#!/usr/bin/env python3
"""Framing & format-ceiling sweep (MESSAGE_SPEC §5.2 / CORELIB_PLAN §4.9/§6.2) — a
sweep axis for two malformation classes with no dedicated coverage.

**Stray / unbalanced sequence-end.** A `sequence end` marker (`0x07`) with no open
sequence is INVALID (`oracle/canonical.md:33`, CORELIB_PLAN §5.2:420 / §6.3:697 —
"a sequence-end marker with no open sequence"). `sweep_truncation` only ever produces
*open* sequences (→ `I`); it never emits a *surplus* end. This axis emits the stray-end
forms the mutator DESIGN planned but the grammar mutator does not yet build.

**Format-wide ceilings** (CORELIB_PLAN §6.2:640-646): a field `id > ID_MAX` (2³¹−1), a
fixlen length `> FIXLEN_MAX`, an array count `> ARRAY_MAX`, or nesting past
`MAX_DEPTH` (255) is INVALID (§6.2). Reachable today only by fuzzer luck. To test the
*format* ceiling (not the schema `maxcount`/`maxlen`, which `sweep_overbound` covers, and
not the *open* over-schema-count+truncated corner — documentation#15, `corpus/
regression/README.md`), the over-ceiling values sit at **unknown field ids** and use
**2³¹** (over the ceiling on *every* profile — FIXLEN_MAX/ARRAY_MAX may be 65,535 on
constrained profiles or 2³¹−1 on heap ones, and 2³¹ is over both).

**§5.2 precedence.** A huge declared length/count also makes the message *truncated*
(the payload never arrives). The over-ceiling length/count is malformed **regardless
of what follows** (§6.2), so INVALID dominates INCOMPLETE — expect `R`, per the adopted
§5.2 clause (documentation#17). Crucially the vectors declare a huge size but carry
**no payload**, so a conformant decoder rejects at the header word and never allocates;
a driver that instead allocates per the declared length is an amplification/DoS finding
(the F-0013 precedent) — caught by the comparator's per-driver timeout.

**Where two rules meet** (crucible#206, crucible#207). Three further groups, each a place
where a finding sat between two axes that were both correct: a fixlen payload made of varint
continuation bytes ahead of a truncated field (F-0056), an overlong varint inside a skipped
array whose count outruns the input (F-0053), and an over-index wrapper element cut inside
its `fixlen_word` (F-0043).

Usage: python3 engine/structured/sweep_framing.py [out_dir]   (default corpus/framing-sweep)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gen import (  # noqa: E402
    varint, WT_U, WT_FIX, WT_ARR_U, WT_ARR_S, WT_ARR_FIX, WT_SEQ_BEG, WT_SEQ_END,
    FL_FP32, FL_FP64, FL_STRING, FL_BLOB,
    hdr, scalar_u, fixlen,
)

ID_MAX = (1 << 31) - 1          # 2,147,483,647 (CORELIB_PLAN §6.2)
OVER_CEIL = 1 << 31             # over ID_MAX, and over FIXLEN_MAX/ARRAY_MAX on every profile
UNKNOWN_ID_A = 50               # ids absent from schema/probe.sofab.yaml (max real id is 201)
UNKNOWN_ID_B = 51
END = bytes([WT_SEQ_END])


def continuation_payloads(add):
    """F-0056: a fixlen payload whose every byte has bit 7 set, then a truncated field.

    A reader that seeks back into such a payload and parses it as a header sees a varint
    longer than 10 bytes and reports INVALID. The payload is valid data, so the truncated
    message is INCOMPLETE and the finished one is accepted. At 12+ payload bytes the run is
    over §4.1.3's bound; `term4` clears bit 7 in every fourth byte, which ends the run and
    is the control.
    """
    def arr_fix(fid, subtype, width, payload):
        return (hdr(fid, WT_ARR_FIX) + varint(len(payload) // width)
                + varint((width << 3) | subtype) + payload)

    runs = {"80": b"\x80" * 4, "ff": b"\xff" * 4,
            "80_term4": b"\x80\x80\x80\x00", "ff_term4": b"\xff\xff\xff\x7f"}
    # (position, enclosing ids, an id for the trailing field that is skipped there, builder)
    spots = [
        ("fp32_arr", (100, 10), 5, lambda p: arr_fix(0, FL_FP32, 4, p * 3)),
        ("fp64_arr", (100, 10), 5, lambda p: arr_fix(1, FL_FP64, 8, p * 4)),
        ("blob_elem", (201,), 1, lambda p: fixlen(0, FL_BLOB, p * 3)),
        # skipped, by an unknown id and by a wire type the schema contradicts (§7.3). A
        # skipped string is not UTF-8 checked (§6.4), so these bytes are legal in it.
        ("unknown_str", (), UNKNOWN_ID_B, lambda p: fixlen(UNKNOWN_ID_A, FL_STRING, p * 3)),
        ("unknown_blob", (), UNKNOWN_ID_B, lambda p: fixlen(UNKNOWN_ID_A, FL_BLOB, p * 3)),
        ("unknown_fp32_arr", (), UNKNOWN_ID_B,
         lambda p: arr_fix(UNKNOWN_ID_A, FL_FP32, 4, p * 3)),
        ("mistyped_blob", (), UNKNOWN_ID_B, lambda p: fixlen(0, FL_BLOB, p * 3)),
    ]
    cases = [(f"{spot}_{run}", path, tail_id, build(p))
             for spot, path, tail_id, build in spots for run, p in runs.items()]
    # A string that is read must be UTF-8: U+00E9 is c3 a9, bit 7 set in both bytes.
    text = "\u00e9".encode("utf-8") * 6
    cases += [("str_utf8", (10,), 4, fixlen(2, FL_STRING, text)),
              ("str_elem_utf8", (200,), 1, fixlen(0, FL_STRING, text))]

    for name, path, tail_id, field in cases:
        head = b"".join(hdr(i, WT_SEQ_BEG) for i in path) + field
        add(f"cont_{name}_complete", head + END * len(path), "accept")
        # cut inside the next header, and after the count of a next array
        add(f"cont_{name}_trunc_header", head + b"\x8a", "incomplete")
        add(f"cont_{name}_trunc_array", head + hdr(tail_id, WT_ARR_S) + varint(5),
            "incomplete")


def overlong_in_skipped_array(add):
    """F-0053: an element varint that is already INVALID (§4.1.3), in a skipped array that
    declares more elements than there are bytes left.

    "Not enough bytes for `count` elements" is no verdict: the bytes that did arrive prove
    the message malformed, and INVALID wins (§5.2.3). A schema bound would reject a
    *declared* array first and hide the order, so every position here is skipped.
    """
    bad = {"11_bytes": b"\x80" * 10,                  # a tenth continuation flag: > 10 bytes
           "bit_64": b"\xff" * 9 + b"\x02"}           # payload at bit position >= 64
    spots = [("unknown", (), UNKNOWN_ID_B), ("mistyped", (), 0),
             ("in_struct", (10,), 4), ("in_unknown_seq", (UNKNOWN_ID_A,), 0)]
    for spot, path, fid in spots:
        head = b"".join(hdr(i, WT_SEQ_BEG) for i in path)
        for sign, wt in (("u", WT_ARR_U), ("s", WT_ARR_S)):
            for good in (0, 2):                       # well-formed elements before the bad one
                lead = b"\x01" * good
                for why, elem in bad.items():
                    # the last count the bytes on hand could satisfy, the first they
                    # could not, and one far past it
                    for count in (good + 10, good + 11, 1000):
                        add(f"skiparr_{spot}_{sign}_lead{good}_{why}_n{count}",
                            head + hdr(fid, wt) + varint(count) + lead + elem, "reject")
            # controls: nine continuation bytes prove nothing yet, a short array is merely
            # truncated, and the count alone is no problem
            add(f"skiparr_{spot}_{sign}_unfinished_ctl",
                head + hdr(fid, wt) + varint(11) + b"\x80" * 9, "incomplete")
            add(f"skiparr_{spot}_{sign}_short_ctl",
                head + hdr(fid, wt) + varint(11) + b"\x01" * 5, "incomplete")
            add(f"skiparr_{spot}_{sign}_complete_ctl",
                head + hdr(fid, wt) + varint(11) + b"\x01" * 11 + END * len(path), "accept")


def over_index_cut_in_word(add):
    """F-0043, one byte finer: an over-index wrapper element, cut inside its `fixlen_word`.

    §4.1.1 settles this case by name. The subtype bits are fixed by the word's first byte,
    but an unfinished varint has no value, so the element is not yet known to be one and
    the message is INCOMPLETE. The verdict turns INVALID with the word's last byte.
    """
    for name, wrapper, subtype in (("str", 200, FL_STRING), ("blob", 201, FL_BLOB)):
        head = hdr(wrapper, WT_SEQ_BEG)
        word = varint((40 << 3) | subtype)            # two bytes, and within maxlen 64
        assert len(word) == 2
        over, last = hdr(5, WT_FIX), hdr(4, WT_FIX)   # the schema's count is 5
        add(f"overidx_{name}_cut_before_word", head + over, "incomplete")
        add(f"overidx_{name}_cut_in_word", head + over + word[:1], "incomplete")
        add(f"overidx_{name}_cut_after_word", head + over + word, "reject")
        # the same word spelled non-minimally (§4.1.2), cut before its last byte
        padded = bytes([word[0], word[1] | 0x80, 0x80, 0x00])
        add(f"overidx_{name}_cut_in_padded_word", head + over + padded[:3], "incomplete")
        add(f"overidx_{name}_cut_after_padded_word", head + over + padded, "reject")
        # a word that is itself over 64 bits is INVALID at any index
        add(f"overidx_{name}_overlong_word", head + over + b"\x80" * 10, "reject")
        # the last legal index, same cuts
        add(f"overidx_{name}_idx4_cut_in_word_ctl", head + last + word[:1], "incomplete")
        add(f"overidx_{name}_idx4_cut_after_word_ctl", head + last + word, "incomplete")
    # §4.1.1's other example: a reserved subtype in a word that has not ended
    add("reserved_subtype_cut_in_word", hdr(UNKNOWN_ID_A, WT_FIX) + b"\xc5", "incomplete")
    add("reserved_subtype_cut_after_word", hdr(UNKNOWN_ID_A, WT_FIX) + b"\xc5\x02", "reject")


def emit(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    vectors = []

    def add(name, data, expect):
        vectors.append((f"{name}.bin", data, expect))

    # --- stray / unbalanced sequence-end (INVALID) ----------------------------
    add("stray_end_toplevel", END, "reject")                       # 07 with nothing open
    add("stray_end_after_scalar", scalar_u(0, 5) + END, "reject")  # valid field, then stray end
    # open+close nested struct (id 10), then one extra end
    add("balanced_then_extra_end",
        hdr(10, WT_SEQ_BEG) + END + END, "reject")
    # open string_array wrapper (id 200) with an element, close, then extra end
    add("stray_end_in_wrapper",
        hdr(200, WT_SEQ_BEG) + fixlen(0, FL_STRING, b"A") + END + END, "reject")
    # two extra ends after a balanced close
    add("two_extra_ends", hdr(10, WT_SEQ_BEG) + END + END + END, "reject")
    # control: a balanced empty nested struct is valid (must NOT reject)
    add("balanced_ok_ctl", hdr(10, WT_SEQ_BEG) + END, "accept")

    # --- field-id ceiling (ID_MAX) --------------------------------------------
    # at ID_MAX: the largest *valid* id — unknown to the schema, so skipped -> accept.
    # Must NOT reject "for the id" (the control the WP calls out).
    add("id_at_ID_MAX_ctl", varint((ID_MAX << 3) | WT_U) + varint(5), "accept")
    # over ID_MAX: id 2³¹ -> INVALID (CORELIB_PLAN §6.2; the on_header id>ID_MAX guard)
    add("id_over_ID_MAX", varint((OVER_CEIL << 3) | WT_U) + varint(5), "reject")

    # --- fixlen length ceiling (FIXLEN_MAX) -----------------------------------
    # unknown-id fixlen declaring length 2³¹, NO payload -> INVALID at the word
    # (over FIXLEN_MAX, §6.2). Also truncated: §5.2 says INVALID dominates (doc#17).
    over_word = (OVER_CEIL << 3) | FL_STRING
    add("fixlen_len_over_FIXLEN_MAX",
        hdr(UNKNOWN_ID_A, WT_FIX) + varint(over_word), "reject")
    # control: a small skipped fixlen (len 1, 1 byte) -> skipped -> accept
    add("fixlen_len_ok_ctl",
        hdr(UNKNOWN_ID_A, WT_FIX) + varint((1 << 3) | FL_STRING) + b"A", "accept")

    # --- array count ceiling (ARRAY_MAX) --------------------------------------
    # unknown-id integer array declaring count 2³¹, NO elements -> INVALID (over
    # ARRAY_MAX, §6.2). Declared-huge / actual-empty: a conformant decoder rejects at
    # the count word and never allocates.
    add("count_over_ARRAY_MAX",
        hdr(UNKNOWN_ID_B, WT_ARR_U) + varint(OVER_CEIL), "reject")
    # control: a small skipped array (count 1, one element) -> skipped -> accept
    add("count_ok_ctl",
        hdr(UNKNOWN_ID_B, WT_ARR_U) + varint(1) + varint(5), "accept")

    # --- nesting depth ceiling (MAX_DEPTH = 255) ------------------------------
    # 300 sequence-opens (id 0) with nothing to balance them -> exceeds MAX_DEPTH
    # (255) before EOF; a conformant decoder rejects at the 256th open (INVALID, §4.9)
    # rather than reporting INCOMPLETE for the unclosed sequences.
    add("depth_over_MAX_DEPTH", hdr(0, WT_SEQ_BEG) * 300, "reject")
    # control: a modest, balanced 8-deep nest is valid -> accept
    add("depth_ok_ctl", hdr(0, WT_SEQ_BEG) * 8 + END * 8, "accept")

    # --- MAX_DEPTH at the BOUNDARY (added 2026-08-02 after F-0050) -------------
    # The two vectors above are 300 and 8 — far over and far under. An off-by-one at
    # the ceiling is invisible to that, and one was: corelib-c-cpp accepted depth 256
    # (corelib-c-cpp#126). Two things had to change, not one:
    #
    #   1. test 255 vs 256, not 300 vs 8; and
    #   2. build the nest through a **declared** sequence.
    #
    # (2) is the subtler half. `hdr(0, WT_SEQ_BEG)` opens root id 0 — a *scalar* (u8) —
    # as a sequence, which §7.3 says to skip, so the whole chain nests inside a skipped
    # subtree and exercises the skip path's depth counter. Measured: 256 built that way
    # is unanimous, while 256 built through the declared `nested` (id 10) splits. Both
    # constructions are therefore swept: they are different counters.
    def _nest(n, closed, declared):
        # declared: open `nested` (id 10) first, then unknown id 4 inside it — real
        # entry, then skipped subtree. Otherwise: mistyped root id 0 all the way down.
        body = (hdr(10, WT_SEQ_BEG) + hdr(4, WT_SEQ_BEG) * (n - 1)) if declared \
            else hdr(0, WT_SEQ_BEG) * n
        return body + (END * n if closed else b"")

    for declared in (True, False):
        via = "declared" if declared else "skipped"
        # AT the ceiling: 255 is legal. Closed -> accept; truncated -> a prefix of a
        # valid message, so A or I but never R.
        add(f"depth_at_MAX_DEPTH_closed_{via}", _nest(255, True, declared), "accept")
        add(f"depth_at_MAX_DEPTH_trunc_{via}", _nest(255, False, declared), "not_reject")
        # ONE past it: INVALID either way. The closed form is the sharp one — with every
        # sequence balanced there is no truncation to blame, so a decoder that accepts it
        # is not mis-ordering INVALID against INCOMPLETE, it is simply not enforcing the
        # ceiling. That is the vector corelib-c-cpp#126 turns on.
        add(f"depth_over_MAX_DEPTH_closed_{via}", _nest(256, True, declared), "reject")
        add(f"depth_over_MAX_DEPTH_trunc_{via}", _nest(256, False, declared), "reject")

    # --- why FIXLEN_MAX / ARRAY_MAX get no boundary vectors -------------------
    # Deliberate, not an oversight. §6.2 gives them as "up to 2,147,483,647 (may be
    # 65,535 on constrained profiles)" — the ceiling is *profile-dependent*, so there is
    # no single at-the-boundary value the whole family must agree on: at 65,536 a
    # constrained profile must reject and a heap profile must accept, and that split is
    # legal, not a finding. The over-ceiling vectors above therefore use 2³¹, which is
    # over the ceiling on *every* profile. `ID_MAX` and `MAX_DEPTH` are fixed
    # format-wide, which is why only those two can be — and now are — swept at their
    # boundary.

    continuation_payloads(add)
    overlong_in_skipped_array(add)
    over_index_cut_in_word(add)

    for name, data, _ in vectors:
        with open(os.path.join(out_dir, name), "wb") as fh:
            fh.write(data)
    by = {}
    for _, _, e in vectors:
        by[e] = by.get(e, 0) + 1
    print(f"{len(vectors)} vectors: " + ", ".join(f"{k}={v}" for k, v in sorted(by.items())))
    return vectors


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "corpus/framing-sweep"
    emit(out)
