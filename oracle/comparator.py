#!/usr/bin/env python3
"""Crucible differential comparator.

Feeds the same corpus to every replay driver (persistent mode,
drivers/common/CONTRACT.md), collects each driver's canonical line per input
(oracle/canonical.md), and reports where implementations DISAGREE — the oracle
of the whole project.

Usage:
    comparator.py --corpus <dir> --driver <name>:<path> [--driver ...] \
                  [--policy <policy.yaml>]

Exit status: 0 = all implementations agree (modulo soft axes); 1 = a hard
divergence (a finding); 2 = harness error.
"""
import argparse
import hashlib
import os
import re
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # also imported as oracle.comparator
from nan import noncanonical_nan, same_nan  # noqa: E402
from projection import related  # noqa: E402


def load_allowances(path):
    """The `allow:` block of policy.yaml — the divergences that are legal by design.

    Each entry names an input and the axis on which that input may differ. The classic
    case is F-0018: a text may contain a zero byte, and every language that stores a
    text with its length gives it back whole — but C ends a text AT the zero byte, so C
    returns the first part only. That is what a C string IS, not a defect.

    Matching is by the input's CONTENT, never by its path. An allowance tied to a path
    would evaporate the moment the file is copied into a test collection, which is
    exactly what one wants to do with it once the divergence is known to be legal.

    Read without a YAML dependency, deliberately (this module has none): only the three
    flat fields are parsed — `id`, `axis`, and a one-line `applies_to: [...]`. The
    `reason` and `spec` blocks are prose for the reader and are skipped.
    """
    entries = []
    if not path or not os.path.exists(path):
        return entries
    cur = None
    in_allow = False
    for line in open(path):
        if re.match(r"^allow:", line):
            in_allow = True
            continue
        if in_allow and re.match(r"^\S", line):      # dedent -> left the block
            break
        if not in_allow:
            continue
        m = re.match(r"^\s*-\s*id:\s*(\S+)", line)
        if m:
            cur = {"id": m.group(1), "axis": None, "sha": set(), "missing": []}
            entries.append(cur)
            continue
        if cur is None:
            continue
        m = re.match(r"^\s*axis:\s*(\S+)", line)
        if m:
            cur["axis"] = m.group(1)
            continue
        if "applies_to:" in line and "[" in line:
            inner = line[line.index("[") + 1:line.rindex("]")].strip()
            for ref in [x.strip() for x in inner.split(",") if x.strip()]:
                full = os.path.join(os.path.dirname(os.path.dirname(
                    os.path.abspath(path))), ref)
                if os.path.exists(full):
                    with open(full, "rb") as fh:
                        cur["sha"].add(hashlib.sha1(fh.read()).hexdigest())
                else:
                    cur["missing"].append(ref)
    return entries


def allowance_for(entries, data, axis, one=None, other=None):
    """The id of the entry that legalises this divergence, or None. For two values, `one` and
    `other` are the canonical lines: the entry covers the difference it describes, a C string
    that ends at NUL (oracle/projection.py), and not just any difference on that input."""
    if axis == "accept_value" and not (related(one, other) or related(other, one)):
        return None
    digest = hashlib.sha1(data).hexdigest()
    for e in entries:
        if e["axis"] == axis and digest in e["sha"]:
            return e["id"]
    return None


def load_policy(path):
    """Minimal reader for the three comparison axes we need. Avoids a YAML dep."""
    axes = {"verdict": "hard", "accept_value": "hard", "reject_class": "soft",
            "limit_class": "soft", "encode_class": "hard"}
    if path and os.path.exists(path):
        in_cmp = False
        for line in open(path):
            if re.match(r"^comparison:", line):
                in_cmp = True
                continue
            if in_cmp:
                m = re.match(r"^\s+(verdict|accept_value|reject_class|limit_class|encode_class):\s*(hard|soft)", line)
                if m:
                    axes[m.group(1)] = m.group(2)
                elif re.match(r"^\S", line):  # dedent → left the comparison block
                    in_cmp = False
    return axes


def read_corpus(corpus_dir):
    """Return [(name, bytes)] sorted by name for deterministic ordering.

    Every regular file is an input, so a corpus dir can carry no bookkeeping of its own —
    except the two kinds below, which are never fuzz inputs. Inputs cannot be selected by
    extension instead: libFuzzer names its corpus files by content hash, with none.

      *.md      — a corpus README (e.g. corpus/regression/README.md)
      *.py      — a generator script kept beside its vectors (e.g. the sweep in
                  findings/F-0020-…/), which would otherwise be fed as an input and
                  show up as a divergence cluster of its own
      .*        — dotfiles, notably the .gitkeep holding an empty gitignored corpus dir
                  (fed as a valid empty message before this skip, silently inflating counts)
    """
    items = []
    for name in sorted(os.listdir(corpus_dir)):
        if name.startswith(".") or name.endswith((".md", ".py")):
            continue
        p = os.path.join(corpus_dir, name)
        if os.path.isfile(p):
            with open(p, "rb") as fh:
                items.append((name, fh.read()))
    return items


CRASH = "\x00CRASH"      # sentinel: the input a driver died on
TIMEOUT = "\x00TIMEOUT"  # sentinel: the input a driver hung on (a DoS finding)


def default_timeout(corpus):
    """Whole-driver wall-clock budget: generous enough that a green run (a small
    seed corpus finishes in well under a second) never false-trips, but a genuine
    hang trips in tens of seconds. max(30s, 0.25s x corpus size)."""
    return max(30.0, 0.25 * len(corpus))


def run_driver(cmd, corpus, timeout=None):
    """Feed every input framed as <u32 le len><payload>; return one line each.

    stdout/stderr go to temp files (not pipes) so a per-driver ``timeout`` can be
    enforced while still recovering the bytes the driver already flushed — on
    POSIX a killed process's TimeoutExpired does not carry partial output.

    If the driver stops early (fewer lines than inputs), the input at index
    len(lines) is the culprit: a CRASH if the process exited, a TIMEOUT if it was
    killed for hanging. Both mark that slot and leave the rest None (unknown).
    A driver that answers every input and THEN exits non-zero has failed too: a leak the
    sanitizer reports at exit, or the driver's own final check. No input can be named, so
    fail_index is None and kind is 'exit'.
    Returns (lines, fail_index_or_None, stderr_tail, kind) where kind is None,
    'crash', 'timeout' or 'exit'."""
    stream = b"".join(struct.pack("<I", len(data)) + data for _, data in corpus)
    n = len(corpus)
    timed_out = False
    code = 0
    with tempfile.TemporaryFile() as outf, tempfile.TemporaryFile() as errf:
        try:
            code = subprocess.run([cmd], input=stream, stdout=outf, stderr=errf,
                                  timeout=timeout).returncode
        except subprocess.TimeoutExpired:
            timed_out = True  # process killed; outf holds whatever it flushed
        outf.seek(0)
        # a decoded NaN's bits are the target's choice (oracle/nan.py): one spelling here,
        # for every consumer of driver output
        lines = [same_nan(ln) for ln in
                 outf.read().decode("utf-8", "replace").splitlines()]
        errf.seek(0)
        stderr_tail = "\n".join(errf.read().decode("utf-8", "replace")
                                .splitlines()[-8:])

    # All lines present ⇒ success, even if a post-last-input slow exit tripped the
    # timeout (nothing to localize; the comparison has every verdict it needs).
    if len(lines) >= n:
        return lines[:n], None, stderr_tail, "exit" if code else None

    fail_idx = len(lines)
    kind = "timeout" if timed_out else "crash"
    sentinel = TIMEOUT if timed_out else CRASH
    padded = lines + [sentinel] + [None] * (n - fail_idx - 1)
    return padded[:n], fail_idx, stderr_tail, kind


# Reject classes that CORELIB_PLAN §6.3 says cannot exist, mapped to why. A driver
# naming one reports a corelib carrying a code the spec abolished — the finding is the
# class itself, not a disagreement about it, which is why this is checked per line
# rather than between drivers. oracle/canonical.md owns the full three-way split.
FORBIDDEN_CLASSES = {
    "usage": "CORELIB_PLAN §6.3 abolishes the category: a type-mismatched read is the "
             "MESSAGE_SPEC §7.3 skip and not an error at all, so every remaining caller "
             "mistake is `argument` and every remaining malformed input is `invalid_msg`. "
             "There is no result code for 'invalid usage'.",
}

# Legal under §6.3's "language- or platform-specific conditions may extend or refine it",
# so never a failure — but on the DECODE path each means a generated layer raised where
# the family cleanly rejects, which is the F-0003 / F-0008 shape. Surfaced rather than
# compared away.
REPORTED_CLASSES = {"argument", "buffer_full", "other"}

# A verdict that must never appear, judged by the same per-line mechanism and for the
# same reason as a forbidden class: agreement cannot make it right.
#
# `E` says one implementation accepted bytes its OWN encoder then refused to write back
# (generator#656 gave that branch a designed trigger: a value past a declared bound).
# Either its decoder let an over-bound value through, or its encode guard refuses a
# value that is within bounds — one of the two halves is wrong, and the whole family
# answering `E` together would mean they all share the defect. oracle/canonical.md
# ("The fifth verdict `E`") owns the reasoning.
FORBIDDEN_VERDICTS = {
    "E": "the decode ACCEPTED and re-encoding that value was REFUSED — one stack "
         "contradicting itself (generator#656 / generator ARCHITECTURE §9.6.1). Either "
         "the decoder admitted a value past a schema bound, or the encode guard refuses "
         "a value within it. A schema fact (count/maxlen/declared width) is generated "
         "code's to know, wire mechanics the corelib's — see CLAUDE.md's triage table.",
}


# Which axis a payload difference is reported on, per verdict. `I` has no payload.
# Mutual E: both refused the re-encode and the classes differ — the verdict already
# failed the run per line, this names the split.
_PAYLOAD_AXIS = {"A": "accept_value", "R": "reject_class", "L": "limit_class",
                 "E": "encode_class"}


def parse(line):
    """(verdict, payload): ('A', hex), ('I', ''), ('R', class),
    ('L', class-or-empty) or ('E', class) — and ('?', line) for anything the grammar
    does not allow, including an `I` that carries a payload (oracle/canonical.md,
    "The `I` line has no payload").

    Verdicts per oracle/canonical.md: A=complete, I=incomplete (decode ended
    mid-message, MESSAGE_SPEC §7 — not an error), R=reject (INVALID), L=limit
    exceeded (a configured receiver-side cap, generator#102 — a policy rejection
    distinct from R, appears in limit mode only), E=the decode ACCEPTED and
    re-encoding that value was REFUSED (generator#656 — not a decode outcome at
    all). These are distinct hard verdict values; disagreeing on which is a
    verdict divergence."""
    if line.startswith("A"):
        return ("A", line[1:].strip())
    if line == "I":
        return ("I", "")
    if line.startswith("R"):
        return ("R", line[1:].strip())
    if line.startswith("L"):
        return ("L", line[1:].strip())
    if line.startswith("E"):
        return ("E", line[1:].strip())
    return ("?", line)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", required=True)
    ap.add_argument("--driver", action="append", required=True,
                    help="name:path, repeatable")
    ap.add_argument("--policy", default=None)
    ap.add_argument("--allow-encode-refused", action="store_true",
                    help="compare the `E` verdict instead of failing on every occurrence "
                         "— for a run that makes the caller's destination fail on purpose "
                         "(SOFAB_ENCODE_FAIL, drivers/common/CONTRACT.md), where a refused "
                         "re-encode is the expected answer and the question is whether "
                         "every implementation refuses the SAME records")
    ap.add_argument("--timeout", type=float, default=None,
                    help="per-driver wall-clock budget in seconds "
                         "(default max(30, 0.25 x corpus size))")
    ap.add_argument("--expect", action="append", default=[], metavar="PREFIX=VERDICT",
                    help="every driver must answer VERDICT on each input whose name starts "
                         "with PREFIX. For a run where agreement is not enough, because all "
                         "of them ignoring the setting under test would agree as well")
    ap.add_argument("--spec", metavar="SCHEMA",
                    help="also compare every line with oracle/spec_decoder.py for this schema, "
                         "which finds a mistake all drivers share")
    args = ap.parse_args()

    axes = load_policy(args.policy)
    allows = load_allowances(args.policy)
    for e in allows:
        if e["missing"]:
            sys.stderr.write(f"[harness] allowance {e['id']} names input(s) that do not "
                             f"exist: {', '.join(e['missing'])} — a stale allowance "
                             "legalises nothing and hides that it was meant to\n")
    corpus = read_corpus(args.corpus)
    if not corpus:
        sys.stderr.write(f"[harness] empty corpus: {args.corpus}\n")
        return 2
    timeout = args.timeout if args.timeout is not None else default_timeout(corpus)

    drivers = []  # (name, [lines])
    hard = 0
    crashed = timed = 0  # counts for the summary
    for spec in args.driver:
        name, _, path = spec.partition(":")
        lines, fail_idx, stderr_tail, kind = run_driver(path, corpus, timeout)
        drivers.append((name, lines))
        if fail_idx is not None:
            seed = corpus[fail_idx][0]
            hard += 1
            if kind == "timeout":
                timed += 1
                got = fail_idx  # lines produced before the hang
                print(f"[TIMEOUT] driver {name} hung after {timeout:g}s "
                      f"(produced {got}/{len(corpus)} lines; culprit ≈ input "
                      f"'{seed}', #{fail_idx})")
            else:
                crashed += 1
                print(f"[CRASH] driver {name} died on input '{seed}' "
                      f"(input #{fail_idx} of {len(corpus)})")
            if stderr_tail:
                print("        " + stderr_tail.replace("\n", "\n        "))
        elif kind == "exit":
            hard += 1
            crashed += 1
            print(f"[CRASH] driver {name} answered all {len(corpus)} input(s) and then "
                  "exited non-zero")
            if stderr_tail:
                print("        " + stderr_tail.replace("\n", "\n        "))

    for rule in args.expect:
        prefix, _, want = rule.partition("=")
        hit = [i for i, (seed, _) in enumerate(corpus) if seed.startswith(prefix)]
        if not hit:
            hard += 1
            print(f"[DIVERGENCE] --expect {rule}: no input is named {prefix}*")
        for i in hit:
            wrong = {nm: ln[i] for nm, ln in drivers if parse(ln[i] or "")[0] != want}
            if wrong:
                hard += 1
                print(f"[DIVERGENCE] {corpus[i][0]}  (expected {want})\n        "
                      + ", ".join(f"{nm}={str(ln)[:20]!r}" for nm, ln in wrong.items()))

    allowed = 0
    if args.spec:
        import spec_decoder
        schema = spec_decoder.load(args.spec)
        dump = os.environ.get("SOFAB_MATERIALIZE") == "1"
        for i, (seed, data) in enumerate(corpus):
            want = same_nan(spec_decoder.line(schema, data, dump))
            wrong = {nm: ln[i] for nm, ln in drivers if (ln[i] or "").rstrip() != want.rstrip()
                     and ln[i] not in (None, CRASH, TIMEOUT)}
            if not wrong:
                continue
            legal = all(allowance_for(allows, data, "accept_value", ln or "", want) for ln in wrong.values()) \
                and allowance_for(allows, data, "accept_value", next(iter(wrong.values())) or "", want)
            tag = f"[allowed] {seed}  (spec)  {legal}" if legal else f"[DIVERGENCE] {seed}  (spec)"
            print(f"{tag}\n        the spec says: {want[:160]}\n        "
                  + "\n        ".join(f"{nm}: {str(ln)[:160]}" for nm, ln in wrong.items()))
            if legal:
                allowed += 1
            else:
                hard += 1

    # --- the class check: what a driver may name, whatever the others named -------
    #
    # `reject_class` compares drivers, so it only fires on DISAGREEMENT. A class that
    # must never appear cannot be policed that way: if every implementation named the
    # same forbidden class the run would be unanimous, and unanimity is what green looks
    # like everywhere else. So the class of each line is judged on its own.
    #
    # CORELIB_PLAN §6.3 fixes the taxonomy at five codes and abolishes one category
    # outright — "there is no result code for 'invalid usage': every remaining caller
    # mistake is an out-of-range argument and every remaining malformed input is
    # InvalidMessage" — because a type-mismatched read is the §7.3 skip and not an error
    # at all. `oracle/canonical.md` owns the resulting three-way split.
    #
    # Reported once per (driver, class) with a count and one example: over a fuzzed
    # corpus the same class can be named thousands of times, and 2464 identical lines
    # would bury the signal this is meant to raise.
    seen_classes = {}   # (driver, class) -> [count, first_seed]
    seen_refused = {}   # (driver, class) -> [count, first_seed]  — the E verdict
    seen_malformed = {}  # driver -> [count, first_seed, first_line]
    seen_nan = {}        # driver -> [count, first_seed, first pattern]
    for i, (seed, _) in enumerate(corpus):
        for nm, ln in drivers:
            line = ln[i]
            if line in (None, CRASH, TIMEOUT):
                continue
            v, p = parse(line)
            if v == "?":
                e = seen_malformed.setdefault(nm, [0, seed, line])
                e[0] += 1
                continue
            if v in FORBIDDEN_VERDICTS and not args.allow_encode_refused:
                e = seen_refused.setdefault((nm, p or "?"), [0, seed])
                e[0] += 1
                continue
            if v == "A" and (nan := noncanonical_nan(p)):
                e = seen_nan.setdefault(nm, [0, seed, nan])
                e[0] += 1
                continue
            if v not in ("R", "L") or not p:
                continue
            if p in FORBIDDEN_CLASSES or p in REPORTED_CLASSES:
                e = seen_classes.setdefault((nm, p), [0, seed])
                e[0] += 1

    # The forbidden VERDICT, same shape and same per-line reasoning as the class
    # check above (oracle/canonical.md, "The fifth verdict `E`").
    for (nm, cls), (count, first) in sorted(seen_refused.items()):
        print(f"[DIVERGENCE] {first}  (encode_refused)\n"
              f"        {nm} refused to re-encode a value it accepted on {count} "
              f"input(s), class {cls!r} — {FORBIDDEN_VERDICTS['E']}")
        hard += count

    # A line outside the grammar is judged on its own, like a forbidden class: if every
    # driver printed the same malformed line the run would otherwise be unanimous.
    for nm, (count, first, line) in sorted(seen_malformed.items()):
        print(f"[DIVERGENCE] {first}  (malformed_line)\n"
              f"        {nm} printed {count} line(s) outside oracle/canonical.md's "
              f"grammar, e.g. {line[:60]!r}")
        hard += count

    # A NaN has one encoding (CORELIB_PLAN §4.6), so writing another is wrong even when
    # every driver writes the same one.
    for nm, (count, first, nan) in sorted(seen_nan.items()):
        print(f"[DIVERGENCE] {first}  (noncanonical_nan)\n"
              f"        {nm} re-encoded a NaN as something other than the canonical one on "
              f"{count} input(s), e.g. {nan} (CORELIB_PLAN §4.6 / §6.5)")
        hard += count

    for (nm, cls), (count, first) in sorted(seen_classes.items()):
        if cls in FORBIDDEN_CLASSES:
            print(f"[DIVERGENCE] {first}  (reject_class_forbidden)\n"
                  f"        {nm} reports class {cls!r} on {count} input(s) — "
                  f"{FORBIDDEN_CLASSES[cls]}")
            hard += count
        else:
            print(f"[warning] {first}  (reject_class_reported)\n"
                  f"        {nm} reports class {cls!r} on {count} input(s) — legal under "
                  "§6.3's language-specific allowance, but on the decode path it means a "
                  "generated layer errored where the family cleanly rejects")

    soft = sum(c for (nm, cls), (c, _) in seen_classes.items()
               if cls in REPORTED_CLASSES)
    # The verdict is compared against the reference — the first driver that did NOT
    # crash/hang on a given input. The payload (value or class) is compared within each
    # VERDICT CAMP, against the camp's first member: comparing it against the reference
    # alone would hide a value split among the drivers that disagree with the reference
    # (when `c` rejects, two accepters decoding different values were never reported).
    for i, (seed, _) in enumerate(corpus):
        # a malformed line already failed the run as malformed_line above
        present = [(nm, ln[i]) for nm, ln in drivers
                   if ln[i] not in (None, CRASH, TIMEOUT) and parse(ln[i])[0] != "?"]
        if len(present) < 2:
            continue
        ref_name, ref_line = present[0]
        rv, _ = parse(ref_line)
        camp_ref = {}   # verdict -> (name, payload) of the camp's first member
        for name, line in present:
            v, p = parse(line)
            if v not in camp_ref:
                camp_ref[v] = (name, p)
                if name == ref_name:
                    continue
            found = []      # (axis, reason) — a driver can split on both
            cname, cp = camp_ref[v]
            if v != rv:
                found.append(("verdict", f"{ref_name}={rv!r} {name}={v!r}"))
            if cname != name and p != cp and v in _PAYLOAD_AXIS:
                where = "" if v == rv else ", outside the reference's camp"
                if v == "A":
                    found.append((_PAYLOAD_AXIS[v],
                                  f"{cname}: {cp}{where}\n        {name}: {p}"))
                else:
                    found.append((_PAYLOAD_AXIS[v], f"{cname}={cp} {name}={p}{where}"))
            for axis, reason in found:
                sev = axes.get(axis, "hard")
                # A divergence this input is ALLOWED to have (policy.yaml `allow:`),
                # matched on the input's bytes rather than its path so the allowance
                # survives the file being promoted into a test collection. Reported —
                # never silent — but it does not fail the run.
                legal = allowance_for(allows, corpus[i][1], axis, f"{v} {cp}", f"{v} {p}")
                if legal:
                    print(f"[allowed] {seed}  ({axis})  {legal}\n        {reason}")
                    allowed += 1
                    continue
                tag = "DIVERGENCE" if sev == "hard" else "warning"
                print(f"[{tag}] {seed}  ({axis})\n        {reason}")
                if sev == "hard":
                    hard += 1
                else:
                    soft += 1

    n = len(corpus)
    d = len(drivers)
    names = ", ".join(name for name, _ in drivers)
    print(f"\n{n} inputs × {d} drivers ({names}): "
          f"{hard} divergence(s) ({crashed} crash, {timed} timeout), "
          f"{soft} warning(s)"
          + (f", {allowed} allowed" if allowed else ""))
    return 1 if hard else 0


if __name__ == "__main__":
    sys.exit(main())
