#!/usr/bin/env sh
# Matrix suite: arrays whose elements are arrays of numbers (schema/probe-matrix.sofab.yaml).
#
# Four passes over one schema. The corpus is generated: engine/structured/sweep_matrix.py states
# the rules of a row one by one, sweep_random.py adds messages nobody thought of.
#   1. differential and spec  -- do the drivers agree, and with oracle/spec_decoder.py (run.sh)
#   2. conformance            -- each vector's own expectation (sweep_run.py --matrix)
#   3. chunk, encode, reuse   -- a driver against itself (run-chunked.sh, run-encode.sh, run-reuse.sh)
#   4. materialized           -- the decoded value, again against the spec (materialize.sh)
#
#   ./scripts/run-matrix.sh
set -u
ROOT=$(cd "$(dirname "$0")/.." && pwd)
export SCHEMA="$ROOT/schema/probe-matrix.sofab.yaml"
DIR=$(mktemp -d)
trap 'rm -rf "$DIR"' EXIT
rc=0

echo "==> [matrix] generating the corpus" >&2
python3 "$ROOT/engine/structured/sweep_matrix.py" "$DIR" >&2 || exit 1
python3 "$ROOT/engine/structured/sweep_random.py" "$SCHEMA" "$DIR" >&2 || exit 1

echo "==> [matrix] 1/4 differential, and the spec decoder" >&2
CORPUS="$DIR" "$ROOT/scripts/run.sh" || rc=1
echo "==> [matrix] 2/4 conformance" >&2
python3 "$ROOT/engine/structured/sweep_run.py" --matrix || rc=1
echo "==> [matrix] 3/4 chunk, encode and reuse invariance" >&2
CORPUS="$DIR" "$ROOT/scripts/run-chunked.sh" --modes chunk,scrub || rc=1
CORPUS="$DIR" "$ROOT/scripts/run-encode.sh" || rc=1
CORPUS="$DIR" PRIMERS="$DIR" "$ROOT/scripts/run-reuse.sh" || rc=1
echo "==> [matrix] 4/4 the decoded value" >&2
CORPUS="$DIR" "$ROOT/scripts/materialize.sh" || rc=1

# RESTORE=0 skips it, as in run-union-deep.sh: nothing runs on these binaries afterwards.
if [ "${RESTORE:-1}" != "0" ]; then
    echo "==> [matrix] restoring probe binaries" >&2
    SCHEMA="$ROOT/schema/probe.sofab.yaml" CORPUS="$ROOT/corpus/seeds" "$ROOT/scripts/run.sh" >/dev/null || true
fi
exit $rc
