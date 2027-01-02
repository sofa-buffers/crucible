# F-0067 — `corelib-cpp`: a matrix row of the other float type is skipped, but still lengthens the array

**Status:** 🔴 **OPEN** — filed 2027-01-02 against corelib-cpp.
**Issue:** [corelib-cpp#173](https://github.com/sofa-buffers/corelib-cpp/issues/173) (filed 2027-01-02)

**Found 2027-01-02** by a random message (`sweep_random.py`, `hit_6_0_46`) on
`schema/probe-matrix.sofab.yaml`, minimized to five bytes.

## The rule

MESSAGE_SPEC §7.3 (`main@75d2e30`): a `fixlen` field with another subtype than the declared one
"MUST be skipped, exactly as a field with an unknown id is skipped". An unknown id does not change
the length of an array.

## The divergence

`f32m` (id 8) is an array of `fp32` arrays, `f64m` (id 9) of `fp64` arrays.

| input | bytes | spec | `cpp` | `c`, `cpp-c-cpp`, `go`, `py-pure`, `csharp`, `java` |
|---|---|---|---|---|
| `r0_fp32_matrix_fp64_row` | `46150141000000000000000007` | `A` (no rows) | `A 4615002007` (three empty rows) | `A` |
| `r1_fp32_matrix_empty_fp64_row` | `4615004107` | `A` | `A 4615002007` | `A` |
| `r2_fp64_matrix_fp32_row` | `4e1501200000000007` | `A` | `A 4e15004107` | `A` |
| `control_fp32_matrix_integer_row` | `4613010507` | `A` | `A` | `A` |

## Attribution: the corelib

`MessageSeq::deserialize()` (`include/sofab/sofab.hpp`, a9243e3) compares the wire type with
`elemWire` before it places the row. `fp32` and `fp64` arrays share that wire type and differ in the
subtype of the `fixlen_word`, which is only looked at by the read after `emplace_back()`. Generated
code names the container with its row type, so the corelib has all it needs; `StringSeq` and
`BlobSeq` publish their subtype as `elemFix`.
