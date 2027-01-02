---
name: check-nightly
description: Download the latest Crucible nightly fuzzing artifact (grown corpus, crashes, cluster report) and triage it locally — merge into corpus/interesting, re-cluster against results/known-clusters.txt with freshly built drivers, minimize and attribute anything new. Use when the user says "check nightly", "nightly checken", "look at the nightly", or asks what last night's fuzzing found.
---

# Check the nightly

`nightly.yml` fuzzes, grows `corpus/interesting`, clusters it against
`results/known-clusters.txt` and uploads everything as an artifact. **The artifact is not
the finding** — CI only says *"this camp is not in the baseline"*. Turning that into a
finding (or into "already explained") is this procedure.

What each file/gate *is* stays in its owner (`docs/CI.md`, `docs/ARCHITECTURE.md`,
`results/known-clusters.txt`); this skill is only the **procedure**.
Do not restate counts or purposes from those files here — they drift.

## 0. Orient (cheap, no build)

```sh
gh run list --workflow nightly.yml --limit 5
gh run view <run-id>                       # step status + annotations (the red continue-on-error steps)
```

Then check whether this run was already triaged — the last analysed run id is stamped in
the `results/known-clusters.txt` header and in `docs/STATUS-LOG.md`:

```sh
grep -rn "<run-id>" results/ docs/ ; git log --oneline -5
```

If it is already recorded, say so and stop — don't re-triage silently.

Read what CI already reported before spending a build (the log is huge; grep it):

```sh
gh run view --job=<job-id> --log | grep -E "baseline:|NEW CAMP|CRASH|panic|total:" | tail -20
```

That gives the fuzz yield (execs / new interesting), the Go-engine step, crash artifacts,
and the camp verdict — often enough to know whether this is a 5-minute or a 2-hour session.

## 1. Download the artifact

Into the scratchpad, never straight into the repo — a stale artifact must not silently
become the local corpus:

**Two artifacts since 2026-10-13**, because the nightly is two jobs: `nightly-<run-id>` is
the corpus + crashes, written by `fuzz`; `nightly-clusters-<run-id>` is the cluster report,
written by `cluster`: what the two cluster steps printed, `probe.txt` and `union.txt`. **The
second one missing, or a file in it empty, means the oracle did not run** — check that before
concluding the night was quiet.

```sh
DL=<scratchpad>/nightly-<run-id>
gh run download <run-id> -n nightly-<run-id> -D "$DL"
ls "$DL"/interesting | wc -l ; ls "$DL"/interesting-union | wc -l ; ls "$DL"/crashes
gh run download <run-id> -n nightly-clusters-<run-id> -D "$DL/clusters" || \
  echo "NO CLUSTER REPORT — the oracle did not run; re-cluster locally (step 4)"
```

The upload's root is `corpus/` (the common ancestor of its paths, `nightly.yml`), so the
artifact holds `interesting/`, `interesting-union/` and `crashes/` at its **top level** — no
`corpus/` prefix. `crashes/` is absent, not empty, on a night without crashes.

Artifacts expire after 14 days; if it is gone, re-run `nightly.yml` via
`gh workflow run nightly.yml -f fuzz_time=<sec>` instead of analysing a stale one.

## 2. Merge into the local corpus — union, kept whole

Policy (decided 2026-08-03, STATUS-LOG): the corpus is the **union** of CI's and ours, and
it is **never minimized for maintenance** — minimization preserves only the divergences
measurable at that instant and throws away inputs that start diverging after the next
corelib rewrite. Minimizing is a triage tool for one input, not corpus hygiene.

```sh
for d in interesting interesting-union; do
  before=$(ls corpus/$d | wc -l)
  cp --update=none "$DL"/$d/* corpus/$d/
  echo "$d: $before -> $(ls corpus/$d | wc -l)"
done
[ -d "$DL"/crashes ] && cp --update=none "$DL"/crashes/* corpus/crashes/
```

`corpus/interesting`, `corpus/interesting-union` and `corpus/crashes` are gitignored — the local accumulation is not in
git, so state the counts in the report.

## 3. Freshen the family, then measure

```sh
FAMILY_BRANCH=main ./scripts/bootstrap.sh      # corelibs @ main + latest green sofabgen CI build
```

Pass `FAMILY_BRANCH=main` explicitly when the checkout is on a working branch: a scheduled
nightly always runs the **main** family, and bootstrap otherwise tracks the local branch
name. Bootstrap already fetches and hard-resets each vendored corelib, so no manual pull.

A codegen finding is only meaningful against a current sofabgen — check the version line
bootstrap prints before concluding anything about generated code.

## 4. Re-cluster locally against the baseline

```sh
CLUSTER=1 TIMEOUT=30 CORPUS=corpus/interesting BASELINE=results/known-clusters.txt ./scripts/run.sh
SCHEMA=schema/probe-union-deep.sofab.yaml CLUSTER=1 TIMEOUT=30 \
  CORPUS=corpus/interesting-union BASELINE=results/known-clusters-union.txt ./scripts/run.sh
```

The second line is the nightly's union-deep clustering step, over the union corpus it grows.

Always via `run.sh` — it builds the roster and passes `--driver` from `drivers/roster`.
Calling `oracle/cluster.py`/`comparator.py` directly risks measuring whatever binaries the
limit/sweep suites left in `drivers/*/build/`.

**`TIMEOUT=30`, matching the nightly — not a tighter one.** A tight budget manufactures
`TIMEOUT` camps out of scheduling stalls, on different inputs every run, and they read
exactly like a new camp until you chase one down. Measured on 2026-08-16 over
17870 inputs: at `TIMEOUT=5` one to three such camps per run, three runs accusing three disjoint
sets of inputs; at 30, none. If a `TIMEOUT` camp does show up, replay the accused
input on its own before believing it — this bit a session on 2026-08-18, and the input decoded
in a millisecond.

**To minimize the local corpus, keep every hard-diverging input** (a verdict split, or an agreed
accept with different bytes) besides what `libFuzzer -merge=1` keeps. The merge alone minimizes by
C coverage, and two inputs equal in C can diverge everywhere else: on 2026-08-02 it dropped 9 of 15
root causes without a word.

## 5. Triage the NEW camps — in this order

**5a. Rule out the false alarm first.** Every baseline signature names *every* driver, so a
**roster change invalidates all of them at once** and the run screams "N NEW CAMPS" with
zero new root causes (2026-08-05: 9 "new" camps = 6 old rows plus two driver names, 3 known
moves). Before triaging: diff the driver roster against the baseline's stamped roster; strip
the added names from each new signature and check whether it matches an old row byte for
byte. If that is all it is, **rebase the baseline** with a commit that says which rows moved
and why — do not open findings.

**5b. Also cheap: a driver that merely *moved* camps** for a reason already on record
(a fix that landed, a quarantine lifted). Check STATUS-LOG/FINDINGS for that driver before
assuming a new defect.

**5c. What is left is the real queue.** Per camp, minimize its representative:

```sh
MINIMIZE=corpus/interesting/<repr> ./scripts/run.sh      # -> <repr>.min.bin
```

⚠️ **Never run a minimization concurrently with any other `run.sh`** — the rebuild unlinks
the rust binary mid-relink and the minimizer dies with a `FileNotFoundError` that looks like
a timeout. Two runs were lost to this.

Then attribute **before** filing — schema facts (`count`, `maxlen`, `N`, declared types) →
`generator` as a `G-00NN`; wire mechanics (varints, framing, INVALID-vs-INCOMPLETE) →
`corelib-<lang>`. Read the generated code *and* the corelib function, and diff a sibling
profile (`cpp` vs `cpp-c-cpp`, `rust-std` vs `rust-nostd`, `py-cython` vs `py-pure`) — a
split inside one language indicts codegen. Full rule: `CLAUDE.md`.

Re-read every cited §-clause **at the documentation tip** before filing (`vendor/documentation`
is not fetched by bootstrap — clone/pull it yourself), and name the owner explicitly in the
write-up.

Refuted hypotheses are worth recording: each one narrows the next isolate.

## 6. The two extra passes that pay for themselves

The round-trip oracle is not the whole net:

```sh
CLUSTER=1 BASELINE=results/known-clusters-materialized.txt \
  CORPUS=corpus/interesting ./scripts/materialize.sh                 # value defects the round-trip can't see
CORPUS=corpus/interesting CHUNK_JOBS=4 \
  ./scripts/run-chunked.sh --modes chunk,scrub
CORPUS=corpus/interesting ./scripts/run-encode.sh
CORPUS=corpus/interesting REUSE_FEED_TIMEOUT=2400 ./scripts/run-reuse.sh
```

The nightly's `cluster` job runs the chunked pass itself, over both corpora (steps `chunked` and
`chunked_union`), so read its log first and repeat it here only to reproduce something.

`REUSE_FEED_TIMEOUT` caps one driver's run over the whole corpus, and its 120 s default is for
the hand-written corpora.

**The overrides above are load-bearing over a fuzzed corpus.** `materialize.sh` without `CLUSTER=1 BASELINE=` reports already-explained
divergences as hard ones — policy exceptions are keyed to an input *file*, so a fuzzed input
cannot match one (19 of them on 2026-10-13, all F-0018). The chunked
pass sizes its own cap from the corpus; a driver over it is listed as `[TIMEOUT]`, and only
that driver's remaining chunkings are unchecked.

`--modes chunk,scrub` deliberately omits `split`: its per-`k` sweep is O(maxlen) per driver
and would take months over a fuzzed corpus. When a chunking fails, the log names a single cut
that does the same (`one cut is enough: SOFAB_SPLIT=k`) or says that there is none. The chunked pass over the fuzzed
corpus is where F-0060 came from, on a corpus the hand-written suites called green.

If the run.sh comparison anchors on `c` rejecting, value splits among the accepters stay
hidden — read camp structure with `CLUSTER=1` rather than trusting a clean comparator line.

## 7. Crashes

Any new file in `corpus/crashes/` (including a Go panic, a `java-crash-*` from Jazzer, a `rust-*` whose panic message says which
two paths disagreed, and
`slow-unit-*` from libFuzzer) is a finding candidate: reproduce it locally, minimize, attribute.
A sanitizer hit is a second net, not the oracle — but it is never noise.

## 8. Record and report

- New root cause → `findings/<id>/NOTES.md` + a row in `results/FINDINGS.md`, upstream issue
  filed against the owning repo.
- Camp explained (finding, legal divergence, benign soft axis) → add its signature to
  `results/known-clusters.txt`, with the reason.
- The session narrative, a snapshot worth keeping and any decision → `docs/STATUS-LOG.md`
  (dated); anything left open → a GitHub issue, with what was *eliminated*.
- Never restate a fact across two of those files.

Report back: run id + date, fuzz yield, corpus before → after, camps total / accounted /
new, what each new camp turned out to be, crashes, and the open queue. If nothing is new,
say that plainly — a quiet nightly is the expected outcome and is a result.

## Timing

Bootstrap + a full 15-driver build is minutes; a cluster run over ~9k inputs is ~10 min; the chunked pass is ~1 min per driver. Don't poll CI in a loop — differential
CI is ~8 min, the catalog job seconds.
