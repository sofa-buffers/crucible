#!/usr/bin/env python3
"""Sweep runner — the two-oracle harness for the structured sweep family.

A sweep vector carries an **expected behaviour**, so the runner checks *two*
independent things the plain differential cannot:

  1. **Agreement** — do all drivers in the roster produce the same canonical line? A
     disagreement is a divergence (the classic oracle; a finding).
  2. **Conformance** — does the agreed behaviour match what the spec requires for
     that vector? `expect=reject` means every driver MUST emit `R`; `expect=accept`
     MUST be `A`, `incomplete` MUST be `I`. A *family-wide* wrong answer (the whole
     roster uniformly accepts an over-bound value) is **agreement-green but conformance-red** — invisible to a
     differential-only oracle, and exactly the gap a "must reject" sweep exists to
     catch.

`expect="identity"` marks a vector that is already the canonical form: it must be
accepted and re-encode to exactly its own bytes. `same:<twin>` compares two re-encodes;
`identity` compares one against the input, so it also catches a rule both spellings break
the same way.

Besides the expectation, the agreed line of every vector is compared with
`oracle/spec_decoder.py`, value included. So `accept`, `merge`, `replace`, `lastwins` and
`not_reject`, which state less than the full answer, cannot hide a wrong one. The expectation
stays: it is a second statement of the rule, by hand, and keeps the decoder honest.
`spec` is the expectation of a vector that has no other.

Runs every registered axis, prints per-axis {divergences, conformance failures},
exits non-zero if either is non-empty.

Usage: python3 engine/structured/sweep_run.py [axis ...]   (default: all)
"""
import importlib
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", ".."))  # repo root for oracle.comparator

from oracle.comparator import run_driver, parse  # noqa: E402
from oracle import roster  # noqa: E402
sys.path.insert(0, os.path.join(HERE, "..", "..", "oracle"))
import spec_decoder  # noqa: E402
from nan import same_nan  # noqa: E402

AXES = ["wiretype_sweep", "sweep_repeated_id", "sweep_overbound", "sweep_reserved_subtype",
        "sweep_truncation", "sweep_malform_truncate", "sweep_varint", "sweep_empty_frame",
        "sweep_tolerance", "sweep_fixlen_array_subtype", "sweep_framing", "sweep_unknown_seq",
        "sweep_repeated_elem", "sweep_single", "sweep_random"]

# `sweep_varint` (WP-03, §2 varint canonicality) is blocking and now **fully
# conformance-asserting**. It used to be agreement-only for its non-minimal vectors
# (`expect="agree"`, ground rule 6) because the spec was silent on whether a
# non-minimal-but-≤64-bit varint is accepted-and-normalized or rejected. That hole
# (documentation#24) was closed by documentation#25 (`c77f72a`): CORELIB_PLAN §4.1 now
# mandates accept-and-normalize, so those vectors carry `expect="accept"` and the runner
# asserts accept-vs-reject on them. §4.1 also sharpened the 64-bit bound into two
# encoding-level halves (>10 bytes; a tenth byte with payload above 0x01), both swept as
# reject contrasts — including an 11-byte encoding whose surplus bytes are zero.

# WP-01: the axes that carry a union pass (emit_union). The union feature lives in a
# separate schema (schema/probe-union.sofab.yaml), so a union run needs drivers built
# against it — scripts/sweep.sh rebuilds the roster before invoking `--union` and
# rebuilds back to probe after (the SCHEMA-switch discipline, ground rule 3).
UNION_AXES = ["wiretype_sweep", "sweep_repeated_id", "sweep_overbound",
              "sweep_reserved_subtype", "sweep_truncation", "sweep_empty_frame",
              "sweep_tolerance", "sweep_union_canon", "sweep_fixlen_array_subtype", "sweep_single",
              "sweep_random"]

# The driver roster, read from drivers/roster — the one place it is stated. Built by
# ./scripts/run.sh already.
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
DRIVERS = list(roster.drivers(roster.gate_tag()).items())


# which schema each pass is built against, for the spec decoder
SCHEMA_OF = {"emit": "probe", "emit_union": "probe-union", "emit_union_deep": "probe-union-deep",
             "emit_ref": "probe-ref", "emit_matrix": "probe-matrix"}


def run_axis(name, emitter="emit", conform=True):
    dump = os.environ.get("SOFAB_MATERIALIZE") == "1"
    spec = spec_decoder.load(os.path.join(ROOT, "schema", SCHEMA_OF[emitter] + ".sofab.yaml"))
    mod = importlib.import_module(name)
    with tempfile.TemporaryDirectory() as d:
        vectors = getattr(mod, emitter)(d)          # [(fname, bytes, expect)]
    corpus = [(fn, data) for fn, data, _ in vectors]
    expect = {fn: exp for fn, _, exp in vectors}
    index_of = {fn: i for i, (fn, _) in enumerate(corpus)}

    # verdict per driver per input
    outs = {}
    divergences_at_exit = []
    for dn, path in DRIVERS:
        lines, fail_idx, _, kind = run_driver(path, corpus, timeout=60.0)
        if fail_idx is not None:
            print(f"  [{name}] driver {dn} {kind} on {corpus[fail_idx][0]}")
        elif kind == "exit":
            divergences_at_exit.append(dn)
        outs[dn] = lines

    divergences, conformance = [], []
    for dn in divergences_at_exit:
        divergences.append((f"(exit status of {dn})", {dn: "answered every vector, then exited non-zero"}))
    for i, (fn, _) in enumerate(corpus):
        vals = {dn: (outs[dn][i] or "") for dn, _ in DRIVERS}
        verds = {dn: parse(v)[0] for dn, v in vals.items()}
        pays = {dn: parse(v)[1] for dn, v in vals.items()}
        # Axis-aware, matching oracle/policy.yaml (as comparator.py does): a verdict
        # split (A/I/R/L) is HARD, and so is a payload split on an agreed verdict — the
        # accept value, the reject class and the limit class are all hard axes. An `I`
        # carries no payload: one that does parses as "?" — a malformed line, which fails
        # even when every driver prints it (as the comparator's per-line check does).
        if len(set(verds.values())) > 1 or "?" in verds.values():
            divergences.append((fn, vals))
            continue
        v = next(iter(verds.values()))
        if v in ("A", "R", "L") and len(set(pays.values())) > 1:
            divergences.append((fn, vals))           # accept_value / *_class — hard
            continue
        # agreed on the hard axes — now check conformance, first against the spec decoder: the
        # whole answer, value included, for every vector
        said = next(iter(outs.values()))[i].rstrip()
        want = same_nan(spec_decoder.line(spec, corpus[i][1], dump)).rstrip()
        if said != want:
            conformance.append((fn, f"all {len(DRIVERS)} say {said[:90]}, the spec decoder {want[:90]}"))
            continue
        if not conform:
            continue
        exp = expect[fn]
        if exp == "reject" and v != "R":
            conformance.append((fn, f"expected R, all {len(DRIVERS)} emit {v}"))
        elif exp == "accept" and v != "A":
            conformance.append((fn, f"expected A, all {len(DRIVERS)} emit {v}"))
        # merge/replace/lastwins -> treated as accept
        elif exp in ("merge", "replace", "lastwins", "skip") and v != "A":
            conformance.append((fn, f"expected A ({exp}), all {len(DRIVERS)} emit {v}"))
        # a prefix of a valid message is A (complete) or I (incomplete), never R
        elif exp == "not_reject" and v == "R":
            conformance.append((fn, "prefix of a valid message emitted R (INVALID)"))
        # cut inside a construct, with nothing malformed before the cut: I and nothing else
        elif exp == "incomplete" and v != "I":
            conformance.append((fn, f"expected I, all {len(DRIVERS)} emit {v}"))
        # `identity` — the vector IS the canonical form: accept AND re-encode to exactly
        # the input bytes. This pins a rule where the twin approach cannot: `same:` only
        # compares two re-encodes, so a rule that both sides violate the same way (a
        # held union option at its default, which a generator may drop from BOTH the
        # spelling and its twin) stays green. Comparing against the input itself has no
        # twin to be dropped with.
        elif exp == "identity":
            if v != "A":
                conformance.append((fn, f"expected A (canonical, must round-trip), all {len(DRIVERS)} emit {v}"))
            elif next(iter(pays.values())) != corpus[i][1].hex():
                conformance.append(
                    (fn, "canonical input did NOT round-trip — re-encode "
                         f"{next(iter(pays.values())) or '(empty)'} != input {corpus[i][1].hex()}")
                )
        # `same:<twin>` — accept AND normalize: a non-canonical but well-formed input
        # must decode to the value its canonical twin denotes and re-encode to the same
        # bytes. This is the half that accept-vs-reject cannot see: a family that
        # accepted the input and echoed the non-canonical form back would agree with
        # itself and pass every other check (CORELIB_PLAN §7.2 class 5b).
        elif exp.startswith("same:"):
            twin = exp.split(":", 1)[1]
            j = index_of.get(twin)
            if j is None:
                conformance.append((fn, f"twin {twin} is not in this axis"))
            elif v != "A":
                conformance.append((fn, f"expected A (normalizes to {twin}), all {len(DRIVERS)} emit {v}"))
            else:
                tw_v = {parse(outs[dn][j] or "")[0] for dn, _ in DRIVERS}
                tw_p = {parse(outs[dn][j] or "")[1] for dn, _ in DRIVERS}
                if tw_v != {"A"} or len(tw_p) != 1:
                    conformance.append((fn, f"canonical twin {twin} is not itself agreed-accept"))
                elif not next(iter(tw_p)):
                    # The twin re-encodes to nothing, so "same payload" is satisfied by
                    # any driver that also produces nothing — the comparison proves no
                    # normalization at all. This is the blind spot F-0054's own isolate
                    # had, and an axis must not be allowed to reintroduce it silently.
                    conformance.append(
                        (fn, f"twin {twin} re-encodes to the EMPTY message — "
                             "the vector cannot observe normalization")
                    )
                elif next(iter(pays.values())) != next(iter(tw_p)):
                    conformance.append(
                        (fn, f"accepted but NOT normalized — re-encode differs from {twin}")
                    )
    return len(corpus), divergences, conformance, {fn: {dn: outs[dn][i] for dn, _ in DRIVERS}
                                                   for i, (fn, _) in enumerate(corpus)}


# The deep union pass: one axis, over schema/probe-union-deep.sofab.yaml (struct / array /
# nested / sparse / array-of-union / union-in-struct options that probe-union cannot reach).
DEEP_AXES = ["sweep_union_deep", "sweep_random"]

# The $ref pass (crucible#212): one axis, run against schema/probe-ref.sofab.yaml AND its
# inline twin. `--save-outputs F` keeps every driver's line per vector; `--compare-outputs F`
# then requires each driver to give the same line under the other build — the two schemas are
# one wire format, so a driver whose answer depends on whether a type was written through
# `$ref` diverges from itself (scripts/run-ref.sh).
REF_AXES = ["sweep_ref", "sweep_random"]

# The matrix pass: arrays of numeric arrays, over schema/probe-matrix.sofab.yaml.
MATRIX_AXES = ["sweep_matrix", "sweep_random"]


def take(args, flag):
    """Remove `flag VALUE` from args; return VALUE (or None)."""
    if flag not in args:
        return None
    i = args.index(flag)
    val = args[i + 1]
    del args[i:i + 2]
    return val


def main():
    args = sys.argv[1:]
    union = "--union" in args
    if union:
        args.remove("--union")
    deep = "--union-deep" in args
    if deep:
        args.remove("--union-deep")
    ref = "--ref" in args
    if ref:
        args.remove("--ref")
    matrix = "--matrix" in args
    if matrix:
        args.remove("--matrix")
    save, against = take(args, "--save-outputs"), take(args, "--compare-outputs")
    # --agreement-only: under SOFAB_MATERIALIZE=1 a driver prints the decoded VALUE, not the
    # re-encoded hex the expectations are stated in, so only agreement (and the twin) applies
    conform = "--agreement-only" not in args
    if not conform:
        args.remove("--agreement-only")
    emitter = "emit_matrix" if matrix else "emit_ref" if ref else ("emit_union_deep" if deep else ("emit_union" if union else "emit"))
    axes = args or (MATRIX_AXES if matrix else REF_AXES if ref else (DEEP_AXES if deep else (UNION_AXES if union else AXES)))
    if union:
        print("[sweep] union pass (schema/probe-union.sofab.yaml) — drivers must be "
              "built against probe-union (scripts/sweep.sh does this)")
    if deep:
        print("[sweep] deep union pass (schema/probe-union-deep.sofab.yaml) — drivers must be "
              "built against probe-union-deep (scripts/run-union-deep.sh does this)")
    if ref:
        print("[sweep] $ref pass (schema/probe-ref*.sofab.yaml) — drivers must be built against "
              "one of the two (scripts/run-ref.sh does this)")
    if matrix:
        print("[sweep] matrix pass (schema/probe-matrix.sofab.yaml) — drivers must be built "
              "against it (scripts/run-matrix.sh does this)")
    total_div = total_conf = 0
    saved = {}
    for name in axes:
        n, div, conf, lines = run_axis(name, emitter, conform)
        saved[name] = lines
        total_div += len(div); total_conf += len(conf)
        status = "OK" if not div and not conf else "FAIL"
        print(f"[{name}] {n} vectors — {len(div)} divergence(s), "
              f"{len(conf)} conformance failure(s)  [{status}]")
        for fn, vals in div[:8]:
            camps = {}
            for dn, v in vals.items():
                camps.setdefault(v[:22] or "(empty)", []).append(dn)
            print(f"    DIVERGE {fn}: "
                  + " | ".join(f"[{outv}] {','.join(ds)}" for outv, ds in camps.items()))
        # SWEEP_ALL=1 prints every failure (a mutation probe wants the full list, not eight)
        for fn, msg in conf[:(len(conf) if os.environ.get("SWEEP_ALL") else 8)]:
            print(f"    NONCONFORM {fn}: {msg}")
    if save:
        with open(save, "w") as fh:
            json.dump(saved, fh, indent=0, sort_keys=True)
    twin_fail = 0
    if against:
        with open(against) as fh:
            other = json.load(fh)
        for name, lines in saved.items():
            diffs = [(fn, dn, other.get(name, {}).get(fn, {}).get(dn), line)
                     for fn, per in sorted(lines.items()) for dn, line in sorted(per.items())
                     if other.get(name, {}).get(fn, {}).get(dn) != line]
            twin_fail += len(diffs)
            print(f"[{name}] vs {os.path.basename(against)}: {len(diffs)} driver answer(s) differ "
                  f"between the two builds  [{'OK' if not diffs else 'FAIL'}]")
            for fn, dn, was, now in diffs[:(len(diffs) if os.environ.get("SWEEP_ALL") else 12)]:
                print(f"    TWIN {fn} [{dn}]: {was!r} (saved) != {now!r} (this build)")
    print(f"\nTOTAL: {total_div} divergence(s), {total_conf} conformance failure(s)"
          + (f", {twin_fail} twin difference(s)" if against else ""))
    return 1 if (total_div or total_conf or twin_fail) else 0


if __name__ == "__main__":
    sys.exit(main())
