# CLAUDE.md — agent entry point

This repo is **Crucible**: the differential fuzzing harness for the SofaBuffers
wire format. It feeds identical bytes to every corelib implementation and fails
when they **disagree** (accept-vs-reject, or decode to different values). The
oracle is *disagreement between implementations*, not a crash — sanitizers are
only a second net.

**Do not rely on this file for the details — read the sources of truth:**

Each row below names a file and the **one** purpose it owns. That purpose is defined
*here* and nowhere else.

| read | its one job |
|---|---|
| [`docs/PLAN.md`](docs/PLAN.md) | the **intended** design (the target): mission, scope, driver ABI, oracles, add-a-corelib checklist, roadmap. Read-only; never edited to match drift. |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | the **as-built** design (the current, actual state) + component status. *Only* the present state: no decisions, no changelog, no dated entries. |
| [`docs/STATUS-LOG.md`](docs/STATUS-LOG.md) | the **changelog + decision log** — dated, session-by-session: what changed, and which decisions were taken and why. |
| [GitHub issues](https://github.com/sofa-buffers/crucible/issues) | open work on the suite / test depth (fixes for found bugs live in the owning repos, not here). There is no TODO file. |
| [`docs/CI.md`](docs/CI.md) | the CI workflows (image / replay / nightly) — which gates block; the CI architecture. |
| [`oracle/canonical.md`](oracle/canonical.md) | the round-trip canonical form every driver must emit. |
| [`oracle/materialized.md`](oracle/materialized.md) | the second (element-access) canonical form — the fully-expanded decoded value. |
| [`oracle/policy.yaml`](oracle/policy.yaml) | which divergences are legal vs bugs; each entry cites `MESSAGE_SPEC.md`. |
| [`drivers/common/`](drivers/common/) | the driver contract every `drivers/<lang>/` obeys. |
| [`results/FINDINGS.md`](results/FINDINGS.md) | **the** findings **index** — one row per entry (F-00NN, and codegen defects G-00NN), carrying only the link, the upstream ticket and the state. **Generated** from the write-ups by `scripts/gen-findings.py`; edit the write-up, not this file. |
| `findings/<id>/NOTES.md` | **the** write-up for one finding, and the single owner of everything about it: what it is, its reproducer, the attribution, and its resolution. Every entry in the index has one. |
| `results/known-clusters*.txt` | the **explained** divergence camps: the baselines `oracle/cluster.py` compares a clustering with. |
| [`README.md`](README.md) | the outward/user-facing description + usage docs — links only; no findings, no todos, no changelog. |
| `drivers/<lang>/{meta,build.sh,driver.*}` | per-language ground truth for build flags, framework, generation. |

**Single source of truth.** The table above is *the* definition of what each file is
for. State a file's purpose — and its counts/state — in its one owner only, never
restated in another file: a description kept in two places **always** drifts on change.

**Write in English.** Every file authored or generated in this repo is in English —
docs, comments, commit messages, code — regardless of the language a task is
discussed in (a request in German still produces English artifacts). Do not use
non-English jargon (e.g. write "as-built / intended", not "IST / SOLL").

Everything below is only what is **not** written in those files.

## Prime directive: PLAN is the intended design, ARCHITECTURE is as-built, STATUS-LOG is the log

- `PLAN.md` is the **intended** design (the target) and stays stable. Do not edit it
  to match code that drifted — the drift is recorded elsewhere, not by rewriting it.
- `ARCHITECTURE.md` is the **as-built** design and *only* that — no decision
  log, no dated history. Any change that alters a component boundary, a contract, a
  build flag, or a data format updates `ARCHITECTURE.md` in the *same* change, so it
  always describes exactly what exists today.
- `STATUS-LOG.md` is where a **decision and its rationale are recorded** (dated).
  When a decision changes the design, log it there *and* fold its effect into
  `ARCHITECTURE.md`'s as-built state: the log carries the *when/why*, ARCHITECTURE the *what is*.
  Neither restates the other.

## Invariants with multiple sync points

- **Crucible builds corelibs instrumented, arena builds them optimized.** These
  are opposite configurations of the *same* code. Never copy a build flag from
  arena's `languages/<lang>/setup.sh` into a `drivers/<lang>/build.sh` without
  re-checking it — arena optimizes for speed, Crucible for sanitizer/coverage
  coverage.
- **The driver contract lives in three places at once:** the prose in
  `drivers/common/`, the canonical grammar in `oracle/canonical.md`, and the
  comparator that parses it in `oracle/`. A change to the wire between engine and
  drivers, or to the canonical output form, must update all three together or the
  comparator silently mis-reads a driver as "divergent."
- **`schema/` is the single source of truth for the fuzzed message** (arena's
  `STATE.md`/`state.json` pattern). Drivers are generated from it via `sofabgen`
  where possible; a schema change regenerates every driver.
- **`oracle/policy.yaml` ↔ `MESSAGE_SPEC.md`.** Every allowed-divergence entry
  cites a spec clause (or records that none exists yet). A policy entry with no
  spec basis is a spec hole to file upstream, not a silent exception.

## Attribute every finding before filing it: generated code, or the corelib?

**Required triage step, not an afterthought.** A divergence is never filed against
"SofaBuffers" — it goes to **the repo that contains the bug**. Guess wrong and you burn a
maintainer's time and the issue gets closed as misfiled: F-0008 was first filed against
corelib-c-cpp#84, and the maintainer had to redirect it (crucible#16) — it was codegen.

**The question that decides it:** *does the fix need knowledge only the schema has?*

| the bug is about… | who can even know it | file against |
|---|---|---|
| `maxcount`, `maxlen`, `N`, a field's declared type — **schema** facts | only **generated code** (the corelib is schema-agnostic *by design*) | `generator` (sofabgen); log it as a `G-00NN` codegen defect — a folder under `findings/`, indexed in [`results/FINDINGS.md`](results/FINDINGS.md) |
| varints, the `fixlen_word`, wire types, subtypes, sequence framing, INVALID-vs-INCOMPLETE precedence — **wire** mechanics | the **corelib** reader/writer | `corelib-<lang>` (one issue per affected impl) |

MESSAGE_SPEC §7 states the same split from the other side: *"The corelib cannot know the
schema, so schema-bound violations are detected — and reported — by generated code."*

**Establish it, don't infer it:**

1. Read the **generated** code for the field (`drivers/<lang>/gen/…`) *and* the corelib
   function it calls.
2. Ask which of the two had the information to reject. If the corelib was handed a
   slice/length and faithfully used it, **the corelib is correct and its caller is the
   bug** — that is how F-0010 was pinned (every corelib array writer correctly writes
   `count = len(passed slice)`; only generated code knows `N`).
3. Diff a **sibling profile** that behaves differently — `cpp` vs `cpp-c-cpp`, `rust-std`
   vs `rust-no-std`, `py-cython` vs `py-pure`. A split *inside one language* usually
   indicts the generated container, not the wire code. (Counting `invalidate()` calls in
   the two generated C++ profiles — 13 vs 0 — is what pinned F-0013's residual.)
4. Put the evidence in the issue: `file:line`, what it validates **vs what it omits**, and
   the minimal isolate. Issues filed that way have been fixed the same day; vague ones
   bounce.

Worked examples: **F-0010 / F-0013** → codegen (`N` is schema-only) → `generator`.
**F-0014** → corelib (each decoder's `ARRAY_FIXLEN` element-word check) → three
`corelib-*` issues, all fixed same-day. **F-0009** → codegen (the C blob descriptor).
**F-0016** → corelib (the varint reader's 64-bit overflow check).

*Caveat:* the answer is occasionally **both** — F-0010's C slice needed corelib-c-cpp#87
alongside the codegen fix. Attribution decides where to *start*, and the write-up should
name the other side when it is implicated.

## Checklists

The canonical **add-a-new-corelib** checklist is in
[`docs/PLAN.md`](docs/PLAN.md) §13 — follow it there (it is the reason the plan
exists), then record the new driver's quirks in `ARCHITECTURE.md`.

## Gotchas

- **Touched a `findings/<id>/NOTES.md`? Regenerate the index.**
  `results/FINDINGS.md` is **generated** from the write-ups — a new finding, a status
  flip, an added `**Guard:**` or `**Issue:**` line all change it:

  ```sh
  python3 scripts/gen-findings.py      # rewrite results/FINDINGS.md from findings/
  python3 scripts/check-catalog.py     # what CI runs: index current + guards declared
  ```

  Editing the index by hand is the mistake this replaced: it used to hold its own copy of
  every state and ticket, and the copies drifted 46 times before anyone noticed. The CI
  catalog job fails on a stale index and prints the command — but it runs after you push,
  so running it before saves a round trip. A write-up needs four fields for the index to
  render: the `# <ID> — <title>` heading, `**Status:**`, `**Issue:**`, and `**Guard:**`
  where the finding carries reproducers.

- **Which family you are testing is decided by the branch you are on.**
  `scripts/bootstrap.sh` vendors the corelibs *and* the generator at Crucible's own
  branch (`FAMILY_BRANCH`), falling back to `main` per repo when a repo lacks it. So a
  family-wide change under review lives on a same-named branch everywhere, and a
  divergence you find on such a branch is a statement about *that* branch — say which
  one in any write-up. Details: `docs/ARCHITECTURE.md`.
- **No toolchains in the bare workspace** — work inside `.devcontainer/`, which
  carries the fuzzing frameworks (libFuzzer, cargo-fuzz, Jazzer, Atheris,
  SharpFuzz, Jazzer.js). This mirrors the corelib repos' setup. The C pacemaker
  additionally needs clang/llvm there (`apt-get install clang libclang-rt-dev
  llvm`); replay drivers build with gcc.
- **Feed the empty message; don't answer it.** A `len==0` record is the valid
  all-default message and goes through the generated decode like any other (one empty
  chunk). A driver that short-circuits it asserts the verdict instead of testing it.
- **Persistent-mode drivers, never process-per-input.** The generator's
  `encode`/`decode` CLI is process-per-input and emits general JSON — it is *not*
  the fuzz driver. Reusing it caps throughput ~1000× and blurs
  absent/default/value. See PLAN §7.
- **C is the coverage pacemaker but not a privileged oracle** — its output is
  compared like every other driver's. Don't special-case it in the comparator.
- **Findings must be minimized and reproducible** — a raw crashing input with no
  minimization and no "who disagreed" tag is not a finding, it's noise. See
  PLAN §10.
- **Zig fuzzing is immature** (Zig 0.16); the Zig driver may need libFuzzer via C
  interop rather than built-in fuzzing. Confirm before committing the approach.
- **Use the generated code like an application, nothing more.** Call the generated
  entry points themselves, never a hand-copied body or a corelib internal, and never
  absorb a defect in the driver or a walker (no `v ? 1 : 0`, no exception unwrapping
  the API does not document). If the generated API cannot surface what the contract
  needs, that is a `G-00NN` codegen finding to file — not a driver workaround.
  `drivers/common/CONTRACT.md` ("Decode core requirements") is the rule.
- **A driver builds against multiple corelibs via one source.** `drivers/rust/`
  has one `driver.rs` for both `corelib-rs` and `corelib-rs-no-std`, selected by
  `build.sh <variant>` and registered as two drivers in `run.sh`. Mirror this if
  another language ships std/embedded corelib pairs (e.g. cpp / c-cpp).

## Status

**Built and running.** This file only orients you — read the owners for detail: the
current state (roster, suites, gates) is [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
how a finding was resolved is [`docs/STATUS-LOG.md`](docs/STATUS-LOG.md); the
findings tally is [`results/FINDINGS.md`](results/FINDINGS.md); open work is
in the [GitHub issues](https://github.com/sofa-buffers/crucible/issues). Counts stated here would only drift stale, so they are
deliberately omitted.
