#!/usr/bin/env python3
"""The rows of an array of arrays, one rule at a time (schema/probe-matrix.sofab.yaml).

A row is a native array inside a wrapper, so two sets of rules meet in it: the row's id is an
index of the outer array (MESSAGE_SPEC §5.1), and the row itself has a count, an element type and
an element width (§7.1, §7.3). Corelibs read rows with code of their own, and the first schema
that had any found corelib-cpp masking an over-width element (corelib-cpp#170).

For every matrix field of numbers: the limits of the element type and one past each; a row at and
past its own count; a row id at and past the outer count; an empty row in the middle and at the
end; a gap; a repeated row and a repeated field; a row of another wire type; every cut.

Usage: python3 engine/structured/sweep_matrix.py [out_dir]   (default corpus/matrix-sweep)
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "oracle"))
import spec_decoder as spec  # noqa: E402
from gen import (WT_ARR_S, WT_ARR_U, WT_FIX, WT_SEQ_BEG, WT_SEQ_END, WT_U,  # noqa: E402
                 arr_fp, arr_s, arr_u, hdr, scalar_u, varint)

SCHEMA = os.path.join(HERE, "..", "..", "schema", "probe-matrix.sofab.yaml")
END = bytes([WT_SEQ_END])


def _matrices(t, path=()):
    """(enclosing ids, field id, type) of every array of native arrays, a union option included.
    The path into an array of structs goes through its element 0."""
    for fid, f in sorted(t.fields.items()):
        if f.kind == "wrapper" and f.elem.kind == "array":
            yield path, fid, f
        elif f.kind == "wrapper" and f.elem.kind == "wrapper" and f.elem.elem.kind == "array":
            yield path + (fid,), 0, f.elem              # one row of the cube is a matrix
        elif f.kind == "wrapper" and f.elem.kind == "struct":
            yield from _matrices(f.elem, path + (fid, 0))
        elif f.kind in ("struct", "union"):
            yield from _matrices(f, path + (fid,))


def _row(elem, index, values):
    if elem.kind == "float":
        fmt = "<f" if elem.width == 4 else "<d"
        return arr_fp(index, values, fmt, elem.subtype)
    return (arr_s if elem.kind == "sint" else arr_u)(index, values)


def emit_matrix(out_dir):
    vectors = []
    for path, fid, t in _matrices(spec.load(SCHEMA)):
        elem, rows, cols = t.elem.elem, t.maxcount, t.elem.maxcount
        tag = "_".join(map(str, path + (fid,)))
        before = b"".join(hdr(i, WT_SEQ_BEG) for i in path)

        def add(name, body, expect, closed=True):
            tail = END * (len(path) + 1) if closed else b""
            vectors.append((f"{tag}_{name}.bin", before + hdr(fid, WT_SEQ_BEG) + body + tail, expect))

        one = 1.5 if elem.kind == "float" else 1
        full = _row(elem, 0, [one] * cols)
        add("full_row", full, "identity")
        add("every_row", b"".join(_row(elem, i, [one] * cols) for i in range(rows)), "identity")
        add("row_past_count", _row(elem, 0, [one] * (cols + 1)), "reject")
        add("last_index", _row(elem, rows - 1, [one]), "identity")
        add("index_past_count", _row(elem, rows, [one]), "reject")
        add("empty_last_row", _row(elem, 0, [one]) + _row(elem, 1, []), "identity")
        add("empty_middle_row", _row(elem, 0, []) + _row(elem, 1, [one]), "accept")
        add("gap", _row(elem, 1, [one]), "identity")
        add("row_twice", full + _row(elem, 0, [one]), "replace")
        add("matrix_twice", full + END + hdr(fid, WT_SEQ_BEG) + _row(elem, 1, [one]), "replace")
        add("row_is_a_scalar", scalar_u(0, 5) + _row(elem, 1, [one]), "skip")
        other = WT_ARR_U if elem.kind in ("sint", "float") else WT_ARR_S
        add("row_of_another_type", hdr(0, other) + varint(1) + varint(2) + _row(elem, 1, [one]), "skip")
        add("other_type_past_the_index", hdr(rows, other) + varint(1) + varint(2) + _row(elem, 0, [one]), "skip")
        add("row_is_a_string", hdr(0, WT_FIX) + varint(1 << 3 | 2) + b"a" + _row(elem, 1, [one]), "skip")
        add("count_declared_huge", hdr(0, t.elem.wire) + varint(2**31 - 1), "reject" if elem.kind != "float" else "incomplete", closed=False)
        for k in range(1, len(full)):
            add(f"cut_{k}", full[:k], "incomplete", closed=False)
        if elem.kind in ("uint", "sint"):
            lo, hi = elem.range
            for name, v in (("max", hi), ("min", lo)):
                add(f"elem_{name}", _row(elem, 0, [1, v]), "identity")
            for name, v in (("over", hi + 1), ("under", lo - 1), ("over_u32_wrap", 2**32 + 1)):
                if lo <= v <= hi or v >= 2**64 or v < 0 and elem.kind == "uint" or v < -2**63:
                    continue
                if elem.kind == "sint" and v >= 2**63:
                    continue
                add(f"elem_{name}", _row(elem, 0, [v]), "reject")
                add(f"elem_{name}_last", _row(elem, 0, [1] * (cols - 1) + [v]), "reject")
                add(f"elem_{name}_second_row", full + _row(elem, 1, [v]), "reject")
                add(f"elem_{name}_then_cut", _row(elem, 0, [v, 1])[:-1], "reject", closed=False)
        if elem.kind == "bool":
            add("elem_300_is_true", _row(elem, 0, [300, 0]), "accept")
        if elem.kind == "float":
            fmt = "<f" if elem.width == 4 else "<d"
            add("elem_negative_zero", _row(elem, 0, [-0.0]), "identity")
            word = varint((8 if elem.width == 4 else 4) << 3 | elem.subtype)
            add("elem_width_of_the_other_float", hdr(0, t.elem.wire) + varint(1) + word + bytes(8), "reject")
            add("empty_row_with_a_bad_word", hdr(0, t.elem.wire) + varint(0) + varint(5), "reject")
            assert struct.calcsize(fmt) == elem.width
            # a row of the other float type is skipped and leaves the length alone (F-0067)
            far, near = ("<d", 1) if elem.width == 4 else ("<f", 0)
            for k, values in (("", [1.5]), ("_empty", [])):
                alone = arr_fp(rows - 1, values, far, near)
                add(f"row_of_the_other_float{k}", alone, "skip")
                add(f"row_of_the_other_float{k}_after_a_row", _row(elem, 0, [one]) + alone, "skip")
    os.makedirs(out_dir, exist_ok=True)
    for name, data, _ in vectors:
        with open(os.path.join(out_dir, name), "wb") as fh:
            fh.write(data)
    return vectors


if __name__ == "__main__":
    made = emit_matrix(sys.argv[1] if len(sys.argv) > 1 else "corpus/matrix-sweep")
    print(f"{len(made)} vectors")
