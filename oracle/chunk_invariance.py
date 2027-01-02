#!/usr/bin/env python3
"""Chunk-invariance oracle — one driver against itself, split versus whole.

CORELIB_PLAN §6.4 states it for UTF-8 and §7.2 item 4 for the decoder at large: **a
chunk boundary must not change the outcome**. So however a record is cut up on its way
into one decoder, the canonical line must be the one feeding it whole produces.

Three ways of cutting it, because they find different things (drivers/common/CONTRACT.md,
"The streaming axes"):

* `SOFAB_SPLIT=k` — two chunks, `[0,k)` then `[k,end)`. Swept over every interior `k`, so
  every metadata/payload boundary in the message is cut, without the harness needing to
  know where those boundaries are. When it fails it also says *which* boundary.
* `SOFAB_CHUNK=n` — fixed-size chunks. `n=1` is the strong one: every varint, length word
  and payload is split, so any parse state a decoder fails to carry across a `feed` shows
  up. A two-way split can straddle exactly the boundary that breaks; byte-at-a-time
  cannot miss it. When one of these fails, `locate` searches the failing input for a single
  cut that does the same, so the boundary is named without the full split sweep.
* `SOFAB_CHUNK_SCRUB=1` — overwrite each chunk's buffer once `feed` returns. This one is
  not about boundaries at all: a decoder that *borrows* from a fed chunk instead of
  copying out of it reads back scrubbed bytes. crucible#132 reported corelib-zig doing
  exactly that for a `string`/`blob` arriving whole in one chunk; its generated decoder
  copies today, and zig runs the axis like every other driver.

Two properties this checks that nothing else in the suite can:

1. **Chunk invariance.** The replay driver feeds each record whole, so a defect that
   only appears at a chunk boundary is invisible to every differential gate.
2. **Resumability.** An `I` must actually resume. corelib-cpp's raw blob read
   returned `INVALID` and then dropped the buffered tail, so the message never
   completed even after the remaining bytes arrived (crucible#130). A harness that
   reads only the first feed's label cannot see that class at all.

Unlike every other oracle here this one is **not differential** — it compares a
driver against itself. That is what makes it worth landing one driver at a time, and
it is also the only way to catch a defect the whole family shares.

A driver opts in by honouring the variables. A driver that ignores them emits
byte-identical output, which is indistinguishable from passing — so drivers are
named explicitly by the caller and never inferred.
"""

import argparse
import os
import struct
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import roster

ROOT = roster.ROOT

# name -> absolute path, from drivers/roster — the one place the roster is stated.
DRIVERS = roster.drivers(roster.gate_tag())

# Fixed chunk sizes to try. 1 is the one that matters — it splits every varint, length
# word and payload. The rest are cheap and catch a decoder that carries state correctly
# across a 1-byte feed but not across a boundary landing mid-payload. The large ones let a
# whole string, blob or array arrive in one chunk with a cut after it: decoders have a fast
# path for that, which small chunks never take (crucible#203). Sizes >= the longest input
# degrade to the whole-message case and are dropped.
CHUNK_SIZES = (1, 2, 3, 5, 8, 16, 37, 131, 521)

# When a chunking changes an outcome, `locate` looks for a single cut that does the same.
# One driver start per cut, so it is bounded: this many inputs per driver, the shortest
# first, and this many cuts for each.
LOCATE_INPUTS = 3
LOCATE_CUTS = 256


# One driver run gets the whole corpus, so the cap has to grow with it: at SOFAB_CHUNK=1 a
# 40 MB fuzzed corpus is 40M single-byte feeds, which is arithmetic, not a hang
# (crucible#201). TIMEOUT_PER_MB is over twice the slowest driver's measured cost
# (docs/STATUS-LOG.md, 2027-01-02). CHUNK_FEED_TIMEOUT overrides the result.
TIMEOUT_BASE = 120
TIMEOUT_PER_MB = 40


def feed_timeout(nbytes):
    """Seconds one driver run may take over a corpus of `nbytes`."""
    override = os.environ.get("CHUNK_FEED_TIMEOUT")
    if override:
        return int(override)
    return int(TIMEOUT_BASE + TIMEOUT_PER_MB * nbytes / 1e6)


def feed(path, inputs, timeout, env=None):
    """Run a driver over `inputs`; returns (lines, returncode, stderr)."""
    blob = b"".join(struct.pack("<I", len(d)) + d for d in inputs)
    e = dict(os.environ)
    if env:
        e.update(env)
    p = subprocess.run([path], input=blob, capture_output=True, env=e,
                       timeout=timeout)
    return (p.stdout.decode(errors="replace").splitlines(), p.returncode,
            p.stderr.decode(errors="replace").strip())


def configs(maxlen, modes):
    """(label, env, applies) for every chunking to try against the whole-message line.

    `applies(n)` says whether the config actually cuts an input of length `n`. A config
    that does not cut it degrades to the whole-message case, which is trivially equal and
    only dilutes the count.
    """
    if "split" in modes:
        # k = 0 and k = len are the whole-message case and add nothing.
        for k in range(1, maxlen):
            yield f"SOFAB_SPLIT={k}", {"SOFAB_SPLIT": str(k)}, (lambda n, k=k: k < n)
    if "chunk" in modes:
        for c in CHUNK_SIZES:
            if c < maxlen:
                yield f"SOFAB_CHUNK={c}", {"SOFAB_CHUNK": str(c)}, (lambda n, c=c: c < n)
    if "scrub" in modes:
        # Scrubbing is a lifetime check, not a boundary one. One byte at a time touches
        # every field, but no payload is ever whole in a chunk then, and that is when a
        # decoder is tempted to borrow: so also large chunks, and the record in one piece.
        for c in (1, 131):
            if c == 1 or c < maxlen:
                yield (f"SOFAB_CHUNK={c} SOFAB_CHUNK_SCRUB=1",
                       {"SOFAB_CHUNK": str(c), "SOFAB_CHUNK_SCRUB": "1"},
                       (lambda n, c=c: n > 0 if c == 1 else c < n))
        yield "SOFAB_CHUNK_SCRUB=1", {"SOFAB_CHUNK_SCRUB": "1"}, (lambda n: n > 0)


def locate(path, data, env, whole):
    """Which single cut changes this input's outcome, as the chunking `env` did? One line.

    Only the boundaries `env` itself cut at are tried, in order, each as SOFAB_SPLIT=k.
    """
    scrub = {k: v for k, v in env.items() if k == "SOFAB_CHUNK_SCRUB"}
    step = int(env.get("SOFAB_CHUNK", "0"))
    if not step:
        return "the record was fed in one piece: no cut is involved"
    cuts = range(step, len(data), step)
    for k in cuts[:LOCATE_CUTS]:
        try:
            lines, _, _ = feed(path, [data], 30, {**scrub, "SOFAB_SPLIT": str(k)})
        except subprocess.TimeoutExpired:
            return f"SOFAB_SPLIT={k} hangs on this input alone"
        if lines != [whole]:
            return (f"one cut is enough: SOFAB_SPLIT={k}, between {data[max(0, k - 8):k].hex()} "
                    f"and {data[k:k + 8].hex()}")
    if len(cuts) > LOCATE_CUTS:
        return f"none of the first {LOCATE_CUTS} of {len(cuts)} cuts does it alone; not searched further"
    return f"none of the {len(cuts)} cuts does it alone: it takes several"


def check(name, files, inputs, modes, timeout):
    """Every chunking of one driver. Returns (failures, report lines)."""
    path = DRIVERS[name]
    maxlen = max(len(d) for d in inputs)
    out = []
    bad = tried = na = 0
    slowest = 0.0  # printed, so the cap can be checked against what it has to cover
    label = "whole"
    failed = {}    # input index -> the env of the first chunking that changed it
    try:
        whole, rc, err = feed(path, inputs, timeout)
        if len(whole) != len(inputs) or rc:
            out.append(f"  [{name}] emitted {len(whole)} lines for {len(inputs)} inputs, "
                       f"exit {rc} — not contract-conformant, skipping: {err[-300:]}")
            return 1, out

        for label, env, applies in configs(maxlen, modes):
            tried += 1
            start = time.monotonic()
            split, rc, err = feed(path, inputs, timeout, env)
            slowest = max(slowest, time.monotonic() - start)
            # Exit 3 = "not applicable at this setting" (CONTRACT.md), the same code
            # the encode axis uses for an unusable SOFAB_FLUSH. corelib-zig documents
            # that a string or blob arriving whole in one chunk is BORROWED from it
            # and that a fed chunk must outlive the message, so scrubbing violates
            # that backend's contract instead of testing it. Reported, never counted
            # as a pass.
            if rc == 3:
                out.append(f"  [{name}] {label}: not applicable — {err}")
                na += 1
                continue
            if len(split) != len(inputs) or rc:
                out.append(f"  [{name}] {label}: {len(split)} lines, expected "
                           f"{len(inputs)}, exit {rc}: {err[-300:]}")
                bad += 1
                continue
            # The announcement is the only evidence the driver actually re-fed in
            # pieces: a driver ignoring the variables emits byte-identical output, so
            # equality with the whole-message line proves nothing by itself. Required
            # by CONTRACT.md since the axis was written, asserted here since
            # 2026-08-16 — before that it was captured and discarded, which is how
            # the encode side came to have a driver that never announced at all.
            # The announcement's key names are the contract's, not the variables':
            # SOFAB_CHUNK_SCRUB is announced as `scrub`.
            announced = {"SOFAB_SPLIT": "split", "SOFAB_CHUNK": "chunk",
                         "SOFAB_CHUNK_SCRUB": "scrub"}
            absent = [f"{announced[k]}={v}" for k, v in env.items()
                      if f"{announced[k]}={v}" not in err]
            if absent:
                out.append(f"  [{name}] {label}: stderr does not announce "
                           f"{', '.join(absent)} — CONTRACT.md requires the driver to say "
                           "which configuration it ran, because identical stdout cannot "
                           f"distinguish re-feeding from ignoring. stderr was: {err!r}")
                bad += 1
                continue
            for i, (a, b) in enumerate(zip(whole, split)):
                if a != b and applies(len(inputs[i])):
                    out.append(f"  [{name}] {files[i]} under {label}: whole={a!r} "
                               f"chunked={b!r}")
                    bad += 1
                    if "SOFAB_SPLIT" not in env:   # a split names its cut already
                        failed.setdefault(i, env)
    except subprocess.TimeoutExpired:
        # Reported as this driver's failure, and the other drivers still run: an abort here
        # used to leave every later driver neither green nor red (crucible#201). The
        # driver's remaining chunkings are dropped, because a real hang would cost the
        # full cap again for each of them.
        out.append(f"[{name}] {label}: no result within {timeout}s over {len(inputs)} "
                   f"input(s), {sum(map(len, inputs))} bytes; {bad} mismatch(es) before "
                   "that, its remaining chunkings were NOT run. A hang, or a cap too "
                   "small for this corpus: raise CHUNK_FEED_TIMEOUT to tell  [TIMEOUT]")
        return bad + 1, out
    for i in sorted(failed, key=lambda i: len(inputs[i]))[:LOCATE_INPUTS]:
        out.append(f"  [{name}] {files[i]}: {locate(path, inputs[i], failed[i], whole[i])}")
    if tried and na == tried:
        out.append(f"  [{name}] refused every chunking, so nothing was tested")
        bad += 1
    status = "OK" if not bad else "FAIL"
    na_note = f", {na} n/a" if na else ""
    out.append(f"[{name}] {len(inputs)} input(s) x {tried} chunking(s){na_note} — "
               f"{bad} mismatch(es), slowest run {slowest:.0f}s of {timeout}s  [{status}]")
    return bad, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", required=True)
    ap.add_argument("--drivers", required=True,
                    help="comma/space-separated driver names that honour the variables")
    ap.add_argument("--modes", default="split,chunk,scrub",
                    help="which cuts to try: split, chunk, scrub (default: all)")
    ap.add_argument("--jobs", type=int, default=int(os.environ.get("CHUNK_JOBS", "1")),
                    help="drivers checked at the same time (default: CHUNK_JOBS or 1)")
    args = ap.parse_args()

    names = [n for n in args.drivers.replace(",", " ").split() if n]
    unknown = [n for n in names if n not in DRIVERS]
    if unknown:
        print(f"unknown driver(s): {', '.join(unknown)}", file=sys.stderr)
        return 2
    modes = {m for m in args.modes.replace(",", " ").split() if m}

    files = sorted(f for f in os.listdir(args.corpus)
                   if not f.endswith(".md") and f != ".gitkeep")
    inputs = [open(os.path.join(args.corpus, f), "rb").read() for f in files]
    if not inputs:
        print("empty corpus", file=sys.stderr)
        return 2
    timeout = feed_timeout(sum(map(len, inputs)))

    failures = 0
    # Each driver is compared with itself only, so they can run side by side. Reports come
    # out whole and in roster order whatever finishes first.
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        for bad, out in pool.map(lambda n: check(n, files, inputs, modes, timeout), names):
            print("\n".join(out), flush=True)
            failures += bad

    print(f"\nTOTAL: {failures} chunk-invariance mismatch(es)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
