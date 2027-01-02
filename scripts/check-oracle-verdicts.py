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

And it pins that green means something was tested: a driver that exits non-zero after its last
line fails everywhere, `--expect` and oracle/encode_fail.py fail when every driver ignores the
setting under test, and a driver that refuses every chunking does not pass.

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


# Answers every record with {line}, then exits {code}. SOFAB_ENCODE_FAIL is honoured if {honour}.
EXIT_STUB = """#!/usr/bin/env python3
import os, struct, sys
n = int(os.environ.get("SOFAB_ENCODE_FAIL") or 0)
chunk = os.environ.get("SOFAB_CHUNK")
if chunk and {refuse}:
    sys.exit(3)
if chunk:
    sys.stderr.write("chunk=" + chunk + "\\n")
line = {line!r}
if {honour} and n and len(line) // 2 - 1 > n:
    line = "E buffer_full"
while True:
    h = sys.stdin.buffer.read(4)
    if len(h) < 4:
        break
    sys.stdin.buffer.read(struct.unpack("<I", h)[0])
    print(line)
sys.stdout.flush()
sys.exit({code})
"""


def vacuity_cases():
    """(description, got, wanted): a gate that tested nothing, or a driver that failed late."""
    import chunk_invariance as ci
    import encode_fail as ef
    with tempfile.TemporaryDirectory() as tmp:
        def stub(name, line="A 0102030405", code=0, honour=True, refuse=False):
            path = os.path.join(tmp, name)
            with open(path, "w") as fh:
                fh.write(EXIT_STUB.format(line=line, code=code, honour=honour, refuse=refuse))
            os.chmod(path, 0o755)
            return path

        corpus = os.path.join(tmp, "corpus")
        os.makedirs(corpus)
        with open(os.path.join(corpus, "over_x.bin"), "wb") as fh:
            fh.write(b"\x00\x01")
        ok, late, deaf = stub("ok"), stub("late", code=1), stub("deaf", honour=False)
        limit, refuses = stub("limit", line="L"), stub("refuses", refuse=True)

        def compare(script, *args):
            return subprocess.run([sys.executable, os.path.join(ROOT, "oracle", script),
                                   "--corpus", corpus, *args],
                                  capture_output=True, text=True, timeout=120).returncode

        empty = os.path.join(tmp, "baseline")
        open(empty, "w").close()
        refused, nan = stub("refused", line="E argument"), stub("nan", line="A 02200100c07f")
        camp = lambda a, b: compare("cluster.py", "--baseline", empty, *two(a, b))   # noqa: E731
        two = lambda a, b: ["--driver", "a:" + a, "--driver", "b:" + b]   # noqa: E731
        ci.DRIVERS.update(late=late, refuses=refuses)
        records = [("over_x.bin", b"\x00\x01")]
        return [
            ("comparator: two agreeing drivers pass", compare("comparator.py", *two(ok, ok)), 0),
            ("comparator: an exit status after the last line fails", compare("comparator.py", *two(ok, late)), 1),
            ("cluster: an exit status after the last line fails", compare("cluster.py", *two(ok, late)), 1),
            ("cluster: agreement is no camp", camp(ok, ok), 0),
            ("cluster: an E that all drivers print is a camp", camp(refused, refused), 1),
            ("cluster: a NaN with other bits that all drivers write is a camp", camp(nan, nan), 1),
            ("comparator: --expect passes when all answer L",
             compare("comparator.py", "--expect", "over_=L", *two(limit, limit)), 0),
            ("comparator: --expect fails when all ignore the cap",
             compare("comparator.py", "--expect", "over_=L", *two(ok, ok)), 1),
            ("comparator: --expect fails when no input has that name",
             compare("comparator.py", "--expect", "under_=A", *two(ok, ok)), 1),
            ("encode-fail: a refusal of what does not fit passes", ef.check("ok", ok, records, 3), []),
            ("encode-fail: a driver that ignores the variable fails",
             len(ef.check("deaf", deaf, records, 3)), 1),
            ("encode-fail: nothing longer than the destination is no test",
             len(ef.check("ok", ok, records, 64)), 1),
            ("chunk oracle: an exit status after the last line fails",
             ci.check("late", ["x"], [b"\x00\x01\x02"], {"chunk"}, 30)[0], 1),
            ("chunk oracle: refusing every chunking fails",
             ci.check("refuses", ["x"], [b"\x00\x01\x02"], {"chunk"}, 30)[0], 1),
        ]


def spec_cases():
    """(description, got, wanted): oracle/spec_decoder.py on rules stated by example in the spec or
    in oracle/canonical.md, and the comparator when all drivers share one mistake."""
    import spec_decoder as sd
    path = os.path.join(ROOT, "schema", "probe.sofab.yaml")
    probe, matrix = sd.load(path), sd.load(os.path.join(ROOT, "schema", "probe-matrix.sofab.yaml"))
    examples = [
        ("the empty message", probe, "", "A "),
        ("a scalar", probe, "0005", "A 0005"),
        ("a default is not written", probe, "0000", "A "),
        ("the last occurrence wins", probe, "00050006", "A 0006"),
        ("a padded varint is normalized", probe, "00858000", "A 0005"),
        ("u8 = 256", probe, "008002", "R invalid_msg"),
        ("the spec's fp64 with length 11, cut (CORELIB_PLAN 5.2.3)", probe, "560a59", "R invalid_msg"),
        ("a cut varint carries no verdict (4.1.1)", probe, "c60c2ac2", "I"),
        ("a stray end", probe, "07", "R invalid_msg"),
        ("another wire type is skipped (7.3)", probe, "0102", "A "),
        ("an unknown sequence is skipped whole", probe, "9603000507" + "0005", "A 0005"),
        ("-0.0 is written", probe, "5602200000008007", "A 5602200000008007"),
        ("a boolean 300 is true", probe, "d80cac02", "A d80c01"),
        ("a u8 matrix row with 256", matrix, "060301800207", "R invalid_msg"),
    ]
    out = [(f"spec decoder: {what}", sd.line(s, bytes.fromhex(h)), want) for what, s, h, want in examples]
    with open(os.path.join(ROOT, "corpus", "regression", "F0018_embedded_nul.bin"), "rb") as fh:
        nul = fh.read()
    whole = sd.line(probe, nul)
    with tempfile.TemporaryDirectory() as tmp:
        def compare(data, lines, *extra):
            corpus = tempfile.mkdtemp(dir=tmp)
            with open(os.path.join(corpus, "x.bin"), "wb") as fh:
                fh.write(data)
            args = [sys.executable, COMPARATOR, "--corpus", corpus, "--policy", POLICY, *extra]
            for i, line in enumerate(lines):
                stub = os.path.join(corpus, f"stub{i}.md")      # .md: not an input
                with open(stub, "w") as fh:
                    fh.write(STUB.format(line=line))
                os.chmod(stub, 0o755)
                args += ["--driver", f"d{i}:{stub}"]
            return subprocess.run(args, capture_output=True, timeout=120).returncode

        bad = bytes.fromhex("008002")           # INVALID, and both stubs accept it
        out += [
            ("a mistake all drivers share is green without --spec", compare(bad, ["A ", "A "]), 0),
            ("a mistake all drivers share is red with --spec", compare(bad, ["A ", "A "], "--spec", path), 1),
            ("F-0018: a string cut at NUL is allowed",
             compare(nul, ["A 56120a4107", whole], "--spec", path), 0),
            ("F-0018: another value on the same input is not", compare(nul, ["A 0005", whole]), 1),
        ]
    return out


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
    for desc, got, want in vacuity_cases() + spec_cases():
        ok = got == want
        print(f"  {'ok  ' if ok else 'FAIL'} {desc}" + ("" if ok else f": got {got!r}, wanted {want!r}"))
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
