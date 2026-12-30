#!/usr/bin/env python3
"""The family's NaN rule, in one place: NaN is ONE value with ONE encoding.

CORELIB_PLAN §4.6 / §6.5 (documentation#106): an encoder writes every NaN, whatever its
sign, kind or payload, as `0x7FC00000` (fp32) / `0x7FF8000000000000` (fp64); a decoder
accepts every NaN pattern and delivers *a* NaN, and which bits it delivers is up to the
target. The two canonical forms therefore need opposite treatment:

* the **materialized** form (oracle/materialized.md) prints a decoded value, whose NaN bits
  are legally unspecified. `same_nan()` maps every NaN token to the canonical pattern, so
  two drivers holding different NaNs compare equal. A NaN that became anything else (or
  the reverse) still differs;
* the **round-trip** form (oracle/canonical.md) prints wire bytes, which are fully
  specified. Nothing is mapped there, and `noncanonical_nan()` finds a NaN written with
  any other pattern — also when the whole family writes it, which agreement cannot see.

The walkers in drivers/ print the bits they were given and know nothing of this.
"""
import functools
import re

from projection import _FL_FP32, _FL_FP64, _Malformed, _wire_tree

FP32_NAN = 0x7FC00000
FP64_NAN = 0x7FF8000000000000

# A float token of the materialized grammar, delimited on both sides. A blob or string
# payload cannot look like one: it is an even number of hex digits, `f` + 8 is odd, and
# `F` is not a lowercase hex digit.
_FLOAT = re.compile(r"(?<=[:,\[])(?:f([0-9a-f]{8})|F([0-9a-f]{16}))(?=[,;\]}])")


def is_nan32(bits):
    return bits & 0x7FFFFFFF > 0x7F800000


def is_nan64(bits):
    return bits & 0x7FFFFFFFFFFFFFFF > 0x7FF0000000000000


def _token(m):
    if m.group(1):
        return "f%08x" % FP32_NAN if is_nan32(int(m.group(1), 16)) else m.group(0)
    return "F%016x" % FP64_NAN if is_nan64(int(m.group(2), 16)) else m.group(0)


def same_nan(line):
    """`line` with every NaN of a materialized dump as the canonical one. Any other line
    (a round-trip `A <hex>`, a reject, a sentinel) is returned unchanged."""
    return _FLOAT.sub(_token, line) if line.startswith("A {") else line


def _leaves(tree):
    for val in tree.values():
        if isinstance(val, dict):
            yield from _leaves(val)
        elif val[0] in ("fix", "arrfix"):
            yield val[1], val[2]


@functools.lru_cache(maxsize=4096)
def noncanonical_nan(payload):
    """The first non-canonical NaN in a round-trip payload (wire hex), as `fp32 0x…` /
    `fp64 0x…`, or None. Bytes that do not parse as a wire message yield None: whether
    they are well-formed is not this function's question."""
    try:
        tree = _wire_tree(payload)
    except (_Malformed, ValueError):
        return None
    for subtype, raw in _leaves(tree):
        if subtype == _FL_FP32:
            for i in range(0, len(raw) - 3, 4):
                bits = int.from_bytes(raw[i:i + 4], "little")
                if is_nan32(bits) and bits != FP32_NAN:
                    return "fp32 0x%08X" % bits
        elif subtype == _FL_FP64:
            for i in range(0, len(raw) - 7, 8):
                bits = int.from_bytes(raw[i:i + 8], "little")
                if is_nan64(bits) and bits != FP64_NAN:
                    return "fp64 0x%016X" % bits
    return None
