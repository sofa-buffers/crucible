#!/usr/bin/env sh
# Crucible limit-mode differential loop (crucible#10 / generator#102).
#
# Limit mode exercises the receiver-side decode caps (max_dyn_array_count /
# max_dyn_string_len / max_dyn_blob_len) that bind only schema-*unbounded* fields.
# It builds a HEAP-ONLY roster from the unbounded probe (schema/probe-dyn.sofab.yaml)
# with identical caps baked into every driver, then feeds the corpus/limits vectors
# and checks that every driver answers L over the cap and A under it. Agreement alone would
# also hold if none of them applied a cap. Because the caps are identical across the roster, a
# disagreement is a real verdict finding — see
# oracle/canonical.md ("The fourth verdict `L`").
#
#   ./scripts/run-limits.sh          # cap = 8, corpus/limits
#   LIMITS=16 ./scripts/run-limits.sh
#   CORPUS=path ./scripts/run-limits.sh
#
# Roster (heap targets only): the fixed-capacity profiles — c, c-cpp, rust-nostd —
# refuse to generate an unbounded field, so they are out by construction. cpp now
# runs the FULL heap roster in every dimension: G-0009 / generator#112 (sofabgen
# 0.16.0 emitted the unbounded array as std::array<T,0>, decoding an accepted array
# to empty) is FIXED in sofabgen 0.16.1 (commit 7899c4b -> std::vector); verified
# 2026-07-15 that cpp matches the family on the arr vectors (under/at/over-cap) and
# on the old repro `03 03 07 08 09` -> `[7,8,9]`. cpp's string/blob caps were always
# correct.
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
CAP="${LIMITS:-8}"
CORPUS="${CORPUS:-$ROOT/corpus/limits}"

# Bootstrap vendor/ + tools/ if missing.
[ -x "$ROOT/tools/sofabgen" ] || "$ROOT/scripts/bootstrap.sh"

echo "==> building heap roster in limit mode (schema=probe-dyn, caps=$CAP)" >&2
# Every heap driver's build.sh reads SCHEMA + LIMITS from the environment.
export SCHEMA="$ROOT/schema/probe-dyn.sofab.yaml"
export LIMITS="$CAP"
# The heap subset of drivers/roster — the rows tagged `limits`. Membership takes BOTH
# halves: a heap profile (a fixed-capacity one cannot represent an unbounded field at
# all) and a corelib whose Error carries LIMIT_EXCEEDED, so the driver can emit `L`.
# That is why `cpp` is in and its three sibling C++ configurations are not — cpp-fixed
# and c-cpp are fixed-capacity, and c-cpp-dyn is growable but the C wrapper's Error has
# no such code. dart qualifies (growable List<...>, and its generated tryDecode bakes
# the max_dyn_* caps into a DecoderLimits).
# NOT `roster.sh build limits | tr ...`: a pipeline's status is its LAST command's, so
# `tr` succeeding hid every failed driver build behind it. `set -e` never fired, the gate
# compared whatever had been built before the break, and reported OK — on 2026-09-14 that
# was 6 of the 12 declared drivers, because the TypeScript build died and the loop stopped
# there. A gate that goes green on a broken build is worse than no gate, so the build runs
# on its own (status visible to `set -e`) and the reshaping happens afterwards.
ALL=$("$ROOT/scripts/roster.sh" build limits)
ALL=$(printf '%s\n' "$ALL" | tr '\n' ' ')
unset SCHEMA LIMITS  # don't leak the limit config into anything downstream

# Optional per-driver hang budget (seconds); unset → comparator defaults to
# max(30, 0.25 x corpus size).
TIMEOUT_ARG=""
[ -n "${TIMEOUT:-}" ] && TIMEOUT_ARG="--timeout $TIMEOUT"

fail=0
run_dim() {
    dim="$1"; shift
    [ -d "$CORPUS/$dim" ] || { echo "==> [$dim] no vectors at $CORPUS/$dim — nothing tested" >&2; fail=1; return; }
    n=$(find "$CORPUS/$dim" -type f -name '*.bin' | wc -l | tr -d ' ')
    echo "==> limit mode :: $dim dimension ($n vector(s))" >&2
    # shellcheck disable=SC2086
    python3 "$ROOT/oracle/comparator.py" --corpus "$CORPUS/$dim" --policy "$ROOT/oracle/policy.yaml" $TIMEOUT_ARG "$@" || fail=1
}

# The names state the answer: over_* is past the cap, under_* and at_* are not.
# They hold for the default cap of 8; another LIMITS compares the drivers only.
expect() { [ "$CAP" = 8 ] || return 0; for _e in "$@"; do printf -- '--expect %s ' "$_e"; done; }
# shellcheck disable=SC2046
run_dim arr $(expect over_=L under_=A at_=A) $ALL
# shellcheck disable=SC2046
run_dim str $(expect over_=L under_=A at_=A) $ALL
# shellcheck disable=SC2046
run_dim blb $(expect over_=L under_=A at_=A) $ALL
# Not a cap dimension: probe-dyn is the only schema with a non-empty array `default:`, and
# this gate is the only one that builds against it. MESSAGE_SPEC §2's empty-frame table
# says an array wrapper is the one position where a conformant encoder emits an empty
# frame — and only where the declared default is non-empty, because otherwise "absent"
# and "explicitly empty" would denote the same value. `def_arr` (id 3, default [7, 9])
# makes the distinction exist; the vectors are built by engine/structured/isolates.py.
run_dim default $ALL

if [ "$fail" -ne 0 ]; then
    echo "==> limit mode: DIVERGENCE(S) found" >&2
    exit 1
fi
echo "==> limit mode: roster agrees across all dimensions" >&2
