#!/usr/bin/env python3
"""Shared schema-position model for the structured *sweep* family.

A sweep enumerates one normative rule across **every field position** in the
schema and expects all drivers to agree; a divergence is a finding. The wire-type
sweep (`wiretype_sweep.py`, §7.3) proved the method — it found F-0022 and F-0023,
two positions the piecemeal §7.3 guard had missed. The bugs live wherever a rule is
enforced at *some* positions but not all, so **position completeness is the whole
game**: this module is the single, shared enumeration every axis builds on, so a new
axis (a new rule) is one function and no axis can silently omit a position.

**This is the ONE position model** (WP-11): `wiretype_sweep.py` used to carry its own
parallel list (a schema change had to be mirrored twice); it now consumes `POSITIONS`
via `CAT_TO_CONSTRUCT`. The wrapper-**element** positions (`string_array`/`blob_array`
element 0) live here too, so every axis — not just §7.3 — sweeps them.

A `Position` is one field slot in `schema/probe.sofab.yaml`:

  path   enclosing sequence ids to open to reach it (empty = root)
  fid    the field id in that scope
  cat    category — how the field is shaped on the wire:
           'scalar_u' 'scalar_s'                     integer scalars
           'scalar_bool' 'arr_bool'                  §4.4 booleans — the unsigned wire
                                                     form (so §7.3/§4.6/§7.4 treat them
                                                     as unsigned, via CAT_TO_CONSTRUCT)
                                                     but their OWN value rule: every
                                                     non-zero reads as true and carries
                                                     no width bound
           'scalar_enum' 'arr_enum'                  an `enum` (crucible#211) — the SIGNED wire
                                                     form (S / ARR_S, MESSAGE_SPEC §7.3) but its
                                                     OWN value rule: bounded by the DECLARED WIDTH
                                                     its constants imply (`itype`, §1), and a field
                                                     may declare a non-zero `default`
           'scalar_bits' 'arr_bits'                  a `bitfield` — the UNSIGNED wire form (U /
                                                     ARR_U), bounded by the width its highest `pos`
                                                     implies (`itype`, §1)
           'fp32' 'fp64' 'str' 'blob'                fixlen leaves
           'arr_u' 'arr_s' 'arr_fp32' 'arr_fp64'     compact/fixlen arrays
           'seq_struct'                               a struct sequence (opens a scope)
           'seq_wrapper'                              an array-wrapper sequence (a value)
           'welem_str' 'welem_blob'                   a wrapper *element* (a fixlen leaf
                                                      inside a wrapper sequence)
  elem   for a wrapper, the element category ('str' for string_array,
         'blob' for blob_array)
  itype  the declared integer width: a plain integer scalar's type, an array's element
         type, and for an enum / bitfield (scalar or array) the width `schema.declared_width` derives from its declaration
  default  an enum / bitfield scalar's declared default (0 unless the schema names one)
  consts an enum's declared constant values / a bitfield's declared bit positions

Every axis filters positions by `cat` (e.g. §7.4 repeated-id cares about the
sequence positions; §7.1 over-bound cares about arrays and bounded strings/blobs;
§4.6 reserved-subtype and §7.3 wiretype sweep *every* position, wrapper elements
included).

**Counts and maxlens are derived from the schema** (WP-11): no bare `5`/`64`/`32`/`4`
literals that silently desync — `_BOUNDS` reads them from `schema/probe.sofab.yaml`,
the single source, so a schema `maxcount`/`maxlen` change flows through automatically.

Wire primitives come from `gen.py` (the one reference encoder) so a wire change
cannot desync any sweep.
"""
import os
import struct
import sys
from dataclasses import dataclass, field as dc_field

import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gen import (  # noqa: E402
    WT_SEQ_BEG, WT_SEQ_END, FL_FP32, FL_FP64, FL_STRING, FL_BLOB,
    hdr, scalar_u, scalar_s, fixlen, arr_u, arr_s, arr_fp,
)
import schema  # noqa: E402  (declared_width / declared_default: the one place that rule lives)

SCHEMA = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                      "..", "..", "schema", "probe.sofab.yaml")


# Inclusive value range a declared integer width admits (§1: "a validity bound, not
# merely a storage hint"). 64-bit widths are omitted deliberately — their range is the
# wire accumulator's own, so no encodable value exceeds them and there is nothing to
# sweep. Mirrors corelib-cpp's `ElemBound::of<E>()`, which is likewise unarmed at 64 bit.
INT_RANGE = {
    "u8":  (0, 255),                  "i8":  (-128, 127),
    "u16": (0, 65535),                "i16": (-32768, 32767),
    "u32": (0, 4294967295),           "i32": (-2**31, 2**31 - 1),
}
# With the 64-bit widths: for the at-limit controls, which those have too.
FULL_RANGE = {**INT_RANGE, "u64": (0, 2**64 - 1), "i64": (-2**63, 2**63 - 1)}


def _consts(spec, root):
    """An enum's declared constant values, or a bitfield's declared `pos`es (sorted)."""
    if spec["type"] == "enum":
        return tuple(sorted(schema.enum_values(spec, root)))
    return tuple(sorted(f["pos"] for f in schema.bitfield_flags(spec, root).values()))


def _load_bounds(path=SCHEMA):
    """(enclosing-id-path, field-id) -> {'count', 'maxlen'} from the schema YAML — the
    single source for every bound the sweeps enforce (WP-11: no literal 5/64/32/4)."""
    with open(path) as fh:
        y = yaml.safe_load(fh)
    (_, mspec), = y["messages"].items()          # the schema carries a single message
    out = {}

    def walk(fields, scope):
        for _, spec in fields.items():
            fid = spec["id"]
            t = spec["type"]
            b = {}
            if t == "array":
                it = spec["items"]
                b["count"] = spec.get("maxcount", 0)
                if "maxlen" in it:
                    b["maxlen"] = it["maxlen"]
                # The declared ELEMENT type. Since documentation#32 a scalar's declared
                # width is a normative validity bound (§1/§7.1), and that binds an array
                # element as much as a scalar — the axis needs the width from the schema
                # rather than a literal (WP-11). F-0052 is what the gap cost.
                b["itype"] = it.get("type", "")
                if b["itype"] in ("enum", "bitfield"):
                    # an enum / bitfield element is bounded by its DECLARED WIDTH (§1, §3)
                    b["consts"] = _consts(it, y)
                    b["itype"] = schema.declared_width(it, y)
            elif t in ("enum", "bitfield"):
                b["itype"] = schema.declared_width(spec, y)
                b["default"] = schema.declared_default(spec, y)
                b["consts"] = _consts(spec, y)
            elif t in FULL_RANGE:
                b["itype"] = t                        # a plain integer scalar: its own type
            elif t in ("string", "blob") and "maxlen" in spec:
                b["maxlen"] = spec["maxlen"]
            out[(tuple(scope), fid)] = b
            if t == "struct":
                walk(spec["fields"], scope + [fid])
            elif t == "array" and spec["items"].get("type") == "struct":
                # struct_array (WP-05): the element struct's own fields, keyed under
                # the element-0 scope (wrapper id, element index 0)
                walk(spec["items"]["fields"], scope + [fid, 0])

    walk(mspec["payload"], [])
    return out


_BOUNDS = _load_bounds()


def _count(path, fid):
    return _BOUNDS.get((path, fid), {}).get("count", 0)


def _maxlen(path, fid):
    return _BOUNDS.get((path, fid), {}).get("maxlen", 0)


def _itype(path, fid):
    """The declared type of an integer scalar, the element type of an array position
    ('u8', 'i16', 'fp32', …), or the declared width of an enum / bitfield scalar."""
    return _BOUNDS.get((path, fid), {}).get("itype", "")


def _default(path, fid):
    """The declared default of an enum / bitfield scalar (0 when none)."""
    return _BOUNDS.get((path, fid), {}).get("default", 0)


def _decl(path, fid):
    """An enum's declared constants / a bitfield's declared positions (scalar or array)."""
    return _BOUNDS.get((path, fid), {}).get("consts", ())


@dataclass(frozen=True)
class Position:
    path: tuple
    fid: int
    cat: str
    elem: str = ""       # element category for a wrapper
    itype: str = ""      # declared integer scalar type / array element type ('u8', 'i16', 'fp32', …)
    count: int = 0       # schema count for arrays / wrappers
    maxlen: int = 0      # schema maxlen for strings / blobs
    default: int = 0     # declared default of an enum / bitfield scalar
    consts: tuple = ()   # enum: the declared constant values; bitfield: the declared `pos`es

    def tag(self):
        scope = "root" if not self.path else "_".join(map(str, self.path))
        return f"{scope}_id{self.fid}"


# schema/probe.sofab.yaml, enumerated exhaustively -- the single source of positions.
# Bounds (count/maxlen) come from _BOUNDS (the schema), not literals (WP-11).
POSITIONS = [
    # root scalars
    *[Position((), fid, "scalar_s" if fid % 2 else "scalar_u", itype=_itype((), fid))
      for fid in range(8)],
    # root sequences
    Position((), 10, "seq_struct"),
    Position((), 100, "seq_struct"),
    Position((), 200, "seq_wrapper", elem="str", count=_count((), 200), maxlen=_maxlen((), 200)),
    Position((), 201, "seq_wrapper", elem="blob", count=_count((), 201), maxlen=_maxlen((), 201)),
    # nested struct (id 10): fixlen leaves
    Position((10,), 0, "fp32"), Position((10,), 1, "fp64"),
    Position((10,), 2, "str", maxlen=_maxlen((10,), 2)),
    Position((10,), 3, "blob", maxlen=_maxlen((10,), 3)),
    Position((10,), 9, "scalar_bool"),
    # arrays struct (id 100): eight numeric arrays + the nested fp-array struct
    Position((100,), 0, "arr_u", count=_count((100,), 0), itype=_itype((100,), 0)), Position((100,), 1, "arr_s", count=_count((100,), 1), itype=_itype((100,), 1)),
    Position((100,), 2, "arr_u", count=_count((100,), 2), itype=_itype((100,), 2)), Position((100,), 3, "arr_s", count=_count((100,), 3), itype=_itype((100,), 3)),
    Position((100,), 4, "arr_u", count=_count((100,), 4), itype=_itype((100,), 4)), Position((100,), 5, "arr_s", count=_count((100,), 5), itype=_itype((100,), 5)),
    Position((100,), 6, "arr_u", count=_count((100,), 6), itype=_itype((100,), 6)), Position((100,), 7, "arr_s", count=_count((100,), 7), itype=_itype((100,), 7)),
    Position((100,), 10, "seq_struct"),
    # arrays.nested (id 100 -> 10): fp arrays
    Position((100, 10), 0, "arr_fp32", count=_count((100, 10), 0), itype=_itype((100, 10), 0)),
    Position((100, 10), 1, "arr_fp64", count=_count((100, 10), 1), itype=_itype((100, 10), 1)),
    # wrapper *elements* (WP-11: moved here from wiretype_sweep's private list so every
    # axis sweeps them — §4.6 reserved-subtype now covers them too, not only §7.3). The
    # element (id 0) is a fixlen leaf inside the wrapper sequence; its maxlen is the
    # wrapper's element maxlen.
    Position((200,), 0, "welem_str", maxlen=_maxlen((), 200)),
    Position((201,), 0, "welem_blob", maxlen=_maxlen((), 201)),
    # struct_array (id 202, WP-05): the wrapper whose elements are struct sequences.
    # Its own slot is `seq_swrapper` (a NEW category, deliberately — the seq_wrapper
    # axes build leaf elements via `p.elem`, which a struct element does not have, so
    # each axis opts in explicitly rather than silently mis-building). Its element 0
    # is a struct sequence at path (202,), and the element's own k/v leaves are
    # ordinary positions at path (202, 0) — every position-driven axis (§7.3 wiretype,
    # §4.6 reserved-subtype, §7.1 over-bound via v's maxlen) sweeps them for free.
    Position((), 202, "seq_swrapper", count=_count((), 202)),
    Position((202,), 0, "seq_struct"),
    Position((202, 0), 0, "scalar_u", itype=_itype((202, 0), 0)),
    Position((202, 0), 1, "str", maxlen=_maxlen((202, 0), 1)),
    Position((202, 0), 2, "scalar_bool"),
    # §4.4 booleans (2026-09-18) — four positions: a root scalar, a root inline array,
    # a struct child (10/9) and a wrapper-element child (202/0/2), so every axis that
    # is position-driven sweeps the boolean wire form wherever the schema puts one.
    Position((), 203, "scalar_bool"),
    Position((), 204, "arr_bool", count=_count((), 204), itype=_itype((), 204)),
    # enum / bitfield (crucible#211) — four positions per kind: root scalars, root compact
    # arrays, a struct child (10/10, 10/11) and a wrapper-element field (202/0/3, 202/0/4).
    # `itype` is the DECLARED WIDTH the declaration implies (schema.declared_width).
    *[Position(path, fid, cat, itype=_itype(path, fid), default=_default(path, fid),
               consts=_decl(path, fid))
      for path, fid, cat in (((), 205, "scalar_enum"), ((), 206, "scalar_enum"),
                             ((), 207, "scalar_bits"), ((), 208, "scalar_bits"),
                             ((10,), 10, "scalar_enum"), ((10,), 11, "scalar_bits"),
                             ((202, 0), 3, "scalar_enum"), ((202, 0), 4, "scalar_bits"))],
    *[Position((), fid, cat, count=_count((), fid), itype=_itype((), fid), consts=_decl((), fid))
      for fid, cat in ((209, "arr_enum"), (210, "arr_enum"),
                       (211, "arr_bits"), (212, "arr_bits"))],
]

SEQ_POSITIONS = [p for p in POSITIONS if p.cat in ("seq_struct", "seq_wrapper")]
# `scalar_bool` is IN: §7.4's merge-vs-replace question is about the field slot, not
# about the value type, and `valid_field` gives a boolean two distinguishable variants
# (true / false) so the axis can still tell which occurrence won.
SCALAR_POSITIONS = [p for p in POSITIONS
                    if p.cat in ("scalar_u", "scalar_s", "scalar_bool", "scalar_enum", "scalar_bits")]
ARRAY_POSITIONS = [p for p in POSITIONS if p.cat.startswith("arr_")]

# cat -> the ONE wire construct that is a §7.3 *control* at a position of that cat
# (all other constructs are mismatches). Lets wiretype_sweep.py consume this shared
# model instead of carrying its own parallel position list (WP-11).
CAT_TO_CONSTRUCT = {
    "scalar_u": "U", "scalar_s": "S",
    # MESSAGE_SPEC §7.3: "u8, u16, u32, u64, boolean and bitfield all map to the
    # unsigned-integer wire type, so a header carrying that type is well-formed for
    # every one of them" — a boolean's §7.3 control is therefore exactly `U`, and an
    # array of boolean reuses the unsigned array wire form (§4.7).
    "scalar_bool": "U", "arr_bool": "ARR_U",
    # §7.3 again: "an `enum` maps to the **signed**-integer wire type (§1, §4.5) and is
    # well-formed for that one" — so at an enum position U / ARR_U are mismatches and MUST
    # be skipped; a bitfield is in the unsigned list above, so there S / ARR_S are.
    "scalar_enum": "S", "arr_enum": "ARR_S", "scalar_bits": "U", "arr_bits": "ARR_U",
    "fp32": "FIX_fp32", "fp64": "FIX_fp64", "str": "FIX_str", "blob": "FIX_blob",
    "arr_u": "ARR_U", "arr_s": "ARR_S", "arr_fp32": "ARR_fp32", "arr_fp64": "ARR_fp64",
    "seq_struct": "SEQ", "seq_wrapper": "SEQ", "seq_swrapper": "SEQ",
    "welem_str": "FIX_str", "welem_blob": "FIX_blob",
}


# --- union positions (schema/probe-union.sofab.yaml) -------------------------
# WP-01: the `union` wire feature lives in a *separate* schema (the full-scale probe
# has no union). Rather than hand-list its positions — a second literal that would
# drift against the schema, the very desync sweep_positions exists to prevent — these
# are DERIVED from the schema descriptor (schema.py, which learned the `union` kind in
# WP-01). A union is a sequence carrying at most one child (MESSAGE_SPEC §4.2); the
# child's id selects the active `oneof` option, so each member is an ordinary field
# position *inside* the union's sequence scope (path == (union_id,)). The `seq_union`
# category marks the union sequence itself (it opens a scope and MERGES on re-open,
# §7.4, exactly like a struct — but empty means `default_id`, not all-default children).
UNION_SCHEMA = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "..", "..", "schema", "probe-union.sofab.yaml")

# descriptor kind -> Position category (the wire-shape the axes perturb)
_UNION_CAT = {"u": "scalar_u", "bool": "scalar_bool", "s": "scalar_s",
              "string": "str", "blob": "blob"}


def _union_positions():
    from schema import descriptor  # schema.py handles the `union` kind (WP-01 step 1)
    out = []
    for f in descriptor(UNION_SCHEMA)["fields"]:
        k = f["kind"]
        if k in ("u", "s"):                       # root scalars: tag, trailer
            out.append(Position((), f["id"], _UNION_CAT[k]))
        elif k == "union":
            uid = f["id"]
            out.append(Position((), uid, "seq_union"))
            for o in f["options"]:                # each member, inside the union scope
                out.append(Position((uid,), o["id"], _UNION_CAT[o["kind"]],
                                    maxlen=o.get("maxlen", 0)))
    return out


UNION_POSITIONS = _union_positions()
UNION_MEMBER_POSITIONS = [p for p in UNION_POSITIONS if p.path]        # inside the union
UNION_SEQ_POSITION = next(p for p in UNION_POSITIONS if p.cat == "seq_union")


# --- framing helpers ---------------------------------------------------------
def open_path(path):
    return b"".join(hdr(p, WT_SEQ_BEG) for p in path)

def close_path(path):
    return bytes([WT_SEQ_END]) * len(path)

def place(path, body):
    """Frame `body` (already a full field, or several) inside `path`'s scopes."""
    return open_path(path) + body + close_path(path)


# --- a canonical *valid* field at a position (the base every axis perturbs) ---
# Each builder takes a field id and a small "variant" int so an axis can make two
# occurrences differ (e.g. for repeated-id last-wins).
def valid_field(cat, fid, variant=0):
    v = 5 + variant
    if cat == "scalar_u": return scalar_u(fid, v)
    if cat == "scalar_s": return scalar_s(fid, v)
    if cat == "fp32":     return fixlen(fid, FL_FP32, struct.pack("<f", 1.0 + variant))
    if cat == "fp64":     return fixlen(fid, FL_FP64, struct.pack("<d", 1.0 + variant))
    if cat in ("str", "welem_str"):   return fixlen(fid, FL_STRING, (b"A", b"B", b"C")[variant % 3])
    if cat in ("blob", "welem_blob"): return fixlen(fid, FL_BLOB, (b"\xde\xad", b"\xbe\xef", b"\x11\x22")[variant % 3])
    # §4.4: `true` is canonically 1 and `false` is 0. The two variants are the two
    # VALUES (not 5/6 as for an integer) — that keeps §7.4's merge-vs-replace test
    # able to tell the occurrences apart, since a boolean has no third value to use.
    if cat == "scalar_bool": return scalar_u(fid, 1 if variant % 2 == 0 else 0)
    if cat == "arr_bool":    return arr_u(fid, [1] * (1 + variant % 2))
    # enum: a NEGATIVE value (zig-zag), inside every declared width, never 0 and never the
    # `Code` default 7; bitfield: 5/6, inside every width. Both name no constant on purpose
    # (in-width unnamed values are valid, MESSAGE_SPEC §1).
    if cat == "scalar_enum": return scalar_s(fid, -v)
    if cat == "arr_enum":    return arr_s(fid, [-v])
    if cat == "scalar_bits": return scalar_u(fid, v)
    if cat == "arr_bits":    return arr_u(fid, [v])
    if cat == "arr_u":    return arr_u(fid, [v])
    if cat == "arr_s":    return arr_s(fid, [v])
    if cat == "arr_fp32": return arr_fp(fid, [1.0 + variant], "<f", FL_FP32)
    if cat == "arr_fp64": return arr_fp(fid, [1.0 + variant], "<d", FL_FP64)
    raise ValueError(f"no valid_field builder for cat {cat!r}")


# The children of each struct scope, as (child_cat, child_id) — the exact schema.
# Keyed by the struct's OWN scope tuple (its enclosing path + its own id). WP-11:
# (100,) now lists all eight numeric arrays (was two). §7.4's merge-vs-replace test
# (sweep_repeated_id) samples the first two — two *distinct* child ids are enough to
# distinguish merge (both kept) from replace (first lost); the rest are available for
# any axis that wants a wider reopen and keep the model complete.
STRUCT_CHILDREN = {
    # APPEND only: struct_children() indexes these lists by `variant`
    (10,):     [("fp32", 0), ("fp64", 1), ("str", 2), ("blob", 3), ("scalar_bool", 9),
                ("scalar_enum", 10), ("scalar_bits", 11)],
    (100,):    [("arr_u", 0), ("arr_s", 1), ("arr_u", 2), ("arr_s", 3),
                ("arr_u", 4), ("arr_s", 5), ("arr_u", 6), ("arr_s", 7)],
    (100, 10): [("arr_fp32", 0), ("arr_fp64", 1)],
    (202, 0):  [("scalar_u", 0), ("str", 1), ("scalar_bool", 2),     # struct_array element
                ("scalar_enum", 3), ("scalar_bits", 4)],              # {k, v, f, code, perm}
}

def struct_children(scope, variant):
    """One valid child field for the struct whose OWN scope tuple is `scope`, in
    `variant` (0 or 1) — variant 0 and 1 are DIFFERENT child ids, so a §7.4
    repeated-open makes merge (both kept) vs replace (first lost) observable."""
    kids = STRUCT_CHILDREN.get(scope, [("scalar_u", 0), ("scalar_s", 1)])
    cat, cid = kids[variant % len(kids)]
    return valid_field(cat, cid)


if __name__ == "__main__":
    print(f"probe: {len(POSITIONS)} positions: "
          f"{len(SCALAR_POSITIONS)} scalar, {len(ARRAY_POSITIONS)} array, "
          f"{len(SEQ_POSITIONS)} sequence, "
          f"{sum(1 for p in POSITIONS if p.cat.startswith('welem_'))} wrapper-element")
    for p in POSITIONS:
        b = f"  count={p.count}" if p.count else (f"  maxlen={p.maxlen}" if p.maxlen else "")
        print(f"  {p.tag():14} {p.cat}{b}")
    print(f"union: {len(UNION_POSITIONS)} positions "
          f"({len(UNION_MEMBER_POSITIONS)} members + union seq + root scalars)")
    for p in UNION_POSITIONS:
        print(f"  {p.tag():12} {p.cat}{f'  maxlen={p.maxlen}' if p.maxlen else ''}")
