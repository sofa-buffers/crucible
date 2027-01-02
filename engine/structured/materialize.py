#!/usr/bin/env python3
"""Materialized-value reference — the ground truth for the element-access oracle
(oracle/materialized.md).

Given a `gen.py` message dict (the same value model the cross-encode corpus is built
from), produce the exact materialized-form dump a *correct* driver must emit under
`SOFAB_MATERIALIZE=1` after decoding that message's wire. Every driver's dump is
validated byte-for-byte against this reference.

It models the decoded value, not the source dict — i.e. `decode(encode(msg))`:
  * an array's length is **what the wire carried** — `maxcount` is a capacity, not a
    length (MESSAGE_SPEC §3, documentation#31): a compact array materializes exactly
    its `M` wire elements with **no fill-to-N**, and a wrapper array materializes
    *highest present id + 1* elements, interior gaps restored as element defaults;
  * a scalar / fp / string / blob is its value or the type default.

Usage: python3 engine/structured/materialize.py            # dump every gen.py vector
       python3 engine/structured/materialize.py --check DIR # compare a driver's
                                                            # SOFAB_MATERIALIZE output in DIR
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gen import vectors  # noqa: E402
from schema import descriptor  # noqa: E402  (the generated schema-type table)

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "oracle"))
from nan import same_nan  # noqa: E402  (which NaN a decoder delivers is its choice)

_DESC = descriptor()


def _array_counts(fields):
    cs = set()
    for f in fields:
        if f["kind"] in ("array", "wrapper"):
            cs.add(f["count"])
        elif f["kind"] == "struct":
            cs |= _array_counts(f["fields"])
    return cs


# The schema `maxcount`s, kept for reference only: since documentation#31 `maxcount` is a
# CAPACITY, so nothing here pads to it — an array materializes exactly what the wire
# carried (§3). Retained so a reader sees the bound this reference deliberately ignores.
ARRAY_CAPACITIES = _array_counts(_DESC["fields"])

# gen.py's message-dict key per schema field PATH — its value-vector naming
# convention, the one thing NOT derivable from the schema (gen.py names arrays.u8
# "au8", nested.f32 "f32", string_array "strarr", …). Everything structural — field
# ids, types, counts, nesting — comes from _DESC, so a schema *type/shape* change
# needs no edit here; only a genuinely new field that gen.py populates does.
_MSG_KEY = {
    ("u8",): "u8", ("i8",): "i8", ("u16",): "u16", ("i16",): "i16",
    ("u32",): "u32", ("i32",): "i32", ("u64",): "u64", ("i64",): "i64",
    ("nested", "f32"): "f32", ("nested", "f64"): "f64",
    ("nested", "str"): "str", ("nested", "bytes_field"): "blob",
    ("arrays", "u8"): "au8", ("arrays", "i8"): "ai8",
    ("arrays", "u16"): "au16", ("arrays", "i16"): "ai16",
    ("arrays", "u32"): "au32", ("arrays", "i32"): "ai32",
    ("arrays", "u64"): "au64", ("arrays", "i64"): "ai64",
    ("arrays", "nested", "fp32"): "afp32", ("arrays", "nested", "fp64"): "afp64",
    ("string_array",): "strarr", ("blob_array",): "blobarr",
    ("struct_array",): "structarr",
    # §4.4 booleans — the four positions (2026-09-18). The struct_array element's own
    # `f` is not here: element fields are read out of the element dict by NAME in the
    # struct_wrapper branch, not through this table.
    ("nested", "flag"): "nflag", ("flag",): "flag", ("flag_array",): "flagarr",
    # crucible#211 — enum / bitfield (2026-10-14). The struct_array element's `code` /
    # `perm` are read by name in the struct_wrapper branch, like `f`.
    ("level",): "level", ("code",): "code", ("perm",): "perm", ("mask",): "mask",
    ("level_array",): "levelarr", ("code_array",): "codearr",
    ("perm_array",): "permarr", ("mask_array",): "maskarr",
    ("nested", "level"): "nlevel", ("nested", "mask"): "nmask",
}


# --- value encoders (one per materialized-form leaf) -------------------------
def _u(v):    return f"u{v}"
def _s(v):    return f"s{v}"
def _f32(x):  # x is a Python float OR raw 4 bytes (an exact bit pattern, WP-06)
    bits = struct.unpack("<I", x)[0] if isinstance(x, bytes) else struct.unpack("<I", struct.pack("<f", x))[0]
    return "f%08x" % bits
def _f64(x):  # x is a Python float OR raw 8 bytes
    bits = struct.unpack("<Q", x)[0] if isinstance(x, bytes) else struct.unpack("<Q", struct.pack("<d", x))[0]
    return "F%016x" % bits
def _text(s): b = s.encode("utf-8"); return f"t{len(b)}:{b.hex()}"
def _blob(b): return f"b{len(b)}:{b.hex()}"
def _obj(fields): return "{" + ";".join(f"{i}:{v}" for i, v in fields) + "}"
def _arr(vals):   return "[" + ",".join(vals) + "]"


def _num_array(vals, signed):
    """A compact numeric array: exactly the elements the wire carried. `maxcount` is a
    capacity, so there is no fill-to-N (§3) — `[1,2,3]` in a `maxcount: 5` array is a
    three-element array, distinct from `[1,2,3,0,0]`."""
    enc = _s if signed else _u
    return _arr([enc(v) for v in vals])


def _fp_array(vals, enc):
    """As _num_array: the wire count is the length, no padding to the capacity."""
    return _arr([enc(v) for v in vals])


def _scalar_fp(v):
    """A scalar fp *field* (not an array element) is omitted on the wire when it
    equals its default — and -0.0 is falsy, so it is omitted too and decodes to +0.0
    (mirrors gen.py's emit condition; the round-trip can't distinguish ±0.0 either,
    canonical.md §Tradeoff). A nonzero value, ±inf, or NaN is emitted and preserved.
    Array *elements* are always emitted explicitly, so they are NOT normalized here."""
    if v or (v != v) or v in (float("inf"), float("-inf")):
        return v
    return 0.0


def _wrapper(items, leaf, empty):
    """A wrapper array (string_array/blob_array). The wire omits *interior* default
    elements and always writes the **last** one (§2), so the decoded length is the
    value's own length — interior gaps come back as the element default."""
    return _arr([leaf(v if v else empty) for v in items])


def _walk(node, msg, path):
    """One descriptor node → its materialized value string, pulling the source value
    from the gen.py msg via _MSG_KEY (structs recurse; the type/count come from node)."""
    kind = node["kind"]
    if kind == "struct":
        return _obj([(c["id"], _walk(c, msg, path + (c["name"],))) for c in node["fields"]])
    if kind == "union":
        # gen.py's union messages carry the held option as msg["member"] = (kind, value)
        return _union_held(msg)
    key = _MSG_KEY[path]
    if kind == "u":      return _u(msg.get(key, 0))
    # §4.4: a boolean is two-valued, so the materialized form is u1/u0 — a decode has
    # already normalized every non-zero spelling away (that is the rule under test).
    if kind == "bool":   return _u(1 if msg.get(key) else 0)
    if kind == "s":      return _s(msg.get(key, 0))
    # MESSAGE_SPEC §1: an enum / bitfield is the stored integer — never a constant name, never
    # masked. An absent field decodes to its declared default (§2), which the descriptor
    # carries for the reference only (`default`, schema.py); a walker never reads it.
    if kind == "enum":     return _s(msg.get(key, node.get("default", 0)))
    if kind == "bitfield": return _u(msg.get(key, node.get("default", 0)))
    if kind == "fp32":
        v = msg.get(key, 0.0)                       # raw bytes are explicit (no omit-normalize)
        return _f32(v if isinstance(v, bytes) else _scalar_fp(v))
    if kind == "fp64":
        v = msg.get(key, 0.0)
        return _f64(v if isinstance(v, bytes) else _scalar_fp(v))
    if kind == "string": return _text(msg.get(key, ""))
    if kind == "blob":   return _blob(msg.get(key, b""))
    if kind == "array":
        vals = msg.get(key, [])
        if node["elem"] == "bool":
            # an array of boolean is an array of unsigned 0/1 (MESSAGE_SPEC §4.7)
            return _num_array([1 if v else 0 for v in vals], False)
        if node["elem"] in ("u", "s", "enum", "bitfield"):
            # an enum array is a compact SIGNED array, a bitfield array a compact UNSIGNED
            # one (MESSAGE_SPEC §3); each element is printed as stored
            return _num_array(vals, node["elem"] in ("s", "enum"))
        return _fp_array(vals, _f32 if node["elem"] == "fp32" else _f64)
    if kind == "wrapper":
        items = msg.get(key, [])
        leaf, empty = (_text, "") if node["elem"] == "string" else (_blob, b"")
        return _wrapper(items, leaf, empty)
    if kind == "struct_wrapper":
        # struct_array (WP-05): elements are sequences; the same length rule as
        # _wrapper applies (§2/§5.1) — nothing trailing is elided.
        items = msg.get(key, [])
        # element leaf kinds, driven by the descriptor (schema-shape-agnostic); the
        # element dict keys are the schema field names (gen.py's convention). Same
        # length rule as _wrapper: interior all-default elements are gaps on the wire
        # and come back as all-default elements, the last one is always written.
        fmts = {"u": (_u, 0), "s": (_s, 0), "string": (_text, ""), "blob": (_blob, b""),
                # §4.4 inside a wrapper element: `false` is the element field's default
                "bool": (lambda v: _u(1 if v else 0), False)}

        def fmt(c, e):
            if c["kind"] in ("enum", "bitfield"):
                # the element field's declared default: a gap element reconstructs it (§5.1)
                return (_s if c["kind"] == "enum" else _u)(e.get(c["name"], c.get("default", 0)))
            f, d = fmts[c["kind"]]
            return f(e.get(c["name"], d))
        return _arr([_obj([(c["id"], fmt(c, e)) for c in node["fields"]]) for e in items])
    raise ValueError(f"unhandled kind {kind!r}")


def materialize(msg):
    """The materialized-form value string (no 'A ' prefix) for a gen.py msg, driven by
    the generated schema descriptor (engine/structured/schema.py) — no hardcoded shape."""
    return _obj([(f["id"], _walk(f, msg, (f["name"],))) for f in _DESC["fields"]])


# --- the union probe (schema/probe-union.sofab.yaml) -------------------------------------
# A union holds exactly ONE option (MESSAGE_SPEC §4.2, generator#608), so its materialized
# value is `{<held id>:<value>}`. gen.py's union messages are {'tag','member':(kind,v)|None,
# 'trailer'}; a missing member, or `u16` (the default_id option), holds option 0.
_UNION_OPTION = {"u16": (0, lambda v: _u(v)), "i32": (1, lambda v: _s(v)),
                 "text": (2, lambda v: _text(v)), "blob": (3, lambda v: _blob(v)),
                 "flag": (4, lambda v: _u(1 if v else 0))}


def _union_held(msg):
    """The `{<held id>:<value>}` of a gen.py union message's member."""
    member = msg.get("member")
    if member is None:
        return _obj([(0, _u(0))])
    kind, v = member
    oid, fmt = _UNION_OPTION[kind]
    return _obj([(oid, fmt(v))])


def union_materialize(msg):
    """The materialized value (no 'A ' prefix) of a gen.py union message."""
    return _obj([(0, _u(msg.get("tag", 0))), (1, _union_held(msg)), (2, _u(msg.get("trailer", 0)))])


def union_vectors():
    from gen import union_vectors as uv
    return uv()


def _check_anchor_vocab_dir(driver_bin, corpus_dir):
    """Fail, with its own message, when the C anchor printed ANCHOR_UNKNOWN for any input of
    CORPUS_DIR. The union schemas other than probe-union have no reference, so this is the only
    way to tell "the anchor is behind" from "the family diverges" there."""
    import struct
    import subprocess
    files = sorted(f for f in os.listdir(corpus_dir) if f.endswith(".bin"))
    stream = b"".join(struct.pack("<I", os.path.getsize(os.path.join(corpus_dir, f)))
                      + open(os.path.join(corpus_dir, f), "rb").read() for f in files)
    env = {**os.environ, "SOFAB_MATERIALIZE": "1"}
    out = subprocess.run([driver_bin], input=stream, capture_output=True, env=env)
    lines = out.stdout.decode("utf-8", "replace").splitlines()
    if len(lines) != len(files):
        print(f"FAIL: driver emitted {len(lines)} lines for {len(files)} inputs")
        sys.exit(1)
    behind = [f for f, l in zip(files, lines) if l.startswith("A") and ANCHOR_UNKNOWN in l]
    if behind:
        print(f"ANCHOR BEHIND: the C anchor printed `{ANCHOR_UNKNOWN}` for {len(behind)}/{len(files)} "
              f"input(s) (first: {behind[0]}) -- md_value() has no case for a field-type tag the "
              f"generated descriptor uses. Teach the anchor the tag, then re-run.")
        sys.exit(1)
    print(f"OK: C anchor vocabulary -- no `{ANCHOR_UNKNOWN}` in {len(files)} dumps of {corpus_dir} -- {driver_bin}")
    sys.exit(0)


def main():
    if len(sys.argv) >= 4 and sys.argv[1] == "--anchor-vocab-dir":
        _check_anchor_vocab_dir(sys.argv[2], sys.argv[3])
        return
    if len(sys.argv) >= 3 and sys.argv[1] == "--driver-union":
        _check_driver(sys.argv[2], union=True)
        return
    if len(sys.argv) >= 3 and sys.argv[1] == "--anchor-vocab-union":
        _check_anchor_vocab(sys.argv[2], union=True)
        return
    if len(sys.argv) >= 3 and sys.argv[1] == "--check":
        _check(sys.argv[2])
        return
    if len(sys.argv) >= 3 and sys.argv[1] == "--driver":
        _check_driver(sys.argv[2])
        return
    if len(sys.argv) >= 3 and sys.argv[1] == "--anchor-vocab":
        _check_anchor_vocab(sys.argv[2])
        return
    for i, (name, msg) in enumerate(vectors()):
        print(f"{i:03d}_{name}\tA {materialize(msg)}")


def _run_driver(driver_bin, union=False):
    """Run a driver binary with SOFAB_MATERIALIZE=1 over corpus/structured (or, with
    union=True, corpus/structured-union); return its output lines and the vectors they
    answer, or exit when the line count is off."""
    import struct
    import subprocess
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    cdir = os.path.join(root, "corpus", "structured-union" if union else "structured")
    files = sorted(f for f in os.listdir(cdir) if f.endswith(".bin"))
    stream = b""
    for f in files:
        d = open(os.path.join(cdir, f), "rb").read()
        stream += struct.pack("<I", len(d)) + d
    schema_json = os.path.join(root, "oracle", "materialized-schema.json")
    env = {**os.environ, "SOFAB_MATERIALIZE": "1", "SOFAB_MATERIALIZE_SCHEMA": schema_json}
    out = subprocess.run([driver_bin], input=stream, capture_output=True, env=env)
    lines = out.stdout.decode("utf-8", "replace").splitlines()
    vecs = union_vectors() if union else vectors()
    if len(lines) != len(vecs) or out.returncode:
        print(f"FAIL: driver emitted {len(lines)} lines for {len(vecs)} inputs, exit {out.returncode}")
        if out.stderr:
            print("  stderr:", out.stderr.decode("utf-8", "replace")[-400:])
        sys.exit(1)
    return lines, vecs


# `?` is outside the materialized grammar (oracle/materialized.md: payloads are hex), and
# the C anchor prints it only from md_value()'s `default:` arm — a field-type tag it has
# not learned. That is the anchor being behind, not the family diverging, and it has to
# read as that: generator#581's new BOOLEAN tag once surfaced as 1904 divergences
# (crucible#190). scripts/check-family-copies.py catches the same thing statically.
ANCHOR_UNKNOWN = "?"


def _check_anchor_vocab(driver_bin, union=False):
    """Fail, with its own message, when the C anchor printed ANCHOR_UNKNOWN anywhere."""
    lines, vecs = _run_driver(driver_bin, union=union)
    behind = [f"{i:03d}_{name}" for i, (name, _) in enumerate(vecs)
              if ANCHOR_UNKNOWN in lines[i]]
    if behind:
        print(f"ANCHOR BEHIND: the C anchor printed `{ANCHOR_UNKNOWN}` for {len(behind)}/"
              f"{len(vecs)} input(s) (first: {behind[0]}) — md_value() in drivers/c/driver.c "
              f"has no case for a SOFAB_OBJECT_FIELDTYPE_* the generated descriptor uses. "
              f"This is NOT a family divergence: teach the anchor the tag, then re-run.")
        sys.exit(1)
    print(f"OK: C anchor vocabulary — no `{ANCHOR_UNKNOWN}` in {len(vecs)} dumps — {driver_bin}")
    sys.exit(0)


def _check_driver(driver_bin, union=False):
    """Run a driver binary with SOFAB_MATERIALIZE=1 over corpus/structured (union=True:
    corpus/structured-union) and diff every line against the reference. This is the
    per-driver acceptance gate for the materialized rollout: 0 mismatches == the driver
    reproduces the form exactly."""
    lines, vecs = _run_driver(driver_bin, union=union)
    bad = 0
    for i, (name, msg) in enumerate(vecs):
        exp = "A " + (union_materialize(msg) if union else materialize(msg))
        if same_nan(lines[i]) != same_nan(exp):
            bad += 1
            if bad <= 6:
                print(f"MISMATCH {i:03d}_{name}\n  ref: {exp}\n  got: {lines[i]}")
    print(f"\n{'OK' if not bad else 'FAIL'}: {bad}/{len(vecs)} mismatch(es) — {driver_bin}")
    sys.exit(1 if bad else 0)


def _check(driver_out_dir):
    """Compare a driver's SOFAB_MATERIALIZE dump (one file `NNN_name` per vector,
    holding its `A <dump>` line) against the reference. Reports mismatches."""
    bad = 0
    for i, (name, msg) in enumerate(vectors()):
        expected = "A " + materialize(msg)
        path = os.path.join(driver_out_dir, f"{i:03d}_{name}")
        if not os.path.exists(path):
            print(f"MISSING {i:03d}_{name}"); bad += 1; continue
        got = open(path).read().strip()
        if same_nan(got) != same_nan(expected):
            print(f"MISMATCH {i:03d}_{name}\n  ref: {expected}\n  got: {got}"); bad += 1
    print(f"\n{'OK' if not bad else 'FAIL'}: {bad} mismatch(es) of {len(vectors())} vectors")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
