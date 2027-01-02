#!/usr/bin/env python3
"""Single vectors for rules that no position axis carries.

The review of 2027-01-02 walked through the normative rules and found these without a vector, or
with one at a single position. None of them showed a defect when they were added.

Usage: python3 engine/structured/sweep_single.py [out_dir]   (default corpus/single-sweep)
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gen import (  # noqa: E402
    FL_BLOB, FL_FP32, FL_FP64, FL_STRING, WT_ARR_FIX, WT_ARR_S, WT_ARR_U, WT_FIX, WT_S,
    WT_SEQ_BEG, WT_SEQ_END, WT_U, arr_fp, fixlen, hdr, scalar_s, scalar_u, varint,
)

END = bytes([WT_SEQ_END])
ID_MAX = 2**31 - 1
TOO_LONG = {"11_bytes": b"\x80" * 10, "bit_64": b"\xff" * 9 + b"\x02"}    # CORELIB_PLAN §4.1.3
UNKNOWN = 50                                                            # no field of any schema here


def _opened(path, body, closed=True):
    return b"".join(hdr(i, WT_SEQ_BEG) for i in path) + body + (END * len(path) if closed else b"")


def _padded(n):
    """n in two bytes more than it needs (§4.1.2)."""
    minimal = varint(n)
    return minimal[:-1] + bytes([minimal[-1] | 0x80, 0x80, 0x00])


def _write(vectors, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    for name, data, _ in vectors:
        with open(os.path.join(out_dir, name), "wb") as fh:
            fh.write(data)
    return vectors


def emit(out_dir):
    vectors = []

    def add(name, data, expect):
        vectors.append((f"{name}.bin", data, expect))

    # --- -0.0 is not the default 0.0 (MESSAGE_SPEC §2, CORELIB_PLAN §4.6) ---
    for name, fid, subtype, fmt in (("fp32", 0, FL_FP32, "<f"), ("fp64", 1, FL_FP64, "<d")):
        add(f"negative_zero_{name}", _opened((10,), fixlen(fid, subtype, struct.pack(fmt, -0.0))), "identity")
        add(f"positive_zero_{name}_beside_a_field",
            _opened((10,), fixlen(fid, subtype, struct.pack(fmt, 0.0)) + scalar_u(9, 1)), "accept")
        add(f"negative_zero_{name}_element",
            _opened((100, 10), arr_fp(fid, [0.0, -0.0, 1.0], fmt, subtype)), "identity")

    # --- a fixlen float of another length, at a field and in an array (§4.6) ---
    for name, fid, subtype, right in (("fp32", 0, FL_FP32, 4), ("fp64", 1, FL_FP64, 8)):
        for n in (0, right - 1, right + 1, 12 - right):
            word = varint(n << 3 | subtype)
            add(f"{name}_of_{n}_bytes", _opened((10,), hdr(fid, WT_FIX) + word + bytes(n)), "reject")
            add(f"{name}_of_{n}_bytes_cut_after_the_word", _opened((10,), hdr(fid, WT_FIX) + word, False), "reject")
            add(f"{name}_array_of_{n}_byte_elements",
                _opened((100, 10), hdr(fid, WT_ARR_FIX) + varint(1) + word + bytes(n)), "reject")
            add(f"{name}_skipped_of_{n}_bytes", hdr(UNKNOWN, WT_FIX) + word + bytes(n), "reject")

    # --- an empty array still has a word, and it counts (§4.8) ---
    add("empty_float_array", _opened((100, 10), hdr(0, WT_ARR_FIX) + varint(0) + varint(4 << 3)), "accept")
    add("empty_float_array_bad_width", _opened((100, 10), hdr(0, WT_ARR_FIX) + varint(0) + varint(5 << 3)), "reject")
    add("empty_float_array_bad_subtype", _opened((100, 10), hdr(0, WT_ARR_FIX) + b"\x00\x05"), "reject")
    add("empty_float_array_cut_before_the_word", _opened((100, 10), hdr(0, WT_ARR_FIX) + b"\x00", False), "incomplete")

    # --- UTF-8 is judged when the payload is complete, not before (§6.4) ---
    for name, path, fid in (("string", (10,), 2), ("string_element", (200,), 0), ("struct_element", (202, 0), 1)):
        head = hdr(fid, WT_FIX) + varint(4 << 3 | FL_STRING)
        add(f"utf8_{name}_bad_byte_then_cut", _opened(path, head + b"\xff", False), "incomplete")
        add(f"utf8_{name}_bad_pair_then_cut", _opened(path, head + b"\xc3\xff", False), "incomplete")
        add(f"utf8_{name}_bad_byte_complete", _opened(path, head + b"\xffabc", False), "reject")
        add(f"utf8_{name}_cut_character", _opened(path, head + b"ab\xe2\x82"), "reject")
        add(f"utf8_{name}_valid", _opened(path, head + "éé".encode()), "identity")

    # --- an array of structs: its index bound and its replacement (§5.1, §7.1, §7.4) ---
    k = scalar_u(0, 7)
    add("struct_index_last", _opened((202, 4), k), "identity")
    add("struct_index_past_count", _opened((202, 5), k), "reject")
    add("struct_index_past_count_cut", _opened((202, 5), b"", False), "reject")
    add("struct_index_past_count_other_type", _opened((202,), scalar_u(5, 1) + _opened((0,), k)), "skip")
    add("struct_array_twice", _opened((202, 0), k) + _opened((202, 1), k), "replace")
    add("struct_array_twice_then_empty", _opened((202, 0), k) + _opened((202,), b""), "replace")

    # --- ID_MAX binds every header (§6.2), wherever it stands ---
    places = {"root": (), "struct": (10,), "wrapper": (200,), "skipped": (UNKNOWN,)}
    for where, path in places.items():
        for wire in range(7):
            add(f"id_over_max_{where}_type{wire}", _opened(path, varint((ID_MAX + 1) << 3 | wire), False), "reject")
            add(f"id_at_max_{where}_type{wire}", _opened(path, varint(ID_MAX << 3 | wire), False), "incomplete")

    # --- ARRAY_MAX binds every array type, also a skipped one ---
    for where, path in places.items():
        for name, wire in (("unsigned", WT_ARR_U), ("signed", WT_ARR_S), ("fixlen", WT_ARR_FIX)):
            add(f"count_over_max_{where}_{name}", _opened(path, hdr(UNKNOWN + 1, wire) + varint(2**31), False), "reject")

    # --- the varint rules in every role a varint has (§4.1.2, §4.1.3) ---
    roles = {"signed_value": ((), hdr(1, WT_S)), "count": ((100,), hdr(0, WT_ARR_U)),
             "float_count": ((100, 10), hdr(0, WT_ARR_FIX)),
             "float_array_word": ((100, 10), hdr(0, WT_ARR_FIX) + varint(1)),
             "string_word": ((10,), hdr(2, WT_FIX)), "signed_element": ((100,), hdr(1, WT_ARR_S) + varint(1)),
             "header_in_struct": ((10,), b""), "skipped_count": ((), hdr(UNKNOWN, WT_ARR_FIX)),
             "skipped_word": ((), hdr(UNKNOWN, WT_FIX))}
    for role, (path, head) in roles.items():
        for why, bytes_ in TOO_LONG.items():
            add(f"varint_{role}_{why}", _opened(path, head + bytes_, False), "reject")
    one = struct.pack("<f", 1.0)
    for role, path, body in (
            ("signed_value", (), hdr(1, WT_S) + _padded(5)),
            ("float_count", (100, 10), hdr(0, WT_ARR_FIX) + _padded(1) + varint(4 << 3) + one),
            ("float_array_word", (100, 10), hdr(0, WT_ARR_FIX) + varint(1) + _padded(4 << 3) + one),
            ("blob_word", (10,), hdr(3, WT_FIX) + _padded(2 << 3 | FL_BLOB) + b"ab"),
            ("signed_element", (100,), hdr(1, WT_ARR_S) + varint(1) + _padded(5)),
            ("sequence_header", (), _padded(10 << 3 | WT_SEQ_BEG) + scalar_u(9, 1) + END)):
        add(f"varint_{role}_padded", _opened(path, body), "accept")
    return _write(vectors, out_dir)


def emit_union(out_dir):
    """The widths of the integer options, which the over-bound axis does not reach (§7.1), and
    the rules above at an option."""
    vectors = []

    def add(name, body, expect, closed=True):
        vectors.append((f"{name}.bin", scalar_u(0, 5) + _opened((1,), body, closed), expect))

    # choice (id 1): as_u16 (0), as_i32 (1), as_text (2), as_blob (3)
    add("option_u16_max", scalar_u(0, 0xFFFF), "identity")
    add("option_u16_over", scalar_u(0, 0x10000), "reject")
    add("option_u16_over_wraps_in_32_bits", scalar_u(0, 2**32 + 1), "reject")
    add("option_u16_over_then_another", scalar_u(0, 0x10000) + scalar_s(1, 1), "reject")
    add("option_i32_max", scalar_s(1, 2**31 - 1), "identity")
    add("option_i32_min", scalar_s(1, -2**31), "identity")
    add("option_i32_over", scalar_s(1, 2**31), "reject")
    add("option_i32_under", scalar_s(1, -2**31 - 1), "reject")
    text = hdr(2, WT_FIX) + varint(3 << 3 | FL_STRING)
    add("option_text_bad_utf8", text + b"a\xffb", "reject")
    add("option_text_bad_byte_then_cut", text + b"\xff", "incomplete", closed=False)
    add("option_text_cut_character", text + b"a\xe2\x82", "reject")
    add("option_word_padded", hdr(3, WT_FIX) + _padded(2 << 3 | FL_BLOB) + b"ab", "accept")
    add("option_id_over_max", varint((ID_MAX + 1) << 3 | WT_U), "reject", closed=False)
    for why, bytes_ in TOO_LONG.items():
        add(f"option_value_{why}", hdr(0, WT_U) + bytes_, "reject", closed=False)
    return _write(vectors, out_dir)


if __name__ == "__main__":
    made = emit(sys.argv[1] if len(sys.argv) > 1 else "corpus/single-sweep")
    print(f"{len(made)} vectors")
