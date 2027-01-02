#!/usr/bin/env python3
"""A destination of n bytes is refused exactly when the message is longer (SOFAB_ENCODE_FAIL).

The comparator asks whether the drivers refuse the SAME records. If none of them honoured the
variable, none would refuse anything, and it would be satisfied. So each driver is also compared
with itself: its plain line says how long the message is, and that decides the line it must print
with the variable set (drivers/common/CONTRACT.md).

  encode_fail.py --corpus <dir> --size n --driver name:path [--driver ...]

Exit 0 = every driver refuses what does not fit, and nothing else.
"""
import argparse
import os
import sys

from comparator import default_timeout, parse, read_corpus, run_driver


def expected(plain, n):
    """The verdict a record must get with an n-byte destination, from its plain line."""
    verdict, payload = parse(plain or "")
    return "E" if verdict == "A" and len(payload) // 2 > n else None


def check(name, path, corpus, n):
    """The problems of one driver, as report lines."""
    os.environ.pop("SOFAB_ENCODE_FAIL", None)
    timeout = default_timeout(corpus)
    plain, bad_plain, _, kind_plain = run_driver(path, corpus, timeout)
    os.environ["SOFAB_ENCODE_FAIL"] = str(n)
    try:
        short, bad_short, _, kind_short = run_driver(path, corpus, timeout)
    finally:
        del os.environ["SOFAB_ENCODE_FAIL"]
    if kind_plain or kind_short:
        return [f"{name}: {kind_plain or kind_short} on input "
                f"#{bad_plain if kind_plain else bad_short}"]
    wrong, refusals = [], 0
    for (seed, _), a, b in zip(corpus, plain, short):
        if expected(a, n) == "E":
            refusals += 1
            if parse(b)[0] != "E":
                wrong.append(f"{seed}: {(len(a) - 2) // 2} bytes into {n}, expected E, got {b[:40]!r}")
        elif b != a:
            wrong.append(f"{seed}: fits into {n}, expected {a[:40]!r}, got {b[:40]!r}")
    if not refusals:
        wrong.append(f"no record is longer than {n} bytes, so nothing was tested")
    return [f"{name}: {w}" for w in wrong]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", required=True)
    ap.add_argument("--size", type=int, required=True)
    ap.add_argument("--driver", action="append", required=True, help="name:path, repeatable")
    args = ap.parse_args()
    corpus = read_corpus(args.corpus)
    if not corpus:
        print(f"[encode-fail] empty corpus: {args.corpus}", file=sys.stderr)
        return 2
    total = 0
    for spec in args.driver:
        name, _, path = spec.partition(":")
        bad = check(name, path, corpus, args.size)
        total += len(bad)
        for line in bad[:5]:
            print(f"[DIVERGENCE] {line}")
        if len(bad) > 5:
            print(f"        ... and {len(bad) - 5} more for {name}")
    print(f"{len(args.driver)} drivers, {args.size}-byte destination: {total} wrong answer(s)")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
