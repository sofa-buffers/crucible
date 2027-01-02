#!/usr/bin/env python3
"""Random messages for any schema, judged by oracle/spec_decoder.py.

The other axes each take one rule to every position. This one goes the other way: it takes the
schema and builds values nobody thought of, so it also reaches the combinations. It needs no
knowledge of a schema beyond the field table, which makes it the first thing to run on a new one:
on the first schema with matrices it found corelib-cpp#170.

Values lean on the edges: the limits of every width, and each number at which a varint gets one
byte longer (a mutation test showed that nothing else here notices that edge moved). From the
valid messages it derives cut ones, damaged ones and repeated ones.

The seed is fixed, so a run repeats exactly. SWEEP_SEED=<n> explores other messages.

Usage: python3 engine/structured/sweep_random.py <schema.yaml> <out_dir> [per-field count]
"""
import os
import random
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "oracle"))
import spec_decoder as spec  # noqa: E402

# the last value of every varint length, and the first of the next
EDGES = [v for bits in range(7, 64, 7) for v in (2**bits - 1, 2**bits)] + [0, 1, 2**64 - 1]
FLOATS = (0.0, -0.0, 1.0, -2.5, float("inf"), float("-inf"))


def _int(rng, t):
    lo, hi = t.range
    if t.kind == "uint":
        near = [v for v in EDGES if v <= hi]
    else:                                   # the edges of the zig-zag form
        near = [v for z in EDGES if lo <= (v := (z >> 1) ^ -(z & 1)) <= hi]
    return rng.choice(near + [lo, hi, 0, 1])


def value(rng, t):
    if t.kind in ("uint", "sint"):
        return _int(rng, t)
    if t.kind == "bool":
        return rng.randint(0, 1)
    if t.kind == "float":
        fmt = "<f" if t.width == 4 else "<d"
        return rng.choice([struct.pack(fmt, v) for v in FLOATS] + [spec.NAN[t.width]])
    if t.kind in ("string", "blob"):
        most = 40 if t.maxlen is None else t.maxlen
        n = rng.choice([0, 1, min(15, most), min(16, most), most])
        if t.kind == "blob":
            return bytes(rng.choice((0x00, 0x07, 0x80, 0xFF)) for _ in range(n))
        text = "".join(rng.choice("abé€") for _ in range(n)).encode()[:n]
        return text.decode("utf-8", "ignore").encode()
    if t.kind == "array":
        most = 6 if t.maxcount is None else t.maxcount
        return [value(rng, t.elem) for _ in range(rng.choice([0, 1, most, rng.randint(0, most)]))]
    if t.kind == "wrapper":
        most = 4 if t.maxcount is None else t.maxcount
        return {i: value(rng, t.elem) for i in range(rng.choice([0, 1, most, most]))}
    if t.kind == "union":
        held = rng.choice(sorted(t.fields))
        return [held, value(rng, t.fields[held])]
    return {i: value(rng, f) if rng.random() < 0.6 else spec.default_of(f) for i, f in t.fields.items()}


def generate(path, per_field=24, mixed=200):
    """[(name, bytes, "spec")]: valid, cut, damaged and repeated messages of one schema."""
    schema = spec.load(path)
    rng = random.Random(int(os.environ.get("SWEEP_SEED", "1")))
    found = {}

    def add(name, data):
        if len(data) <= 4000:
            found.setdefault(bytes(data), name)

    for fid, t in sorted(schema.fields.items()):
        for n in range(per_field):
            msg = spec.default_of(schema)
            msg[fid] = value(rng, t)
            add(f"field{fid}_{n}", spec.encode(schema, msg))
    for n in range(mixed):
        add(f"mixed_{n}", spec.encode(schema, value(rng, schema)))
    good = [d for d in found if d]
    for n, data in enumerate(rng.sample(good, min(len(good), 300))):
        for k in sorted({rng.randrange(1, len(data)) for _ in range(2)} if len(data) > 1 else ()):
            add(f"cut_{n}_{k}", data[:k])
    for n, data in enumerate(rng.sample(good, min(len(good), 400))):
        for _ in range(3):                  # an id, a type, a count, a length or a value
            k = rng.randrange(len(data))
            hit = bytearray(data)
            hit[k] = (hit[k] + rng.choice((1, 2, 4, 8, 0x80, -1, -8))) % 256
            add(f"hit_{n}_{k}_{hit[k]:02x}", hit)
    for n in range(100):                    # a repeated field replaces or continues (§7.4)
        add(f"twice_{n}", rng.choice(good) + rng.choice(good))
    return [(f"{name}.bin", data, "spec") for data, name in found.items()]


def _emit(name, out_dir):
    vectors = generate(os.path.join(HERE, "..", "..", "schema", name + ".sofab.yaml"))
    write(vectors, out_dir)
    return vectors


def write(vectors, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    for name, data, _ in vectors:
        with open(os.path.join(out_dir, name), "wb") as fh:
            fh.write(data)


def emit(out_dir):
    return _emit("probe", out_dir)


def emit_union(out_dir):
    return _emit("probe-union", out_dir)


def emit_union_deep(out_dir):
    return _emit("probe-union-deep", out_dir)


def emit_ref(out_dir):
    return _emit("probe-ref", out_dir)


def emit_matrix(out_dir):
    return _emit("probe-matrix", out_dir)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    made = generate(sys.argv[1], *(int(a) for a in sys.argv[3:4]))
    write(made, sys.argv[2])
    print(f"{len(made)} messages")
