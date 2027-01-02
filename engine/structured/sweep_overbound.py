#!/usr/bin/env python3
"""Over-bound sweep (MESSAGE_SPEC §7.1) — the third sweep axis.

§7.1: a declared `maxcount` (array) or `maxlen` (string/blob) binds **every** target
regardless of allocation strategy; a value exceeding it is malformed input and MUST
decode as `INVALID` on all implementations. F-0013 (over-index / over-count) and
F-0015 (over-maxlen) established this at specific positions. This sweep applies it at
**every** bounded position and every depth, to catch a codegen that enforces the
bound at some positions but not others (the §7.3 piecemeal-guard pattern).

For each bounded position it emits an over-bound value and expects **all drivers to
reject** (`R`), plus an at-bound control that all drivers must **accept**:

  * maxcount:5 numeric array  -> 6 elements (M>N)          expect R ; control: 5 elements
  * maxcount:5 fp array       -> 6 elements                expect R ; control: 5
  * maxlen:32 string       -> 33 bytes                  expect R ; control: 32
  * maxlen:4  blob         -> 5 bytes                    expect R ; control: 4
  * string_array element   -> a 65-byte element (maxlen 64)  expect R ; control: 64
  * string_array           -> an element id >= count 5 (over-index)  expect R
  * blob_array element      -> the blob analogue of both (over-maxlen + over-index);
                              exercises the _BlobSeq heap path F-0013 left untested.
  * numeric array element   -> a value outside the declared element WIDTH, at both ends
                              for signed types, plus at-bound controls  expect R / A
  * plain integer scalar    -> the same width bound, plus a value whose low 32 bits are in
                              range; expect R; at both ends: identity (64 bit: only these)
  * enum (scalar, array elem) -> outside the DECLARED WIDTH its constants imply, both ends
                              and beyond i32, expect R; at both ends, an undeclared in-width
                              value and (Code) 0 != the default: expect identity
  * bitfield (scalar, elem)  -> over the width its highest pos implies and 2^64-1, expect R;
                              at the top and an undeclared bit: accept; declared bits: identity
  * enum / bitfield array    -> the over-width element LAST as well, and the count vectors

**The width is a bound too** (added 2026-08-03). documentation#32 made a scalar's declared
width a normative validity bound — §1: "not merely a storage hint" — and that binds an
array *element* exactly as it binds a scalar. This axis swept `maxcount` and `maxlen` from the
start; the width arrived later and was never added, while F-0033's four width vectors sat
only at SCALAR positions (the scalars themselves joined this axis with crucible#272). The gap cost F-0052: cpp masking an over-width array element survived
F-0033's closure and took a 4-hour fuzz round to surface. The bound is read from the schema
via `Position.itype` (WP-11 — no literal 255/65535 in this file), and 64-bit widths are
skipped because no encodable value can exceed them.

WP-07 adds, per bounded position, a **mid-magnitude** over (2×bound) and a **large**
over (index `BIG` = 100_000, declared but not materialized — a well-formed element at
a huge index, small input), all expect `R`: F-0013 showed the memory-amplification bug
is a *large-index* class, and a decoder must reject at the header word without sizing a
container to the declared magnitude. (A large *over-maxlen* is inherently declared-huge
+ truncated — the §5.2 precedence corner — so it lives on the malform×truncation axis,
WP-09, not here.)

**Enum and bitfield: the declared width, both sides** (crucible#211, 2026-10-14). MESSAGE_SPEC
§1 bounds an `enum` by the smallest SIGNED type holding every declared constant and a `bitfield`
by the smallest UNSIGNED type holding its highest declared `pos` — not by the set of constants or
the mask the flags form. §7 / §7.1: outside that width is INVALID on every target, whatever its
storage could hold ("an `enum` held in a language's 32- or 64-bit integer is rejected outside the
width its constants declare"); inside it a value is valid even when it names no constant or sets
an undeclared bit, and is never masked. The width comes from `Position.itype`, which
`schema.declared_width` derives from the declaration (the one place that rule lives). An in-width
ENUM value is stored as received (§1), so its vectors expect `identity`; for a BITFIELD the
survival of undeclared bits through a re-encode is a storage choice the spec leaves open (§1: "a
**storage** question the format deliberately leaves open"), so vectors carrying undeclared bits
expect only `accept`, and only the declared-bits control expects `identity`. `accept` drops
the comparison against the INPUT, not the agreement oracle: the drivers must still print the
same value, so the family as built (every profile stores a bitfield as one integer) is held to
keeping the bits. A profile that stores named booleans would split that agreement legally —
the dormant `bitfield-undeclared-bits-storage` entry in oracle/policy.yaml is where it goes.

Positions and wire primitives come from `sweep_positions.py` / `gen.py`.

Usage: python3 engine/structured/sweep_overbound.py [out_dir]
       (default corpus/overbound-sweep)
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gen import (  # noqa: E402
    WT_FIX, WT_SEQ_BEG, WT_SEQ_END, FL_FP32, FL_FP64, FL_STRING, FL_BLOB,
    hdr, varint, fixlen, arr_u, arr_s, arr_fp, scalar_u, scalar_s,
)
from sweep_positions import POSITIONS, INT_RANGE, FULL_RANGE, place  # noqa: E402

# The element-width vectors below were carved out from 2026-08-03 while generator#279 was
# open: this axis is BLOCKING and `cpp` failed all nine of them (F-0052 — the C++ backend
# never armed `readArray`'s `ElemBound`, so an over-width array element was masked and
# kept). #279 landed as generator PR #281 and the carve-out was removed 2026-08-16; the
# axis goes 49 -> 67 vectors, 0 divergences and 0 conformance failures across all 15
# drivers. The reason is kept because it still constrains the axis: the width bound is
# swept at array ELEMENT positions, not only at scalar ones, and exactly that gap is what
# let F-0052 survive F-0033's closure and cost a 4-hour fuzz round to surface.

# A "large but harness-safe" over-bound (WP-07): big enough to catch a decoder that
# allocates per the DECLARED length/count/index (the F-0013 amplification class), small
# enough in *actual* bytes that a conformant decoder rejects at the header word and never
# materializes it. Not so large it OOMs the test if a driver *does* amplify (100k slots /
# 100 KB, not F-0013's 2 M) — a timeout/OOM here is itself a DoS finding.
BIG = 100_000


def _big_fixlen(fid, subtype, declared_len, payload=b"AAAA"):
    """A fixlen field whose word DECLARES `declared_len` bytes but carries only a short
    payload — over FIXLEN/maxlen, so a conformant decoder rejects at the word (§7.1)
    without reading (or allocating) the declared length."""
    return hdr(fid, WT_FIX) + varint((declared_len << 3) | subtype) + payload


def _enum_bits_width(p):
    """The declared-width vectors at one enum / bitfield position, scalar or array (the
    value goes into element 0 of `[v] + [1]*(n-1)`). See the module docstring."""
    lo, hi = INT_RANGE[p.itype]              # a KeyError here = a 64-bit width: nothing to sweep
    is_enum = p.cat in ("scalar_enum", "arr_enum")
    is_arr = p.cat in ("arr_enum", "arr_bits")
    n = p.count

    def at(v, last=False):
        if not is_arr:
            return place(p.path, (scalar_s if is_enum else scalar_u)(p.fid, v))
        vals = [1] * (n - 1) + [v] if last else [v] + [1] * (n - 1)
        return place(p.path, (arr_s if is_enum else arr_u)(p.fid, vals))

    def identity(name, v):
        # the canonical form by construction: one field, framed once — unless the value is the
        # declared default, which the canonical form omits (a scalar only; an array element
        # has no default)
        assert is_arr or v != p.default, f"{p.tag()}: identity value {v} is the default"
        return (name, at(v), "identity")

    tag = p.tag()
    out = []
    if is_enum:
        # the nearest in-width value naming no constant: above the highest constant, else
        # below the lowest, else (constants on both edges, as Level's) the first gap
        undeclared = next(v for v in (*range(max(p.consts) + 1, hi + 1),
                                      *range(min(p.consts) - 1, lo - 1, -1),
                                      *range(lo, hi + 1))
                          if v not in p.consts)
        assert lo <= undeclared <= hi and undeclared not in p.consts
        out += [(f"{tag}_enum_over_width.bin", at(hi + 1), "reject"),
                (f"{tag}_enum_under_width.bin", at(lo - 1), "reject"),
                # a 32-bit holder that wraps instead of checking (§7.1, l.707-711)
                (f"{tag}_enum_over_i32.bin", at(2**31), "reject"),
                (f"{tag}_enum_under_i32.bin", at(-(2**31) - 1), "reject"),
                identity(f"{tag}_enum_at_max_ctl.bin", hi),
                identity(f"{tag}_enum_at_min_ctl.bin", lo),
                identity(f"{tag}_enum_undeclared_ctl.bin", undeclared)]
        if not is_arr and p.default != 0:
            # 0 names no constant here, is in width, and differs from the default: written
            # and kept (§1 "stored as received")
            assert 0 not in p.consts
            out.append(identity(f"{tag}_enum_zero_nondefault_ctl.bin", 0))
    else:
        free = next(b for b in range(int(p.itype[1:])) if b not in p.consts)
        declared = sum(1 << b for b in p.consts)
        out += [(f"{tag}_bits_over_width.bin", at(hi + 1), "reject"),
                # masked to the width this would read back as the at-max value, so a masking
                # port shows as a verdict split (§7: "never silently masked")
                (f"{tag}_bits_over_u64.bin", at(2**64 - 1), "reject"),
                (f"{tag}_bits_at_max_ctl.bin", at(hi), "accept"),
                (f"{tag}_bits_undeclared_ctl.bin", at(1 << free), "accept"),
                identity(f"{tag}_bits_declared_ctl.bin", declared)]
    if is_arr:
        # an element check that stops after the first element
        out.append((f"{tag}_elem_over_width_last.bin", at(hi + 1, last=True), "reject"))
    return out


def _int_scalar_width(p):
    """The declared-width vectors at one plain integer scalar (crucible#272)."""
    lo, hi = FULL_RANGE[p.itype]
    enc = scalar_u if p.cat == "scalar_u" else scalar_s
    tag = p.tag()

    def vec(name, v, expect):
        return (f"{tag}_{name}.bin", place(p.path, enc(p.fid, v)), expect)

    out = [vec("at_max_ctl", hi, "identity")]
    if lo < 0:
        out.append(vec("at_min_ctl", lo, "identity"))
    if p.itype in INT_RANGE:                 # no encodable value exceeds a 64-bit width
        out += [vec("over_width", hi + 1, "reject"),
                # in range again once truncated to 32 bits: a check after the narrowing
                vec("over_u32_wrap", 2**32 + 1, "reject")]
        if lo < 0:
            out += [vec("under_width", lo - 1, "reject"),
                    vec("under_i32_wrap", -(2**32) - 1, "reject")]
    return out


def emit(out_dir):
    vectors = []  # (name, bytes, expect)  expect in {"reject","accept","identity"}

    for p in POSITIONS:
        tag = p.tag()
        if p.cat in ("scalar_u", "scalar_s"):
            vectors += _int_scalar_width(p)
        if p.cat in ("scalar_enum", "scalar_bits", "arr_enum", "arr_bits"):
            vectors += _enum_bits_width(p)
        if p.cat in ("arr_u", "arr_s", "arr_bool", "arr_enum", "arr_bits"):
            n = p.count
            # `arr_bool` is swept here for its COUNT: §7.1 binds an array of boolean
            # exactly like any other array (count 5 is a schema bound, and M > N is
            # INVALID). What it is NOT swept for is the element WIDTH — `INT_RANGE` has
            # no entry for `boolean`, so `rng` below is None and the width vectors are
            # skipped. That is the §4.4 rule, not an omission: a boolean carries no
            # width bound, and the positive half of that ("256 IS a legal true") is
            # asserted by sweep_tolerance.py.
            signed = p.cat in ("arr_s", "arr_enum")
            # `1..n` are legal booleans but non-canonical ones, so at a boolean position
            # they would make this §7.1 count vector assert §4.4's normalization too and
            # go red on G-0042. Elements stay canonical here; §4.4 is sweep_tolerance's.
            vals = (lambda k: [1] * k) if p.cat == "arr_bool" \
                else (lambda k: list(range(1, k + 1)))
            over = arr_s(p.fid, vals(n + 1)) if signed else arr_u(p.fid, vals(n + 1))
            at = arr_s(p.fid, vals(n)) if signed else arr_u(p.fid, vals(n))
            vectors.append((f"{tag}_overcount.bin", place(p.path, over), "reject"))
            vectors.append((f"{tag}_atcount_ctl.bin", place(p.path, at), "accept"))

            # --- the declared ELEMENT WIDTH as a bound (added 2026-08-03, F-0052) ----
            # documentation#32 made a scalar's declared width a normative validity bound
            # (§1: "not merely a storage hint"), and that binds an array element exactly
            # as it binds a scalar. The axis swept `maxcount` and `maxlen` but never the
            # width, and F-0033's width vectors sat only at SCALAR positions — so cpp
            # masking an over-width array element survived F-0033's closure and needed a
            # 4-hour fuzz round to surface (generator#279). The bound comes from the
            # schema via `p.itype`, not a literal.
            # (enum / bitfield arrays: the width vectors are _enum_bits_width's, above)
            rng = INT_RANGE.get(p.itype) if p.cat in ("arr_u", "arr_s") else None
            if rng:
                lo, hi = rng
                enc = arr_s if signed else arr_u
                # first element over the top of the range, the rest well inside
                vectors.append((f"{tag}_elem_over_width.bin",
                                place(p.path, enc(p.fid, [hi + 1] + [1] * (n - 1))),
                                "reject"))
                # the boundary itself must still be accepted — an off-by-one in the
                # check would otherwise pass unnoticed, the shape F-0050 was
                vectors.append((f"{tag}_elem_at_width_ctl.bin",
                                place(p.path, enc(p.fid, [hi] + [1] * (n - 1))),
                                "accept"))
                if lo < 0:
                    # signed: the bound has two ends, and only the negative one exercises
                    # zig-zag's asymmetry (min is representable, min-1 is not)
                    vectors.append((f"{tag}_elem_under_width.bin",
                                    place(p.path, enc(p.fid, [lo - 1] + [1] * (n - 1))),
                                    "reject"))
                    vectors.append((f"{tag}_elem_at_min_ctl.bin",
                                    place(p.path, enc(p.fid, [lo] + [1] * (n - 1))),
                                    "accept"))
            # WP-07: mid-magnitude over (2N elements) — still R (a count-prefixed array
            # can't declare a huge count without materializing the elements, so no BIG here).
            mk = arr_s if signed else arr_u
            vectors.append((f"{tag}_overcount_2x.bin",
                            place(p.path, mk(p.fid, vals(2 * n))), "reject"))
        elif p.cat in ("arr_fp32", "arr_fp64"):
            n = p.count
            fmt, st = ("<f", FL_FP32) if p.cat == "arr_fp32" else ("<d", FL_FP64)
            over = arr_fp(p.fid, [1.0] * (n + 1), fmt, st)
            at = arr_fp(p.fid, [1.0] * n, fmt, st)
            vectors.append((f"{tag}_overcount.bin", place(p.path, over), "reject"))
            vectors.append((f"{tag}_atcount_ctl.bin", place(p.path, at), "accept"))
            vectors.append((f"{tag}_overcount_2x.bin",
                            place(p.path, arr_fp(p.fid, [1.0] * (2 * n), fmt, st)), "reject"))
        elif p.cat == "str":
            m = p.maxlen
            over = fixlen(p.fid, FL_STRING, b"A" * (m + 1))
            at = fixlen(p.fid, FL_STRING, b"A" * m)
            vectors.append((f"{tag}_overmaxlen.bin", place(p.path, over), "reject"))
            vectors.append((f"{tag}_atmaxlen_ctl.bin", place(p.path, at), "accept"))
            # WP-07: mid (2*maxlen bytes) + large declared-but-not-materialized (BIG)
            vectors.append((f"{tag}_overmaxlen_2x.bin",
                            place(p.path, fixlen(p.fid, FL_STRING, b"A" * (2 * m))), "reject"))
            # NB: a large *over-maxlen* is inherently a declared-huge-length + short-payload
            # fixlen, i.e. over-maxlen AND truncated — the §5.2 over-length-vs-INCOMPLETE
            # precedence corner (splits R-vs-I; documentation#15-adjacent). That belongs to
            # the malform×truncation axis (WP-09), not this clean-magnitude axis, so the
            # large over-len case is deliberately NOT here — the large over-INDEX below is
            # the amplification test (declared big, complete element, small input).
        elif p.cat == "blob":
            m = p.maxlen
            over = fixlen(p.fid, FL_BLOB, b"\x11" * (m + 1))
            at = fixlen(p.fid, FL_BLOB, b"\x11" * m)
            vectors.append((f"{tag}_overmaxlen.bin", place(p.path, over), "reject"))
            vectors.append((f"{tag}_atmaxlen_ctl.bin", place(p.path, at), "accept"))
            vectors.append((f"{tag}_overmaxlen_2x.bin",
                            place(p.path, fixlen(p.fid, FL_BLOB, b"\x11" * (2 * m))), "reject"))
        elif p.cat == "seq_wrapper":
            m, n = p.maxlen, p.count
            # element fixlen subtype follows the wrapper's declared element type
            # (str -> FL_STRING, blob -> FL_BLOB) so the ONLY irregularity is the bound.
            st = FL_BLOB if p.elem == "blob" else FL_STRING
            def _wrap(elem):  # one element inside the wrapper sequence
                return hdr(p.fid, WT_SEQ_BEG) + elem + bytes([WT_SEQ_END])
            # over-maxlen element (element 0, m+1 bytes) -> reject
            vectors.append((f"{tag}_elem_overmaxlen.bin",
                            place(p.path, _wrap(fixlen(0, st, b"A" * (m + 1)))), "reject"))
            # over-index element (id == count n, i.e. >= n) -> reject
            vectors.append((f"{tag}_elem_overindex.bin",
                            place(p.path, _wrap(fixlen(n, st, b"A"))), "reject"))
            # at-bound control: element 0, m bytes -> accept
            vectors.append((f"{tag}_elem_atmaxlen_ctl.bin",
                            place(p.path, _wrap(fixlen(0, st, b"A" * m))), "accept"))
            # WP-07: mid + large over-INDEX (element id 2N / BIG — declared, small input;
            # a decoder must reject without sizing a container to the index — the F-0013
            # amplification class). The element itself is well-formed, so no truncation.
            vectors.append((f"{tag}_elem_overindex_2x.bin",
                            place(p.path, _wrap(fixlen(2 * n, st, b"A"))), "reject"))
            vectors.append((f"{tag}_elem_overindex_big.bin",
                            place(p.path, _wrap(fixlen(BIG, st, b"A"))), "reject"))

    os.makedirs(out_dir, exist_ok=True)
    for name, data, _ in vectors:
        with open(os.path.join(out_dir, name), "wb") as fh:
            fh.write(data)
    by = {}
    for _, _, exp in vectors:
        by[exp] = by.get(exp, 0) + 1
    print(f"{len(vectors)} vectors: " + ", ".join(f"{k}={v}" for k, v in sorted(by.items())))
    return vectors


# --- union pass (schema/probe-union.sofab.yaml) ------------------------------
# WP-01: §7.1 over the union schema's bounded members — as_text (maxlen 16) and
# as_blob (maxlen 8). A member over its maxlen is malformed input and MUST decode as
# INVALID on all implementations, exactly like a bounded field at any other position;
# an at-bound member is a valid single-member union (accept control). maxlen is a
# schema fact, so a divergence here points at generated code, not the corelib.
def emit_union(out_dir):
    from sweep_positions import UNION_MEMBER_POSITIONS, place  # noqa: E402
    vectors = []
    for p in UNION_MEMBER_POSITIONS:
        if p.cat not in ("str", "blob"):
            continue
        st = FL_STRING if p.cat == "str" else FL_BLOB
        fill = b"A" if p.cat == "str" else b"\x11"
        m = p.maxlen
        vectors.append((f"u_{p.tag()}_overmaxlen.bin",
                        place(p.path, fixlen(p.fid, st, fill * (m + 1))), "reject"))
        vectors.append((f"u_{p.tag()}_atmaxlen_ctl.bin",
                        place(p.path, fixlen(p.fid, st, fill * m)), "accept"))

    os.makedirs(out_dir, exist_ok=True)
    for name, data, _ in vectors:
        with open(os.path.join(out_dir, name), "wb") as fh:
            fh.write(data)
    return vectors


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "corpus/overbound-sweep"
    emit(out)
