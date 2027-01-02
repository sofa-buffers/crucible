#!/usr/bin/env sh
# Run the **Rust** coverage engine for one corelib variant — a further steering engine
# beside C, Go and Java (crucible#273; scripts/fuzz-go.sh says why one per language).
#
# corelib-rs-no-std is the reason it exists: its generated types are fixed-capacity
# containers, code that neither the C nor the Go decoder has. The target
# (drivers/rust/fuzz_probe.rs) also compares the chunked decode and the streaming encode
# with the whole-buffer ones, so one run covers block and streaming paths.
#
# libFuzzer through cargo-fuzz's runtime crate, with ASan. The image has the stable
# toolchain only; RUSTC_BOOTSTRAP=1 lets it accept the one unstable flag ASan needs.
#
#   ./scripts/fuzz-rust.sh                 # rs-no-std
#   ./scripts/fuzz-rust.sh rs              # corelib-rs (std)
#   ./scripts/fuzz-rust.sh rs-no-std-dyn   # rs-no-std with allow_dynamic
#
# Env:
#   FUZZ_TIME=<seconds>   wall-clock budget (default 120)
#   CORPUS=<dir>          corpus to seed from and harvest into (default corpus/interesting)
#   FUZZ_SCHEMA=<file>    fuzz another schema (default schema/probe.sofab.yaml). The message must
#                         be keyed `probe`; use it with a CORPUS of that schema's own.
#   FUZZ_SEEDS=<dir>      the read-only seed dir (default corpus/seeds)
#
# Exit 1 on a finding (the input is in corpus/crashes/rust-*); the harvest happens either way.
set -eu

VARIANT="${1:-rs-no-std}"
ROOT=$(cd "$(dirname "$0")/.." && pwd)
FUZZ_TIME="${FUZZ_TIME:-120}"
CORP="${CORPUS:-$ROOT/corpus/interesting}"
SEEDS_DIR="${FUZZ_SEEDS:-$ROOT/corpus/seeds}"
SCHEMA_FILE="${FUZZ_SCHEMA:-$ROOT/schema/probe.sofab.yaml}"
CRASH="$ROOT/corpus/crashes"
TAG="rust-fuzz:$VARIANT"
CFGS="--check-cfg cfg(crucible_reuse)"

case "$VARIANT" in
    rs)            CORELIB="$ROOT/vendor/corelib-rs";        CFG="targets: { rust: {} }"
                   CFGS="$CFGS --cfg crucible_reuse" ;;
    rs-no-std)     CORELIB="$ROOT/vendor/corelib-rs-no-std"; CFG="targets: { rust: { corelib: rs-no-std } }" ;;
    rs-no-std-dyn) CORELIB="$ROOT/vendor/corelib-rs-no-std"
                   CFG="targets: { rust: { corelib: rs-no-std, allow_dynamic: true } }" ;;
    *) echo "unknown variant '$VARIANT' (want: rs | rs-no-std | rs-no-std-dyn)" >&2; exit 2 ;;
esac
command -v cargo >/dev/null || { echo "error: cargo not on PATH (use the devcontainer)" >&2; exit 1; }
[ -x "$ROOT/tools/sofabgen" ] || { echo "missing tools/sofabgen — run scripts/bootstrap.sh" >&2; exit 1; }
mkdir -p "$CORP" "$CRASH"

# --- build: a crate of its own, beside the replay driver's (which stays untouched) ----------
OUT="$ROOT/drivers/rust/build/fuzz-$VARIANT"
mkdir -p "$OUT"; rm -rf "$OUT/gen" "$OUT/fuzz"; mkdir -p "$OUT/gen" "$OUT/fuzz"
printf 'generic:\n  emit: project\n%s\n' "$CFG" > "$OUT/cfg.yaml"
echo "==> [$TAG] generating from $(basename "$SCHEMA_FILE")" >&2
"$ROOT/tools/sofabgen" --config "$OUT/cfg.yaml" --lang rust --in "$SCHEMA_FILE" --out "$OUT/gen" >&2
sed -i "s#\${SOFAB_RS_CORELIB}#$CORELIB#" "$OUT/gen/Cargo.toml"

if [ "$VARIANT" = rs ]; then     # the std project is a binary without a lib: take its module
    PREAMBLE='#[path = "../gen/src/message.rs"]\n#[allow(dead_code)]\nmod message;\nuse message::{Probe, DecodeError};\n'
    DEPS=$(printf 'sofab = { package = "sofa-buffers-corelib", path = "%s" }\nserde = { version = "1", features = ["derive"] }' "$CORELIB")
else                             # default-features off: the lib as a bare-metal user builds it
    PREAMBLE='use sofabuffers_generated::{Probe, DecodeError};\n'
    DEPS=$(printf 'sofabuffers-generated = { path = "../gen", default-features = false }\n%s' \
        "$(grep '^sofab = ' "$OUT/gen/Cargo.toml")")
fi
{ sed -n '/^\/\//p' "$ROOT/drivers/rust/fuzz_probe.rs"; echo '#![no_main]'
  # shellcheck disable=SC2059
  printf "$PREAMBLE"
  sed -e '/^\/\//d' -e '/^#!\[no_main\]/d' "$ROOT/drivers/rust/fuzz_probe.rs"; } > "$OUT/fuzz/main.rs"
cat > "$OUT/fuzz/Cargo.toml" <<TOML
[package]
name = "crucible-fuzz"
version = "0.0.0"
edition = "2021"
[dependencies]
libfuzzer-sys = "0.4"
$DEPS
[[bin]]
name = "fuzz_probe"
path = "main.rs"
[profile.release]
debug = 1
debug-assertions = true
overflow-checks = true
[workspace]
TOML

echo "==> [$TAG] cargo build (libFuzzer + ASan)" >&2
( cd "$OUT/fuzz" && RUSTC_BOOTSTRAP=1 CARGO_TARGET_DIR="$OUT/target" \
    RUSTFLAGS="-Zsanitizer=address -Cpasses=sancov-module -Cllvm-args=-sanitizer-coverage-level=4 \
-Cllvm-args=-sanitizer-coverage-inline-8bit-counters -Cllvm-args=-sanitizer-coverage-pc-table \
-Cllvm-args=-sanitizer-coverage-trace-compares -Ccodegen-units=1 $CFGS --cfg fuzzing --check-cfg cfg(fuzzing)" \
    cargo build -q --release --target "$(rustc -vV | sed -n 's/^host: //p')" >&2 )
BIN=$(ls "$OUT"/target/*/release/fuzz_probe)

# --- fuzz ------------------------------------------------------------------------------------
# As in fuzz-java.sh: new inputs go to a directory of their own, and only those that add
# coverage are written (-reduce_inputs=0).
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
mkdir "$TMP/new"
set -- "$TMP/new" "$CORP" "$SEEDS_DIR"
for d in "$ROOT"/findings/*/; do [ -d "$d" ] && set -- "$@" "$d"; done
echo "==> [$TAG] fuzzing ${FUZZ_TIME}s (corpus: $(basename "$CORP"))" >&2
rc=0
ASAN_OPTIONS="${ASAN_OPTIONS:-detect_leaks=0}" "$BIN" "$@" \
    -reduce_inputs=0 -max_total_time="$FUZZ_TIME" -timeout=25 -rss_limit_mb=4096 \
    -print_final_stats=1 -artifact_prefix="$CRASH/rust-$VARIANT-" >"$TMP/log" 2>&1 || rc=$?
grep -E 'INITED|DONE|stat::(number|average|peak)' "$TMP/log" >&2 || true
[ "$rc" -eq 0 ] || { echo "==> [$TAG] FINDING (status $rc), input in corpus/crashes/rust-$VARIANT-*:" >&2
    grep -a -A3 "^thread .*panicked at" "$TMP/log" >&2 || true   # the message, which the backtrace pushes out of the tail
    tail -40 "$TMP/log" >&2; }

new=0
for f in "$TMP/new"/*; do
    [ -f "$f" ] || continue
    h=$(sha1sum "$f" | cut -d' ' -f1)
    [ -f "$CORP/$h" ] && continue
    cp "$f" "$CORP/$h"
    new=$((new + 1))
done
echo "==> [$TAG] $new new input(s) harvested into $(basename "$CORP")" >&2
[ "$rc" -eq 0 ] || exit 1
