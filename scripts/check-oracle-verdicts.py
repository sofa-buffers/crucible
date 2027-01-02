#!/usr/bin/env python3
"""Does the comparator actually react to each verdict the canonical form defines?

Every other gate here needs built drivers and a corpus, and reports what the family
does. This one reports what the ORACLE does, by driving `oracle/comparator.py` with
stub drivers that emit chosen canonical lines. No corelib, no schema, no build.

It exists because of `E` (the refused re-encode, generator#656). An `E` is only
reachable from the wire through a decoder bug, so there is no input that produces one
today and no gate that would notice if the plumbing for it were wrong — a verdict whose
handling nothing exercises is decoration. The same reasoning covers the per-line checks
that cannot be reached by agreement either: the forbidden `usage` class, and `E` itself.

    ./scripts/check-oracle-verdicts.py

It also pins the NaN rule (oracle/nan.py) in both forms, and oracle/projection.py's NUL-projection relation (the cause a cluster camp
is tagged with for F-0018), which matches only on inputs no corpus is guaranteed to hold.

And it pins what oracle/chunk_invariance.py does with a driver that never finishes: that
driver is a failure of its own, and the ones after it are still checked (crucible#201); and
that a chunk-size failure names the cut that causes it (crucible#203).

Exit 0 = every case below reacted as oracle/canonical.md says it must.
"""
import os
import stat
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMPARATOR = os.path.join(ROOT, "oracle", "comparator.py")
POLICY = os.path.join(ROOT, "oracle", "policy.yaml")

# A stub driver: reads the length-prefixed records (drivers/common/CONTRACT.md) and
# answers with one fixed line per record, so the comparator sees a real driver process.
STUB = """#!/usr/bin/env python3
import struct, sys
line = {line!r}
while True:
    n = sys.stdin.buffer.read(4)
    if len(n) < 4:
        break
    (ln,) = struct.unpack("<I", n)
    sys.stdin.buffer.read(ln)
    sys.stdout.write(line + "\\n")
    sys.stdout.flush()
"""

CASES = [
    # (description, {driver: line}, expect_hard_failure, must_appear_in_output)
    ("unanimous A agrees",
     {"a": "A 00", "b": "A 00"}, False, []),
    ("A vs A with different bytes is an accept_value divergence",
     {"a": "A 00", "b": "A 01"}, True, ["accept_value"]),
    # The reason `E` is not just another verdict: it fails on its own. Two drivers
    # agreeing that they cannot re-encode what they accepted is two drivers with the
    # same bug, and agreement is what green looks like on every other axis.
    ("unanimous E still fails, per line",
     {"a": "E argument", "b": "E argument"}, True, ["encode_refused"]),
    ("E against A is also a verdict divergence",
     {"a": "A 00", "b": "E argument"}, True, ["encode_refused", "verdict"]),
    ("E classes that differ name the encode_class axis",
     {"a": "E argument", "b": "E other"}, True, ["encode_refused", "encode_class"]),
    # The neighbour it must not be confused with: a decode reject is an R, and two
    # drivers agreeing on one is green.
    ("unanimous R agrees",
     {"a": "R invalid_msg", "b": "R invalid_msg"}, False, []),
    ("the abolished `usage` class fails per line, as before",
     {"a": "R usage", "b": "R usage"}, True, ["reject_class_forbidden"]),
    # I has no payload (oracle/canonical.md "The `I` line has no payload"): one that
    # carries one is outside the grammar, and that fails per line — even unanimously.
    ("unanimous bare I agrees",
     {"a": "I", "b": "I"}, False, []),
    ("an I with a payload is a malformed line, even unanimously",
     {"a": "I 00", "b": "I 00"}, True, ["malformed_line"]),
    # The payload is compared inside every verdict camp, not only the reference's: when
    # the reference rejects, two accepters with different values are still a split.
    ("a value split outside the reference's camp is reported",
     {"a": "R invalid_msg", "b": "A 00", "c": "A 01"}, True,
     ["verdict", "accept_value", "outside the reference's camp"]),
    # NaN is one value (oracle/nan.py). Decoded: which bits a target delivers is its choice.
    ("materialized NaNs with different bits agree",
     {"a": "A {0:f7f800001;1:[Ffff8000000000000,F3ff0000000000000]}",
      "b": "A {0:fffc00001;1:[F7ff0000000000001,F3ff0000000000000]}"}, False, []),
    ("a materialized NaN against an infinity is still a split",
     {"a": "A {0:f7f800001}", "b": "A {0:f7f800000}"}, True, ["accept_value"]),
    ("materialized -0.0 against 0.0 is still a split",
     {"a": "A {0:f80000000}", "b": "A {0:f00000000}"}, True, ["accept_value"]),
    # Encoded: one pattern, so another one fails even when the whole family writes it.
    ("a unanimous canonical fp32 NaN agrees",
     {"a": "A 02200000c07f", "b": "A 02200000c07f"}, False, []),
    ("a unanimous signaling fp32 NaN on the wire fails",
     {"a": "A 02200100807f", "b": "A 02200100807f"}, True, ["noncanonical_nan"]),
    ("a unanimous negative fp64 NaN on the wire fails",
     {"a": "A 0241000000000000f8ff", "b": "A 0241000000000000f8ff"}, True,
     ["noncanonical_nan"]),
    ("a unanimous NaN payload in an fp32 array fails",
     {"a": "A 0502200000803f0100c07f", "b": "A 0502200000803f0100c07f"}, True,
     ["noncanonical_nan"]),
]


def projection_cases():
    """oracle/projection.py's NUL-projection relation, which tags a cluster camp with
    F-0018's cause: true for the real shapes, false for any other value split — including
    one that merely sits next to a NUL-carrying string."""
    sys.path.insert(0, os.path.join(ROOT, "engine", "structured"))
    sys.path.insert(0, os.path.join(ROOT, "oracle"))
    from gen import fstr, fblob, hdr, scalar_u, WT_SEQ_BEG, WT_SEQ_END
    from projection import related

    def seq(fid, body):
        return hdr(fid, WT_SEQ_BEG) + body + bytes([WT_SEQ_END])

    def a(b):
        return "A " + b.hex()

    nul = "\0"
    return [
        ("a top-level string cut at its NUL",
         related(a(seq(8, fstr(2, "A"))), a(seq(8, fstr(2, "A" + nul + "B")))), True),
        ("a string cut to empty may be omitted with its sequence",
         related(a(scalar_u(0, 5)), a(seq(8, fstr(2, nul + "B")) + scalar_u(0, 5))), True),
        ("a wrapper's last element cut to empty stays written",
         related(a(seq(200, fstr(0, "q") + fstr(4, ""))),
                 a(seq(200, fstr(0, "q") + fstr(4, nul + "st")))), True),
        ("an interior wrapper element cut to empty may be omitted",
         related(a(seq(200, fstr(4, "z"))),
                 a(seq(200, fstr(1, nul + "x") + fstr(4, "z")))), True),
        ("the materialized form",
         related("A {0:t1:41}", "A {0:t3:410042}"), True),
        ("a different string is not a projection",
         related(a(seq(8, fstr(2, "X"))), a(seq(8, fstr(2, "A" + nul + "B")))), False),
        ("a lost wrapper length beside a NUL string is not a projection",
         related(a(seq(8, fstr(2, "a")) + seq(200, fstr(0, "q") + fstr(1, ""))),
                 a(seq(8, fstr(2, "a" + nul + "b")) + seq(200, fstr(0, "q") + fstr(4, "")))),
         False),
        ("a dropped all-zero blob beside a NUL string is not a projection",
         related(a(seq(8, fstr(2, "a"))),
                 a(seq(8, fstr(2, "a" + nul + "b")) + fblob(3, bytes(3)))), False),
        ("a dropped explicit zero beside a NUL string is not a projection",
         related(a(seq(8, fstr(2, "a"))),
                 a(seq(8, fstr(2, "a" + nul + "b")) + scalar_u(1, 0))), False),
        ("identical values are not a projection",
         related(a(seq(8, fstr(2, "A"))), a(seq(8, fstr(2, "A")))), False),
        ("a malformed line is not a projection",
         related("A {0:t1:4", "A {0:t3:410042}"), False),
    ]


# Honours SOFAB_CHUNK as the contract asks (announces it, same lines), unless told to hang.
CHUNK_STUB = """#!/usr/bin/env python3
import os, struct, sys, time
if "SOFAB_CHUNK" in os.environ:
    if {hang}:
        time.sleep(60)
    sys.stderr.write("chunk=" + os.environ["SOFAB_CHUNK"] + "\\n")
while True:
    n = sys.stdin.buffer.read(4)
    if len(n) < 4:
        break
    sys.stdin.buffer.read(struct.unpack("<I", n)[0])
    print("A 00")
"""


# Breaks when the cuts in {bad} are ALL made (every announced variable is honoured).
CUT_STUB = """#!/usr/bin/env python3
import os, struct, sys
chunk, split = (int(os.environ.get(v) or 0) for v in ("SOFAB_CHUNK", "SOFAB_SPLIT"))
sys.stderr.write("chunk=%d split=%d scrub=1\\n" % (chunk, split))
while True:
    n = sys.stdin.buffer.read(4)
    if len(n) < 4:
        break
    n = struct.unpack("<I", n)[0]
    sys.stdin.buffer.read(n)
    cuts = set(range(chunk, n, chunk)) if chunk else {{split}} if 0 < split < n else set()
    print("A 01" if {bad} <= cuts else "A 00")
"""


def chunk_locate_cases():
    """(description, got, wanted): what is said about WHERE a chunking broke."""
    import chunk_invariance as ci
    said = {}
    with tempfile.TemporaryDirectory() as tmp:
        for name, bad in (("one", {7}), ("two", {3, 7})):
            path = os.path.join(tmp, name)
            with open(path, "w") as fh:
                fh.write(CUT_STUB.format(bad=bad))
            os.chmod(path, 0o755)
            ci.DRIVERS[name] = path
            said[name] = "\n".join(ci.check(name, ["in.bin"], [bytes(range(12))], {"chunk"}, 30)[1])
    return [
        ("a break at one cut names it",
         "one cut is enough: SOFAB_SPLIT=7, between 00010203040506 and 0708090a0b" in said["one"], True),
        ("a break that needs two cuts is not blamed on one",
         "none of the 11 cuts does it alone" in said["two"], True),
    ]


def chunk_timeout_cases():
    """(description, got, wanted) over a roster whose FIRST driver hangs when chunked."""
    sys.path.insert(0, os.path.join(ROOT, "oracle"))
    import chunk_invariance as ci
    with tempfile.TemporaryDirectory() as tmp:
        for name, hang in (("hangs", True), ("fine", False)):
            path = os.path.join(tmp, name)
            with open(path, "w") as fh:
                fh.write(CHUNK_STUB.format(hang=hang))
            os.chmod(path, 0o755)
            ci.DRIVERS[name] = path
        res = {n: ci.check(n, ["one.bin"], [b"\x00" * 4], {"chunk"}, 5)
               for n in ("hangs", "fine")}
    return [
        ("a driver over the cap fails as [TIMEOUT]",
         (res["hangs"][0], "[TIMEOUT]" in res["hangs"][1][-1]), (1, True)),
        ("the driver after it is still checked",
         (res["fine"][0], "[OK]" in res["fine"][1][-1]), (0, True)),
        ("the cap grows with the corpus",
         ci.feed_timeout(40_000_000) > ci.feed_timeout(500) >= 120, True),
    ]


def main():
    fail = 0
    for desc, got, want in chunk_timeout_cases() + chunk_locate_cases():
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} chunk oracle: {desc}")
        fail += not ok
    for desc, got, want in projection_cases():
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} projection: {desc}")
        fail += not ok
    with tempfile.TemporaryDirectory() as tmp:
        corpus = os.path.join(tmp, "corpus")
        os.makedirs(corpus)
        with open(os.path.join(corpus, "one.bin"), "wb") as fh:
            fh.write(b"\x00")

        for desc, lines, expect_fail, expect_tokens in CASES:
            args = [sys.executable, COMPARATOR, "--corpus", corpus, "--policy", POLICY]
            for name, line in lines.items():
                path = os.path.join(tmp, f"drv-{name}-{abs(hash(line))}.py")
                with open(path, "w") as fh:
                    fh.write(STUB.format(line=line))
                os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
                args += ["--driver", f"{name}:{path}"]
            p = subprocess.run(args, capture_output=True, text=True, timeout=120)
            failed = p.returncode != 0
            missing = [t for t in expect_tokens if t not in p.stdout]
            ok = (failed == expect_fail) and not missing
            print(f"  {'ok  ' if ok else 'FAIL'} {desc}")
            if not ok:
                fail += 1
                print(f"       exit={p.returncode} (wanted "
                      f"{'non-zero' if expect_fail else 'zero'})"
                      + (f", missing from the report: {missing}" if missing else ""))
                print("       " + p.stdout.strip().replace("\n", "\n       "))

    if fail:
        print(f"\n{fail} case(s) where an oracle does not do what "
              "its specification says.")
        return 1
    print("\nevery canonical verdict reacts as specified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
