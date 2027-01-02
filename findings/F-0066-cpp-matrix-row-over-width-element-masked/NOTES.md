# F-0066 — `corelib-cpp` reads a matrix row without the element width: an over-width value is masked and kept

**Status:** ✅ **RESOLVED** 2027-01-02 by [corelib-cpp#171](https://github.com/sofa-buffers/corelib-cpp/pull/171) (`f980ff5`).
**Guard:** sweep_matrix — the `elem_over*` and `elem_under*` vectors of every integer matrix, blocking in `scripts/run-matrix.sh`. The reproducers are for `schema/probe-matrix.sofab.yaml`, so they cannot go to `corpus/regression`.
**Issue:** [corelib-cpp#170](https://github.com/sofa-buffers/corelib-cpp/issues/170) (filed 2027-01-02)

**Found 2027-01-02** in the review of the suite, by the first schema here that has an array of
numeric arrays. Until then no gate ran the code that reads a row.

## The rule

MESSAGE_SPEC §7.1: an element outside the width of its declared type is `INVALID`, never masked.

## The divergence

| input | bytes | spec | `cpp`, `cpp-fixed` | the other 18 |
|---|---|---|---|---|
| `r0_u8_row_256` | `060301800207` | `R` | `A 0603010007` (value 0) | `R` |
| `r1_i16_row_under` | `1e040181800407` | `R` | accepted, masked to 32767 | `R` |
| `r2_cube_u16_65536` | `7e0603018080040707` | `R` | accepted, masked to 0 | `R` |
| `control_u8_row_255` | `060301ff0107` | `A` | `A` | `A` |

Also affected: u32 and bitfield rows, and a matrix in a struct. Not affected: plain arrays, enum
rows, a row past its count, a row id past the outer count. In the first run 100 of 5841 vectors
were wrong, all of this kind.

## Attribution: the corelib

The width is a schema fact, which usually points at generated code. Here generated code has no way
to state it: it names a container (`MessageSeq<…>`), and the corelib's
`MessageSeq::deserialize()` (`include/sofab/sofab.hpp`, lines 7800, 7809 and 7817 at e7e2f94) calls
`readArray` without its last argument, the `ElemBound`. The container knows the element type, so it
can pass the bound itself. That is what the fix does; boolean and float rows have no bound. The
generator needed no change.
