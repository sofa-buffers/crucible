#!/usr/bin/env sh
# Run the **Java** coverage engine — a further steering engine beside C and Go
# (crucible#273; scripts/fuzz-go.sh says why one per language is worth having).
#
# Jazzer (libFuzzer for the JVM) instruments the generated `message` classes and
# corelib-java and mutates towards new coverage in them. Its inputs are raw bytes named by
# their SHA-1, like the C pacemaker's, so nothing has to be converted. New inputs are
# written to a directory of their own and copied into the corpus afterwards, so the run can
# say how many it contributed.
#
# Jazzer is not in the image (`jazzer` on PATH there is Jazzer.js, for node). The pinned
# release is fetched once into drivers/java/build/jazzer and checked against its SHA-256.
#
# Env:
#   FUZZ_TIME=<seconds>   wall-clock budget (default 120)
#   CORPUS=<dir>          corpus to seed from and harvest into (default corpus/interesting)
#   FUZZ_SCHEMA=<file>    fuzz another schema (default schema/probe.sofab.yaml). The message must
#                         be keyed `probe`; use it with a CORPUS of that schema's own.
#   FUZZ_SEEDS=<dir>      the read-only seed dir (default corpus/seeds)
#   JAZZER=<path>         use this Jazzer launcher instead of fetching one
#
# Exit 1 when Jazzer reported a finding or could not run; the harvest happens either way.
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
JDIR="$ROOT/drivers/java"
FUZZ_TIME="${FUZZ_TIME:-120}"
CORP="${CORPUS:-$ROOT/corpus/interesting}"
SEEDS_DIR="${FUZZ_SEEDS:-$ROOT/corpus/seeds}"
CRASH="$ROOT/corpus/crashes"
JAR="$ROOT/vendor/corelib-java/target/sofab.jar"

JAZZER_VERSION=0.30.0
case "$(uname -m)" in
    x86_64)        JZ_ASSET=jazzer-linux-x86-64.tar.gz
                   JZ_SHA=6eeaf0026d75599b07527d93b576593ce847cfca8b337a579971a5a9cdf792d0 ;;
    aarch64|arm64) JZ_ASSET=jazzer-linux-arm64.tar.gz
                   JZ_SHA=16636a4d3e98f1d3a7fcf59d4ab37f5be1d1ad6df9d94d5c3ca8de644838e369 ;;
    *) echo "error: no Jazzer release for $(uname -m)" >&2; exit 1 ;;
esac

command -v javac >/dev/null || { echo "error: javac not on PATH (use the devcontainer)" >&2; exit 1; }
mkdir -p "$CORP" "$CRASH" "$JDIR/build"

if [ -z "${JAZZER:-}" ]; then
    JZ_DIR="$JDIR/build/jazzer/$JAZZER_VERSION"
    JAZZER="$JZ_DIR/jazzer"
    if [ ! -x "$JAZZER" ]; then
        echo "==> [java-fuzz] fetching Jazzer $JAZZER_VERSION" >&2
        mkdir -p "$JZ_DIR"
        curl -fsSL --retry 3 -o "$JZ_DIR/$JZ_ASSET" \
            "https://github.com/CodeIntelligenceTesting/jazzer/releases/download/v$JAZZER_VERSION/$JZ_ASSET"
        echo "$JZ_SHA  $JZ_DIR/$JZ_ASSET" | sha256sum -c - >/dev/null || {
            echo "error: checksum mismatch on $JZ_ASSET" >&2; rm -f "$JZ_DIR/$JZ_ASSET"; exit 1; }
        tar -xzf "$JZ_DIR/$JZ_ASSET" -C "$JZ_DIR"
        rm -f "$JZ_DIR/$JZ_ASSET"
    fi
fi

# --- build: the generated classes via the driver's own build, plus the fuzz target ---------
[ -n "${FUZZ_SCHEMA:-}" ] && { SCHEMA="$FUZZ_SCHEMA"; export SCHEMA; }
echo "==> [java-fuzz] building the probe classes${FUZZ_SCHEMA:+ from $(basename "$FUZZ_SCHEMA")} + the fuzz target" >&2
sh "$JDIR/build.sh" >/dev/null
# another schema's classes are in drivers/java/build now: SKIP_BUILD must not reuse them
[ -n "${FUZZ_SCHEMA:-}" ] && rm -f "$ROOT"/drivers/.roster-build-*
FCLASSES="$JDIR/build/fuzz-classes"
rm -rf "$FCLASSES"; mkdir -p "$FCLASSES"
javac -cp "$JDIR/build/classes:$JAR" -d "$FCLASSES" "$JDIR/FuzzProbe.java" >&2

# --- fuzz ----------------------------------------------------------------------------------
# The first directory is the writable one; the rest are read-only seeds. A finding does not
# end the run (--keep_going), so one known crash cannot eat the night's budget.
# -reduce_inputs=0: write an input only for new coverage, not also every smaller spelling of
# an old one. Measured on `probe`: 2337 files for 15 new edges with reduction on (300 s), 73
# files for 13 without (180 s), and every file is replayed through the whole roster from then on.
OUT=$(mktemp -d); trap 'rm -rf "$OUT"' EXIT
mkdir "$OUT/new"
set -- "$OUT/new" "$CORP" "$SEEDS_DIR"
for d in "$ROOT"/findings/*/; do [ -d "$d" ] && set -- "$@" "$d"; done

echo "==> [java-fuzz] fuzzing ${FUZZ_TIME}s (Jazzer $JAZZER_VERSION, corpus: $(basename "$CORP"))" >&2
rc=0
"$JAZZER" --cp="$FCLASSES:$JDIR/build/classes:$JAR" --target_class=crucible.FuzzProbe \
    --instrumentation_includes='message.**:org.sofabuffers.**' \
    --custom_hook_includes='message.**:org.sofabuffers.**' \
    --keep_going=10 --reproducer_path="$OUT" --jvm_args=-Xmx1g \
    -reduce_inputs=0 -max_total_time="$FUZZ_TIME" -timeout=25 -rss_limit_mb=4096 -print_final_stats=1 \
    -artifact_prefix="$CRASH/java-" "$@" >"$OUT/log" 2>&1 || rc=$?
grep -E 'INITED|DONE|stat::|== Java Exception|^Caused by|AssertionError|SUMMARY|ERROR|DEDUP_TOKEN|crash-|timeout-|oom-' "$OUT/log" >&2 || true
# With --keep_going Jazzer exits 0 when the time is up, findings or not, so they are counted
# here: a crash that leaves the step green is a crash nobody looks at.
found=$(grep -c '^== Java Exception' "$OUT/log" || true)
[ "$found" -eq 0 ] || { echo "==> [java-fuzz] $found finding(s), inputs in corpus/crashes/java-*" >&2; [ "$rc" -ne 0 ] || rc=77; }
[ "$rc" -eq 0 ] || { echo "==> [java-fuzz] the end of Jazzer's log (status $rc):" >&2; tail -40 "$OUT/log" >&2; }

# --- harvest --------------------------------------------------------------------------------
new=0
for f in "$OUT/new"/*; do
    [ -f "$f" ] || continue
    h=$(sha1sum "$f" | cut -d' ' -f1)
    [ -f "$CORP/$h" ] && continue
    cp "$f" "$CORP/$h"
    new=$((new + 1))
done
echo "==> [java-fuzz] $new new input(s) harvested into $(basename "$CORP")" >&2
[ "$rc" -eq 0 ] || exit 1
