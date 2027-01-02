#!/usr/bin/env python3
"""A decoder and encoder written from the specification alone, as a judge for the whole family.

Every other oracle here compares implementations with each other, so a mistake all of them share
looks like agreement. This module says what the answer must be. It is written from MESSAGE_SPEC
and CORELIB_PLAN and takes nothing from a corelib, from generated code, or from
engine/structured/gen.py. It is slow and simple on purpose: one function per rule, no buffering,
no chunking, no limits.

    line(schema, data)               the round-trip line   (oracle/canonical.md)
    line(schema, data, dump=True)    the materialized line (oracle/materialized.md)

`schema` comes from load(path). The answer is one of `A ...`, `I`, `R invalid_msg`. Receiver caps
(`L`) are not modelled.

When this module and the family disagree, either can be wrong. Read the clause before filing.
"""
import functools
import os
import struct
import sys

import yaml

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "engine", "structured"))
import schema as schema_table  # noqa: E402  ($ref resolution and the declared enum/bitfield width)

# wire types, CORELIB_PLAN §4.3, and fixlen subtypes, §4.6
UNSIGNED, SIGNED, FIXLEN, ARRAY_U, ARRAY_S, ARRAY_FIX, SEQ_BEGIN, SEQ_END = range(8)
FP32, FP64, STRING, BLOB = range(4)
ID_MAX = FIXLEN_MAX = ARRAY_MAX = 2**31 - 1     # §6.2
MAX_DEPTH = 255                                 # §4.9
NAN = {4: bytes.fromhex("0000c07f"), 8: bytes.fromhex("000000000000f87f")}   # §4.6

INT_RANGE = {f"u{w}": (0, 2**w - 1) for w in (8, 16, 32, 64)}
INT_RANGE.update({f"i{w}": (-2**(w - 1), 2**(w - 1) - 1) for w in (8, 16, 32, 64)})


class Invalid(Exception):
    """The bytes are malformed whatever follows (§5.2.2)."""


class Incomplete(Exception):
    """The bytes end inside a field (§5.2.1)."""


# --- the schema: one small object per declared type ---------------------------------------------

class Type:
    """kind: uint, sint, bool, float, string, blob, struct, union, array (a native array of
    numbers) or wrapper (a sequence whose child ids are the indices, MESSAGE_SPEC §5.1)."""

    def __init__(self, kind, **facts):
        self.kind = kind
        self.__dict__.update(facts)

    @property
    def wire(self):
        if self.kind == "array":
            return {"uint": ARRAY_U, "bool": ARRAY_U, "sint": ARRAY_S, "float": ARRAY_FIX}[self.elem.kind]
        return {"uint": UNSIGNED, "bool": UNSIGNED, "sint": SIGNED, "float": FIXLEN, "string": FIXLEN,
                "blob": FIXLEN, "struct": SEQ_BEGIN, "union": SEQ_BEGIN, "wrapper": SEQ_BEGIN}[self.kind]


def _build(spec):
    t = spec["type"]
    if t in INT_RANGE:
        return Type("sint" if t[0] == "i" else "uint", range=INT_RANGE[t], default=spec.get("default", 0))
    if t == "boolean":
        return Type("bool", default=int(bool(spec.get("default", False))))
    if t in ("enum", "bitfield"):       # bounded by the declared width, not by the constants (§1)
        return Type("sint" if t == "enum" else "uint",
                    range=INT_RANGE[schema_table.declared_width(spec, {})],
                    default=schema_table.declared_default(spec, {}))
    if t in ("fp32", "fp64"):
        fmt = "<f" if t == "fp32" else "<d"
        return Type("float", subtype=FP32 if t == "fp32" else FP64, width=struct.calcsize(fmt),
                    default=struct.pack(fmt, spec.get("default", 0.0)))
    if t in ("string", "blob"):
        default = spec.get("default", "" if t == "string" else b"")
        return Type(t, subtype=STRING if t == "string" else BLOB, maxlen=spec.get("maxlen"),
                    default=default.encode() if isinstance(default, str) else bytes(default))
    if t == "struct":
        return Type("struct", fields={s["id"]: _build(s) for s in spec["fields"].values()})
    if t == "union":
        options = {s["id"]: _build(s) for s in spec["oneof"].values()}
        return Type("union", fields=options, default_id=spec.get("default_id", min(options)))
    if t == "array":
        elem = _build(spec["items"])
        native = elem.kind in ("uint", "sint", "bool", "float")
        default = spec.get("default", [])
        if native and default:
            default = [struct.pack("<f" if elem.width == 4 else "<d", v) if elem.kind == "float" else int(v)
                       for v in default]
        return Type("array" if native else "wrapper", elem=elem, maxcount=spec.get("maxcount"), default=default)
    raise ValueError(f"spec_decoder: unknown type {t!r}")


@functools.lru_cache(maxsize=None)
def load(path):
    with open(path) as fh:
        messages = schema_table._dereference(yaml.safe_load(fh), os.path.abspath(path))["messages"]
    (message,) = messages.values()
    return Type("struct", fields={s["id"]: _build(s) for s in message["payload"].values()})


# --- values: a struct is {id: value}, a union [held id, value], a wrapper {index: value} ---------

def default_of(t):
    if t.kind == "struct":
        return {i: default_of(f) for i, f in t.fields.items()}
    if t.kind == "union":
        return [t.default_id, default_of(t.fields[t.default_id])]
    if t.kind == "wrapper":
        return {}
    return list(t.default) if t.kind == "array" else t.default


def is_default(t, v):
    """Floats are compared by bit pattern, so -0.0 is not the default 0.0 (MESSAGE_SPEC §2). A
    union holding another option than default_id is never default, whatever the value."""
    if t.kind == "struct":
        return all(is_default(f, v[i]) for i, f in t.fields.items())
    if t.kind == "union":
        return v[0] == t.default_id and is_default(t.fields[v[0]], v[1])
    return v == default_of(t)


# --- decode -----------------------------------------------------------------------------------

class _Reader:
    def __init__(self, data):
        self.data, self.pos = data, 0

    def varint(self):
        """§4.1: at most 10 bytes and 64 bits, judged on the encoding; no value before the last
        byte. Redundant zero groups are accepted."""
        value = 0
        for i in range(10):
            if self.pos >= len(self.data):
                raise Incomplete
            byte = self.data[self.pos]
            self.pos += 1
            if i == 9 and byte & 0x7F > 1:
                raise Invalid
            value |= (byte & 0x7F) << (7 * i)
            if not byte & 0x80:
                return value
        raise Invalid

    def take(self, n):
        if self.pos + n > len(self.data):
            raise Incomplete
        self.pos += n
        return self.data[self.pos - n:self.pos]

    def fixlen_word(self, in_array=False):
        """§4.6, §4.8: length and subtype, judged where the word is read."""
        word = self.varint()
        subtype, length = word & 7, word >> 3
        if length > FIXLEN_MAX or subtype > BLOB or (in_array and subtype > FP64):
            raise Invalid
        if subtype <= FP64 and length != (4, 8)[subtype]:
            raise Invalid
        return subtype, length

    def count(self):
        n = self.varint()
        if n > ARRAY_MAX:
            raise Invalid
        return n

    def skip(self, wire, depth):
        """A field nobody declared, or declared with another wire type (MESSAGE_SPEC §7.3). Its
        framing is still checked; its content is not (no UTF-8 check, §6.4)."""
        if wire in (UNSIGNED, SIGNED):
            self.varint()
        elif wire == FIXLEN:
            self.take(self.fixlen_word()[1])
        elif wire in (ARRAY_U, ARRAY_S):
            for _ in range(self.count()):
                self.varint()
        elif wire == ARRAY_FIX:
            n = self.count()
            self.take(n * self.fixlen_word(in_array=True)[1])
        else:
            self.scope(None, None, depth + 1)

    def scope(self, t, v, depth):
        """The fields up to the sequence end, or to the end of the message at depth 0. t is None
        inside a skipped sequence."""
        if depth > MAX_DEPTH:
            raise Invalid
        while True:
            if depth == 0 and self.pos == len(self.data):
                return
            header = self.varint()
            wire, fid = header & 7, header >> 3
            if fid > ID_MAX:
                raise Invalid               # binds every header, a sequence end included
            if wire == SEQ_END:
                if depth == 0:
                    raise Invalid           # nothing is open
                return                      # its id is discarded (§4.9)
            field = None
            if t is not None:
                field = t.elem if t.kind == "wrapper" else t.fields.get(fid)
            if field is None or field.wire != wire:
                self.skip(wire, depth)
            else:
                self.field(t, v, fid, field, depth)

    def field(self, parent, v, fid, t, depth):
        def index_bound():
            """§5.1, §7.1: an element id is an index. It only counts once the element is known
            to be one, so after the type test of §7.3."""
            if parent.kind == "wrapper" and parent.maxcount is not None and fid >= parent.maxcount:
                raise Invalid

        def store(value):
            if parent.kind == "union":      # the last correctly typed option wins (§7.4.1)
                v[0], v[1] = fid, value
            else:
                v[fid] = value              # a repeated scalar or array replaces (§7.4)

        if t.kind in ("uint", "sint", "bool"):
            index_bound()
            store(self.integer(t))
        elif t.kind in ("float", "string", "blob"):
            subtype, length = self.fixlen_word()
            if subtype != t.subtype:
                self.take(length)
                return
            index_bound()
            if t.kind != "float" and t.maxlen is not None and length > t.maxlen:
                raise Invalid
            payload = self.take(length)
            if t.kind == "string":
                try:
                    payload.decode("utf-8")     # strict, and only once the payload is complete
                except UnicodeDecodeError:
                    raise Invalid from None
            store(_one_nan(payload) if t.kind == "float" else payload)
        elif t.kind == "array":
            n = self.count()
            if t.wire == ARRAY_FIX:
                subtype, width = self.fixlen_word(in_array=True)
                if subtype != t.elem.subtype:
                    self.take(n * width)
                    return
            index_bound()
            if t.maxcount is not None and n > t.maxcount:
                raise Invalid
            store([_one_nan(self.take(t.elem.width)) if t.elem.kind == "float" else self.integer(t.elem)
                   for _ in range(n)])
        else:
            index_bound()
            if parent.kind == "union":
                if v[0] != fid:             # another option starts from its own default (§7.4.1)
                    v[0], v[1] = fid, default_of(t)
                elif t.kind == "wrapper":
                    v[1] = {}
                self.scope(t, v[1], depth + 1)
            else:
                if fid not in v or t.kind == "wrapper":     # a wrapper is replaced, a struct or
                    v[fid] = default_of(t)                  # union continues (§7.4)
                self.scope(t, v[fid], depth + 1)

    def integer(self, t):
        raw = self.varint()
        if t.kind == "bool":
            return int(raw != 0)                            # §4.4: no width bound
        value = raw if t.kind == "uint" else (raw >> 1) ^ -(raw & 1)
        if not t.range[0] <= value <= t.range[1]:
            raise Invalid                                   # §7.1: never masked
        return value


def _one_nan(payload):
    value, = struct.unpack("<f" if len(payload) == 4 else "<d", payload)
    return payload if value == value else NAN[len(payload)]


# --- encode ------------------------------------------------------------------------------------

def _varint(n):
    out = bytearray()
    while n > 0x7F:
        out.append(n & 0x7F | 0x80)
        n >>= 7
    return bytes(out + bytes([n]))


def _header(fid, wire):
    return _varint(fid << 3 | wire)


def _encode(t, v):
    """The value of a field, without its header."""
    if t.kind in ("uint", "bool"):
        return _varint(v)
    if t.kind == "sint":
        return _varint(v << 1 if v >= 0 else (-v << 1) - 1)
    if t.kind in ("float", "string", "blob"):
        return _varint(len(v) << 3 | t.subtype) + v
    if t.kind == "array":
        if t.elem.kind == "float":
            return _varint(len(v)) + _varint(t.elem.width << 3 | t.elem.subtype) + b"".join(v)
        return _varint(len(v)) + b"".join(_encode(t.elem, x) for x in v)
    return _children(t, v) + bytes([SEQ_END])


def _children(t, v):
    """What is written inside a sequence (MESSAGE_SPEC §2): a field iff it differs from its
    default, the held option of a union, and always the last element of a wrapper array."""
    if t.kind == "union":
        held = t.fields[v[0]]
        return b"" if is_default(t, v) else _header(v[0], held.wire) + _encode(held, v[1])
    if t.kind == "wrapper":
        last = max(v, default=-1)
        return b"".join(_header(i, t.elem.wire) + _encode(t.elem, v[i]) for i in sorted(v)
                        if i == last or not is_default(t.elem, v[i]))
    return b"".join(_header(i, f.wire) + _encode(f, v[i]) for i, f in sorted(t.fields.items())
                    if not is_default(f, v[i]))


# --- the materialized form (oracle/materialized.md) ----------------------------------------------

def _dump(t, v):
    if t.kind in ("uint", "bool"):
        return f"u{v}"
    if t.kind == "sint":
        return f"s{v}"
    if t.kind == "float":
        return ("f" if t.width == 4 else "F") + v[::-1].hex()
    if t.kind in ("string", "blob"):
        return f"{'t' if t.kind == 'string' else 'b'}{len(v)}:{v.hex()}"
    if t.kind == "array":
        return "[" + ",".join(_dump(t.elem, x) for x in v) + "]"
    if t.kind == "wrapper":             # the length is the highest index + 1, gaps are defaults
        return "[" + ",".join(_dump(t.elem, v[i] if i in v else default_of(t.elem))
                              for i in range(max(v, default=-1) + 1)) + "]"
    if t.kind == "union":
        return "{" + f"{v[0]}:{_dump(t.fields[v[0]], v[1])}" + "}"
    return "{" + ";".join(f"{i}:{_dump(f, v[i])}" for i, f in sorted(t.fields.items())) + "}"


# --- the answer ------------------------------------------------------------------------------------

def decode(schema, data):
    """('A', value), ('I', None) or ('R', None)."""
    value = default_of(schema)
    limit = sys.getrecursionlimit()
    sys.setrecursionlimit(max(limit, 4000))     # MAX_DEPTH sequences, two frames each
    try:
        _Reader(data).scope(schema, value, 0)
    except Invalid:
        return "R", None
    except Incomplete:
        return "I", None
    finally:
        sys.setrecursionlimit(limit)
    return "A", value


def encode(schema, value):
    return _children(schema, value)


def line(schema, data, dump=False):
    verdict, value = decode(schema, data)
    if verdict == "A":
        return "A " + (_dump(schema, value) if dump else encode(schema, value).hex())
    return "I" if verdict == "I" else "R invalid_msg"
