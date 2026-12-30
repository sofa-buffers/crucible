# F-0065 — typescript quiets an fp64 signaling NaN once the process is warm

**Status:** ⚪ **WITHDRAWN** — the rule it rests on was changed: a NaN has one encoding now, in every language (documentation#106).
**Issue:** [generator#796](https://github.com/sofa-buffers/generator/issues/796) (closed 2026-12-28 as not planned, in favour of [generator#812](https://github.com/sofa-buffers/generator/issues/812))
**Guard:** corpus/structured — `049_f64_snan.bin` is this reproducer byte for byte; the round-trip gate fails on any NaN written with another pattern than the canonical one (`oracle/nan.py`).

## Resolution

The behaviour below was measured correctly and the finding was right under the spec of its
day. CORELIB_PLAN §4.6 / §6.5 (documentation `693e0db`) now has every encoder write
`0x7FF8000000000000` whatever NaN it holds, and leaves the bits a decoder delivers to the
target. corelib-ts does so since corelib-ts#234, so what Maglev does to a NaN's bits no
longer reaches the wire. Measured 2026-12-30 (node v26.15.1, corelib-ts `6d052f4`): the
reproducer fed 20000 times to one `typescript` process gives 20000 identical canonical lines. The text below describes the state before that change.

**Axis:** reuse invariance, and self-consistency over a long stream (round-trip and
materialized). **Impl:** `typescript` only. Family branch `main`, corelib-ts `936921d`,
sofabgen `0.0.0-20261120192833-22f1e86cff09`, node v26.13.1.

## Reproducer

`f64_snan.bin` (`560a41010000000000f07f07`: `nested.f64` = `0x7FF0000000000001`), fed 20000
times to one driver process. The first records re-encode `...f07f07`; from some hundred
records on, most re-encode `...f87f07` (quiet bit set). The other 19 drivers print one and
the same line 20000 times. Fed once, typescript is correct, which is why the differential
gates are green and why it surfaced as 187 `run-reuse.sh` mismatches over
`corpus/interesting`, with a fresh destination being no protection.

## Mechanism

V8's mid-tier compiler **Maglev** does not keep a NaN's bit pattern. Plain JavaScript shows
it without any SofaBuffers code (`DataView.getFloat64`, then a write of that value, in a
loop; node v26.13.1, x86_64):

| node flags | result |
|---|---|
| `--jitless`, or `--no-maglev --no-turbofan` | bits kept |
| `--no-maglev` (Turbofan on) | bits kept |
| `--no-turbofan` (Maglev on) | quieted on almost every iteration |
| default | quieted while Maglev code is running |

The real driver agrees: 20000 records give 0 quieted under `--no-maglev` and about 19500
under `--no-turbofan`.

With only the writing function optimized the value is quieted, with only the reading one it
is not. Writing through a `Float64Array` or copying bytes from a scratch buffer also quiets
under Maglev (less often), so swapping the writer's store is no fix. A plain JS array of
doubles quiets always, in every tier. ECMA-262 leaves the stored bit pattern of a NaN to the
implementation, so this is not taken to be a V8 bug.

The behaviour depends on the V8 version: node v24.16.0 (V8 13.6) keeps the bits, v26.13.1
(V8 14.6) quiets them. Deterministic form: force Maglev with `--allow-natives-syntax` and
`%OptimizeMaglevOnNextCall` (scripts in the generator#796 comments).

## Spec (superseded)

CORELIB_PLAN (documentation `6edb7960`) §4.6 requires every `NaN` to survive exactly.
§6.5 says that for `fp64` this "is free: a native 64-bit double holds all 64 bits
verbatim". That premise does not hold for JavaScript.

## Attribution

Generated code stores the field as a `number` (`this.o.f64 = v`), and corelib-ts offers no
raw-bits path for `fp64` as it does for `fp32`. A fix needs corelib-ts first, then
generator; documentation §6.5 needs the premise corrected or an `fp64` carve-out.

Not tested: `fp64` array positions.
