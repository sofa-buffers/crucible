# Crucible — status log (chronological journal)

The **changelog + decision log**: dated, session-by-session history of what changed,
which decisions were taken and why, and where the build deviates from PLAN. This is
**history**, not the authoritative current state:

- The current as-built state is [`ARCHITECTURE.md`](ARCHITECTURE.md).
- Per-finding truth (root cause, resolution, links) and codegen defects (G-00NN) are
  in [`../results/FINDINGS.md`](../results/FINDINGS.md).

Entries below are append-only and may contain running totals that were later
superseded; trust `FINDINGS.md` for the current tally.

---

## 2027-01-02 — The small weaknesses of the suite review (crucible#306)

- **C and C++ give ASan something to see.** Every record, every chunk and every short destination is
  a heap block of its exact size. Before, a read past a chunk ended inside the record, and a write
  past a short destination inside a larger array.
- **The go driver** asks `NewEncoderSink` whether a buffer is too small. It used to compare the
  constant itself, so the corelib's refusal was never tested.
- **The C# and Java walkers** fail on a `null` instead of printing the default.
- `SOFAB_MATERIALIZE` means `1` in C and C++ too; any value used to switch it on.
- **`cluster.py`** reports an input on which all drivers print the same forbidden line.
- **`roster.sh`** keeps one stamp for all tags, which share their build folders, and sees a second
  edit to a file under `drivers/`.
- A gate without participants fails. The reuse gate runs over the deep union and the matrix schema.
- **`SOFABGEN_CI_REQUIRED`** is set in the workflows: a token that stopped working used to mean
  testing the last release. Decision: a pull request from a fork has no token and still falls back.

## 2027-01-02 — A decoder written from the spec judges every gate; matrices

The second half of the suite review: what the gates never looked at.

- **Every gate knew only disagreement.** 987 of the 2299 probe sweep vectors checked that a message
  is accepted and not which value comes out, so a wrong value shared by all drivers stayed green.
  `oracle/spec_decoder.py` is now compared with every line. Decision: it is a judge and not one more
  driver, so it lives in `oracle/`, has no roster row, and is written from the spec text only.
  Before it became a gate it agreed with all twenty drivers on 32,792 probe messages except for the
  NUL strings of F-0018.
- **No schema had an array of numeric arrays.** `schema/probe-matrix.sofab.yaml` and
  `run-matrix.sh` do. The first run found F-0066 in corelib-cpp (corelib-cpp#170, fixed the same
  day), the random messages F-0067 (corelib-cpp#173, open). `run-matrix.sh` joins the CI when that is
  fixed; until then it would only be red for a known reason.
- **Random messages** (`sweep_random.py`) for every schema, with cut, damaged and repeated ones.
- **The edge where a varint gets one byte longer** had no vector: a mutation that moved it in an
  encoder passed every gate. It is swept at every integer position now.
- **`sweep_single.py`** holds the rules that had no vector, or one at a single position.
- **`-0.0`** is written (MESSAGE_SPEC §2 compares a float with its default by bit pattern). The
  reference encoder still dropped it, so two structured vectors were empty messages.
- **The F-0018 allowance** covers only a difference that is a C string ending at NUL. It used to
  excuse any difference on those inputs.
- **Limit mode** has vectors exactly at the cap and one past it, in all three dimensions.
- The nightly compares its grown corpora with the spec decoder and runs new random messages.

## 2027-01-02 — Gates that could be green without testing anything

A review of the whole suite (three independent readings, a mutation test, and a decoder written
from the spec alone) found gates that let a failure through. Repaired:

- **Undefined behaviour in C and C++.** UBSan printed a message and went on, and the comparator
  dropped the exit status. Both C builds and the C fuzz targets use `-fno-sanitize-recover=all`
  now, and a driver that exits non-zero after its last line fails in every oracle. A sample of 3400
  inputs in four modes had no such message, so nothing was hidden so far.
- **Limit mode and the encode-fail gate** asked only whether the drivers agree. A family that
  ignored the cap, or the short destination, would have passed. Both state the expected answer now.
- **Two Rust rows were one program.** The generator's default for `heapless` had moved to 0.9, so
  0.8 was tested nowhere. The row asks for 0.8 and checks what it got.
- **`py-cython`** only warned when it ran the pure engine. It fails.
- **The chunk gate** ignored exit statuses and passed a driver that refuses every chunking.
- **The nightly lost its corpus on a red night.** `actions/cache` saves only when the job succeeds,
  and the job fails on purpose when an engine finds something (run 52939396691). It saves in a step
  of its own now.

`check-oracle-verdicts.py` has a case for each of the oracle changes. The gaps in the vectors that
the same review found are not part of this.

## 2027-01-02 — The schemas use maxcount and named types; the pin is lifted

Every schema writes an array's capacity as `maxcount` beside `items` (generator#841, decision in
generator#840). The materialized table and the `$ref` vectors are unchanged. `probe-ref` uses
`$defs/type` where it copied single fields; the field copies and the pointer into another message
are `reject` forms now. `scripts/sofabgen.pin` is deleted, so bootstrap follows the generator again.

## 2027-01-02 — The generator is pinned while its schema format changes

`scripts/sofabgen.pin` holds bootstrap at generator@002e1bf8 (CI run 53292210798), in CI, in the
nightly and locally. generator#841 renames `count` to `maxcount` and refuses the old key, so no
schema here would generate after it, and every gate would be red for a reason that is not a finding.

**Decision: one committed file, not a variable in each workflow.** It applies everywhere, shows up
in the diff, and is lifted by deleting it, together with the migration of the schemas. The cost: a
generator regression goes unseen here meanwhile. The corelibs are not pinned.

## 2027-01-02 — ARCHITECTURE.md is a map again

`docs/ARCHITECTURE.md` goes from 108 KB to 22 KB. It had grown dated history and table cells of up
to 4700 characters, and several statements were no longer true: only go checks the sink, Kotlin has
no `limits` tag, the tolerance axis is red, the C fuzzer is not structure-aware, go does not honour
the chunk variables.

**Decision: one or two sentences per component; the detail lives in the header of the file that
owns it.** No dates, no growing counts. What had no other owner is in sections of its own: which
family is under test, the materialized form, the sweep expectations, the per-language notes. The
old text is in git history (`git show d3e4346:docs/ARCHITECTURE.md`).

`engine/mutator/DESIGN.md` describes the mutator as it is instead of how to build it.

## 2027-01-02 — The docs are cleaned up, and the nightly uploads its real cluster report

**The nightly's cluster report was never one.** `oracle/cluster.py` only prints; the artifact held
the checked-in `results/CLUSTERS.md`, last edited 2026-08-16 (run 53123774524: byte for byte the
same file). The cluster steps write `probe.txt` and `union.txt` now, and those are uploaded.

**Decision: `results/CLUSTERS.md` is deleted.** It was called generated, but it was a hand-written
diary of clustering runs until August, and nothing read it. Its two lasting lessons are in the
`check-nightly` skill: `TIMEOUT=30`, and how to minimize a corpus without losing root causes. The
rest is in git history.

Counts of drivers, languages and inputs that had drifted (15, 17, 13, 238) now point to
`drivers/roster` or are gone. References to the removed `docs/TODO.md` say what came of the item.
`check-catalog.py` fails on a relative Markdown link without a target.

## 2027-01-02 — Large chunks, and the chunk oracle names the cut itself

The split sweep tries every single cut of every input. Over the grown `probe` corpus, whose longest
input has 70007 bytes now, that extrapolates to about 250 days for the roster (crucible#203). What
was missing without it there:

- **A whole payload followed by a cut.** With chunks of at most 16 bytes a long string never
  arrives whole, so a decoder's fast path for that was not followed by a boundary. Chunk sizes 37,
  131 and 521 are new.
- **The same for scrubbing.** It ran at one byte per chunk only, where no payload longer than a
  byte is ever whole in a chunk, and that is the case in which a decoder would keep a reference
  (crucible#132). It also runs at 131 bytes and over the whole record now.
- **Which cut is guilty.** When a chunking fails, the oracle tries the cuts it made one at a time
  on that input, for the three shortest failing inputs per driver, and names the first that is
  enough by itself.

**Decision: no random sample of split points**, which the issue proposed. 64 per input would take
about 5.5 h of driver time locally. The split sweep stays complete over `corpus/seeds`.

The new settings over `corpus/interesting` (29944 inputs) and `corpus/regression`: no mismatch on
the 20 drivers. They are cheap, at most 49 s for one driver run locally, where one byte per chunk
took up to 715 s.

## 2027-01-02 — The fuzzers steer the encoders too, and a C finding is no longer green

The block targets of C and Go stopped after the decode. C, Go, Rust and Java now take every
accepted input through encode, decode and encode again, and the two encodes must be the same bytes
(crucible#209; PLAN §6, round-trip idempotence, which no check had stated on its own).

**Decision: values still come in through the decoder.** Every in-bounds value can be decoded from
some message, so that reaches the encoder without a value setter in eleven languages. What it
cannot reach is a value past its bound. The generator tests that refusal itself, for every backend
(`tests/conformance/lib/check_encode_bounds.py`, generator#656).

Trial over the grown corpora, no finding:

| target | schema | executions |
|---|---|---|
| C | `probe` / `probe-union-deep` | 1.4 M / 448 k |
| Go | `probe` / `probe-union-deep` | 6.5 M / 809 k |
| Java | `probe` / `probe-union-deep` | 874 k / 777 k |
| Rust `rs-no-std` | `probe` / `probe-union-deep` | 87 k / 237 k |
| Rust `rs` | `probe` | 143 k |

A one-off run of the same round trip through all 20 drivers was stable as well: the 30 k inputs of
the `probe` corpora hold 1033 distinct accepted messages.

**`scripts/fuzz.sh` always exited 0.** Its output goes through a pipe that dropped libFuzzer's
status, so a crash in the C engine left the nightly green, with only the uploaded artifact to show
for it. Found because a deliberately falsified round trip stopped the other three scripts and not
this one. It exits 1 on a finding now, after the harvest. The nightly's first C step became
non-blocking like the others, so that a finding does not cost the other engines their time.

## 2027-01-02 — Every driver checks what its encoder hands the sink

CORELIB_PLAN §5.1.6: a sink only ever receives bytes inside the installed output buffer. Only go
checked that; now every driver does (crucible#208). Where the sink is handed the buffer object or
a view of it, the driver compares identity (Java, C#, TypeScript, Kotlin, Dart, Python);
elsewhere it compares addresses (C, C++, Rust, Zig, go). A violation makes the driver exit
non-zero.

**Decision: the encode gate requires the `foreign sink handovers=` line** at every flush size.
Without it a driver that lacks the check would look the same as one that passes.

No corelib violates the rule. That the check can fail was tested with a decoy buffer in place of
the installed one: each of the 14 driver builds tried then counted every handover and exited 1.

## 2027-01-02 — A skipped or cancelled nightly turns something red

`nightly-watch.yml` runs `scripts/check-nightly-ran.py` every 6 h and after each nightly on `main`
(crucible#202). It fails when the newest nightly is older than 36 h, or when the last finished one
ended as neither success nor failure.

**Decision: 36 h, not the 30 h the issue proposed.** GitHub still lists 169 nightlies on `main`.
Three of them came 31.6 to 33.6 h after their predecessor and were only late; the skipped
2026-09-20 left 47 h. Replayed over that history every 6 h, the rule fires for 2026-09-20, for the
cancelled 2026-10-12 and for a gap around 2026-10-03, where at least one run has been deleted
since. It never fires for a late nightly.

## 2027-01-02 — Three gaps between sweep axes, and a fuller flush sweep for go

`sweep_framing` goes from 22 to 250 vectors, all green on the 20 drivers on the first run. The
new groups sit where two rules meet, which is where three earlier findings came from:

- `cont_*` (crucible#206): a fixlen payload whose every byte has bit 7 set, ahead of a truncated
  field. F-0056 was a reader that parsed such a payload as a varint.
- `skiparr_*` (crucible#207): an overlong varint in a skipped array whose count outruns the
  input (F-0053).
- `overidx_*` (crucible#207): an over-index wrapper element cut inside its `fixlen_word` (F-0043).
  CORELIB_PLAN §4.1.1 now settles it: `INCOMPLETE` until the word ends. F-0043's write-up had
  called the opposite answer correct and says so now.

`sweep_run.py` gained the expectation `incomplete` (the verdict must be `I`), because
`not_reject` would also pass a family that accepts a cut message.

The encode gate swept one flush size for go, the port with the highest `MIN_OUTPUT_BUFFER`; it is
four now (20, 21, 31, 40; crucible#215). No mismatch.

crucible#216 is closed: `SKIP_BUILD` and the parallel jobs of `replay.yml` did what it asked for.

## 2027-01-02 — The nightly feeds the fuzzed corpora in pieces

Two steps in the nightly's `cluster` job run `run-chunked.sh --modes chunk,scrub` over the grown
corpora (crucible#204). Full local run first, four drivers at a time on 6 cores, 20 drivers,
7 chunkings each, no mismatch:

| corpus | inputs | bytes | wall clock incl. roster build | slowest single run |
|---|---|---|---|---|
| `interesting` | 29944 | 42.8 MB | 68 min | `py-cython`, 715 s |
| `interesting-union` | 17665 | 8.1 MB | 16 min | `py-pure`, 56 s |

On a CI runner it is far cheaper (nightly 53264270551, `fuzz_time` 60, no mismatch): 6 min for
`interesting` (21055 inputs, slowest run 53 s) and 2 min for `interesting-union` (15953). The
corpus there is smaller, and the local machine was slower per byte as well. Each step gets
30 min; the job stays at 120 and took 20.

**Decision: the chunk oracle's time cap follows the corpus size** (crucible#201): 120 s plus 40 s
per MB, where the slowest run above needed 17 s per MB. A driver over the cap is a `[TIMEOUT]`
failure of its own and the rest of the roster is still checked; before, the exception ended the
pass and the later drivers were neither green nor red. Its remaining chunkings are dropped,
because a real hang would cost the full cap for each. `check-oracle-verdicts.py` pins this with a
stub driver that hangs.

## 2026-12-31 — Rust steers the fuzzer, and the nightly's time is shared out anew

`scripts/fuzz-rust.sh` runs libFuzzer over the generated Rust code and either corelib
(crucible#273). Trial, 180 s each against the grown local corpora, no finding:

| variant | schema | edges before -> after | new inputs |
|---|---|---|---|
| `rs-no-std` | `probe` | 1812 -> 1891 | 413 |
| `rs-no-std` | `probe-union-deep` | 2204 -> 2293 | 628 |
| `rs` | `probe` | 1937 -> 1982 | 407 |
| `rs` | `probe-union-deep` | 2024 -> 2053 | 648 |

The 2096 distinct inputs agree on the 20 drivers in the round trip, the decoded value and the
chunked decode, except two in the union corpus: F-0018's embedded NUL, for the first time in a
string option of a union. Its row is in `results/known-clusters-union.txt` now. On `probe` the
encode and reuse passes are clean as well.

**Decision: `fuzz_time` goes from 1800 to 600 s and everything else is a share of it.** Six
scheduled nights (2026-12-22 to 12-30) showed the C engines ending on the coverage they started
with, the streaming and union ones included. The one jump was between two nights, when the NaN
change reached the corelibs: new coverage comes from changed code, and a short run sees that.
C goes from 52 to 25 min, Go from 30 to 20, Rust gets 25, Java stays at 11. No weekly long run:
the corpus compounds, so the nights together are one.

The trial nightly 52939396691 went red on a Go step that had found nothing: `go test` reported its
own `-fuzztime` deadline as the failure. `fuzz-go.sh` forgives exactly that message and only
when no failing input was written; a panic or a build error still fails the step.

## 2026-12-31 — Java steers the fuzzer too

First step of crucible#273: `scripts/fuzz-java.sh` runs Jazzer over corelib-java and the
generated Java code, on `probe` and on `probe-union-deep`, and is in the nightly.

Trial against the grown local corpora, about 7.5 million executions, no finding:

| schema | time | Java edges before -> after | new inputs |
|---|---|---|---|
| `probe` | 180 s | 906 -> 919 | 73 |
| `probe-union-deep` | 120 s | 1108 -> 1138 | 250 |

All 323 inputs agree on the 20 drivers, except one in the known embedded-NUL camp. So the corpus
grown by C and Go already covers nearly all of the Java decoder, and the gain is much smaller
than Go's was. **Decision: keep it, at an eighth of the C budget on `probe` and a quarter on the
union schema**, because it costs about 15 minutes of a job with 40 to spare.

A planted exception showed that Jazzer exits 0 with `--keep_going` even after a finding; the
script counts findings itself.

## 2026-12-30 — `sweep_fixlen_array_subtype` blocks

The axis (crucible#173: a fixlen array whose element word says string or blob is malformed, never
a field to skip) was report-only because the roster did not build when it was written
(crucible#177). That closed long ago and the promotion was forgotten. It is in the blocking
probe call now, and in the union pass, where it had never run.

## 2026-12-30 — `docs/TODO.md` is gone, open work lives in the GitHub issues

Of 1323 lines, 22 entries were still open and 14 issues already covered 15 of them, so every
item had two owners. **Decision: the issues are the one place for open work.**

- New: crucible#272 (integer scalar widths), #273 (Rust, Java and C# steering the fuzzer),
  #274 (wrapper array with a non-empty default), #275 (reuse with chunked decoders), #276
  (bounded lazy sequence headers), #277 (strict UTF-8 off). A cancelled nightly went into
  crucible#202.
- Every active file that pointed at the TODO names its issue now. The write-ups under
  `findings/`, `results/CLUSTERS.md` and this log are records and keep their mentions; the
  last version is `git show 6d16130:docs/TODO.md`.

## 2026-12-30 — a NaN has one encoding (documentation#106); F-0065 withdrawn

CORELIB_PLAN §4.6 / §6.5 reversed the NaN rule: every encoder writes the canonical NaN, every
decoder accepts any pattern and may deliver any NaN. All twelve corelibs implement it.

- **Decision: the rule lives in the engine, once** (`oracle/nan.py`), not in the walkers. A
  materialized NaN counts as the same value whatever its bits; a non-canonical NaN on the
  wire fails per line, since a family that agreed on one would otherwise be green.
- The dart, kotlin and typescript walkers stopped reading the fp32 raw-bits companions
  (`Fp32Bits`, `Fp32Raw`, `Seq.fp32BitsView`). generator#812 removes them next, which would
  have broken the dart and kotlin builds.
- New vector `145_arr_fp64_nan_bits`: non-canonical NaNs at the fp64 array position had none.
- F-0065 is withdrawn with generator#796. F-0031, F-0049, F-0063 and G-0046 stay resolved;
  their write-ups argue from the old rule, and their vectors now assert the new one.

Verified with sofabgen `0.0.0-20261230092743-537dccbe5ae8`, the corelibs at their main tips and
documentation `693e0db`: every replay suite green on the roster, no new camp over
`corpus/interesting` (28388 inputs) in either form. Chunk invariance ran with `--modes chunk`
only, not the full split sweep.

## 2026-12-07 — Kotlin 2.5.0 in the CI image

Nightly 47640596062 was red without having clustered anything: corelib-kotlin-mp moved to
Kotlin 2.5.0, the image pins 2.4.21, and `drivers/kotlin/build.sh js` exits 3, which ends
both clustering steps. Both `KOTLIN_VERSION` pins in `.devcontainer/Dockerfile` are now
2.5.0.

The run's corpora were clustered locally with every driver except `kotlin-js`: no new camp.

## 2026-10-18 — G-0050 and G-0051 resolved; the enum and bitfield alias def join `probe-ref`

Both `$ref` codegen defects found by crucible#212's tests were fixed upstream the same day:
G-0050 by generator#779 (`6c03d35b`: a `$ref` must name the `$defs` category its site
declares) and G-0051 by generator#781 (`61bf3f04`: an enum or bitfield alias def carries the
constants, and so the width, of the def it names). Verified with sofabgen
`0.0.0-20261018151733-61bf3f049efa` (generator CI run 39139819425) and every corelib at its
main tip.

- `scripts/check-ref-codegen.py` reported `FIXED?` for the five forms that carried a `known:`
  line; the lines are dropped and the baseline is re-recorded. What remains for the two
  alias forms is the shared def's own declaration at the right width.
- The alias forms went into `schema/probe-ref.sofab.yaml` (fields `ea`, `fa`), which the
  TODO had held back while the Go output did not compile. Thirteen `q_*` vectors pin the
  width: `BIG = 1000` and the flag at pos 9 accepted, past i16 / u16 refused.
  `scripts/run-ref.sh`: 367 vectors × 20 drivers, 0 divergences, 0 conformance failures, 0
  differences between the alias and the written-out build, chunk and encode invariance 0.

Environment note: this session's container had lost `kotlin-dom-api-compat.klib`, so the
kotlin-js build failed and `run-ref.sh` first reported 159 kotlin-js divergences against the
stale binary it left behind. Installing the klib as `.devcontainer/Dockerfile` does fixed it.

## 2026-10-18 — replay.yml in parallel jobs

The `differential` job of `replay.yml` ran every driver gate in one job, one after another:
45 min on main (run 39103078446), and 1 h 20 min once crucible#264 added the `$ref` suite
(16 min) and the `$ref` codegen check (8 min). Most of it was building: almost every step
rebuilt the twenty drivers, and every schema switch rebuilt them from scratch.

Now `prepare` + six parallel jobs (`codegen`, `roundtrip`, `streams`, `schemas`,
`ref-roundtrip`, `ref-values`), each in the same image; `catalog` unchanged beside them.

Decisions:
- **One bootstrap for all jobs**, handed on as a tarball artifact (an artifact drops file
  modes; `tools/sofabgen` must stay executable). Bootstrapping per job would let a push to a
  corelib or the generator between two job starts give two jobs two families — a correctness
  rule, not a saving.
- **Only real prerequisites gate the parallel jobs**, all in `prepare` and under a minute: the
  oracle self-check (moved there from `catalog` — with a broken comparator every "0
  divergences" means nothing), the Kotlin compiler vs the klibs (the one silent toolchain
  mismatch) and the C anchor tags (the materialized gates' anchor). The seed differential is
  NOT a gate in front: it would add a full roster build to the critical path and prove nothing
  each job does not prove itself.
- **`SKIP_BUILD=1`** (scripts/roster.sh) reuses the previous roster build only when a stamp of
  everything a build reads still matches — the variables the build scripts and walker
  generators read, the content of schema and materialized table, the checkout, sofabgen and
  each corelib's commit. Measured locally: a same-schema step 2 s instead of ≈5 min; a schema
  switch and the switch back both rebuilt, as they must.
- **`RESTORE=0`** drops the "rebuild back to probe" four scripts end with; in a separate job
  nothing runs on those binaries afterwards. Local defaults unchanged.
- **`run-ref.sh --part 1|2`** splits the `$ref` suite over two jobs.
- **`check-ref-codegen.py` checks its cells in parallel** (one process per form × target), and
  its rename derivation now aligns lines instead of whole-file token streams and pairs
  order-free lines by skeleton (identifiers masked): the full check went from 8 min (CI) to
  21–23 s locally on 6 loaded cores; its slowest cell (`probe-ref [python]`) from 476 s to 6 s.
  One cell's residual text changed: `defs-union-ref-options-split [c]` keeps 60 instead of 61
  renames — one identifier inside a line that is a residual either way, found before only by
  the quadratic whole-file alignment. Grades and every other cell are unchanged; the three
  mutation probes (a literal, a swapped statement, a Python dedent) still fail the gate.

## 2026-10-18 — every `$ref` form, with and without `$ref` (crucible#212)

crucible#212 asked for a recursive schema. sofabgen refuses every cycle, so the issue grew into
the question behind it: does it matter whether a type is written through `$ref`? The target is
that it does not — not on the wire, and ideally not in the generated code either. Two new
gates, both in `replay.yml`:

- `scripts/check-ref-codegen.py` over `schema/ref-forms/`: 33 forms as pairs (with `$ref` /
  written out) and 25 forms sofabgen must refuse (four of them `$ref` cycles), × 11 targets.
- `scripts/run-ref.sh` over `schema/probe-ref.sofab.yaml` (33 fields) and its inline twin,
  354 vectors, six passes.

Measured with sofabgen `0.0.0-20261017174557-c82ead33edeb` (generator main) and every corelib at
its main tip, family branch `main`, documentation `main@b6586b5`:

- **Wire and value: no difference.** 354 vectors × 20 drivers under each build: 0 divergences,
  0 conformance failures, 0 driver answers and 0 decoded values (materialized oracle, C anchor
  complete) that differ between the `$ref` build and the inline build; chunk and encode
  invariance on the `$ref` build 0 mismatches. Every pair is the same schema dereferenced and
  the same sofabgen model (IR).
- **Generated code: identical only where no named type differs.** IDENTICAL on all 11 targets
  only for pointers outside `$defs` (a struct body or a whole field copied from another
  message); C for the enum forms (it emits no enum type), C/C++/Java/Kotlin for whole-field,
  payload and unused-def forms (they emit only reachable types). Everywhere else the type names
  differ, and they always will: a def is named after the def, an inline type after its path,
  and the generator's naming rules make the two spellings disjoint. Beyond the rename: C and C++
  move `$defs` types into `sofab-defs.{h,c,hpp}` with their own guards; Rust marks inline types
  `#[allow(non_camel_case_types)]`; Java/Kotlin doc comments name `probe.c` vs `Hue`; Go and
  others order defs differently; csharp/dart/go/python/rust/typescript/zig emit every `$defs`
  type, used or not (an alias, an unused def or a whole-field source adds a type; Rust's
  driver crate then warns `dead_code`); a def at N sites is one type where inline gives N; a
  split union gives one type per `default_id` where inline gives one per site. Every residual
  per form and target is in `results/ref-codegen-baseline.txt`.
- **Two generator gaps and a spec question**: **G-0050** (generator#776) a struct↔union category
  mismatch through `$ref` is accepted and the declared type silently replaced; **G-0051**
  (generator#777) an enum/bitfield def that is only a `$ref` becomes a type with one constant
  named `$ref` — Go refuses its own output, the others narrow the field's width (found by the
  review). **G-0049**: sofabgen refuses every recursive `$ref` although MESSAGE_SPEC §5.4 says a
  struct "may" reference itself — first logged as a generator gap, then decided (below): by design.

A review of the first version (fresh agent, read-only) found: G-0051; two ways the checker could
grade a real change as rename/layout (Python indentation was invisible; layout compared line
counts, not order); forms and vectors that were missing (Vec2 as a union option, a second array
site per element def, a `$defs` union built from `$refs`, whole-field copies of union fields and
options, cross-file chains and collisions, five more refusals); reject forms that accepted any
error; comment lines making the baseline churn; the materialized oracle not run. All fixed in
the same change.

Decisions:
- **The codegen gate grades instead of demanding identity.** Byte identity is impossible for any
  named type by the generator's naming design, so a hard "must be identical" gate would be red
  forever. It grades each cell and holds every residual code line, in order, against a
  baseline, so any change in either direction fails and is reviewed. Comment lines are held as
  per-file counts only, so a comment reworded upstream does not turn CI red.
- **A rename must be one the schemas state.** The rename is derived from the two outputs but
  only accepted where walking both documents pairs an inline type path with a def (a split
  union's variant or its base name), with every name segment around the type part equal. LAYOUT
  only ever covers whole top-level declarations both sides hold verbatim; anything else,
  including the same statements in another order, is DIFF. Mutation probes on the final
  checker — a literal `!= 7` → `!= 8`, two statements swapped inside a Go function, a Python
  statement moved out of its block — each turn the cell to DIFF and fail against the baseline.
- **Two independent equivalence proofs per pair.** sofabgen's IR records that a field has a
  default but not its value, so the IR comparison alone would miss a wrong default in a
  hand-written twin; the YAML-level dereference comparison covers it.
- **`schema.py` dereferences every `$ref` first**, so a `$ref` schema and its inline twin give
  one descriptor; the probe table (`oracle/materialized-schema.json`) is byte-unchanged. With
  `--types` (non-probe schemas only) it marks each union with sofabgen's own type name, which
  the Rust walker now spells instead of guessing; the walker also escapes Rust keywords the way
  the backend does (`crate_`, `r#type`) — both surfaced by the first materialized run.
- **No recursive types.** §5.4 is explicit but only a permission ("may", not marked normative,
  §6 a "proposed extension"). A `$ref` cycle buys nothing on the wire — it is plain nested
  sequences either way — and costs: heap-less targets cannot hold a recursive value type, encode
  can loop on a cyclic object graph (§5.4 only says "should" guard), and every generated walker
  in 11 backends would recurse. A tree stays expressible as a flat array of nodes with index
  references. So the generator's refusal is right (G-0049 by design), the spec is to forbid it
  (documentation#101, wording proposed there), and `schema/ref-forms/recursive-*` now expect
  `reject circular $ref`, so a generator that starts accepting a cycle fails the gate.
- **What stays out of `probe-ref`**: a `$ref` cycle (refused) and an enum/bitfield alias
  (G-0051: no roster could be built); both live as forms in `schema/ref-forms/`.

## 2026-10-18 — nightly 39012657011 (2026-10-17) triaged: quiet, no finding

The scheduled run on the `main` family. Fuzz yield: the Go engine ran 17.2 M execs and
added 47 interesting inputs; the two libFuzzer targets ran 7–47 M execs each. The artifact
carries no `crashes/` directory. CI's own clustering: main schema 1/1 camp accounted for,
union-deep 0/0. Merged into the local, gitignored corpora: `corpus/interesting`
25507 → 26617, `corpus/interesting-union` 9667 → 10918.

Re-measured locally with sofabgen `0.0.0-20261017174557-c82ead33edeb` (newer than the one
the nightly ran) and every corelib at its main tip:

- round-trip, `corpus/interesting`: 26616 agree, 1 diverge → 1 camp, accounted for (the
  benign java `incomplete_value` row). kotlin-js, rust-nostd-dyn and rust-nostd-h09 joined
  its existing camp; the drivers the row names are split as before.
- union-deep, `corpus/interesting-union`: 10918 agree, 0 camps.
- materialized (`CLUSTER=1`, materialized baseline): 1 camp, accounted for.
- chunk invariance (`--modes chunk,scrub`), encode invariance: 20/20 drivers, 0 mismatches.
- reuse invariance, first run over a fuzzed corpus: 13 participants, 0 mismatches; the
  other 7 rows refuse with exit 3.

## 2026-10-17 — reuse invariance: a decode into a reused destination against a fresh one

The generator's reuse wave (generator#755 for rust, and the Go, C#, TypeScript and C++
commits beside it) made most generated decoders write into a destination the caller keeps
across messages, with one promise: the result reads as a fresh decode. No gate took that
path, because every driver decoded each record into a fresh message. New axis
`SOFAB_REUSE=1` (CONTRACT.md): a driver holds one destination for the whole run, decodes
every record into it through the generated entry point, never resets it itself, and
announces `reuse=1`. `oracle/reuse_invariance.py` + `scripts/run-reuse.sh` compare each
record's line with the fresh-destination line over three streams (primed by
`corpus/structured`, sequential, reversed), each in round-trip and materialized form.

Decisions:
- **Per variant, not per backend.** `meta`'s `reuse_decode` is `all`, `none` or a list of
  build variants, because rust's `rs` has the entry point and its rs-no-std rows do not
  (corelib-rs-no-std#133). `roster.sh caps reuse` derives the participants; every other
  row must exit 3, which the gate asserts, so no row is silent.
- **C refuses.** Its generated header says to call `message_probe__init` before decoding,
  so it promises nothing about a reused destination. Python and Zig return a new message.
- **Whole-buffer path only.** Composing with the chunk axes is left open (`docs/TODO.md`).

The oracle was checked for teeth: with the Go driver calling `sofab.AcceptBytes` on the
held destination without the generated `Reset`, it reported 1342 mismatches. With the
generated entry points, against sofabgen `0.0.0-20261017131832-cda911765150` and every
corelib at its main tip: 13 participants, 265 inputs x 145 primers x 6 streams,
0 mismatches; 7 rows refuse with exit 3. No finding.

## 2026-10-17 — rust driver: follow sofabgen's reused-destination try_decode (generator#755)

generator `ef6b6754` changes the rs profile's `Probe::try_decode` to `try_decode(data, &mut
out) -> Result<(), DecodeError>`; rs-no-std keeps `try_decode(data) -> Result<Probe, _>`
(corelib-rs-no-std#133 declined the reuse). The shared `driver.rs` stopped compiling for rs.
It now selects the form behind a new `crucible_reuse` cfg (set by `build.sh` for `rs` only)
and decodes each input into a fresh `Probe::default()`, which keeps it a one-shot decode. The
reuse path itself (decoding into a destination that held an earlier message) is not exercised
by any gate yet. Verified with sofabgen `0.0.0-20261017131832-cda911765150` and every corelib
at its main tip: all replay.yml gates green, 20 drivers, 0 divergences.

## 2026-10-15 — G-0048 resolved: Java enums and bitfields get named constants

generator#763 (`d2f79dd1`, closes generator#758) emits a holder class of `long` constants per
enum and bitfield type — a flag as its mask — beside the unchanged `long` field, and links each
field to it with `@see`. Verified with that build's `sofabgen-linux-amd64` artifact on `probe`:
`Level`/`Code`/`Perm`/`Wide` are generated, and the Java driver's output over the four main
corpora is identical with the old and new generator on four axes (0 changed lines). G-0048 is
closed with `**Guard:** none`: the defect is not wire-observable, and the generator's new
`tests/conformance/java/NamedConstants.java` leg is what re-checks it.

Not yet the bootstrap default: generator CI run 38688582104 for `d2f79dd1` concluded `failure`
through five "Set up job" infrastructure failures, so `scripts/bootstrap.sh` still installs the
previous green build until a green run lands.

## 2026-10-14 — probe grew an enum and a bitfield; the declared-width rule reaches every position

crucible#211. `probe` had no `enum` and no `bitfield`, so no gate could see either bound. The
rule at documentation `main@b6586b5` (MESSAGE_SPEC §1, §7, §7.1, §7.3) is the **declared
width**. An `enum` is a signed integer bounded by the smallest signed type that holds every
declared constant. A `bitfield` is an unsigned integer bounded by the smallest unsigned type
that holds its highest declared `pos`. A value inside the width that names no constant or sets
an undeclared bit is valid and is stored as received. A value outside the width is `INVALID`.
This replaces the closed-type rule (2026-09-08), which was withdrawn on 2026-09-14. Verified
with sofabgen `0.0.0-20261014101647-9b68239d849a` and every corelib at its main tip.

- **Change.** Four `$defs` types: `Level` `{-128, -3, 0, 1, 127}` → `i8`, `Code`
  `{-1000, 2, 7, 300}` → `i16`, `Perm` pos 0/1/3 → `u8`, `Wide` pos 0/9/31 → `u32`. They sit
  at 12 positions: root scalars 205-208, root compact arrays 209-212 (count 5), `nested`
  children 10/11, and `struct_array` element fields 3/4. No existing id moved.
  `corpus/structured` gained 26 vectors (119-144, appended). `sweep_positions` gained 12
  positions. `sweep_overbound` gained 90 vectors, and `sweep_malform_truncate` gained 2
  malformations, and `wiretype_sweep` 12 over-width mismatches (707 in total). The Java walker
  (`ProbeDump.leaf()`) and the Rust walker (`_ARR_FN`) learned enum and bitfield **array
  elements**; both had known the kinds only as scalars. The reference `materialize.py` learned
  both kinds, with the reference-only `default`. The other eight walkers and the C anchor
  needed no change.
- **Decision: own position categories, and the width test lives in `sweep_overbound`.** The
  enum and bitfield positions get their own categories (`scalar_enum`, `scalar_bits`,
  `arr_enum`, `arr_bits`) instead of reusing `s`/`u`. That way `CAT_TO_CONSTRUCT` gives
  `wiretype_sweep` the §7.3 consequence for free: an unsigned header at an enum position, or a
  signed header at a bitfield position, is a skipped field. Both sides of the width belong to
  the strict axis: over-width `reject`, the at-bound values, and the in-width undeclared values.
  The test values are derived from the declaration, never hard-coded.
- **Decision: bitfield undeclared bits expect `accept`, not `identity`; a booleans profile is
  a dormant policy entry.** §1 (l.150-156) leaves it to the storage whether those bits survive
  a decode and re-encode. Enums do get `identity` (l.115-122: stored as received, as the
  declared integer type). `accept` only drops the comparison against the input: the agreement
  oracle still compares the value across drivers, and so do the seeds, `sweep_truncation`'s
  rich message and every axis built on `valid_field` (5/6 set bit 2, undeclared in both
  bitfields). Every current profile stores a bitfield as one integer and keeps the bits, so the
  family is held to keeping them, and an integer profile that masks them is caught (§1: "not
  masked away on decode"). A profile that stored named booleans would split that agreement
  legally. Moving the vectors out would not have helped, since agreement pins them anyway;
  instead `oracle/policy.yaml` gained the dormant `bitfield-undeclared-bits-storage` entry,
  to be scoped to those inputs if such a profile joins.
- **Decision: a non-zero `Code` default with no 0 constant.** §1 makes a 0-less enum declare a
  default, and §2 reconstructs it on absence. A received `0` is therefore a valid in-width value
  that differs from the default and must be written back. An all-default `struct_array`
  element in an id gap must come back as `code = 7`. The materialized all-default dump prints
  `s7` at both `code` fields.
- **Decision: the descriptor's `default` key is reference-only.** `schema.py` puts it on an
  enum/bitfield node when the declared default is non-zero. `materialize.py` and `gen.py`
  read it; a walker never does, because it prints what the generated code decoded
  (drivers/common/CONTRACT.md).
- **Decision: enum constants on the width edges.** `Level` declares `-128` and `127`, so the
  width vectors (`128` → reject, `-128` / `127` → identity) also test how a backend derives
  the width from the constants (§1 l.70-72: "the smallest signed integer type that holds
  every one of them"). A derivation that is off by one would pick `i16` for `127`. With no
  constant on an edge, the vectors only checked that the derived width agreed with Crucible's.
- **Decision: a mistyped enum/bitfield field is skipped before any width check.** §7.3
  (l.742-746) skips it and l.752-754 puts value range outside that clause. The generic
  mismatch payloads (`U=5`, `S=3`) are inside every width and cannot tell a skip from a
  decoder that checks the width first, so `wiretype_sweep` places each enum/bitfield mismatch
  again with a payload outside the declared width under either varint reading. Expected:
  accept, field absent.
- **Decision: one `declared_width()`.** `schema.py` is the only place in Crucible that derives
  the width. `sweep_positions` takes it from there, and through its position table so does
  every axis.
- **Measured.** `gates.sh` ran every `replay.yml` gate in sequence over the 20-driver roster.
  All 22 exit 0, on a full re-run after the review follow-ups (edge constants, over-width
  §7.3 mismatches, the dormant policy entry).
  - Round trip, materialized and cross-encode over `corpus/structured`: 145 inputs, 0
    divergences. The C anchor has 0/145 mismatches against the reference, with no `?` in its
    vocabulary.
  - Sweep axes, each with 0 divergences and 0 conformance failures:
    - `sweep_overbound` 160 (accept 41 / identity 26 / reject 93)
    - `wiretype_sweep` 707 (12 of them the over-width §7.3 mismatches)
    - `sweep_truncation` 270
    - `sweep_malform_truncate` 103 (15 malformations)
    - `sweep_reserved_subtype` 199
    - `sweep_fixlen_array_subtype` 196
    - `sweep_repeated_id` 170
    - `sweep_tolerance` 100
    - `sweep_empty_frame` 44
  - Union, deep union, limits, chunk invariance, encode-fail and the streaming encode are
    green too.
  - The width is enforced in every backend. Most do it in generated code. In C and the
    c-cpp profiles the corelib does it (corelib-c-cpp's object layer by element size, and its
    C++ wrapper's `read(intN_t&)`), from the destination width the generated code declares.
    In Python, corelib-py does it from the `min_value`/`max_value` the generated binding
    passes. No backend disagrees at any of the 12 positions.
- **Finding: G-0048 (generator, Java backend, open, not filed yet).** Java materializes an
  `enum` as a bare `long` with no named constants. MESSAGE_SPEC §1 (l.119-122) names Java and
  requires "named constants beside it". Kotlin, Dart and Rust emit them. The generator's own
  ARCHITECTURE records the Java gap as deliberate, which conflicts with the spec. No gate can
  see this, since it is API-level, so it does not affect any gate. Draft issue written; the
  user decides on filing.
- **Not done here.** Plain integer *scalars* still have no width sweep of their own (only the
  F-0033 regression inputs); this is in `docs/TODO.md`. crucible#211's body already matched this
  design (rewritten earlier today). Its closing note with these numbers was not posted from this
  change.

## 2026-10-14 — the last two driver restatements go: generator#747 / #748 landed

The 2026-10-13 review left two places where a driver restated generated code, each citing
the generator issue that would make it unnecessary. Both landed on generator main
(e7554e2c) the next morning; this removes the restatements. Verified with sofabgen
0.0.0-20261014085723-e7554e2c5ba6 and every corelib at its main tip.

- **go (generator#747 → generator#751).** The scrub axis now pushes through the generated
  `Probe__NewDecoder()` / `Feed` / `Message()` instead of rebuilding `Probe__DecodeFrom`'s
  `Probe__New` + `sofab.NewDecoder(m)`. `SOFAB_ENCODE_FAIL` encodes through the generated
  `EncodeInto(dst)`, and the stream surface's sink encoder takes `Probe__EncodeOptions()`
  instead of a restated `WithMaxDepth(Probe__MaxDepth)`. Split/chunk still pull through
  `Probe__DecodeFrom`, so both generated decode surfaces stay exercised.
- **java (generator#748 → generator#752).** `encode()` declares `throws IOException` and
  `decode()` `throws SofabException`; the driver's encode-path `RuntimeException` unwrap
  is gone. `FuzzProbe` (crucible#254) no longer compiled against that generator — it
  caught `RuntimeException` as the expected rejection; it now catches `SofabException`,
  and an unchecked throwable escapes to Jazzer as the finding it is. `build.sh` does not
  compile it, so it was compiled by hand and run over the four main corpora (399 inputs,
  nothing escaped).
- **cpp, not asked for but required (generator#749).** The generated `try_decode` now
  decodes in place on both profiles — `_out.reset(); IStreamInto<Probe> _in{_out}` (with
  the receiver `Limits` on corelib-cpp). The chunk-axis stream the driver builds must be
  built the same way or the chunk-invariance gate compares two constructions instead of
  two deliveries, so `decode_streamed` follows: `IStreamInline` + `deserialize` (cpp) and
  the copy-on-ok `IStreamObject` (c-cpp) are both replaced by that one shape.

Before/after over seeds, regression, conformance and structured on nine axes (plain,
materialize, chunk 1, split 3, scrub, stream, flush 20, encode-fail 8 and 40) for java,
go and the four cpp profiles: 0 changed lines in 54 comparisons, and every chunked/scrubbed
run equals the whole-record run.

## 2026-10-13 (review) — the drivers use the generated code the way an application does

A review of `main` @ f6807e4 asked one question of every driver, walker and gate: does
Crucible use the sofabgen-generated code like an ordinary user — call the generated entry
points and the corelib's public API — or has it grown special handling that works around
the concept? It had grown some. Everything found is fixed in this change; the drivers'
own before/after captures show no output change except where one was intended.

**Decision: the rule is written down.** `drivers/common/CONTRACT.md` ("Decode core
requirements") now states it: call the generated entry points themselves, never a
hand-copied generated body, never a corelib internal, never a workaround that absorbs a
generator or corelib defect; and a materialized walker prints the stored value as it is.
CLAUDE.md's gotchas point at it; two stale gotchas (the `datalen>0` empty-message guard,
the Rust second-pass) are replaced.

**What hid defects, now fixed.**
- The C and C++ materialized walkers normalized booleans (`v ? 1 : 0`) — exactly what
  `oracle/materialized.md` forbids, and C is the conformance anchor. Both print the raw
  stored value now. Measured: no driver stores anything but 0/1 on today's corpora, so no
  divergence was being hidden yet.
- `results/known-clusters*.txt` had an `accept:c | accept:<everyone else>` row for F-0018.
  A camp signature records who split, not the values, so that row accepted *any* future
  value split where only `c` differs. `oracle/projection.py` now names the relation —
  one camp's value is the other's with every string cut at its first NUL — and
  `oracle/cluster.py` tags such a camp `accept@nul-projection`. The rows name the tag; any
  other C-only value split is NEW again. Driver-agnostic: the tag never names `c`.
- The comparator compared every payload against the reference driver only, so when `c`
  rejected, a value split among the accepters was never reported. Payloads are now
  compared inside each verdict camp.

**Decision: an `I` line has no payload.** Only java and the Kotlin legs printed
`I <partial-hex>`; the `incomplete_value` axis was soft and fired thousands of times on a
difference that was the drivers', not the corelibs'. What an out-parameter API leaves in
its destination after `INCOMPLETE` is defined nowhere, and a value-returning API (Rust)
hands back nothing, so a payload compares API shapes. The grammar (`oracle/canonical.md`),
the comparator (a payload on `I` is a `malformed_line`, failed per line), the policy (axis
removed), `sweep_run.py` and the baselines (four benign rows deleted) follow.
`sweep_run.py` also treated `reject_class`/`limit_class` as soft although the policy made
them hard on 2026-08-16; aligned.

**Decision: a 0-byte record is decoded, not answered.** Every driver short-circuited the
empty message (CONTRACT rule 4, justified by corelib-c-cpp's old `datalen>0` assert). The
assert is gone — `feed(ctx, NULL, 0)` is the documented spelling — so the driver was
asserting the verdict instead of testing it. Rule 4 now: one empty chunk, fed once; the
one-shot path calls the generated decode with the empty input.

**Bypassed generated API, now called.**
- cpp ×4: the generated `try_decode` was never called — a hand copy (`decode_streamed`)
  ran instead, and for c-cpp the copy was not even the same construction. It is called in
  every mode now; only the chunk axes drive a stream by hand (no generated `decoder()`,
  crucible#132). `CRUCIBLE_LIMIT_MODE` (a bypass for generator#228, closed, and passing
  the same cap anyway) is gone; `CRUCIBLE_ISTREAM_TAKES_LIMITS`/`CRUCIBLE_HAS_LIMIT_EXCEEDED`
  became one `CRUCIBLE_CORELIB_CPP` for the two real API differences.
- typescript: the generated `encode()` exists and was never called (the driver rebuilt it
  and claimed it did not exist). Called now; `encode_surfaces=new,stream`.
- go: `meta` said `chunked_decode=none`, but corelib-go has had a push decoder since
  crucible#178. The replay driver runs the chunk axes now (30 configurations, every
  chunked line equal to the whole-record line), so `go` joined `run-chunked.sh` by
  construction. Decode errors map by `errors.Is` instead of all becoming `invalid_msg`.

**Upstream.** Java's unwrap of `RuntimeException` causes stays, narrowed to the one
carrier the API documents: rejections from generated visitor code reach the caller as
`UncheckedIOException` around the `SofabException`, although `IStream.feed` declares and
documents `SofabException` — filed as corelib-java#129 (corelib boundary; no schema
knowledge needed). Fixed the next morning in corelib-java#130 (merged 2026-10-14, 68bbd5a):
`feed` now throws the `SofabException` for every code, and the driver's decode-path
unwrap is gone — output unchanged over the four main corpora on five axes and in limit
mode. Generated Go has no push decoder and no caller-buffer encode, and its
encoder options are unexported — filed as generator#747; the Go driver decodes the chunk
axes through the generated `Probe__DecodeFrom` and restates the push construction (scrub
only) and `WithMaxDepth` (encode-fail/stream) with that issue cited. Generated Java
`encode()`/`decode()` wrap the `SofabException` in a bare `RuntimeException` — filed as
generator#748; the driver's encode-path unwrap cites it.

**Decision: Crucible does not grep generated code.** `scripts/check-encode-bounds.py`
regex-modelled where each backend places its encode guards (573 lines, with a self-test of
its own model) and `check-family-copies.py` check 4 asserted generated code calls certain
corelib symbols (generator#587's design). Both are the generator's conformance questions,
owned by its suite; both are removed. `check-encode-bounds.py` keeps only what is
Crucible's own: no driver is built with an encode-bound opt-out switched on.

**Smaller.** Per-driver class fallbacks map an unknown error to `other`, never
`invalid_msg` (java, kotlin, python, go, typescript). Dead coverage placeholders deleted
(`ts/fuzz.ts`, `dart/fuzz.dart`, `zig/fuzz.zig`; python's atheris install); `meta`
`framework=none` where no entry point exists (also cpp and rust, which claimed one).
`scripts/fuzz.sh` builds the C pacemaker with the replay driver's corelib configuration
(strict UTF-8 was missing). C: old-sofabgen naming shims removed, silent byte drops on the
encode and scrub paths now fail loudly, unreachable "guess the length" walker fallbacks
fail loudly. Zig: driver allocation failure no longer prints as a corelib `buffer_full`;
the scrub axis runs (the "zig borrows" claim in the docs was stale). Rust: the `limit`
feature is a `--cfg` instead of an edit to the generated `Cargo.toml`. Kotlin: dead
unwrap, silent unknown-union-tag skip. Catch-alls no longer swallow VM errors: kotlin,
dart, csharp, typescript and python let a stack overflow / out-of-memory surface as a
crash instead of printing `R other`. Stale comments across all drivers.

**Second pass, from the closing review of this change.** `oracle/projection.py` first
compared the two trees after dropping every default leaf, which let *any* other value
split ride along as long as one string held a NUL (a lost wrapper length, a dropped
all-zero blob). It now drops nothing: the trees must be identical except that a string
the projection itself cut to "" may be absent, with a sequence left holding only such
strings. The cases — the real F-0018 shapes and those counterexamples — are pinned in
`scripts/check-oracle-verdicts.py` (catalog job). `sweep_run.py` now fails a malformed
line even when every driver prints it.

**Correction to the review itself:** it called Zig's chunked verdict a contract breach
(no `finish()`). Wrong — the generated Zig `feed` returns the `sofab.Status`, which is
exactly what CONTRACT rule 3 says to read; only the comment was off.

## 2026-10-13 — the nightly's two findings from the triage, fixed: a budget for the oracle, and a baseline for the materialized one

Both came out of the triage entry below, and neither is a wire bug — they are the harness
failing to report.

**Decision: `nightly.yml` is two jobs, because one job meant the fuzzing could spend the
oracle's budget.** `fuzz` runs the eight engines and uploads the grown corpus as
`nightly-<run_id>`; `cluster` downloads that artifact and runs both cluster steps, uploading
`nightly-clusters-<run_id>`. The split, not merely a bigger ceiling, because the failure mode
was *ordering*: the oracle ran last, so it absorbed every overrun. Three details are
deliberate. The corpus is uploaded **before** any oracle runs, so a failure in `cluster` cannot
cost the night's fuzzing. `cluster` reads the corpus from the **artifact**, not the cache — a
missing upload fails it loudly rather than quietly clustering an empty checkout. And `fuzz` no
longer ships `results/CLUSTERS.md`: shipping the checked-out copy is what made 38231657547's
artifact look like it carried a report when the cluster step had died, which cost a chunk of
this session before the log said otherwise. `fuzz` also went 120 → 150 min, since its own half
measured 117 and a cancelled job does not run `if: always()` steps either.
*Not fixed:* nothing notices a **cancellation** — `check-nightly-steps.py` is a step, so a
cancel kills it too and the run reads `cancelled`, not red. Logged in `TODO.md` as open; the
split makes it less likely, not visible.

**Decision: `materialize.sh` gets a baseline, and its conformance anchor stops depending on
the differential.** `CLUSTER=1 BASELINE=results/known-clusters-materialized.txt` routes the run
through the same `cluster.py` camp machinery `run.sh` uses, over the materialized payload. This
is what makes the pass usable over a fuzzed corpus at all: `policy.yaml`'s exceptions are keyed
to an input **file**, so a fuzzed input hitting an already-explained root cause can match none
of them — measured as 19 hard `accept_value` divergences, all one input, all F-0018. A camp
signature does not depend on which input produced it. The policy entry was **left narrow on
purpose**: widening `c-embedded-nul-string-projection` to "any input" would also excuse a C
truncation with no embedded NUL in it.
The second half is the real bug: the comparator's non-zero exit met `set -e` *before* the
C-anchor check, so the half of this oracle that catches a family-wide-wrong dump was skipped
exactly when a divergence existed. The status is captured now and the anchor always runs, with
the script exiting on the combined verdict. Verified both ways — with the baseline, 3/3
accounted over 25507 × 20 and the anchor green 0/119; against an empty baseline, `1 NEW CAMP`,
exit 1, and the anchor still ran.
`results/known-clusters-materialized.txt` is a **separate** file from `known-clusters.txt`
because the two oracles diff different payloads, so a camp explained for one is not
automatically explained for the other. On this corpus they happen to partition identically
(the same three camps), which is a fact about the corpus, not a reason to merge the files.

## 2026-10-13 (later still) — nightlies 37756595827 … 38231657547 triaged — quiet; the last one never clustered, out of wall-clock

- The five scheduled nightlies since 37599016108 (2026-10-08 … 10-12) all fuzzed, with **no
  crashes in any engine**. Four of them clustered clean (3/3 block, 1/1 union accounted, no new
  camp). The fifth, **38231657547** (10-12), was **cancelled at 2h0m45s** against
  `timeout-minutes: 120`: its probe cluster step got ~2 min and died inside the roster build, and
  the union step never started. The corpus was still uploaded, so the artifact looks ordinary —
  its `results/CLUSTERS.md` is just the checked-out repo copy, not a report. The 2026-10-08
  red-on-failed-step signal does not cover this: a cancellation kills
  `check-nightly-steps.py` too, so the run reads as `cancelled` rather than red.
- **This is a budget problem, not a corpus problem.** The eleven scheduled runs from 10-02 to
  10-11 took 101–112 min, so the headroom was 8–19 min before the JS leg joined the roster on
  10-13. In 38231657547: bootstrap 15 min, the eight fuzz engines 09:59→11:41 (102 min against a
  75 min `FUZZ_TIME` budget — the remainder is one roster rebuild per step), ~2 min left for the
  oracle. Both cluster steps run last, so the step that produces the verdict is the first thing
  lost, and every driver added widens each of those rebuilds. Written up in `TODO.md`
  (CI / infra) with the three levers; not decided here.
- Artifact 38231657547 merged into the local corpus: `interesting` 25234 → 25507,
  `interesting-union` 8577 → 9667.
- Local round at family `main` (corelib-c-cpp and corelib-java moved; both verified rebuilt
  rather than served from a stale artifact), sofabgen 0.0.0-20261012221330-63eab81867a3, 0 commits
  behind the tip: re-cluster **3/3 accounted** over 25507 and **1/1** over 9667, no new camp —
  `kotlin-js`, `rust-nostd-dyn` and `rust-nostd-h09` joined existing camps in every one, none
  alone. Chunk invariance (`--modes chunk,scrub`, `CHUNK_FEED_TIMEOUT=2400`) **0 over 25507 × 19**;
  encode invariance **0 over 25507 × 20**.
- **materialize was run on the fuzzed corpus this time, and it is the one pass that is not
  green**: 19 `accept_value` divergences over 25507 × 20 — all of them *one* input
  (`381da1befda7`) × 19 driver pairs, and all of them **F-0018**, whose C projection to the first
  NUL is legal (`policy c-embedded-nul-string-projection`). Nothing new, but it exits 1 and
  `set -e` then skips the C-anchor conformance half. Recorded in `TODO.md` (engine & oracles):
  the policy exception is keyed to one *file*, so a fuzzed input with the same root cause cannot
  match it, while `run.sh` matches camps on the signature and passes.
- `CI.md` said the nightly cron is `02:37`; `nightly.yml` has had `42 2 * * *` for a while.
  Corrected.

## 2026-10-13 (later) — the gate `kotlin-js` was still missing: the `limits` tag

Yesterday's un-quarantine put the JS leg in the blocking roster with one tag, `blocking`,
and the entry left its own loose end written down: no `limits` tag, and nobody had checked
whether Kotlin/JS qualifies for the limit roster. Checked now, and it does.

**Membership is not a property of the target.** The limit suite takes two things from a
row (`drivers/roster`): a heap profile, because a fixed-capacity one cannot represent an
unbounded field at all, and a corelib whose `Error` carries `LIMIT_EXCEEDED`, because
otherwise the driver has no way to say `L`. Both answers for Kotlin sit one level *below*
the KMP target — `LimitExceeded` is declared in corelib-kotlin-mp's `commonMain/Types.kt`,
not per target, and the generated probe is one sofabgen output with heap containers for
`jvm`, `native` and `js` alike. So no leg can qualify without the others, which is the
real reason this was never a question about Kotlin/JS: it was a question nobody asked when
the row was added with the minimum tag that made CI green.

**Measured, not assumed.** `LIMITS=8 SCHEMA=schema/probe-dyn.sofab.yaml drivers/kotlin/build.sh js`
builds clean — nothing in the JS arm needed a change, as `SCHEMA`/`LIMITS` are read before
the per-target branch. The suite then ran the full roster, now **13 rows**: arr 3×13,
str 2×13, blb 2×13, default 6×13, **0 divergences**.

And because a new row agreeing with twelve others is also what a row that answers nothing
looks like, the JS leg was read on its own: `over_arr.bin` → `L`, `over_str.bin` → `L`,
`under_*` and `at_arr_8.bin` → `A` with the decoded bytes. The verdict is really produced
there.

*Reading a single driver by hand:* write **every** record first, then read the lines —
`drivers/kotlin/build/js/driver` is Node with block-buffered stdout, so a
request/response loop that waits for each line deadlocks on the first one. That is why
`oracle/comparator.py` feeds the whole stream in one `subprocess.run` and splits the
output afterwards; it is not just convenience.

## 2026-10-12 (the actual last) — the JS leg's third blocker: a klib the compiler zip does not ship

Un-quarantining `kotlin-js` turned the seed gate red on the first try, and the crash read
like a corelib bug: it died inside `feed` → `decode` → `fastCompound`, in corelib frames,
on the first input. It is not one.

```
IrLinkageError: Can not read value from variable 'f':
  Variable uses unlinked class symbol 'org.khronos.webgl/Float32Array|null[0]'
    at fp32BitsView → arrayBegin → arrayBeginFixlen → fastFixlenArray → fastCompound → decode → feed
```

`org.khronos.webgl` left the JS stdlib in Kotlin 1.9 and lives in **kotlin-dom-api-compat**,
a Maven artifact Gradle resolves for any JS target and the compiler distribution does not
carry. Our `kotlinc-js` call — hand-rolled for the reason `drivers/java` calls `javac` —
never passed it. That was invisible until today: `Seq.fp32BitsView` (corelib-kotlin-mp#56)
is the corelib's first use of the package, and it is *how* the G-0046 fix keeps an fp32
array's signalling NaN on a target whose `Float` is a double. So the fix for one blocker
uncovered the next.

**What made it look like someone else's bug** is Kotlin 2.x's partial linkage: an
unresolved symbol is not a link error, it is deferred to **run time**. The driver decodes
happily until the first fp32 array, then throws from inside the corelib. The image fetches
the klib now (same version as `KOTLIN_VERSION`) and `build.sh` refuses to build without
it, naming it.

**Debugged locally, which took installing the matching compiler** (2.4.21) into this
container — the CI-only route would have been a diagnostic step pushed to the branch and
a 45-minute round trip per question. Worth recording as the general shape: a leg that only
CI can build is a leg nobody can debug.

Green afterwards, 20 drivers: seeds, regression (265), conformance, structured (119),
materialize (0 divergences, C anchor still 0/119 against the reference), encode invariance
(`kotlin-js` 119 × 9 configs), chunk invariance, and destination failure at 1/16/64 bytes.
The materialize result is the end-to-end proof for G-0046: `043_f32_snan.bin` and
`083_arr_fp32_nan_bits.bin` now agree with the family on the JS leg, which is where they
did not.

## 2026-10-13 — `kotlin-js` is in the gates: three blockers, closed in sequence

The row carries `blocking` from today, and the sequence is worth keeping because each
blocker was only visible once the one in front of it was gone:

1. **G-0046** — the generated Kotlin visitor took an fp32 as a widened `Float`, so
   Kotlin/JS quieted a signaling NaN. Fixed upstream by generator#716 (2026-10-07), plus
   this repo's half: the materialized walker reading the raw-bits channel.
2. **crucible#244** — the image's `kotlinc` was older than the Kotlin the corelib builds
   its klibs with, which an older `kotlinc` ignores *silently*. Fixed by the Dockerfile's
   2.4.21 pin, with `check-kotlin-version.py` asserting the relationship from now on.
3. **crucible#247** — the compiler distribution does not ship `kotlin-dom-api-compat`,
   which holds the `org.khronos.webgl` that the corelib's `Seq.fp32BitsView` needs. That
   helper is *how* (1) was fixed, so (3) existed only because (1) had been: the fix for
   one blocker created the next. Kotlin's partial linkage deferred the unresolved symbol
   to run time, so it arrived looking like a corelib bug, in corelib frames.

And the lift itself needed its own merge: the CI image is only rebuilt after a Dockerfile
change reaches main, so a PR that both adds the klib and un-quarantines the row cannot
pass its own CI. Twice in two days the same shape — crucible#244 had it one level up — and
both times the honest move was to split rather than to find a way around the gate.

Green on all seven gates, 20 drivers: seeds, regression (265), conformance, structured
(119), materialize (0 divergences, C anchor still 0/119 against the independent
reference), encode invariance (`kotlin-js` 119 × 9 configs), chunk invariance, destination
failure at 1/16/64 bytes.

## 2026-10-12 (last, really) — `kotlin-js` verified, and still quarantined for one more merge

Both blockers closed within the day, and a third surfaced behind them (the next entry). The
leg is green on all seven gates locally — 20 drivers — but the row keeps its quarantine for
one more change: lifting it needs a CI image carrying `kotlin-dom-api-compat.klib`, and
that image is only built after the Dockerfile change reaches main. Un-quarantining in the
same PR that makes the leg buildable cannot pass its own CI, which is the same sequencing
crucible#244 had one level up. What follows applies to the state after that merge: G-0046 by generator#716 plus this repo's half of it (the
materialized walker reading the raw-bits channel), and crucible#244 by the Dockerfile's
2.4.21 pin — `image.yml` rebuilt `crucible-ci:latest` on the merge, as it does for any
Dockerfile change, so CI's compiler now matches the Kotlin the corelib's klibs are built
with.

**Verified in CI, not here, and that is a property of the change rather than a shortcut.**
This container is older than the corelib's Kotlin, so `build.sh js` exits 3 by the
pre-flight added with crucible#244 — and with the row un-quarantined that aborts the roster
build rather than one leg, which is worth knowing before someone wonders why every gate
stopped working locally. The fix is to rebuild the devcontainer from the Dockerfile
(crucible#217, which is exactly about the image a developer gets rather than the one CI
gets); the fallback is `ROSTER_TAG=` with a hand-picked subset.

What stays open on the leg: no `limits` tag. The `limits` rows are the heap profiles whose
corelib reports LIMIT_EXCEEDED, and whether Kotlin/JS qualifies has not been looked at.

## 2026-10-12 (last) — crucible#244: the silent half of the Kotlin toolchain, asserted

The JS leg could not be built because the image's `kotlinc` (2.4.10) is older than the
Kotlin that builds the corelib's klibs (2.4.21). Three things came out of looking at it.

**The Dockerfile was already ahead of the image.** It pinned 2.4.20 — bumped on 2026-10-02
when the JS leg was wired — and the running container still carries 2.4.10, so the image
was never rebuilt for that change. It rebuilds on a push to **main** that touches
`.devcontainer/Dockerfile` (image.yml), which is also what will carry this one: both pins
(the standalone compiler and the Kotlin/Native prebuilt) now say 2.4.21, the corelib's
current version.

**Decision: assert the relationship rather than comment it.** The Dockerfile already told
a reader to "keep the version in step with the `kotlin("multiplatform")` version in that
repo's build.gradle.kts" — and that side moves on its own, because Renovate bumps the
corelib whenever Kotlin releases. `scripts/check-kotlin-version.py` compares both numbers,
and splits the question by what a PR can actually fix: the **Dockerfile** pin is hard (the
sync point this repo owns, reviewable in the diff), the **running image** is reported. The
image lags the Dockerfile by one merge by construction, so failing on it would make the
fix unmergeable — the one case where "report, don't fail" is structural rather than a
deferral. Wired into the differential job after bootstrap, since it needs `vendor/`.

**And the per-build half, where it bites.** `drivers/kotlin/build.sh`'s js arm pre-flights
the same comparison and exits 3 — the contract's "cannot operate at this configuration" —
naming both numbers, instead of letting the first compile step write nothing and the
second fail with `No module with …/driver.klib found`. Two failure directions, and only
one of them was ever loud: a newer compiler than the library fails on metadata version, an
older one ignores the klib **without a word**. The jvm leg hides the whole problem, because
its corelib artifact is a jar.

`kotlin-js` stays quarantined until an image carrying 2.4.21 exists and a run proves the
leg builds; that is a follow-up to this change, not part of it.

## 2026-10-12 (later still) — G-0046 is fixed upstream too; what blocks `kotlin-js` now is the toolchain

generator#670 closed on 2026-10-07 via generator#716 (with corelib-kotlin-mp#56 under it)
and nothing here had noticed: the finding still read 🔴 and `kotlin-js` was still
quarantined five days later, with its quarantine naming a condition that had already been
met. Worth saying plainly, because the gap was not in a gate — it was that nobody asked.

**What the fix required on this side.** The Kotlin materialized walker had the defect's
premise written into it as a type note: "a real Kotlin Float, so `Float.toRawBits()` is
the exact wire pattern … and no `<field>Fp32Bits` companion channel is involved." True on
JVM and Native, false on Kotlin/JS — where a `Float` **is** a JS number — and it named the
very channel generator#716 then introduced. `drivers/kotlin/materialize_gen.py` now reads
it: a scalar passes `<expr>Fp32Bits`, an array reads `Seq.fp32BitsView(FloatArray):
IntArray?` once per container and indexes it, both `null` where neither is needed so the
other two legs keep `toRawBits()` as the fallback rather than as an exception. Materialize
is 119 × 19 drivers 0 divergences with the C anchor still 0/119 against the reference, so
the fallback is exact where it is taken.

**Decision: the quarantine stays, under a new name.** Lifting it was the point of the
exercise and it does not build: the image's `kotlinc-js` is **2.4.10** while
corelib-kotlin-mp builds its JS klib with **2.4.21** since its Renovate bump this morning,
and an older kotlinc-js ignores a newer klib *without a word* — which
`drivers/kotlin/build.sh`'s own comment predicted, and which surfaces two steps later as
"No module with …/driver.klib found". The Kotlin/Native distributions carry no JS
front-end, so there is nothing newer to point at locally; the JVM leg is unaffected
because its corelib artifact is a jar. Filed as **crucible#244**.

**And `driver-audit.sh` had to learn what a quarantine may name.** Its rule is that a
quarantine names the finding justifying it, so it can be lifted the day that finding
closes. Here the finding closed and the exclusion remained for an unrelated reason —
naming G-0046 anyway, to satisfy the grep, would have been exactly the silent exclusion
the rule exists to prevent. It accepts a tracked issue (`crucible#NNN`) as well now, and
the roster names crucible#244.

**One more thing fell out of it.** `build.sh`'s native arm resolved its compiler with
`find … | head -1` over the konan installs, and with two of them present (2.4.10 and
2.4.21, Gradle provisions one per Kotlin version it is asked for) it picked **2.4.10** to
read a 2.4.21 klib. That worked, by luck — and it is the same class of bug as the JS one,
one step less visible. It takes the newest now (`sort -V | tail -1`).

## 2026-10-12 (later still) — G-0047 fixed upstream within the session; the workaround is gone

generator#736 was filed at 14:1x and closed at 16:39, in `05176bb8` ("fix(cpp): encode()
and encodeTo() report a refusal") — about two and a half hours. The fix is the shape the
issue pointed at, Rust's generator#673 one: both entry points return `sofab::Error` and
are `[[nodiscard]]`, `encode(std::vector<std::uint8_t>&)` and `encodeTo(dst, cap, used)`.
It cites a clause the issue did not (CORELIB_PLAN §5.1.2: "a one-shot helper that ignores
that report is non-conformant") and adds a conformance check asserting, in all four
profiles, that a refusal and the all-default message agree on their bytes and differ in
their status.

**So the workaround came out the same day it went in.** `drivers/cpp/driver.cpp` no longer
re-runs `serialize()` to find out whether an empty answer was a refusal; it reads the
status the call returns. The `[[nodiscard]]` also means a regression to the old shape stops
compiling rather than going quiet — which is how CI found the API change in the first
place: the differential job bootstraps the newest green sofabgen, and the driver no longer
built against it.

Two things are worth keeping from the workaround's short life. It was first written reading
the `Result` that `serialize` **returns**, which is not the accumulated verdict: the
generated body discards its intermediate Results and hands back the last write's, so a
two-byte destination answered `code() == None` while the stream was already not ok. The
stream's own `ok()`/`error()` is the status — which is what the `stream` arm still reads,
and what `encode()`/`encodeTo()` always read internally. And the defect that exposed it was
caught by `scripts/run-encode-fail.sh` on its first run, by the gate written to make the
`E` verdict happen at all. G-0047 is ✅ and its guard is that gate.

## 2026-10-12 (later) — the two limits the encode-bound work left behind, closed

The `E` verdict and the arming check landed with four limits written down (ARCHITECTURE,
and the STATUS-LOG entry below). Two of them were worth closing, and this is them. The
other two stay: the per-field literal check cannot prove a bound is *right* — only that it
is one of that field's own numbers — and that gap is the generator conformance suite's, not
ours; and a `heapless` profile pair still covers one major each, which is a roster cost
rather than a hole.

**The `E` verdict had never actually run.** It reports a decode that accepted a value its
own encoder then refused, and reaching that from the wire takes a decoder bug: every value
a driver re-encodes came out of its own decoder and is in-bounds by construction. So the
mapping in all eleven driver sources was unexercised — not by a gate, not by a nightly,
not once. Written that way it is the failure mode this repo keeps naming: a check nothing
runs.

**Decision: make the destination fail, not the value.** `SOFAB_ENCODE_FAIL=n`
(drivers/common/CONTRACT.md) has a driver re-encode into an n-byte buffer with **no sink**
behind it. Every port has that one shape, and the refusal then comes from the **corelib** —
§6.3's `BufferFull` — rather than from an exception the driver threw at itself. A failing
*sink* was the first design and was dropped: three ports cannot report one at all (C's
flush callback returns `void`, C++'s is a `void` `std::function` on a `noexcept` stream,
Rust's `Flush::flush` returns `()`), so it would have covered eight ports with eight
shapes and a class that differed per shape.

**And it is differential, which no other encode-side axis is.** The family is
byte-canonical: one value has one encoding, so it has one length. With the same `n` every
implementation must refuse the *same* records and re-encode the rest byte-identically — so
the gate is the ordinary comparator (`scripts/run-encode-fail.sh`), with
`--allow-encode-refused` to say that here an `E` is the expected answer rather than a
contradiction to fail on per line.

**It found two defects on its first run, both in this harness, and that is the point.**
The C++ driver was reading the `Result` that `serialize` returns instead of the stream's
sticky status — the generated body discards its intermediate Results (`(void)_os.write(…)`)
and hands back the last write's, which is exactly why `encode()`/`encodeTo()` read
`_os.ok()`; measured, a two-byte destination answered `code() == None` while the stream was
already not ok. And the Python driver sliced its buffer with `e.bytes_used` where the
generated code calls `e.bytes_used()`, so a message that encodes perfectly well came back
as `E other`. Both were invisible until something made the path run.

Green afterwards: destinations of 1, 16 and 64 bytes over `corpus/seeds` and
`corpus/structured`, 19 drivers, **0 divergences** — including the 1-byte run, where a
refusal and the all-default message (whose wire form is genuinely zero bytes, §2) would
collide if a driver confused them, which is G-0047's shape exactly.

**The arming check now asks whether a guard guards the right number.** Phase 1 asked
whether a guard exists; a guard comparing `str` (maxlen 32) against 31, or against 4 —
`bytes_field`'s bound on the wrong field — passed it. Phase 2 reads the schema and asserts
that **every literal a comparison on a schema field is made against is one of that
field's own declared numbers**: its `maxlen`, its `count`, its element bounds, the min/max
of its declared width, its field id, and 0/1. Two tiers, because not every comparison can
be attributed: the left operand names a field, or it falls back to the union of every
field's numbers. 1 183 comparisons across the 19 profiles, 0 unexplained.

Deliberately narrow, and the wide version is upstream's: to know a backend refuses the
right *values* you have to run it, per backend and per variant, which is
`tests/conformance/lib/check_encode_bounds.py`. What this adds is the one question that is
cheap here and that a guard **count** can never answer.

It carries its own self-test, for the same reason the oracle check does: the planted cases
(a literal that is no bound at all, another field's bound on the wrong field, an
off-by-one count, a wrong bound riding a call argument) must each be caught, and a field's
own bound must pass. The self-test carries its **own** three-field schema model, which it
did not at first: written against the live one it passed on `probe` and failed on every
other schema, because `str`, `bytes_field` and `string_array` are probe's fields and their
bounds are probe's numbers — CI found that on the cross-encode gate's union pass. A
self-test that depends on the subject under test is not one. And it needed
two fixes before it was trustworthy — the walker missed `oneof` and `$defs`, so every width
comparison in the deep union schema read as belonging to no field (the deep union gate is
where that showed), and a type parameter (`heapless::String<8>`, `InlineVector<T, 5>`)
parsed as a comparison until the literal was required not to be followed by `>`. The
"this tree was built from another schema" guard also had to move from the comparisons to
the **files**: whether a comparison happens to name a field is a property of the backend's
idiom — the C# tree for a union schema does its width checks on locals and attributes
nothing while naming every field elsewhere — so "no comparison named a field" was skipping
two profiles that were perfectly checkable.

**`check-family-copies` learned the two new Rust rows.** Its full half — the one that needs
built drivers — requires every roster entry to declare which corelib layer its generated
code must reach, and the rows added earlier today had no entry. CI caught it after a local
run of only the `--static` half: exactly the "roster entry that quietly does less" that
check exists for, and a reminder that running a gate's cheap half is not running the gate.

## 2026-10-12 — the family moved to encode-side bound refusal (generator#656); the harness got a fifth verdict for it

Pulled every corelib to `origin/main` and sofabgen to the generator's tip (CI run 38231570981,
`0.0.0-20261012094159-af99e570da92`, 36 commits). Eleven of the twelve corelibs moved; the
delta is dominated by **one** change, and it is an API change that reaches into every driver
here.

**What changed upstream.** generator#656: a value past its own declared bound — a
`string`/`blob` over `maxlen`, an array over `count`, an integer/enum/bitfield outside its
declared width — is **refused at encode** with CORELIB_PLAN §6.3's `InvalidArgument`, written
nowhere and clamped nowhere (generator `docs/ARCHITECTURE.md` §9.6.1). Before it, every backend
either wrote such a value unchecked (and its own decoder then rejected what it had written),
silently clamped it, or refused only because the *whole message* overflowed `MAX_SIZE` — an
accident that a single over-bound value in a small message slips past. The corelibs grew the
argument-taking halves it needs (`writeString(id, s, maxlen)` in java/kotlin/cs/ts,
`write_*_bounded` + width-typed writers in py, `RejectArgument` in go, `rejectArgument` in both
C++ corelibs, `write{Unsigned,Signed}ArrayInRange` in dart, a descriptor-driven refusal in C),
which is §6.2.1's "a limit is passed, never held" applied to the encode side. The rest of the
delta is small: #718 (python hands values to the writer uncoerced — an `int()` wrapper was
truncating a float instead of refusing it), #719/#720 (reserved name, refusal text names the
row), #721 (a conformance cell), #727/#729 (rust heapless 0.9 as an option, serde/alloc on
no_std).

**Decision: a refused re-encode is its own verdict, `E <class>`, not a reject class.** Every
driver re-encodes on every accepted record, so #656 handed all of them a branch that used to be
unreachable — and all eleven mapped it into a *decode* verdict: ten to `R other` or to whatever
class the exception carried, and the C++ driver could not see it at all. `R` says the input was
malformed, which is the opposite of what the decode had just reported, and the two facts are
about opposite halves of one stack. So `oracle/canonical.md` grew a fifth verdict, for the same
reason `L` is not `R`.

Three consequences, each deliberate:

- **An `E` fails the run per line, whatever the others answered** — the mechanism the abolished
  `usage` class already used. An `E` is one implementation contradicting itself (its decoder
  admitted a value past a schema bound, or its encode guard refuses one within it), so every
  driver agreeing would mean the family shares the defect, and unanimity is what green looks
  like everywhere else. `encode_class` compares the class on mutual `E`; it is the smaller half.
- **On the `INCOMPLETE` path a refused re-encode drops the payload, never the verdict.** `I` is a
  decode fact and hard; its hex is soft and optional. Java and Kotlin used to answer `R` there,
  which would have let an encode failure perform exactly the `I`-into-`R` collapse F-0001 exists
  to catch. Java is the only driver that emits `I <hex>` at all, so it was the only one where it
  could fire.
- **Three bypasses found while wiring it, each a place a fact was being discarded rather than
  mapped:** the TypeScript driver never guarded the re-encode at all, so a refusal would have
  escaped `canonical()` and killed the process (a crashed driver, and every line after it lost);
  the Zig driver's streaming arm read `catch break :blk error.BufferFull`, relabelling a refusal
  as a full buffer before the `R other` even happened; and `drivers/python/driver.py`'s class
  table still keyed on `SofaRangeError`, which corelib-py has made an **alias** of
  `SofaArgumentError` — so `type(e).__name__` could no longer spell it and an `argument` was
  being reported as `invalid_msg`. That is the second time a stale alias row went unnoticed
  there (`SofaStateError` was the first), and the fix is the same: match the class, not the name
  it used to have.

**G-0047 — the generated C++ `encode()`/`encodeTo()` cannot report a refusal.** Both answer "no
bytes", which is also the all-default message, whose wire form is genuinely empty; the generated
doc comment sends the caller to `encodeTo()` to tell them apart and `encodeTo()` returns 0 in
both cases. Measured in a 25-line isolate against the probe's own header
(`findings/G-0047-*/isolate.cpp`). Attribution is **generator** (the C++ backend), not
`corelib-cpp`: the corelib's `OStreamImpl::Result` carries `ok()`/`code()` and the generated
`serialize()` returns it — the two generated entry points read that status and throw it away.
It is the exact twin of generator#673, which made the Rust `encode()` fallible, and the sequel
to generator#322: that issue found `encode()` ignoring `os.ok()` altogether and its fix — `if
(!os.ok()) { return {}; }` — was unambiguous under its own premise, because on a bounded schema
the only remaining errors were caller mistakes unreachable through the generated setters. #656
added one that is reachable, and the backend's comment above that check still enumerates the old
two. Filed as **generator#736**. Until it is fixed the C++ driver runs `serialize()` once more on
a stream it owns, and only when the surface under test came back empty, so the three surfaces the
encode gate compares stay the ones actually called.

**Decision: the encode guards are asserted statically, not by a vector.** A refusal is reachable
from the wire only through a decoder bug, so no corpus can demonstrate that a profile still has
its guards, and a profile whose guards silently stopped being generated looks exactly like one
that has nothing to refuse — the `cpp` and `cpp-c-cpp-dyn` profiles generate 19
`rejectArgument()` calls each while `cpp-fixed` and `cpp-c-cpp` generate none *by contract*,
which is the same 13-vs-0 shape that pinned F-0013's residual. `scripts/check-encode-bounds.py`
holds each profile to the mechanism generator §9.6.1 assigns it, in both directions, asserts C's
corelib-side refusal at its source (an absence in generated code alone would also be satisfied
by nobody checking), and asserts no opt-out is compiled in — Crucible compares implementations
as a user gets them, so `SOFAB_DISABLE_ENCODE_BOUNDS` or the `disable_encode_bounds` cargo
feature would make one profile quietly more permissive than the rest. It runs inside `run.sh`,
right after the build, where the generated code is on disk.

**Decision: `rs-no-std` is now in the roster twice, once per heapless major.**
generator#727 made the heapless major a config option (`heapless: "0.8" | "0.9"`, default
0.8), because a `heapless::Vec` from 0.8 and one from 0.9 are different types and a project
on 0.9 would otherwise copy every value across. For Crucible that is not a packaging detail:
with `allow_dynamic: false` a schema-bounded field **is** a `heapless::String<N>` /
`Vec<T, N>`, so heapless is the entire bound mechanism of that profile — it refuses an
over-bound value at encode (which is why §9.6.1 emits no generated guard there) and fills a
bounded array at decode. Two majors are two implementations of that under one generated API,
and the generated source is byte-identical between them, so a divergence between the rows can
only come from the container. That is the argument the four C++ rows and the two Python
engines already rest on. `drivers/rust/build.sh rs-no-std-h09` + one roster row;
rustc here is 1.98, above heapless 0.9's 1.87 minimum, which the generated `Cargo.toml`
declares so an older toolchain is refused by cargo rather than failing inside the crate.

**The arming check's own first red run is worth recording**, because it failed for two
reasons that have nothing to do with the family. Run against `probe-union` (sweep.sh's union
pass) it reported `go` as having **no** guard and java/kotlin as **not built**: the paths were
a hand-listed file set, and which files sofabgen emits depends on the schema's shape — Go's
guards for a union live in `sofab_types.go`, not in `probe.go`, and `probe-union` has no
`Probe_Nested` at all. The paths are globs over the generated tree now, with the drivers' own
files (`main.rs`, the materialize walkers, `Driver.cs`) excluded, since those name the very
error values the patterns look for. The second reason was the expectation itself: §9.6.1 emits
a width guard only where the storage is wider than the declared width, so on the **unbounded**
`probe-dyn` that limit mode uses, zero guards in go / rust / cpp / csharp / zig is the correct
answer. The check now reads the same `SCHEMA` the build scripts read and conditions each
profile on the bound kinds that schema actually declares. (The C row also had to become
code-shaped: the generated C header *names* `SOFAB_RET_E_ARGUMENT` in a per-field doc comment,
which is the corelib's refusal being documented, not a guard being emitted.) A gate that goes
red for a reason outside the thing it guards is worse than no gate, and this one did it on its
first non-default schema.

**Two holes in that check, closed the same day they were named.** (1) A `by contract` row
asserted only that a profile emits *no* generated guard — which a corelib that stopped
checking would satisfy just as well. The mechanism is now asserted where it lives:
`corelib-cpp`'s `FixedString` / `InlineVector` clamps and its `utf8Prefix` boundary rule,
the `c-cpp` wrapper's equivalents, Zig's `FixedArray.set`, C's descriptor-driven refusal,
and heapless under the two static Rust rows. Signature-based, with
`check-family-copies.py`'s caveat: an upstream rename turns it red and §9.6.1 has to be
re-read, which is the intended outcome rather than a silent pass. (2) The **only
encode-bound opt-out in the family** — the `disable_encode_bounds` cargo feature — belongs
to `rs-no-std` with `allow_dynamic: true`, and Crucible did not build that profile at all.
An opt-out nothing builds is one nobody can notice being switched on, so it is a fourth
Rust roster row now (`rust-nostd-dyn`): its fields are `alloc::String` / `Vec`, nothing
refuses on assignment, and §9.6.1 emits 25 real guards behind that `#[cfg(not(feature =
…))]`. The check asserts both halves, and tells *declaring* the feature (what the generated
Cargo.toml does, off by default — the state we want) apart from *enabling* it.

**And the oracle itself is now exercised.** `scripts/check-oracle-verdicts.py` drives the
comparator with stub drivers emitting chosen canonical lines, because `E` has no input that
produces one and neither do the per-line checks: a verdict whose handling nothing exercises is
decoration. Eight cases, driver-free, in the `catalog` job.

**Measured after the change**, family `main`, sofabgen af99e570da92, 18 drivers (the new
heapless-0.9 row included): `corpus/seeds` 7 inputs 0 divergences; `corpus/regression` 265
inputs 0 divergences (24 warnings, 16 allowed — the standing `incomplete_value` and F-0018
entries); `corpus/conformance` 8 inputs 0; `corpus/structured` 119 inputs 0; encode
invariance 119 inputs × 5–9 configs per driver, **0 mismatches** — so the C++ driver's extra
`serialize` pass changes no surface's bytes; chunk invariance (`--modes chunk`) 0 over the 17
chunked-capable rows; materialize 119 × 18 drivers 0 divergences with the C anchor still
0/119 against the independent reference. `rust-nostd-h09` agrees with the other seventeen
everywhere it runs. The full blocking suite is green behind it: union 11 × 18 drivers 0;
deep union, sweep (12 probe axes + the 8 union ones, 1562 vectors) 0 divergences and 0
conformance failures; limit mode 0 over the 12 heap rows. **Zero `E` lines anywhere**, which
is what the verdict should report today: every value this family accepts, it re-encodes.

**What was deliberately not built.** The encode-bound *cells* — a value filled past its bound
through the generated setters, per backend, per variant, with the clamping containers' expected
output — already exist upstream as `tests/conformance/lib/check_encode_bounds.py`, and
duplicating them here would mean a second place to keep in step with §9.6.1. Crucible's half is
the one that suite structurally cannot see: the **asymmetry** between one implementation's two
directions.

## 2026-10-08 — nightlies 37189912266 … 37599016108 triaged — quiet; three of them never clustered

- The four scheduled nightlies since 36992410554 (2026-10-04 … 10-07) all fuzzed: no crashes in
  any engine. Only 37189912266 (10-04) clustered (3/3 block, 1/1 union accounted). In 37290985130,
  37442590999 and 37599016108 both cluster steps died in the roster build — `drivers/rust` did not
  compile against sofabgen after generator#673 (fixed 2026-10-07, after the last of them) — and
  the job stayed green because the steps are `continue-on-error`. That is the third time a
  non-blocking nightly step stopped contributing without a signal (the Go engines 2026-08-14…18
  and 2026-10-01 were the others).
- **Decision: a failed non-blocking nightly step now turns the run red.** Each `continue-on-error`
  step carries an `id`; the last step (`scripts/check-nightly-steps.py`, after the artifact
  upload) reads `steps.<id>.outcome` and reports every failure as an annotation, a summary row
  and a red run. Red rather than a printed list, because the annotations were already there
  (`Process completed with exit code 101`) and nobody saw them for three nights; a red scheduled
  run sends a notification. It also goes red on an unexplained cluster camp, which is the signal
  the cluster steps exist for. `check-nightly-steps.py --lint` in replay.yml's `catalog` job keeps
  a new non-blocking step from being added without an `id`.
- Artifact 37599016108 (cumulative) merged into the local corpus: `interesting` 24881 → 25234,
  `interesting-union` 5422 → 8577.
- Local round at family `main`, sofabgen cb894c1 (installed as the CI binary — the push-run pick
  from 2026-10-07): re-cluster 3/3 + 1/1 accounted, no new camp; chunk invariance
  (`--modes chunk,scrub`, `CHUNK_FEED_TIMEOUT=2400`) 0 over 25234 × 16; encode invariance 0 over
  25234 × 17. materialize was not re-run on the fuzzed corpus (0/119 on `corpus/structured` in the
  2026-10-07 full suite).

## 2026-10-07 — the Rust driver follows sofabgen's fallible `encode()` (generator#673)

- Re-bootstrap on `main` (sofabgen built from source at generator@cb894c1: the newest green
  run was a scheduled one without a binary, and the release fallback v0.24.1 predates the
  2026-10-01 build). generator@44e6c23 (generator#673) made the Rust backend's `encode()`
  return `Result` instead of truncating an over-bound value, so `drivers/rust/driver.rs` no
  longer compiled on either corelib.
- `encode_via` now returns the error, from `encode()` and from the `serialize()` the flush
  surface calls (whose `Result` was dropped before); the accept path reports it as
  `R <class>`, per `oracle/canonical.md`'s rule for an encode failing after a decode.
  `run.sh` and `materialize.sh` green, 17 drivers.
- **The sofabgen pick prefers a push run.** For one commit, `scripts/sofabgen_pick.py` took
  the newest green run — at cb894c1 that was the nightly `schedule` run, which attaches no
  `sofabgen-<os>-<arch>` binary, so every bootstrap (CI included) fell back to v0.24.1 and the
  Go driver no longer compiled against the old type names. The pick now takes the newest green
  `push` run of the commit when there is one; `check-sofabgen-pick.py` covers both cases.

## 2026-10-02 — the Kotlin/JS leg is wired (crucible#213), and finds G-0046 at once

- `drivers/kotlin/build.sh js` + `io_js.kt` build the driver for corelib-kotlin-mp's `js(IR)` target
  and run it on Node. Registered as `kotlin-js`, **quarantined** (no `blocking` tag): across
  `corpus/structured`, `conformance`, `seeds`, `regression` and the 24 881-input grown corpus the
  only divergences it adds are two fp32 signaling-NaN inputs, both oracles. Filed as **G-0046**
  (generated code: it consumes `fp32(Float)` where the corelib offers `fp32Bits`). Un-quarantine
  when the generator fix lands. Not run on this leg yet: the chunked / encode-invariance axes and
  the limit suite (no `limits` tag).
- Two things that cost time and are now in `build.sh`: kotlinc-js resolves the corelib only from
  the packed `jsJar` klib (the unpacked `compileKotlinJs` directory is ignored without a word —
  the package just comes up empty), and 2.4.20's `kotlinc-js` compiles sources to a klib and links
  JS only through a second `-Xinclude` pass.
- **Decision: the image's `kotlinc` moves 2.4.10 → 2.4.20.** The Dockerfile's own comment says to
  keep it in step with `kotlin("multiplatform")` in corelib-kotlin-mp, which went to 2.4.20; the
  mismatch was invisible on the JVM leg (a jar) but kotlinc-js silently ignores a klib, and
  rejects a stdlib klib, built by a different compiler. **Unverified in the image**: the Dockerfile
  edit was checked only by running all three legs with a standalone 2.4.20 `kotlinc` locally; the
  image has to be rebuilt (`image.yml`) to confirm.
- Two gates assumed every roster row is built, which a quarantined driver breaks; both are fixed
  in this change. `scripts/check-family-copies.py` skips (with a note) a quarantined driver whose
  generated code is not there, and `run-chunked.sh` / `run-encode.sh` now pass the gate tag to
  `roster.sh caps` (as `run.sh` does) — before, the union-deep suite's chunk and encode passes
  failed with `unknown driver(s): kotlin-js`, because the capability list was not filtered by tag
  while the driver table was.
- crucible#213 stays open: `linuxArm64` is deliberately not done (a cross-compile on an x86
  runner tests nothing — wait for an arm64 runner). crucible#214 (native coverage front-end) is
  untouched: it is the shared zig/dart/kotlin C-interop-to-libFuzzer question, a design task, not a
  wiring one.

## 2026-10-02 — bootstrap waits for the generator's CI instead of aborting at once

- crucible#236's `differential` job died in the bootstrap: generator@main's newest commit had a
  CI run in progress, and the bootstrap's rule (abort rather than install an older build) fired
  on a coincidence of timing. The re-run, once that run had finished, got past it.
- **Decision: wait, bounded.** `scripts/bootstrap.sh` now asks `sofabgen_pick.py` again every
  `SOFABGEN_WAIT_POLL` seconds (30) for up to `SOFABGEN_WAIT_MIN` minutes (15; `0` restores the
  old abort-at-once) while the tip is `RUNNING` or `FRESH`. The generator's CI takes 4-9 minutes.
  The rule itself is unchanged: what happens once the run is done is still the pick's decision,
  and a wait that runs out aborts with the same message — never a silent older build.
  The wait loop was tested in isolation against a stub pick (running twice then OK; running with
  `WAIT_MIN=0`; OK at once); the end-to-end path was not exercised against the real API.


## 2026-10-02 — nightly 36992410554 triaged — quiet, confirmed by a full local round

- Nightly 36992410554 (dispatched on the Go fuzz-harness fix) is the first run since the sofabgen
  rename with every engine fuzzing: the four Go engines compile again and harvested 3 + 4 (block)
  and 421 + 240 (union) inputs. No crashes; both cluster steps accounted for every camp (3/3 block,
  1/1 union). The scheduled 36987082797 ran before the fix landed and shows the same four Go
  compile failures as 36979164106.
- The three artifacts (36979164106, 36987082797, 36992410554) were merged into the local corpus:
  `interesting` 24440 → 24881, `interesting-union` 0 → 5422.
- Local round at family `main`, sofabgen `46154138` (newer than the nightly's): re-cluster
  3/3 + 1/1 accounted, no new camp; materialize 0/119; encode invariance 0 over 24881 × 17;
  chunk invariance (`--modes chunk,scrub`) 0 over 24881 × 16. The chunk pass again died on
  `py-pure` at the default `CHUNK_FEED_TIMEOUT=120` and completed at 2400.

## 2026-10-02 — the nightly's Go fuzz engines were compiling against the old generated names

- Nightly 36842488556 (2026-10-01) died in the build before fuzzing: `fuzz.sh` still named
  `probe.c`, which the renamed sofabgen output no longer has. Already fixed by the 2026-10-01
  adaptation; the re-run 36979164106 fuzzed, and both cluster steps accounted for every camp.
- That re-run still had four red steps: all four Go engines (`FuzzProbe`/`FuzzProbeStream`, block
  and union schema) failed to compile, because the adaptation renamed the calls in `driver.go` but
  not in `drivers/go/fuzz_test.go` (`msg.DecodeProbe`/`msg.NewProbe`). They harvested nothing, and
  the job stayed green because those steps are `continue-on-error`. `fuzz_test.go` now calls
  `msg.Probe__Decode`/`msg.Probe__New`.

## 2026-10-01 — G-0045 found by the first union nightly, filed and resolved the same day

- Nightly 36829015200 (first run with the union steps) produced one new camp: the four C++
  drivers reject a mistyped element past a nested array's capacity (`grid`), the other 13 skip it
  (§7.3). Attribution: generated code (the bespoke element struct checks the bound before the wire
  type; the one-level `list` uses corelib `MessageSeq` and is correct). Filed as generator#627,
  fixed in `575c64bb` the same day. Write-up: G-0045.
- `sweep_union_deep` gained ten vectors for it (grid, list, names; mistyped and well-typed past the
  bound). They exposed a second manifestation the verdict-only camp had hidden: at an in-range index
  the C++ drivers materialize an empty row for a mistyped element. Both are green on `575c64bb`.
- Decision: the vectors went in live rather than held back until the fix; they were red only
  between filing and the fix and were never pushed in that state.
- The same sofabgen build also renamed generated API names (`message_probe__*` in C,
  `Probe__Decode`/`Probe__MaxSize` in Go, `Probe__Decoder` in TypeScript; generator `7960a3e8`) and
  split C output into `probe_sofab.{c,h}` + shared `sofab-defs.{c,h}` (`0c746f21`). The C, Go and TS
  drivers and `scripts/fuzz.sh` were adapted; the C driver aliases the new names so it still builds
  against older output.

## 2026-10-01 — the Go fuzz engines run on the union schema

**The gap.** The union fuzz of the previous days steered only the C pacemaker. corelib-go's own decoder had
never been steered on a union, and the Go streaming target (`FuzzProbeStream`) is the one that checks chunk
invariance — re-encode of a one-shot against a chunked decode — which is where a union's option switch across a
chunk boundary would show. Both engines were assumed probe-only because `fuzz-go.sh` regenerates the probe types.

**What it took: little.** The Go fuzz targets call only `DecodeProbe`, `NewProbe` and `Encode`, which every schema
keyed `probe` generates, so they were already schema-agnostic. `scripts/fuzz-go.sh` gained `FUZZ_SCHEMA` (exported
as `SCHEMA` for `drivers/go/build.sh`) and `FUZZ_SEEDS`. **One trap:** Go keeps its fuzz corpus in
`$GOCACHE/fuzz/<pkg>/<target>`, it accumulates across runs, and the harvest takes everything in it. A second
schema would have harvested the first one's inputs into its own corpus and been seeded with them, so a
`FUZZ_SCHEMA` run gets its own `GOCACHE` per schema (`drivers/go/.gocache-<schema>`, git-ignored). The nightly
runs both targets after the C union engines, into the same `corpus/interesting-union`.

**Local run** (deep union schema, 60 s each): block path 1 114 524 executions, 267 new inputs, PASS; streaming
path 170 new inputs, PASS, no chunk-invariance violation, no crash. The default probe run is unchanged (PASS).
Not verified: the two new nightly steps as a workflow run, and what a longer run finds — 60 s is a smoke test,
not coverage of the Go decoder.

## 2026-09-30 — the materialized oracle reaches the deep union schema (WP-02 Part B completed)

**What was open.** The previous entry stopped at `probe-union`'s five leaf options. The deep schema adds
struct, array, blob and nested-union options, a union inside a struct, `enum` and `bitfield` options, arrays
of unions and of arrays of unions, and `$defs` unions at several `default_id`s.

**What it took.** `schema.py` resolves `$ref` unions and an omitted `default_id` (the lowest option id) and
gains three kinds: `enum` and `bitfield` (their own leaf kinds, because most languages hold them as a native
type that a walker must convert) and `node_wrapper` (a wrapper array whose item is a nameless node: a union, or
another array). The C anchor needed **no change** — its descriptor walk already handled every one of them, and
the dumps of the interesting vectors read right by eye (an interior gap in an array of unions is the default
union, `[{0:s3},{2:{0:u9}},{0:s4}]`). The ten language walkers were extended by ten agents in parallel, each
held to its own walker and driver build and to three checks: the deep dump, the two earlier union dumps, the
probe gate. Two of the five generated walkers had a real bug only nesting exposed: an `_Indent` helper that
reached into the emitter's line list and crashed for a union inside a union option (Dart and Kotlin); the type
names were the hard part of the generated ones (Rust: parent type plus CamelCase field name, `$ref` unions read
back from the schema YAML; Dart: the escaped member names read from the generated `message.dart`).

**Result** (sofabgen `ba496587`): `corpus/union-deep` (238) x 17 drivers, **0 divergences**, the C anchor free
of `?`; `probe-union` (23, 11), the probe gate (119) and `corpus/regression` (261) unchanged;
`check-family-copies.py` full green. **No generator or corelib defect found** in any of the eleven generated
APIs: they agree on the held option, on the length of an array of unions and on the default element of a gap.

**`materialize.sh` is schema-aware about its reference.** The union reference is defined on gen.py's messages
(probe-union's shape), so for any other union schema the anchor-vocabulary check runs over the corpus and the
log says, in words, that agreement plus the C anchor is the whole oracle. That is a real limit: a bug every
driver shares would be invisible. A mutation shows the gate is not blind to the class: a Go walker that pads an
array of unions to `count` (the removed fill-to-N) leaves the round trip **identical** to C and differs on **175
of the 238** lines.

**Caveats.** The agents' reports (no `which`/value inconsistency anywhere) are verified only as far as the gates
above. Java and both Kotlin legs print `I <hex>` where the anchor prints `I`: the known soft `incomplete_value`
axis, which the comparator reports as a warning, not a divergence (135 warnings on the deep corpus, as on the
round-trip one). The Rust `$ref` naming is a heuristic on the generator's current scheme; a rename breaks the
build, it does not go wrong quietly. One of the agents (C++) re-delivered its identical final report more than a
dozen times; the content never changed and nothing was lost, but the task was already gone when I went to stop it.

**Still open, by design:** an independent reference for the deep schema.

## 2026-09-30 — the materialized oracle learns the union (WP-02 Part B, leaf options)

**The gap.** The TODO said the C anchor "materializes a union out of the box". That was true before
generator#608, when a union was a struct of side-by-side options. Since the tagged-union rewrite the options
share storage (a C union behind a `which` tag), so `md_value()` walking the descriptor like a struct would
print every option out of the same bytes — and the other sixteen drivers had no union node at all (the
generated walkers emitted a compile-only stub for any non-probe schema, so `materialize.sh` over a union
schema compared empty strings). The round-trip oracle cannot stand in: a stale tag re-encodes identically.

**The form.** A union is `{<held id>:<value>}` (oracle/materialized.md): one field, the held option, read
through the generated API — the tag, the variant a native `enum` holds — never by re-encoding and never by
testing every option for a non-default value. It always holds one option (`{0:u0}` fresh, `{4:u0}` for a held
`as_flag = false`). A `which` that names no option prints `{}`.

**Built.** `md_union` in the C anchor; a union reference over gen.py's messages
(`materialize.py --driver-union`, independent of any implementation); `schema.py --schema PATH` (the old
`--json` wrote to the path it was handed and always read the probe schema — while testing it I overwrote
`schema/probe-union.sofab.yaml` with the probe descriptor and restored it from git); `materialize.sh` with
`SCHEMA=<non-probe>` derives the table from that schema and exports it *before the roster build*, and the five
generators take it instead of a stub; and the union node in the walkers of go, java, ts, cs, python (runtime)
and rust, cpp (all four), zig, dart, kotlin (generated). Ten agents wrote those in parallel, one per language,
each restricted to its own walker and its own driver build; each had to match the C anchor's dumps on both
union corpora and keep the probe gate at 0/119 before handing back.

**Result** (sofabgen `ba496587`): `corpus/structured-union` (23) and `corpus/union` (11) x 17 drivers, 0
divergences, anchor == reference 23/23; the default probe gate unchanged (119 x 17) and over `corpus/regression`
(261 x 17); `check-family-copies.py` full green. `check-family-copies.py` now also requires every walker to
name the `union` kind — the probe descriptor has none, so the gate had never asked. Adding it flagged, at once,
that the reference's own `_walk` did not name it; fixed.

**Is it non-vacuous?** Mutation, on Go: the walker reports `default_id` as held whatever it is (a stale tag),
the encoder untouched. The round trip of the mutated driver is **identical** to C's (same schema); the
materialized dump differs on **19 of 23** lines. The clean walker differs on none.

**What the agents reported, unverified beyond the gates above:** no `which`/value inconsistency and no
generator or corelib defect in any of the eleven generated APIs. One caveat from the Rust walker: enum and
variant names for a *nested* struct or union are derived (parent type + CamelCase field name) and only
verified for the flat probe-union, which has no such option.

**Not done (TODO WP-02 Part B, now `[~]`).** The deep schema. `list` / `grid` (arrays of unions) need a new
descriptor kind in every walker and in the anchor's un-sized-holder emptiness test (`md_slot_empty` still
walks a union as a struct); `enum` and `bitfield` options need those kinds (no walker has them, in a union or
out of one); `$defs` / `$ref` and an omitted `default_id` need resolving in `schema.py`. The part expressible
with today's kinds (struct option, nested union, union in a struct, array and blob options) is the next step.
## 2026-09-30 — union coverage completed: bitfield/enum width, blobs, grid, `$ref` splits, MAX_DEPTH, streaming fuzz

**What was still open** (TODO "Union depth"): a bitfield option, a blob option and blob/array options
inside an array-of-unions element, an array of arrays of unions, one `$defs` union at two `default_id`s,
a union near `MAX_DEPTH`, and a union streaming fuzz.

**Added to `probe-union-deep`** (152 -> **238 vectors**: 89 `identity`, 79 `same:`, 53 `not_reject`, 17
`reject`), each expectation derived from MESSAGE_SPEC, none from an implementation:
- `choice` gains a **bitfield** option (default bit 1 = 2; declared width u8, so 255 is valid and 256 INVALID,
  nothing masked), a **blob** and a **wrapper array of blobs**; an enum at 127 (outside the values, inside
  the width: valid) and 128 (INVALID).
- the `list` element gains a **blob**, a **wrapper array of strings** and a **compact array**.
- `grid`: an **array of arrays of unions** (the last-element rule at both levels, a re-opened row and a
  re-opened grid are replaced whole).
- `refa` / `refb` / `refc`: **one `$defs` union at three sites** (`default_id` 1, 0 and omitted = lowest id).
  A backend that shares one type and ignores `default_id` gets one site wrong; the same value (`name = ""`,
  `num = 5`) is omitted at one site and written at another.
- `chain`: **union -> struct option -> union -> struct option -> union -> struct option**, six declared frames,
  and **`MAX_DEPTH` swept through it**: an unknown sequence nested to exactly 255 (accepted, and it re-encodes
  to the twin without it) and 256 (INVALID even when every sequence is closed), closed and truncated, through
  four declared paths (the chain, a bare union frame, a struct option, an array-of-unions element's option).
  F-0050 showed a declared scope and a skipped subtree use different depth counters; F-0055 was a scope stack
  sized from the schema. A union frame is now on both sides of that.
- the streaming target takes a schema too (`FUZZ_STREAM=1` with `FUZZ_SCHEMA`, `FUZZ_STREAM_CORPUS`), so the
  union code is fuzzed through feed/finish as well; the nightly runs it. The Go engines stay probe-only.

**Result** (sofabgen `ba496587`, corelib-dart `ed78b11`, corelib-kotlin-mp `3cf2a6e`): 238 vectors x 17
drivers, 0 divergences, 0 conformance failures, chunk 17/17 and encode 17/17 with 0 mismatches; the union
sweeps including the canon axis green; 980 union inputs (block plus streaming fuzz, 90 s each,
976 650 + 656 857 executions, 0 crashes) cluster into one camp, the benign `incomplete_value` axis, already in
`results/known-clusters-union.txt`. **No defect found in any backend or corelib.** Everything the new vectors
assert held on the first run, which is why the next paragraph matters.

**Mutation check, and its limit.** Against the pre-#608 sofabgen the extended schema is not a usable
baseline: the old generator does not produce one consistent wrong answer for these constructions but a
different one per backend, so 221 of the 238 vectors already *diverge* between the 15 drivers that build it
(476 divergences in the differential; `typescript` and `dart` do not build at all), and the conformance check,
which runs only on agreement, is never reached. That is evidence the vectors are not vacuous — the new
generator agrees on all of them, the old one on 17 — but it is **not** the clean "uniformly wrong, only the
conformance oracle sees it" result of the earlier, smaller schema (34 conformance failures). The `MAX_DEPTH`
vectors in particular have no old-generator failure to show; their strength is argued from F-0050/F-0055, not
measured here.

**Still open:** the deep-schema part of the materialized oracle (the entry above: the leaf-option union landed
in crucible#229 first, which also fixed the C anchor's struct walk of a union) and the Go streaming/block
engines on a union schema.

## 2026-09-30 — bootstrap: a generator build whose CI is still running aborts the run (decision reversed)

**What happened.** The replay job on main for the merge of crucible#223 failed in the union sweeps with
eleven conformance failures — exactly the signature of the pre-generator#608 sofabgen from the mutation
probe. Its log: the bootstrap had installed generator run `36159022412` (`aa3609f3`, 2026-09-25) while
generator@main was at `5896b165` and runs from that morning existed. The same walk-back had already
happened twice locally in the same session (a bootstrap that installed `aa3609f3` while a newer green build
existed). The next two replay runs on main, minutes later, were green, so they got a generator with #608;
which build each installed I did not read from the log.

**Cause, as far as it is known.** `bootstrap.sh` took the newest of a *list* of successful runs
(`ci.yml/runs?branch=main&status=success&per_page=50`, sorted by date in the client). The client-side sort
was already there because a `per_page=1` answer had once been four weeks old (crucible#183). It cannot help
when the list itself lacks the newest runs; a later query of the same URL returned them (and still lacks run `36590535888`, the
`f8d3ecc3` build that a bootstrap earlier the same day had chosen from it). I have not
established why the list was short (a lagging index is the guess, not a finding). The list is a search-index
answer and this script must not rest on it.

**Decision (reverses an earlier one).** The old comment in `bootstrap.sh` said a generator tip whose CI is
still running "is legitimate and must not fail the run". That is the second route to the same stale
toolchain: the run fell through to the newest older green build. It now **aborts** (exit 1): the newest build
is minutes away, and comparing a fresh family against an older generator is the mismatch this repo exists to
avoid. The rule (`scripts/sofabgen_pick.py`) walks the generator's **commits** from the tip and asks about
each; a run in progress, or a fresh tip whose CI has not started (under 30 minutes), aborts; a red commit is
skipped to the newest green ancestor, and the log says so. Overrides: `SOFABGEN_ALLOW_RUNNING=1` walks past
it, `SOFABGEN_RUN=<id>` pins. `scripts/check-sofabgen-pick.py` states 14 cases offline (a running or queued
tip, a re-run in progress, a red or cancelled tip, a fresh tip without a run, a PR run of the same sha, no
green build at all) and is a step of the fast `catalog` job.

**Cost, stated.** A replay or nightly job that starts while the generator's CI is running now fails at
bootstrap instead of testing an older generator; re-run it. Verified locally: the live API answers with the
generator tip, the real script installs it, and a stubbed `RUNNING` / `FRESH` picker makes the script exit 1
without touching `tools/sofabgen`. **Not verified:** that the replay and nightly workflows behave as intended
on a real running-CI window; the first time will show in a job log.

## 2026-09-30 — union tests reviewed and deepened: a second union schema, a canon axis, a union fuzz engine

**Review of what the union tests could not see** (after generator#608). `probe-union` has five
*leaf* options and one `default_id` (0), so everything in MESSAGE_SPEC §2/§4.2/§7.4.1 that needs a
struct, array or nested option — a held option written as an empty frame, "the same option
continues", "away and back restarts at its OWN default" — ran nowhere. No fuzz engine, no chunked
pass and no encode pass reached a union at all (they all run `probe`, which has none), and the
reference encoder `gen.py` was checked against nothing.

**Added.**
- `schema/probe-union-deep.sofab.yaml` + `sweep_union_deep.py` + `scripts/run-union-deep.sh`: a
  struct option with a non-zero member default, an empty struct option, array options, enum/fp32
  options with non-zero defaults, a non-zero `default_id` option default, a struct `default_id`,
  a union of union, an array of unions, non-contiguous option ids and a union in a struct. 152
  vectors whose expectation is derived from the spec (`identity` / `same:` / `not_reject` /
  `reject`); four passes — differential, conformance, chunk, encode — in `replay.yml`.
- `sweep_union_canon.py`: the 23 vectors of `gen.py` as `identity` (the reference encoder is now
  pinned to the roster).
- A union fuzz engine: `fuzz.sh` takes `FUZZ_SCHEMA` / `FUZZ_CORPUS` / `FUZZ_SEEDS`; `nightly.yml`
  fuzzes `probe-union-deep` into `corpus/interesting-union` and clusters it against
  `results/known-clusters-union.txt`. The union cache key deliberately does not start with
  `crucible-corpus-`: the probe corpus restores by that prefix and would take a union cache.

**Result against the current family** (sofabgen `f8d3ecc3`): 152 vectors × 17 drivers, 0
divergences, 0 conformance failures; chunk 17/17 and encode 17/17 with 0 mismatches; the union
sweeps including the canon axis green. Local union fuzz, 90 s: 976 650 executions, 0 crashes,
653 inputs, one camp — the benign `incomplete_value` axis. **No defect found in any backend or
corelib.** One vector of mine was wrong (a twin with `y=5` for an input that decodes to `y=2`) and
was fixed; every driver had agreed with the spec.

**Mutation check** against the pre-#608 sofabgen (`aa3609f3`): `probe-union` sweeps **16**
conformance failures (`sweep_repeated_id` 6, `sweep_empty_frame` 4, `sweep_tolerance` 1,
`sweep_union_canon` 5); the deep suite **34** (15 drivers, 0 divergences — the whole roster is
uniformly wrong, which only the conformance oracle can see). The failing vectors are exactly the
#608 rules: an empty struct option held, "away and back" restarting at the option default,
`default_id` re-selected at its default. The old generator also does not build the deep schema for
`typescript` (a wrapper-array option in a union is emitted without its field) or `dart` (an enum
option named `e` shadows the encoder variable); those two were left out of the deep mutation
roster. Both are pre-#608 defects that the tagged-union rewrite removed.

**Still open**, in `TODO.md`: a bitfield/blob option, an array-of-array of unions, a `$ref`-split
union type, the streaming (feed/finish) union fuzz, and the union kind of the materialized oracle.

## 2026-09-29 — nightly 36546281225 triaged: one camp, F-0018 at a new position

CI: green, `baseline: 1/1 camp(s) accounted for`, 0 crashes. Locally (artifact merged into
`corpus/interesting`: 22432 -> 24440; sofabgen `f8d3ecc3`, the first build with generator#608,
pinned with `SOFABGEN_RUN=36590535888` because `bootstrap.sh` otherwise falls back to the newest
*green* tip, which was the pre-#608 `aa3609f3`): 24440 inputs, 3 camps, 2 known, **1 new** —
a single input (`381da1be…`, 14 B). Decoded: `string_array[4] = "\0\x0est"`, an embedded
U+0000 in a wrapper-array string element. `c` re-encodes an empty element; the other 16 keep
the four bytes. That is **F-0018** (allowed, `policy.yaml` `c-embedded-nul-string-projection`),
not a new root cause. Two differences from the original reproducer, both recorded in the row:
the position (a string_array element, not `nested.str`) and the set — only `c` projects here,
`cpp-c-cpp` preserves. Added to `results/known-clusters.txt`; no new finding, no upstream issue.

## 2026-09-29 — generator#608 (tagged unions, generator#613 @ `f8d3ecc3`): the union tests follow the new rule

**What changed upstream.** A schema `union` now holds exactly one option in every backend
(MESSAGE_SPEC §2/§4.2/§7.4.1, documentation#97). Encode writes the held option even at its own
default unless it is `default_id`; decode keeps the last correctly-typed option, and several
children in one frame are not `INVALID`.

**Decision: assert the value, not only agreement.** Against the new sofabgen the union
differential (`run-union.sh`, 11 seeds × 17 drivers) stayed green without any change — the
whole roster moved together, so agreement could not see the change. What did fail was the one
place that pinned a *value*: `sweep_tolerance`'s `as_flag = false` twins, which still expected
the old "member at its default folds into the omitted union" (2 conformance failures). The
suite was adapted in four places, each to the new rule:

- `sweep_tolerance` (union pass): the canonical `false` twin is now the written `as_flag = 0`
  frame; the non-minimal spelling must normalize to it. The redundant explicit-`false` vector
  is gone (it is that same byte string).
- `sweep_repeated_id` (union pass): "two members merge" was the old rule and was checked only
  for agreement. It is now 21 vectors with `same:` twins — last option wins in both orders,
  within one frame and across a re-opened frame; a mistyped or unknown id after a held option
  never switches it.
- `sweep_empty_frame` (union pass): `default_id` at its default must re-encode like the empty
  frame; a padded `as_i32 = 0` must normalize to the written form.
- `gen.py` (the reference encoder) + `corpus/structured-union`: only `default_id` at its
  default is omitted. Five vectors were added at the END (`flag_false`, `flag_false_tag_trailer`,
  `i32_zero`, `text_empty`, `blob_empty`) — they were retired before because they collapsed to
  the default message; the existing 18 files are byte-identical.

**Mutation probe, and what it found in the first version of these tests.** The union sweeps
were run against the *pre-#608* sofabgen (`aa3609f3`, the product type) to see whether the
adapted tests would notice the old behaviour. They mostly did not: after the adaptation
`sweep_tolerance` and `sweep_empty_frame` stayed **green** against the old generator, because
`same:` compares two re-encodes and the old generator drops a held option at its default from
the vector *and* its twin alike. The one rule the change is about — a held option other than
`default_id` is written at its default — was asserted nowhere. Fixed with a new runner
expectation, **`identity`** (accept, and re-encode to exactly the input bytes), applied to the
canonical union vectors. Result: old generator **11 conformance failures** (`sweep_repeated_id`
6, `sweep_empty_frame` 4, `sweep_tolerance` 1), current generator **0**. The mutation also
exposed a vector bug that had been latent since 2026-09-18: `sweep_empty_frame`'s
`u_member_id4_default` fell into the blob branch for the boolean member (an empty blob at a
boolean id, a §7.3 skip) instead of `as_flag = 0`; it only ever asserted `accept`.

**Not covered (open).** `probe-union` has only leaf options, so §7.4.1's struct-option cases
(continue the same option, restart at its default after a switch) are not reachable through this
schema; generator's `check_union.py` carries them. The materialized oracle still has no union kind
(TODO WP-02 Part B).

## 2026-09-24 — nightly 35834392940 triaged: quiet, and a full local bootstrap+fuzz+triage round agrees

**Nightly 35834392940** (2026-09-23, schedule, green, 48m43s): CI's own clustering already
reported `baseline: 2/2 camp(s) accounted for` in the job log — no new camp — and the
uploaded artifact's `corpus/crashes/` is empty (0 crashes). Downloaded and spot-checked
rather than trusted on the log line: `corpus/interesting` in the artifact is 13686 inputs.

**Independently, earlier the same session:** a full cold bootstrap (`scripts/bootstrap.sh`,
all 12 corelibs @ `main`, sofabgen `0.0.0-20260923071324-be58fcd65e3e`) + the complete
`replay.yml` gate set (all 11 differential/chunked/encode steps + catalog) + all four
steering engines run for 2h each (C block, C stream, Go block, Go stream — 715 984 505
executions total, 0 crashes) + a local cluster pass over the resulting 2723-input corpus
against `results/known-clusters.txt`: **also `2/2 camp(s) accounted for`, no new camp.**
Same two known rows both times (the `incomplete_value` soft axis — java + both Kotlin legs
handing back what they'd already read on an incomplete stream, unanimous `I` verdict).
Two independent corpora, two independent triage passes, same clean answer.

**The 2026-09-24 nightly had not started as of this triage** (07:20 UTC, ~4.5h past the
02:42 cron) — a live instance of the gap crucible#202 describes (a nightly that never
starts is invisible; the cron has been measured up to +11h late historically, so this is
evidence, not yet a confirmed skip). Not manually re-triggered — that's a decision for
whoever owns the cadence, not something to do silently mid-triage.

Nothing new to record in `results/known-clusters.txt` or `results/CLUSTERS.md`. Local
`corpus/interesting`/`corpus/crashes` from this session's fuzzing are in a throwaway
worktree (gitignored either way) and were not merged anywhere persistent.

## 2026-09-23 — crucible#177: the roster builds clean again, resolved upstream not here

A fresh-worktree build found the roster broken: `go`, `rust-std`/`rust-nostd` and `cpp`
each failed compiling their **generated** code against the vendored corelib mains, three
independent API-shape mismatches (a `Visitor` interface change, `feed`'s return type
gaining `Status`, and `readArray`/`StringSeq`/`BlobSeq` arity changes). Traced to the
root cause and posted as evidence on crucible#177: `scripts/bootstrap.sh` correctly picks
the *newest green* `generator@main` CI run, but at that point the newest green run was
from 2026-08-22 (`0ca1f000`) — a month stale, because `generator@main`'s CI had not gone
green since. Bootstrap's own selection logic was re-verified live against the same API
query and is not at fault.

Re-running the same build hours later, `generator@main` had shipped a new green CI run
(`35823855381`, 2026-09-23T05:47:10Z, `a8a0bb3f`) carrying the matching generated-code
changes — the roster now builds clean, all **17** drivers, with no change on Crucible's
side: nothing in `drivers/*/meta`, build flags, or driver sources needed fixing. The
break and its resolution were both entirely upstream, matching the issue's own framing
that this class of API movement is `sofabgen`'s to absorb, not this repo's.

**Completed #177's remaining checklist against this state:**
- `run.sh` over `corpus/regression` (258×17, 0 divergences, 24 soft warnings / 16
  allowed — all pre-existing, catalogued rows, nothing new), `corpus/structured`
  (119×17, 0 divergences, 0 warnings), `corpus/conformance` (8×17, 0 divergences).
- `materialize.sh`: C-anchor vocabulary clean (no `?` in 119 dumps), 119×17 differential
  0 divergences, C anchor vs. the schema-driven reference 0/119 mismatches.
- `scripts/run-chunked.sh --modes chunk`: 0 mismatches across the 16 participating
  drivers (`go` absent by design, no resumable decoder).
- `scripts/run-encode.sh`: 0 mismatches across all 17 drivers, every declared surface.

**The family state this roster now pins:** `sofabgen 0.0.0-20260923054707-a8a0bb3f`
(generator run `35823855381`) against `corelib-c-cpp@3e90be8`, `corelib-cpp@5ec3fc2`,
`corelib-cs@26d2790`, `corelib-dart@b78eedb`, `corelib-go@27814af`,
`corelib-java@18aec63`, `corelib-kotlin-mp@8189575`, `corelib-py@1d87b23`,
`corelib-rs@17adb94`, `corelib-rs-no-std@ade110f`, `corelib-ts@0615f80`,
`corelib-zig@7caab5a`. Every corelib is further along than the heads crucible#177
originally named (e.g. `corelib-go` `bdd5f8b`→`27814af`, `corelib-rs`
`36e7719`→`17adb94`, `corelib-cpp` `0c8dbee`→`5ec3fc2`) — this is a later point on the
same post-`c837108` wave, not the original one, and a divergence found on these heads is
a statement about *this* later point.

## 2026-09-23 (later) — crucible#178: streaming (feed/finish) steering engines for c and go

Implemented the plan posted on crucible#178: nothing previously fuzzed the STREAMING
decode path — every coverage engine called the one-shot decode, so `feed`/`finish` was
only ever *replayed*, over a corpus the block path grew. Now `c` and `go` each have a
second, independent steering target for it.

**Found while planning, before any code changed:** `drivers/go/meta` still declares
`chunked_decode=none` and `docs/ARCHITECTURE.md`'s streaming table says the same — that
record is stale. `corelib-go` has gained a resumable push decoder
(`sofab.Decoder.Feed`, `vendor/corelib-go/istream.go`) since that declaration was
written, and the generated `drivers/go/message/probe.go`'s `DecodeProbeFrom` already
uses it. Teaching the go **replay** driver the chunked axes from it (flipping `meta` to
`push`, joining `run-chunked.sh`) is real work and is left for a separate issue — this
session only used `Feed` directly inside the new fuzz target, which needed no change to
the replay driver or its `meta`.

**Design, both engines:**
- The chunk cut position comes from the fuzz input itself and means exactly what the
  replay driver's own axes mean: `mode&1==0` → `SOFAB_SPLIT=param` (two chunks), `==1`
  → `SOFAB_CHUNK=param` (fixed-size chunks). A violation either engine finds therefore
  reproduces directly against the replay driver with that variable — verified by hand
  for both (a deliberately sabotaged `decode_chunked`/`decodeProbeChunked` was caught
  within a handful of executions and its printed recipe replayed the exact same
  mismatch through the ordinary replay driver).
- Neither target is crash-only. Every streaming defect found so far (F-0058, F-0060,
  F-0061, crucible#130) was a value or verdict mismatch, not a memory fault, so each
  target decodes its input twice — one-shot and chunked — and fails (C: `abort()`; Go:
  `t.Fatalf`) on a verdict-class or re-encoded-bytes mismatch. This is the same
  intra-driver invariant `run-chunked.sh` checks over the replay driver
  (`drivers/common/CONTRACT.md`: "an intra-driver invariant"); these are its fuzz-time
  form. Each fed chunk is scrubbed (`0xA5`) after the corelib returns from it, so a
  decoder that borrowed rather than copied is caught too.
- **c** (`drivers/c/driver.c`, `-DCRUCIBLE_FUZZ_STREAM`): the cut position is a 3-byte
  `[mode][param_lo][param_hi]` header in front of the message. The existing structure-
  aware custom mutator (`engine/mutator/`) is unchanged; `driver.c` wraps it so the
  header and the message are mutated separately, never both in one call, or the
  grammar-aware ops would read the header as wire bytes. `decode_streamed` was
  refactored into `decode_chunked(m, buf, len, split, chunk, scrub)` — settings as
  arguments instead of the replay driver's `g_cfg` globals — so the replay driver and
  the new fuzz target share one implementation rather than risking two that drift.
  `scripts/fuzz.sh` gained `FUZZ_STREAM=1`, its own corpus `corpus/stream/`
  (header-prefixed, never shared), and a harvest step that strips the header before
  merging into `corpus/interesting/` by content hash.
- **go** (`drivers/go/fuzz_test.go`, `FuzzProbeStream`): the cut position is two further
  Go fuzz arguments (`mode uint8`, `param uint16`) rather than a header — Go's fuzzer
  mutates typed arguments independently, so `data` stays a clean message and no header
  scheme was needed. `scripts/fuzz-go.sh` gained `FUZZ_TARGET` (default `FuzzProbe`).
  **Gotcha caught before it could break the existing engine:** `-fuzz` is a *regex*, so
  an unanchored `-fuzz=FuzzProbe` also matches `FuzzProbeStream` once it exists, and
  `go test` refuses to run with more than one match — the anchor (`^FuzzProbe$`) had to
  land even for the unchanged default target, in the same change, or the nightly's
  existing Go engine breaks the moment this merges. `gocorpus.py` gained a
  `decode --first-bytes` mode tolerant of `FuzzProbeStream`'s multi-argument corpus
  entries (Go itself writes the trailing scalar args as `byte('\x7f')`/`uint8(1)` —
  both forms are now parsed); the original strict single-argument `decode` is
  unchanged and still what `FuzzProbe` uses.
- CI: `nightly.yml` runs both new engines after the existing two, `continue-on-error`,
  at a quarter of the block-path budget each — same non-blocking shape as the Go
  engine, since a violation here is a crash finding for a human to triage, not a build
  break.

Verified locally (devcontainer): all four C build combinations
(block/stream × with/without the custom mutator) compile; short fuzzing runs of every
target find nothing on the current tree; harvested inputs contain no header/corpus-text
leakage into `corpus/interesting/` (spot-checked, and swept programmatically for the Go
side); `go vet` clean; a deliberately sabotaged chunked-decode helper is caught by both
oracles within seconds and its printed replay recipe reproduces the exact mismatch
through the ordinary replay driver. Not run in CI yet — that happens on the next
scheduled `nightly`.

## 2026-09-22 (later) — nightly 35702107666 triaged locally: CI's verdict was blind, the local one is quiet

The scheduled run fuzzed normally — libFuzzer 128.6M execs at ~71k/s with 524 new units,
the Go engine 45.6M execs with 14 new inputs, **no crashes** — but its cluster step never
produced a verdict: it bootstrapped the family 75 minutes after generator#592 merged, and
`kotlin-jvm` failed to compile (`cannot inline bytecode built with JVM target 17`), the
break the entry below fixed in `drivers/kotlin/build.sh`. The artifact was therefore only a
corpus, and the whole verdict had to be produced here. A nightly on a family that moved
under it goes blind the same way until Crucible catches up; nothing flags that except the
red `continue-on-error` annotation.

Same family as the run: every corelib at the tip bootstrap reported unchanged, sofabgen
`0.0.0-20260922064217-1c88f418d2be`. Local corpus 21919 → 22432 (+513 of CI's 13556).
Against `results/known-clusters.txt` with the fixed driver set (17): **2 camps, 2/2
accounted for, no new camp** — both are the known `incomplete_value` soft axis (unanimous
`I`, java and the Kotlin legs handing back different payloads). Roster unchanged against the
baseline stamp, so no roster-change false alarm to rule out. Chunk invariance
(`--modes chunk,scrub`, `CHUNK_FEED_TIMEOUT=1800`) over all 22432 inputs: **16 drivers, 0
mismatches**; encode invariance over the same corpus: **17 drivers, 0 mismatches**.
`materialize.sh` over `corpus/structured` was already green in the entry below (anchor
0/119). Nothing to file, baseline untouched.

## 2026-09-22 — generator#587 lands; crucible#192's family-copies gate

**Refresh.** Re-bootstrapped on `main` after generator#587 closed (generator#592): sofabgen
`0.0.0-20260920075919-cb28dc5e7007` → `0.0.0-20260922064217-1c88f418d2be`, nine corelibs
advanced (cs, java, kotlin-mp, py, rs, rs-no-std, ts, zig with the new wrapper-array
helpers; c-cpp only `start.sh`), documentation `382159e` → `c5cb2d8` (a bench row, no
normative change). One break: **kotlin-jvm stopped compiling** — generated code now calls
corelib-kotlin-mp's `inline` `Seq.reserveElem`, built for JVM 17, and `kotlinc` refuses to
inline that into its default 1.8 output. `drivers/kotlin/build.sh` now passes
`-jvm-target 17`, the corelib's own pinned target. Crucible-side, not a corelib defect.
After it, every replay gate is green locally in `replay.yml` order: seeds, regression,
conformance, cross-encode, union, limits, sweep (0/0), materialize (119 × 17, anchor 0/119),
chunked ×2 and encode — 0 divergences, 0 mismatches.

**crucible#192 audited.** The question was whether Crucible keeps private copies of logic
the family now owns. Answer, item by item:

- *Driver decode destinations (item 1):* no driver owns a container — every grow/append hit
  is an output byte accumulator, a chunk split or JSON parsing. The generated probe code of
  all 17 roster drivers reaches its corelib's layer (`placeElem`/`reserveElem`/`checkIndex`,
  `*Seq`/`MessageSeq`, C's descriptor transcoder), at least once per wrapper field.
- *C anchor (item 2):* `md_value()` covers all 13 `SOFAB_OBJECT_FIELDTYPE_*` tags today;
  its `default:` still prints `?`.
- *Materialized walkers (item 3):* ten walkers plus the reference name all 11 schema kinds.
- *Test-local stand-ins (item 4):* corelib-rs's `sequence_growth` test already delegates to
  `seq::reserve_elem` since corelib-rs#110 — nothing left to re-point.

**Decision: a standing gate, not a sweep** (the issue's point — item 2's drift happened
after the last review). `scripts/check-family-copies.py` holds the inventory *as its data*
(one owner, no YAML dependency, the `check-catalog.py` shape) and asserts four things:
signature hits vs inventory both ways, anchor tag coverage read from the vendored
`object.h`, walker kind coverage read from `materialized-schema.json`, and generated code
calling the corelib layer per roster driver. The static half runs in the `catalog` job; the
full run sits right after the seed `run.sh`, because limit mode, the union suite and the
sweeps rebuild against other schemas. Mutation-checked: seven planted drifts (a dropped
anchor case, a new `enum` kind, a driver-defined `place_elem`, go bypassing its collectors,
a stale entry, an unlisted zigzag coder, a new roster row) each fail by name. Known limit,
stated in ARCHITECTURE: signature-based, so a copy spelled unlike any signature passes
(e.g. the mutator's `vread`). `findings/` is out of scope — frozen reproducers.

**Decision: `?` from the anchor is its own failure.** `materialize.sh` now runs
`materialize.py --anchor-vocab` *before* the differential: `?` is outside the materialized
grammar, so any occurrence means the anchor is behind, and it reports `ANCHOR BEHIND`
instead of the 1904-divergence red of crucible#190. Checked against a wrapper that renders
`u1` as `?` (11/119 flagged, exit 1) and against the real anchor (0/119).

## 2026-09-20 — the nightly cron moves off the top of the hour

Noticed while waiting for the 2026-09-20 run: the nightly has not been running at night
for weeks. The cause is not configuration drift — `0 3 * * *` had stood unchanged since
`55cb93d` created the workflow on 2026-07-15, and `docs/CI.md` matched it. GitHub's
shared scheduler simply dispatches the run late, and by a margin that moves on its own:
+2.5 h in late July, back to +0.6 h from 2026-08-15 to 2026-08-26, then +4.5 h through
September, with two outliers on 2026-08-27/28 that landed at 13:17 and 14:41 UTC. Same
YAML throughout.

**Decision:** set the cron to `37 2 * * *`. The top of the hour is the most contended
slot in that queue, so an odd minute is the one lever available; it is a mitigation with
no guarantee attached, and the comment in the workflow says so rather than implying the
run is now punctual. `CI.md` records the delay as a property of the nightly, because two
things follow from it that matter when reading a run: the wall-clock start says nothing
about the fuzz budget, and the run bootstraps the family at whatever `main` was when it
*started* — which is exactly how 35320714690 and 35429832255 both died on a dart driver
that `235e422` had already fixed.

No finding, no corpus change. The 2026-09-19 run remains the last triaged one.

## 2026-09-21 — nightly 35571124194 triaged: two phantoms, one stale finding, nothing new

The scheduled nightly **did not run on 2026-09-20** — no failed run, no cancelled run,
nothing dispatched, on an active workflow with an unchanged cron. A missing nightly raises
no red CI, so the fuzzing coverage simply stopped and only surfaced because someone looked.
The cron was nudged from 02:37 to 02:42 (`9af57ba`), which is a cheap move further from the
congested slot and explicitly **not** a fix — `10cba6d` had already moved it off the hour for
the same reason, and 09-20 was skipped anyway. Noticing an absent run is the real gap and is
not addressed.

Run 35571124194 was then dispatched by hand: 48 min, clean (no red `continue-on-error` step,
unlike the two runs before it), 21.6M execs at ~50k/s, 40 new interesting inputs, **no
crashes**. It is the first run to see the family after the 22 merges of 09-20/09-21 — both new
shared vector blocks, corelib-py's boolean read kind, and generator `cb28dc5e`.

Local corpus 21421 → 21919. CI reported `1/2 accounted for` + 1 NEW CAMP; locally, against the
larger union, **3 camps: 1 accounted for, 2 reported NEW**. Both resolve to nothing:

* **`TIMEOUT: py-pure` (1 input, 393 B) — phantom.** The accused input replays alone in
  0.33–0.82 s and, fed through the comparator on its own, reports `1 agree, 0 diverge`. A
  scheduling stall inside a 21919-input run, exactly the failure mode `results/CLUSTERS.md`
  documents and the reason the nightly moved to `TIMEOUT=30`. Not added to the baseline: the
  camp is a property of the machine, not of a driver, and baselining it would mute a real
  hang later.
* **`I:… | I:java | I:kotlin-jvm,kotlin-native` (7 inputs) — benign, and now baselined.** Same
  soft axis as the existing row: the verdict is unanimous `I`, and only the `incomplete_value`
  payload differs (`policy.yaml:32`). The existing row covers the case where java and the two
  Kotlin legs hand back the *same* payload; these seven inputs are the case where they hand
  back different ones (`e30c03010101` vs `e30c050101010000`).

**The find of the round was not in the fuzzing.** The second baseline row stopped matching
because **F-0062 has been fixed since 2026-08-22** — `generator#377` closed a month ago and
nothing here noticed: the write-up still said 🔴 OPEN, and its five vectors had never been
promoted, though the Guard line reserved exactly that for the fix. Verified before flipping:
`r0` no longer diverges (only a control shows the benign java/kotlin split), and the camp is
absent from the 21919-input run that previously carried it. Now RESOLVED, vectors promoted as
`F0062_*`, and the stale baseline row replaced rather than deleted.

Both extra oracles are clean. `materialize.sh` over the grown corpus: 21919 × 17, **0
divergences**, 19431 `incomplete_value` warnings, C anchor 0/119 against the reference — the
boolean fix from 09-20 holds across a fuzzed corpus. Chunk invariance (`--modes chunk,scrub`)
over the **whole** 21919-input corpus: **16 drivers, 0 mismatches**.

That last one needed `CHUNK_FEED_TIMEOUT=1800`. At the default it dies on `py-cython` after 7
drivers, which was first read here as a budget the corpus had outgrown — wrongly:
`oracle/chunk_invariance.py:61-67` already documents that the cap is per *driver run over the
whole corpus*, states the same arithmetic (measured 2026-08-18), and makes it overridable for
exactly this case. Raising it, every driver completes. What is genuinely missing is the link
between the two: the failure is a bare `subprocess.TimeoutExpired` naming neither the variable
nor the corpus size, so it reads like a hang and leaves ten drivers reporting neither green nor
red. Recorded in TODO as a diagnostics gap rather than a capacity one.

Method note, recorded because it cost a run: the first chunked pass was started while a
`run.sh` replay was still building, and the linker lost `drivers/cpp/build/c-cpp/*.o`
mid-relink — `exit=1`, no comparison, and a "0 mismatches" line that meant nothing. The
concurrency warning in the check-nightly skill and in CLAUDE.md is about exactly this, and it
applies to two of *my own* runs, not just to other jobs.

## 2026-09-19 (night) — F-0064 + G-0042 closed on the family tip, and the C anchor learns `boolean`

Verification round for the §4.4 boolean pair, prompted by triaging crucible#189. Both
upstream tickets had closed the same day: **corelib-c-cpp#172** (F-0064, the scalar read)
and **generator#581** (G-0042, `array of boolean` as `uint8_t`), the latter fixed by
`d408700e` and needing **corelib-cpp#143** beside it — the shared `sofab::` surface
excluded `bool` from its integral span branch, so the generated container had no wire type
to emit at all.

**Bootstrap is the whole story on the generator side.** The vendored sofabgen was
`…20260919074829-7470127355ba` (07:48 UTC); the fix landed at 22:47 UTC. Running the sweep
without re-bootstrapping would have reproduced the *old* defect and read as an open bug on
a closed ticket. Re-bootstrapped to `0.0.0-20260919224754-d408700eac19`, every corelib at
`main` (`corelib-c-cpp@35f2df7`, `corelib-cpp@45466d7`).

Result on 17 drivers: `sweep_tolerance` 100 vectors, **0 divergence / 0 conformance
failure** — it was red on 3 of 17 when the pair was filed. Both write-ups flipped to
RESOLVED and their ten vectors promoted to `corpus/regression` as `F0064_*` / `G0042_*`
(253 inputs, 0 divergences), which is what their `**Guard:**` lines had reserved.

This also closes a red `main`: replay 35441456504 (`405f9332`, 2026-09-19 11:56) failed the
sweep gate with those same 24 divergences — `c` emitting the raw `0207` where the other
sixteen emit `0107`, and answering `invalid_msg` to `256`. That is F-0064 itself, so `main`
was red by design from the moment the axis went blocking until the upstream fix landed.

**The second oracle was blind here, and that is the finding of the round.** `materialize.sh`
came back with 1904 divergences — not the family, but *our own anchor*: `drivers/c/` printed
`?` at every boolean position while the other sixteen drivers agreed on `u1` /
`[u1,u1,u0,u1,u1]`.

**The gap was opened by the generator fix, not by a driver that lagged behind** — first
attributed here to `5e1c6bf` (which added the `bool` kind to the descriptor and nine language
drivers) and corrected the same night. That commit was complete for its moment: the other
drivers read the *JSON* descriptor and did need the new kind, while C reads the **C object
descriptor** out of generated code, and sofabgen then still emitted a boolean field as
`SOFAB_OBJECT_FIELDTYPE_UNSIGNED`. The anchor took the unsigned arm and was correct. The
proof is in CI: run 35441456504 (`405f9332`, the old generator) has `materialize` at 119
inputs / 0 divergences — with `5e1c6bf` already in. generator#581's fix `d408700e` switched
the emitted field type to `SOFAB_OBJECT_FIELDTYPE_BOOLEAN` (visible in its golden
`tests/matrix/testdata/golden/c/scalars.c`), and *that* is what dropped the anchor into the
`default:` arm of `md_value()`.

So the lesson is not "a driver was forgotten" but: **a generator change can silently widen
the descriptor's vocabulary, and the C anchor is the one consumer that learns it from
generated code rather than from the JSON descriptor.** A new `SOFAB_OBJECT_FIELDTYPE_*` is a
Crucible-side task even when no Crucible commit touched the kind.

That is worse than a cosmetic gap, because C is the reference the comparator anchors on: a
`?` at every boolean position makes the materialized oracle red *regardless* of what the
corelibs do, so it could not have answered the one question it exists for — whether `256`
silently decodes to `false`. Until it was fixed, the pair's verification rested on the
round-trip sweep alone. `drivers/c/driver.c` now handles the scalar and `ARRAY_BOOLEAN`,
reading each destination as bytes rather than through a `bool` lvalue (an object holding a
value outside `{0,1}` has none as a `bool`, so reading it could not show whether the decode
normalized — the same care crucible#189 asks of the shared-vector runners). After the fix:
119 inputs × 17 drivers, 0 divergences, and the C anchor matches
`engine/structured/materialize.py` 0/119. `audit_boolean.py` passes.

## 2026-09-19 (evening) — nightly 35429832255 triaged locally: quiet, nothing new

The 2026-09-19 nightly fuzzed (Go engine: 19.1M execs in 7m31s, 131 new units; pacemaker 0
crashes; no `corpus/crashes` uploaded) but again produced **no cluster verdict**: its
differential step died building the dart driver on corelib-dart's `Inline*` destinations.
It checked out `81ba8c7`; the fix, `235e422`, reached main after the run started. Same
shape as 35320714690: a red `continue-on-error` step inside a green run.

Re-done locally on the **main** family (every corelib at `main`, sofabgen
`0.0.0-20260919074829-7470127355ba`, the G-0043 fix), all 17 drivers built. Corpus
0 → 12694 (a fresh workspace, so the local corpus is exactly the artifact). `CLUSTER=1
TIMEOUT=30`: 5135 agree, 7559 diverge, **one camp, accounted for** — the JVM
`incomplete_value` split. `materialize.sh` over the grown corpus: 0 divergences, 12756
warnings, every one `incomplete_value`; C anchor 0/111 against the reference. Chunk
(`--modes chunk,scrub`) and encode invariance: 0 mismatches. No new camp, no crash, no finding.

## 2026-09-19 (later) — G-0043 closed: generator#576 lands the same morning, verified on the main family

generator#575 was fixed within hours by generator#576 (`7470127`, *"every visitor-handled
position declines a header that contradicts its declared type"*), covering all three scopes the
widened issue named. Pulled sofabgen `0.0.0-20260919074829-7470127355ba` from generator CI run
35430323783 (sha256 verified); every corelib unchanged at `main`. All gates green on 17 drivers:
the reproducers, the three nightly inputs, `wiretype_sweep` (471 vectors, 18 → 0), `sweep.sh`
(12 axes + union pass), `corpus/regression` (now 243 with the four `G0043_*` files), chunk
invariance over it, and seeds. The G-0043 rows are removed from `results/known-clusters.txt`, so
a return reads as NEW.

**Decision: verify against the CI artifact, not a local build.** A `go build` of `7470127` ran
the standalone reproducer green while generator CI was still running, but the verdict was only
taken on the binary bootstrap installs, because that is the one the nightly and the gates run.

## 2026-09-19 — nightly 35320714690 triaged locally: two Python camps, one codegen root cause (G-0043), and `wiretype_sweep` learns that a skip has no size

The 2026-09-18 nightly fuzzed (89M execs, 47 new units, 0 crashes) but produced **no cluster
verdict**: its differential step died building the go driver on `sofab.WithPassThrough`, which
`eac69af` fixed on main after the run. The job still read green, because the fuzz steps are
`continue-on-error` — a red step inside a green run, so read the step list, not the badge.
Re-done locally on the **main** family (every corelib at `main`, sofabgen
`0.0.0-20260918231252-6b375bfb7b1a`), with the dart walker fix cherry-picked so the roster
builds: corpus 19847 → 21421, three camps, one known (the JVM `incomplete_value` split), **two
new**, both py-cython + py-pure against the other fifteen.

**Both were regressions, and both were one codegen defect.** Each isolate puts a
non-sequence header directly inside `struct_array`'s wrapper (id 9 `ARRAY_SIGNED`, id 1378
`ARRAY_UNSIGNED`): a mistyped element that MESSAGE_SPEC §7.3 says to skip. Generated Python's
`on_field` accepted it, so corelib-py read it: the receiver cap fired at the count word (`L`), or
the partial payload overflowed the one-shot reassembly buffer, sized to the schema's largest
readable value (`R`). The inputs had sat in the corpus since August; the move onto corelib-py's
destination table (generator#561) is what turned them red. Filed as
[generator#575](https://github.com/sofa-buffers/generator/issues/575), written up as G-0043.

**Decision: the attribution went through three owners before it settled, and each wrong answer
is recorded in the write-up.** The first pass read the stack traces (`_visit_varints`,
`_retain`) and blamed corelib-py; corelib-py's own tests then showed the refusal was its
specified behaviour, and the reassembly-buffer contract pointed at the generator's sizing; only
decoding the carry byte for byte (one array's partial payload, not a header run) and patching
the generated `on_field` alone settled it. The rule the CLAUDE.md attribution section gives —
*which layer had the information to reject* — was the one that worked: whether a header
contradicts the schema is schema knowledge.

**Decision: close the gap in the sweep, not only in the regression corpus.** `wiretype_sweep`
placed every mismatch with a one-element body, and a small read is indistinguishable from a
skip — so the axis was green over exactly this defect. It now carries the same mismatch at three
sizes at every position (complete at 70000 entries, above both default cap tiers; truncated at a
count word of 1886575; truncated 1024 into 1100 entries), plus index 9 in each wrapper: **363 →
471 vectors**. That found more than the nightly did — the same accept-instead-of-skip at the
wrapper-array **fields** in the root scope and at a **scalar inside a struct element**, 18
divergences, all Python-only. generator#575 was widened to all three scopes before anyone read
it. The axis is blocking and stays red until the fix lands, the F-0064 precedent.

The chunk-invariance pass over the fuzzed corpus also showed that `CHUNK_FEED_TIMEOUT=120` is
too short for py-pure at chunk size 1 over 21k inputs: the run aborts and every driver after it
goes unchecked. `CHUNK_FEED_TIMEOUT=1800` completed it. Recorded in `docs/TODO.md`.

## 2026-09-18 — `probe` grew a `boolean`, and the §4.4 tolerance rule found three drivers

Derived from AUDIT_v3's largest single class: ten of the twelve ports carry an open "no
dedicated boolean read function" finding against CORELIB_PLAN §4.4, and `corelib-cpp` has
neither half of the clause. That is a normative decode rule with no implementation in most
of the family — and every gate here was green, because **`schema/probe.sofab.yaml` declared
no `boolean`**. No vector in any corpus could carry one, so the rule was not merely untested:
it was unreachable.

**Decision: model the boolean as its own kind, not as `u`.** On the wire a boolean *is* an
unsigned integer (MESSAGE_SPEC §7.3 cannot even distinguish them), so every position-driven
axis must treat it as one — `CAT_TO_CONSTRUCT` maps `scalar_bool`/`arr_bool` to `U`/`ARR_U`
and the §7.3, §4.6, §7.4 and §2 sweeps sweep it unchanged. But its *value* rule is its own:
every non-zero reads as `true` and normalizes to `1`, and it is the one integer-backed leaf
type with **no width bound** (MESSAGE_SPEC §1). Folding it into `u` would have got the wire
right and made both halves of the value rule inexpressible — over-width would have read as
`INVALID` (the over-bound sweep) and normalization would have had nothing to assert. Hence a
separate `bool` kind in `engine/structured/schema.py`, with `INT_RANGE` deliberately carrying
no `boolean` entry so `sweep_overbound` skips the width vectors and sweeps only the count.

**Four positions** (ids chosen so no existing vector changes meaning — 50/51 are the sweeps'
unknown ids and 202 was the highest declared id): root scalar `flag` (203), root inline
`array of boolean` `flag_array` (204, count 5), struct child `nested.flag` (10/9 — *not* 4,
which `sweep_framing` places as the unknown id inside `nested`), and wrapper-element child
`struct_array[…].f` (202/0/2).

**The tolerance axis owns the rule.** `sweep_tolerance` (§7.2 class 5b) already existed for
exactly this shape — a rule about what a decoder must *accept and normalize*, which no
agreement oracle can see, since a family that is uniformly too strict is unanimous and
unanimity is what green looks like. The boolean family adds 47 vectors over the four
positions: the canonical `true` as control, then `2`, `0xff`, `256`, `2^32`, `2^64-1` and a
non-minimally spelled `1`, each `same:` the control; `false` written explicitly, `same:` the
*field-absent* twin at the same position (not a bare marker — the enclosing scopes then
re-encode identically for both, so §2 omission and §5.1 last-element framing need no
modelling in this axis); and an over-64-bit varint as the strict-side contrast, because §4.4
lifts the width bound, not the format's own varint ceiling.

**Result: 20 divergences on the first run — 24 once the sign-bit value and the union
member were added — and 14 of 17 drivers correct.** Two findings, and the attribution split
is the interesting part:

* **F-0064 — `corelib-c-cpp`.** `sofab_istream_read_bool` (`istream.h:403`) delegates to
  `read_field` with a **one-byte destination of type unsigned**: the raw value is stored
  as-is and anything above 255 is an over-width read reported `InvalidMessage`. `drivers/c`
  echoes `2` straight back; `cpp-c-cpp` gets worse than wrong — the wrapper hands the raw
  value to a `bool` object, which violates the C++ ABI invariant, and g++'s `test al,1`
  makes `2` decode as **`false`** while `0xff` decodes as `true`. The reason this is the
  corelib's and not the generator's is `object.h:57-67`: the object layer has eleven field
  types and **no boolean among them**, so the descriptor route has no tag the backend could
  have emitted. The schema fact has nowhere to go until the corelib grows a slot for it.
* **G-0042 — `sofabgen`, the C++ backend.** `array of boolean` generates
  `std::vector<std::uint8_t>` / `InlineVector<std::uint8_t, 5>` while the scalar at the same
  position correctly generates `bool`. So elements are never normalized, and `256` truncates
  to eight bits: a `true` the sender wrote decodes as **`false`** with a `COMPLETE` verdict
  and no error anywhere. Silent value corruption on sender-chosen bytes.

`sweep_tolerance` is **blocking and therefore red** until these land. Both are catalogued
with minimized isolates, which is the condition sweep.sh states for an axis to block.

**One Crucible-side hazard came out of it**, in `drivers/cs/Driver.cs`: the materialized
walker cast a compact array to `System.Array`, and the C# backend emits `T[]` for a numeric
element type but `List<bool>` for a boolean one — so the walker threw `InvalidCastException`
on every vector carrying `flag_array` and the materialize gate reported two crashes. Fixed
by walking `IList`, which both shapes implement. Worth recording because it is the third
time a walker has been written against the *one* container shape the schema happened to
produce (`c`/`go`/`zig`/`dart` had the capacity-vs-length version in 2026-07-29); a new
element type is exactly when that assumption surfaces.

**One axis, one rule — a correction the first full sweep forced.** Running every axis
showed `wiretype_sweep` (4 vectors) and `sweep_overbound` (1) red as well, and on
inspection neither was finding anything new: their generic unsigned constructs carry the
value `5` (`[1..n]` for an array), which at a boolean position is a perfectly legal but
NON-canonical `true` — so a §7.3 control cell and a §7.1 count vector were both asserting
§4.4's normalization on the side, and both failed on F-0064 / G-0042. Those constructs now
use the canonical spelling at a boolean position. This hides nothing: §4.4 is swept in full
by `sweep_tolerance` at all five positions over six values, and the two findings carry their
own isolates. What it buys is that one defect makes one axis red, and that fixing it turns
exactly that axis green — the property the axis family is built on.

**Coverage, measured rather than asserted.** After the work, seven of the twelve blocking
axes reach a boolean position: `wiretype_sweep` 44 vectors, `sweep_tolerance` 51 (+10 in
its union pass), `sweep_reserved_subtype` 16, `sweep_truncation` 9 cut points inside a
boolean field, `sweep_repeated_id` 3, `sweep_overbound` 3 (count only — `INT_RANGE` has no
`boolean`, so the width vectors are correctly absent), `sweep_empty_frame` 1, plus one
malformation×truncation vector (an over-64-bit varint as a boolean's value: §4.4 lifts the
width bound and only the width bound, and §5.2's precedence still applies). The five axes
that reach none are the sequence-shaped ones — `sweep_framing`, `sweep_unknown_seq`,
`sweep_repeated_elem`, `sweep_malform_truncate`'s other twelve malformations and
`sweep_varint`, whose five varint ROLES a boolean does not add to (its value varint is the
"array element value" role at a different position, and the non-minimal spelling of a
boolean is swept by the tolerance axis at all five positions).

---

## 2026-09-18 — the TypeScript backend moved to typed arrays, the status accessor left five drivers, and the flush path lost a signaling NaN

Pulled again (every corelib to `origin/main`, `tools/sofabgen` to run 35319313674,
`0.0.0-20260914075539-8287f6c5` → `0.0.0-20260918072500-d865b921`, sha256 verified). Only
`corelib-ts` moved among the corelibs; the generator moved a great deal more. Six drivers
needed work, one real finding came out of it, and a second was found by reading generated
code rather than by any input.

**Typed arrays (`cf6de0fb`, "every native array is a typed array").** A scalar array now
materializes as the typed container of its declared width — `Uint8Array` … `BigInt64Array`,
`Float32Array`, `Float64Array` — instead of `number[]`/`bigint[]`, and decode fills it
through one new visitor hook, `arrayBulk(id, kind, count) -> ArrayTarget`. The corelib half
is the same change seen from the other side: corelib-ts `f4c64c0` deletes the bulk kernel's
element-width estimate, which had been read off `values.constructor` — an `ArrayLike`
claiming to be a `Uint16Array` while holding `0xffffffff` got three bytes an element
reserved, needed five, and the kernel wrote past the buffer while `bytesUsed` reported the
length that was never written. With the width a property of the storage, there is nothing
left to misreport.

*Three breaks in `drivers/ts/driver.ts`, all in the materialized walk, none of which failed
the build.* The walk reached its elements with `(value as unknown[]).map(...)`:
`Uint8Array.prototype.map` coerces the callback's **return** value back to a number, so
`[1, 2, 255]` materialized as `[u0,u0,u0]`; `BigInt64Array.prototype.map` throws on the same
line; and the fp32 array lost its bit-exact channel, because the generated type no longer
parks a `<field>Fp32Raw` sibling beside it — it does not need one, the decoder writes the
32-bit wire words straight into the `Float32Array`'s buffer. The walk asked for the sibling,
found nothing, and fell back to repacking the widened double, which is F-0031 exactly.

**Decision: a cast is not a type-check, and this is where that bites.** `tsc --noEmit
--strict` runs over this file on every build since 2026-09-14 and passed all three, because
the defect lives in `value as unknown[]` — an assertion the compiler is obliged to believe.
The walk now casts to `ArrayLike<unknown>`, true of both a typed array and a plain one, and
iterates by index. The type-check remains worth its seconds; what it cannot do is check a
claim the author invented.

**§5.2.1 reached five drivers at once (`4f0076c1`, generator#541).** *"COMPLETE and
INCOMPLETE are returned, not implied … no second place to ask"* — the generated decoder's
`status` accessor is gone, and java, kotlin, zig, typescript and csharp all read it. Each
now keeps what the last `feed` returned, initialised to COMPLETE so a zero-length record
(which feeds nothing) still answers for the valid empty message. TypeScript additionally
loses its `Invalid` arm: `feed` returns only `Complete`/`Incomplete` there, a refusal
arrives as the throw the catch already classifies.

### F-0063 — the encode gate found a signaling NaN going quiet on the flush path

Ten gates green, `encode` red on one driver: `typescript`, 6 mismatches, one input, every
flush size. `corelib-ts`'s `writeFp32Array` is bit-exact on one of its two paths — when
`reserveBulk(n*4)` cannot get the payload contiguously it falls back to per-element
`putFp32(values[i])`, which reads a `Float32Array` element as a widened double and sets the
quiet bit. `0x7f800001` comes back `0x7fc00001`. The fallback is not an edge case: it is the
streaming case, which is what a smaller-than-message buffer is for.

Two clauses, and the second needs no argument about NaNs: §6.5 requires bit-exactness at
every `fp32` position including each array element, and §5.1.4 requires any buffer at or
above `MIN_OUTPUT_BUFFER` to produce output **byte-identical to the one-shot path** — this
port declares 1. Filed as [corelib-ts#185](https://github.com/sofa-buffers/corelib-ts/issues/185);
write-up and four vectors in `findings/F-0063-ts-fp32-array-snan-quieted-on-the-flush-path/`.

**Fixed the same day** (corelib-ts `1c370a4`), and cut better than this repo proposed: a
`Float32Array` is diverted at the **entry** to `writeFp32Array` rather than by a branch beside
the number loop, because that branch alone measured a 20 % loss on the loop (Callgrind, 1000
elements through a 64-byte sink). The guard went 6 mismatches → 0, and the full suite is green
on all eleven gates.

*Not F-0031 coming back.* That guard replays the default path, which is green here on every
driver. This is the same class at a site the guard never reached — the flush path of an
array — decided by reading `ostream.ts`, not by re-running the old reproducer, the same
discipline F-0062 needed against F-0043. It surfaced now because the old codegen carried the
wire bytes beside the value and called `writeFp32ArrayRaw` whenever an element was a NaN,
bypassing the path entirely; the new codegen drops that companion, correctly, and depends on
`writeFp32Array` being exact.

### G-0041 — the one backend the IStream contract never reached

While checking which languages lost the `status` accessor: ten of eleven backends emit none,
**dart still does** (`generators/dart/backend.go:929`). Not a line the sweep forgot — dart
was outside #541's scope ("six exception-shaped backends") and outside #463's before it, so
the accessor predates the whole arc. corelib-dart itself has no such accessor and latches the
terminal verdict at the top of `feed` (`decoder.dart:858`), which is #541's own argument
applied to dart; the extra surface is generated code alone. Filed as
[generator#555](https://github.com/sofa-buffers/generator/issues/555).

Stated there so it is not assumed: #541's *behavioural* complaint does not reproduce on dart,
whose `DecodeStatus` is four-valued and carries a cap refusal faithfully. And it is not a
deletion — dart's `finish()` is built on the accessor and its doc sends the caller there, so
it needs the restructuring the six got.

**Fixed the same day** (`e243e25c`, 12:15, seven minutes before the issue closed), and as the
restructuring rather than a deletion: `_st` gone, `feed` a plain forward, `finish()` re-asking
the stream with a zero-length feed. Verified by regenerating the probe schema for all eleven
backends — no `status` accessor anywhere. `drivers/dart/driver.dart` follows, the sixth and
last driver to make this move, so the family is uniform again: the verdict is what `feed`
returned, everywhere.

**No corelib disagreed with another anywhere in the run.** Across seeds, regression,
conformance, cross-encode, union, limits, the twelve sweep axes, the materialized oracle and
both chunk-invariance gates: 0 divergences, 0 conformance failures, 0 chunk mismatches. The
one red gate is upstream.

---

## 2026-09-15 — the last pull-shaped driver, and a gate that reported green on a broken build

Pulled again (every corelib to `origin/main`, `tools/sofabgen` to run 34820141892,
`0.0.0-20260914073114-cb465063` → `0.0.0-20260914075539-8287f6c5`, sha256 verified) and ran
all eleven gates end to end: 9 green, 2 red, and — the one worth the entry — 1 **falsely**
green. No corelib disagreed with another anywhere: 385 corpus inputs, 1008 sweep vectors and
111 encode inputs over 17 drivers produced **0 divergences**. Everything below is Crucible's
side again.

**python ×2 — the last pull-shaped driver, and it had stopped working.** Both Python drivers
failed chunk invariance at *every* split point — 1028 mismatches over the seeds, 2044 over the
findings corpus, identical counts on `py-cython` and `py-pure` because they share one
`driver.py`. Whole-buffer said `A`, chunked said `R other`, which is this driver's label for an
exception that is not a `SofaError` — a Python error escaping, not a verdict. The cause is
`corelib-py#142` (2026-09-02, *"feed is the only answer; the status property is gone"*):
corelib-py became a **push** decoder with a visitor, like every other port. The driver still
opened with *"Python is the one PULL-shaped backend: there is no push `feed`"* and chunked by
handing the decoder a reader that returned short reads; that reader is gone, and so is the
`Decoder(reader, chunk_size=)` constructor it needed — `Decoder` is keyword-only now and takes
a `visitor`/`binding`. It now feeds `Probe.decoder()` the pieces `drivers/common/CONTRACT.md`
specifies, the same split the Java driver performs, and re-raises what the one-shot
`Probe.decode` would have raised so both paths answer in one currency. 3072 mismatches → 0.

### Decision: the scrub axis is live for Python, because the reason it was skipped expired

`SOFAB_CHUNK_SCRUB` exited 3 ("cannot be tested here") on the grounds that the pull reader was
handed immutable `bytes` and there was no buffer the driver could overwrite. That was true of
the reader and is not true of `feed`, which takes any buffer and states the lifetime itself:
*"the chunk is borrowed only for the duration of this call … the caller may reuse or overwrite
that memory the moment `feed` comes back."* A skip whose premise the corelib has retired is not
a skip, it is an untested claim, so `_chunks` hands over `bytearray`s and overwrites each one
after its `feed`. **The claim holds** — 311 chunkings, 0 mismatches, and the gate line no
longer carries the `1 n/a`. Python is now the only driver that asserts §6.7 chunk lifetime
rather than merely not contradicting it; zig still declines for its own reason (it borrows).

**`scripts/run-limits.sh` reported OK having compared half its roster.** The gate exited 0 with
6 of the 12 drivers it declares — `typescript, csharp, zig, dart, kotlin-jvm, kotlin-native`
never took part, and the last five were never even built. One line did it:

```sh
ALL=$("$ROOT/scripts/roster.sh" build limits | tr '\n' ' ')
```

A pipeline's status is its **last** command's. `tr` always succeeds, so a failed driver build
was invisible, `set -e` never fired, and the comparison ran over whatever had been built before
the break. Every other gate calls `roster.sh build` without a pipe, which is why only this one
could lie. The build now runs on its own and the reshaping happens after, so a broken build
fails the gate — and it immediately did, which is how the next item was found. A gate that goes
green on a broken build is worse than no gate: it converts an outage into a reassurance.

**generator#545 — the TypeScript backend targets an API corelib-ts has never had.** What broke
the limits build is `error TS2305: … has no exported member 'ArrayTarget'`. `ArrayTarget`,
`Visitor.arrayBulk` and `BULK_MIN` do not exist in corelib-ts — not at main, and not at any of
eight points sampled back to 2026-08-05, so this is **not** a corelib regression. The generator
emits the CORELIB_PLAN §6.6.3 *hand-back a destination* form; corelib-ts implements §6.6.3's
*in pieces* form, and the generator's own comments state the missing constant as fact
(`generators/typescript/visitor.go:1055`, *"tsBulkMin mirrors corelib-ts's BULK_MIN"*).

The trigger is far wider than limit mode, and that is the part worth recording: `bulkEligible`
takes any narrow-width array element that is **unbounded or declared `count >= 16`**. A
three-line schema reproduces it; `count: 15` generates clean. Crucible saw it only in limit mode
because `schema/probe.sofab.yaml` bounds every array below 16 and `probe-dyn.sofab.yaml`
carries a count-less one. The other four drivers the gate had never reached build clean in limit
mode, so TypeScript is the only blocker.

---

## 2026-09-14 — the family moved 42 generator commits; four drivers stopped building, two more were quietly wrong

Pulled every corelib to `origin/main` and `tools/sofabgen` to the latest green CI build
(`0.0.0-20260902221642-33d065ed` → `0.0.0-20260914073114-cb465063`, run 34818240355,
sha256 verified). Eleven of twelve corelibs moved; only `corelib-c-cpp` was already at
its tip. Between the two generator builds lie **42 commits**, and they were not additive:
four drivers stopped compiling and two more compiled into something that no longer did
what it said. Every fix below is on Crucible's side — none of the six is a finding, they
are this repo owing the family an update.

**rust (both variants) — the verdict now arrives in two types.** generator#463 adopted
the §5.2.1 IStream contract: `IStream::feed` answers `Result<Status, Error>`, and
`sofab::Error` lost its `Incomplete` variant entirely. The reasoning is worth keeping,
because it is the same distinction `oracle/canonical.md` draws between `I` and `R`:
running out of bytes mid-field is an **outcome**, not a failure, since only the caller's
framing knows whether more bytes are coming. The generated whole-buffer entry points
(`try_decode`, `Decoder::finish`) *are* that framing, so they — and only they — fold a
trailing `Status::Incomplete` into `DecodeError::Incomplete`, which stays distinct from
`DecodeError::Sofab(InvalidMsg)`: unfinished is not malformed. `driver.rs` now matches on
`DecodeError`, treats both `Ok(Status::…)` as non-terminal mid-stream, and `build.sh`'s
per-variant preamble imports `DecodeError` beside `Probe` — it is generated code, not
corelib API.

**cpp (both corelib-cpp variants) — the receiver cap became a constructor argument.**
corelib-cpp#128 (§6.2.1, "no held limit, and no cap that can be left out") removed
`IStreamInline`'s and `IStreamObject`'s default: the library has no number to invent, so
the caller states one. The driver's hand-built stream must therefore state the **same**
number the generated `try_decode` states, or the chunked path would decode under a
different policy than the one-shot path and `oracle/chunk_invariance.py` would report the
difference as a divergence. So it mirrors generated code literally —
`SOFAB_MAX_DYN_BUFFERED_FIELD` where the build configured caps, `SIZE_MAX` otherwise —
rather than picking a value of its own. The c-cpp wrapper kept its one-argument
constructor, which is why `build.sh` now selects between the shapes with
`-DCRUCIBLE_ISTREAM_TAKES_LIMITS` instead of the driver guessing.

**dart — the pub package was renamed.** `sofabuffers` → `sofa_buffers_corelib` (the org
slug plus `corelib` in pub.dev's required form, the derivation every port follows). pub
verifies a path dependency's name against the target's own `pubspec.yaml`, so `pub get`
refused outright. Generated code had already followed the rename; the hand-written
`driver.dart` and `fuzz.dart` had not — the recurring shape where generated and
hand-written halves of one driver drift.

**typescript — compiled clean, crashed on record #0.** corelib-ts#161 ("one visitor
surface, heap-free codec, no views") made the output buffer the caller's (§6.6), so
`new OStream()` lost its allocating form; the driver's default encode path threw a
`TypeError` on the first input and the comparator reported it as a crash divergence. The
second break in the same commit was worse because it was **silent**: `FlushSink` became
`(buffer, start, end)` — coordinates rather than a subarray, since a view would be an
allocation per flush — and the driver's one-argument sink `(c) => parts.push(...)` would
have kept running while copying the whole window instead of the written region, i.e.
wrong bytes on the `SOFAB_FLUSH` axis, on a gate whose entire job is to prove the bytes
do not change.

**Decision: `drivers/ts/build.sh` type-checks before it bundles.** esbuild strips types
without checking them, which is how both TS breaks reached runtime — one as a crash on an
arbitrary input, one as bytes nobody would have questioned. A `tsc --noEmit --strict` pass
over `driver.ts` + the generated `message.ts` against the corelib source catches both at
build time and costs seconds. Every other driver's build already type-checks by virtue of
its compiler; TS was the only one where "it built" meant nothing.

### Decision: the §5.1 pass-through axis is retired, and inverted

`corelib-go` stopped compiling because `sofab.WithPassThrough` is gone — deleted on
2026-08-24 (`db4933b`) citing **CORELIB_PLAN §5.1.6**, which is normative at the
documentation tip (main@38c3736, re-read before acting): *"An encoder MUST NOT hand any
memory other than the installed output buffer to the sink."*

**The permission's whole life was fifteen days, and Crucible's axis was built inside it.**
documentation `27ad9a0` introduced it on 2026-08-08; `8d9e668` withdrew it on 2026-08-23,
as one of four prohibitions in the CORELIB_PLAN restructure that *"remove features rather
than adding rules"*. Crucible built the axis on 2026-08-17 — six days before it was
withdrawn — and kept it for three weeks after. The spec's own reason is worth quoting,
because it is the streaming argument and not a stylistic one: *"It only ever worked under
chunked encoding, and there it contradicted what a chunk is: a flushed unit may be a
fragment of a lower-layer protocol, framed by the caller — foreign memory in the middle of
that sequence is not such a fragment. Four sub-rules existed only to keep it safe; all
gone."* corelib-ts#161 states the same from its own side.

The straightforward repair would have been to delete the axis. What was done instead is to
**invert** it, because the assertion did not disappear — it flipped from *prove the
permission was exercised* to *prove it never happens*, and the driver already had the hard
part. `drivers/go/driver.go` kept `withinBuffer` and now applies it to **every** sink call
unconditionally, prints `foreign sink handovers=<n>` at clean EOF (printed even at zero, so
a reader can tell the check from a check that never ran) and **exits non-zero** above zero.

Two consequences follow, and both are deletions:

* **No gate wiring.** The encode gate's flush sweep already runs the stream surface at
  every declared size and already fails a driver that exits non-zero, so the §5.1.6 block
  in `oracle/encode_invariance.py` is gone rather than rewritten. An axis that needs no
  configuration needs no axis.
* **No `meta` declaration.** `pass_through=yes|no` is deleted from all eleven `meta` files,
  from `oracle/roster.py`, and as a column from `scripts/driver-audit.sh`. It was a real
  declaration while the permission was optional — which port takes it was the port's
  choice, and an absent key meant nobody had looked. §5.1.6 fixes the answer for every port,
  and a declaration whose only legal value is set by the spec is not a declaration.

`drivers/common/CONTRACT.md` now specifies the assertion instead of the variable. **Only
`go` implements it** — the other sink-capable drivers prove nothing about §5.1.6 today,
they merely do not contradict it, and extending the few lines to them is tracked in
`docs/TODO.md`. That is the honest state, and it is the same "a skip must be visible"
rule the retired axis was built under.

---

## Findings & tracking
Reproducers in `findings/<id>/`; catalog in `results/FINDINGS.md`; codegen-bug log
in `results/FINDINGS.md`. Fixes live in the **owning repos** (done in fresh contexts);
Crucible is the catalog + verifier.

**README pass across all twelve corelibs (2026-08-22/23) — what shipped is not what
was built first.** The corelib READMEs had drifted into spec commentary: 244 §-clause
citations across the twelve, a justification clause on most paragraphs, and changelog
material (removed helpers, benchmark figures measured against implementations that no
longer exist) sitting next to tables those figures no longer matched. All twelve are
now tightened and merged — corelib-go#125, corelib-cpp#122, corelib-c-cpp#147,
corelib-rs#94, corelib-rs-no-std#106, corelib-py#108, corelib-ts#159, corelib-java#100,
corelib-kotlin-mp#25, corelib-cs#97, corelib-dart#81, corelib-zig#76.

*The cut rule.* Remove justification, never facts: every assertion, example and table
stays, and per-symbol detail may only leave a README if it already lives in the port's
API documentation — the Docs badge target §9.4 designates. Measured after the fact,
**code and table lines are unchanged in all twelve** (corelib-go 141→132 code lines,
corelib-c-cpp 91→91 and 132→132) while prose fell 16–46 %. The spread is the point: go
and cpp lost ~45 % because they argued the most; corelib-c-cpp lost 18 % because a third
of it is footprint and Ir/op tables and its prose carries interop bounds an embedded
caller needs. **No line target** — a README already lean was left alone.

*Two review decisions changed the shape of the work, and both are the record here.*

**1. The README guards were built, then removed.** The first pass put a doc test in each
port — the §9 section list, the badge block, the §9.5 examples, §6.4's UTF-8 knob,
§9.6's `MIN_OUTPUT_BUFFER`, §6.1.1's closed name set, resolving links — proven to pass on
the *unmodified* README and to fail on deliberate damage before a word was cut. On review
that was judged too far: a test that goes red when a heading is renamed makes
documentation expensive to change, which is the opposite of what it should be. All of it
was removed, **including the pre-existing ones this repo had not written** — 11 whole
files and 9 individual tests across ten ports. Behaviour that was only asserted inside a
doc test was kept and moved to a test of its own rather than deleted with it (corelib-go's
decode-path ownership check is now `decode_ownership_test.go`).

*The guards earned their keep on the way out, though.* Their first run found **19 defects**
no existing test could see: invented top-level sections in **seven** ports (§9 forbids
them; corelib-cs even carried a comment asserting `## Feature flags` was de-facto family
shape, which go and cpp had already dropped); **corelib-dart never documented the raw
fp32-bytes path** CORELIB_PLAN §6.5 obliges a double-only target to expose, so a reader
following its README would have written a bit-inexact fp32 round trip; and a
**corelib-kotlin-mp guard that could never have run**, because Gradle's `jvmTest` did not
declare `README.md` an input and a README-only edit left it `UP-TO-DATE`. Plus stale facts
in four ports — a pinned Gradle version, two CI descriptions that no longer matched
`ci.yml`, three footprint figures no job compares against the tool that produces them.

**2. Testing the README's *code* is the part worth keeping, and it is now family-wide.**
The same review that rejected prose tests asked for the opposite of the opposite: every
port should run the example its README shows. Six had one already (cs, java, py, rs, ts,
zig); six did not and now do (go, cpp, c-cpp, rs-no-std, kotlin-mp, dart). Each puts the
example in a **real translation unit the compiler sees**, runs it — round trip, streaming
through a buffer far smaller than the message, decode fed one byte at a time — and checks
that every line (or call) the README shows stands in that compiled file. Each was
negative-tested by corrupting one line of the README. corelib-kotlin-mp's
`build.gradle.kts` now declares `README.md` an input for exactly the reason above.

*Measured figures left the READMEs too*, on the same review: they belong to the
cross-language arena, which runs every port on one host under one methodology, and a table
taken on one contributor's machine goes stale silently. **Two exceptions stay** — the
sibling comparisons `corelib-c-cpp` ↔ `corelib-cpp` and `corelib-rs-no-std` ↔ `corelib-rs`.
Two ports of the same language for opposite use cases can only be chosen between on their
performance and footprint difference, and nothing outside those READMEs compares them.
Those tables were then **re-measured** with valgrind and the ARM/AVR/RISC-V cross
toolchains installed for the purpose: all 30 Ir/op values of the C/C++ pair, all four
c-cpp footprint tables and the per-switch table, and rs-no-std's 24 flash/RAM values
reproduce **exactly** — nothing needed changing. Two figures remain unverified and are
recorded as such: the arena MB/s row (the arena is a separate repo) and c-cpp's
`SOFAB_DISABLE_LAZY_SEQ_SUPPORT` column, whose ~6 Ir/op delta the single-shot method
cannot resolve. Reconciling the Rust pair did surface three **contradictions** between the
two READMEs (1.3× vs 1.4× micropb, ~7.0 vs ~6.8 KB, 1.4× vs 1.5× prost); each was settled
in favour of the repo the figure belongs to.

*One finding filed upstream.* **G-0040** — the TypeScript backend gives every generated
message class `decodeFrom` and `decodeInto` alongside `decode`, and §6.1.1 names
`decode_from` and `decode_into` among the spellings a port must not invent, permitting only
a casing adaptation. Attribution is codegen and was established, not inferred: the corelib
is schema-agnostic and emits no message classes, and grepping every backend's output under
`drivers/*` finds the two names in the TypeScript output only, where Zig names the same
entry point `decoder()`. Filed as [generator#384](https://github.com/sofa-buffers/generator/issues/384).
The neighbouring case — Go's `Decode<Name>From` against §6.1.1's `decoder()` — is raised in
that issue as a separate question rather than folded in, since the words there are not
literally `decode_from`. **One cosmetic item is left open**: corelib-cs' docfx emits
`InvalidFileLink` for the logo in `docs/index.md`. It is a build-time validation
warning only — docfx resolves the link against the markdown file's own folder, while the
`resource` rule copies `assets/**` into the site root, where the path is correct. The
published page renders the logo; verified by building the docs.

*The workflow script is kept*, at `.claude/workflows/corelib-readme-tighten.js`: one agent
per repo, strictly sequential because the agents build and test inside the shared `vendor/`
checkouts and two concurrent build jobs corrupt each other. It drove nine of the twelve;
one agent was refused by a safety classifier reading a stale timing instruction, and that
port was finished by hand. Its post-processing had one defect worth recording — it reported
a guard as "unproven" when the guard had *failed on the unmodified README*, which is the
recipe's designed outcome for a port with a real §9 violation, not a broken guard.

**Nightly 32444261107 (2026-08-21) — one new camp, and it is a missed site of a class we
had already closed.** The run was otherwise unremarkable: ~11.1 M execs, 51 new inputs
harvested by the Go steering engine (which is reporting its harvest again since #166), no
crashes, no sanitizer hits, no `slow-unit-*`. It exited non-zero on a single five-byte
input, `ce 0c 22 e3 30`, where **py-cython and py-pure alone say `INCOMPLETE`** and the
other fifteen drivers reject it.

Triaged to **F-0062 / G-0039** ([generator#377](https://github.com/sofa-buffers/generator/issues/377)): generated Python checks a **blob wrapper-array element**'s
`maxlen` *after* `d.bytes()` rather than at the `fixlen_word`, so an element that is both
over-`maxlen` and truncated reaches end-of-input before the check runs. Write-up and the
five vectors are in `findings/F-0062-py-blob-array-element-maxlen-checked-after-payload/`.

**This is the F-0043 class at a site generator#267 never covered — not a regression of
it.** That ticket is scoped `[rust, rust-no-std, java, csharp, zig]`, and the control
`56 1a e3 30` proves Python's *plain*-field path is fixed. What survives is the blob
**wrapper element**, which is the one site of five in the generated `message.py` that does
not use `fixlen_len()`; the string wrapper element one field earlier does. Deciding this by
reading the emitter rather than by re-running the old reproducer is what kept it from being
filed as "F-0043 came back".

*Attribution — the generator, established not inferred.* `maxlen` is a schema fact, so
corelib-py cannot know it and `INCOMPLETE` is the only answer it can give for a declared
780-byte blob with no payload. Its `schema_bounded()` docstring hands the obligation to the
caller in as many words — declaring is "a **promise to enforce**" — and that call *is*
emitted here, so the generated code switches the receiver-side `max_blob_len` cap off and
then enforces nothing at the word. The wrong verdict is what the oracle sees; the removed
cap is why this is worth fixing promptly. Both Python profiles fail identically (so: not
the Cython path), and within one language `string_array` and `nested.bytes_field` are both
correct (so: one emitter site, not the wrapper machinery or the blob type).

*The controls are the deliverable, not the reproducer.* Four of them, each changing exactly
one thing; the load-bearing one is `ce 0c 22 23` — the same truncation with an in-bound
declared length, unanimously `INCOMPLETE` including Python. Without it, a "fix" that simply
dropped the bound would also turn the finding green. Filed with them for that reason.

**Decision — the camp goes into `results/known-clusters.txt` while the finding is open.**
The file's rule is that a camp belongs there once *explained*, not once *fixed*; leaving it
out would keep the nightly red on a catalogued finding, which is precisely the cry-wolf
failure the file exists to prevent. The row names the reason and carries the instruction to
delete it when the fix lands, so a return then reads as NEW. Verified: `2/2 camps accounted
for, no new camp`.

*Measurement.* CI's 10 969 inputs merged into the local corpus, 19 157 → **19 847** (union,
not minimized, per the 2026-08-03 policy). Clustered at the `main` family — corelibs at
their 2026-08-21 tips, sofabgen `0.0.0-20260821072613-fdb72c0ea113`: **9 127 agree, 10 720
diverge → 2 camps**, the benign java/kotlin-jvm `incomplete_value` row and this one. So
nothing else new surfaced in a corpus nearly twice the size of CI's.

*Two environment notes, neither a repo defect.* **`kotlin-native` was missing from this
workspace and has been installed.** The image predates `34c0702` (2026-08-18), the commit
that added both the Kotlin driver and the Dockerfile's Kotlin/Native stage — so
`KONAN_DATA_DIR=/opt/konan` was set but empty, `kotlinc` had no native front-end, and
`roster.sh build` aborted the whole gate rather than compare a subset (by design). Fixed by
running that Dockerfile stage's own steps against the live container: the
`kotlin-native-prebuilt-linux-x86_64-2.4.10` distribution plus the LLVM 21 / LLDB / libffi
dependencies it fetches lazily on first compile — 1.8 GB under `/opt/konan`. **The Dockerfile
needed no change**; a devcontainer rebuild would have sufficed. The first local measurement
therefore ran on 16 of 17 drivers and was **re-measured on all 17**: identical counts, with
`kotlin-native` rejecting `r0` exactly as CI reported.
Second: a **stale compiled `.so` survived the vendor checkout** again —
`vendor/corelib-py/build/lib.../_speedups*.so` — and was removed before measuring. That is
the same trap as 2026-08-18 on corelib-py#96, and it would have been measured against the
*old* Python corelib had it stood.

*The other two oracles were run over the same corpus, since the round-trip oracle is not
the whole net.* The **materialized** (element-access) pass is green — 111 × 16 drivers, 0
divergences, and 0/111 on the C-anchor conformance check, so no value defect hides behind
the agreeing verdicts. The **chunked** pass (`--modes chunk,scrub`) is green too: 16
chunk-capable drivers x 19 847 inputs x 7 chunkings, **0 chunk-invariance mismatches**,
`kotlin-native` included (39 min). `split` was deliberately omitted, as its per-`k` sweep is
~44 h over a fuzzed corpus (`docs/TODO.md`).

**The encode pass over the same corpus did not complete — and the cause was this repo's own
gate, now fixed.** It printed `differential comparison over 19847 input(s)` and exited 1 with
no summary, no divergence count and no traceback, which reads exactly like a killed process;
OOM was the first hypothesis and it was **wrong**.

`scripts/run-encode.sh` used `run.sh` only to build the roster — but `run.sh` also *runs the
differential comparison* and takes `CORPUS` from the environment. Unpinned, it inherited the
encode gate's own `CORPUS` and compared all 19 847 inputs; that corpus has 10 720 legitimate
divergences, so the comparator exited non-zero, `set -e` aborted the script, and
`encode_invariance.py` never started. The silence is the same bug's other half: `run.sh`'s
stdout — the summary — goes to `/dev/null`, so only the stderr progress line survives.

The twin gate is the proof: `scripts/run-chunked.sh` pins `CORPUS="$ROOT/corpus/seeds"` for
its build step and therefore passed on the same corpus in the same session; `run-encode.sh`
did not. Reproduced on a 3-input corpus (identical signature) before fixing, and fixed by
pinning the corpus the same way — with a comment naming the trap, since the sibling pins it
without recording why and the wart was latent there too.

**Scope beyond this session: the gate was unrunnable over any corpus containing divergences**
— which is exactly what `docs/CI.md` and the check-nightly procedure point it at
(`CORPUS=corpus/interesting ./scripts/run-encode.sh`). Anyone who ran that step got a silent
exit 1 and no encode coverage at all.

*With the gate fixed, the run itself is clean — and its one red line is the gate working as
designed, not a defect.* 17 drivers x 19 847 inputs: **16 report 0 mismatches**; `go` reports
1. That 1 is **not** a byte divergence and not a §5.1 refusal failure — it is the
`0 handovers` branch of the pass-through check, which increments the counter on purpose
(`oracle/encode_invariance.py:300`). `go` is the only port declaring `pass_through=yes`; the
gate granted the permission and the driver exercised it zero times, and the gate refuses to
call an unexercised configuration passing — the vacuous-green shape it exists to prevent.

**The cause is the corpus, not the port.** The same driver over `corpus/structured` reports
**6 handovers, 0 mismatches, OK**. So the permission is wired and works; `corpus/interesting`
simply carries no *accepted* input whose payload clears the port's threshold — unsurprising,
since only accepted inputs re-encode and most of a fuzzed corpus is rejected. Established by
running both corpora, not by reading the driver.

**Consequence to know before the next run:** the encode gate over `corpus/interesting` will
keep reporting that single `go` line until the fuzzed corpus grows a large-payload accepted
input. It is a coverage statement, not a regression. If that proves noisy, the pass-through
axis belongs on `corpus/structured` while the surface/flush axes run on the fuzzed corpus —
not yet decided, and deliberately not changed here.

*A note on that pass, because the first attempt looked like a finding and was not.* It first
died with a `TimeoutExpired` on the cpp driver, which reads exactly like a hang. It was the
fixed 120 s per-feed cap in `oracle/chunk_invariance.py` — a cap that file's own comment
documents as too small for a fuzzed corpus, and makes overridable via `CHUNK_FEED_TIMEOUT`.
One driver run gets the *whole* corpus, so the cap scales with corpus size: at 34.5 MB and
`SOFAB_CHUNK=1` that is 34.5 M single-byte feeds. Re-run at `CHUNK_FEED_TIMEOUT=2400` it
passes clean. The skill's step-6 command line does not mention the override; anyone running
that pass over a grown `corpus/interesting` needs it.


---

**The nightly's second steering engine has been throwing its whole harvest away since
2026-08-14 (found 2026-08-18, triaging run 32096008437).** The nightly's *own* verdict was
quiet — one camp, already accounted for, no crashes — but the run was red in a place nobody
has to look at: the Go step is `continue-on-error`, so its failure never coloured a run.
Five consecutive nightlies (2026-08-14 … 2026-08-18) end that step with the same three
lines and nothing else:

```
PASS
ok  	crucible/driver/go	452.244s
##[error]Process completed with exit code 1.
```

`PASS` means the fuzzing itself was fine. What is missing is everything `fuzz-go.sh` prints
*after* it — the harvest count, the crash scan, the corpus total. The step died between the
fuzzer stopping and its first report.

*Which line, established rather than guessed.* Exactly one command in that stretch had its
stderr discarded — `PKG=$(cd "$GODIR" && … go list … 2>/dev/null)` — and the script runs
under `set -e`, so a failing `go list` ends it instantly and silently. Replaying the old
script against a `go` shim whose `list` always fails reproduces the CI log exactly: `PASS`,
`ok`, exit 1, not one further word.

*Why it earns a session.* The C pacemaker is saturated on this schema. Over its full
30-minute budget in this run it moved `cov: 667 → 667`, `ft: 4731 → 4732`, `corp: 481 → 482`
— one new feature, one new unit, in ~7.7M executions, every other event a `REDUCE`. The Go
engine, on a quarter of that budget, reported **194 new interesting inputs** (its corpus
10493 → 10687) in 7m31s. Those are precisely the inputs a C-steered corpus does not reach,
which is the whole reason the second engine exists — and every one was dropped, five nights
running. `nightly.yml` caches only `corpus/interesting`, so nothing survived in `$GOCACHE`
either.

*The fix, and what it deliberately does not do.* `scripts/fuzz-go.sh` no longer lets cache
discovery fail the step: `go env GOCACHE` and `go list` are each guarded, their stderr is
**printed** rather than discarded, the import path falls back to the `module` line of
`drivers/go/go.mod` (the one line that `go list` call was after), and the cache directory
falls back to a search for the single `FuzzProbe` directory under `$GOCACHE/fuzz`. A harvest
that finds nothing now says so out loud. The step still exits with `go test`'s own status,
so a Go panic remains a crash finding rather than a harness error.

Verified both ways in a worktree: with `go list` working, 465 inputs harvested, exit 0; with
the shim making it fail, the warning and the underlying error are printed, the `go.mod`
fallback takes over, 483 inputs harvested, exit 0.

*And with the error finally visible, the cause took one run.* A dispatched nightly on the fix
(run 32126917676) printed what five nights had swallowed:

```
==> [go-fuzz] WARNING: 'go list' failed — falling back to go.mod:
    error obtaining VCS status: exit status 128
    	Use -buildvcs=false to disable VCS stamping.
==> [go-fuzz] 41 new input(s) harvested into interesting
==> [go-fuzz] corpus now 10319 input(s); go test exit 0
```

`go list` stamps VCS metadata, which shells out to git; in the CI container the checkout is
not owned by the build user, so git exits 128 and takes `go list` with it. `go build` and
`go test` never trip it, which is why only this one call died. The call now passes
`-buildvcs=false`, so the nightly stops relying on the fallback — the fallback stays, because
the lesson is that this step must not be able to die of a lookup. That run also carried the
whole fix end to end: **41 inputs harvested, step exit 0, no red step in the run.**

**The streaming gates' feed cap is sized for the hand-written corpora, not for a fuzzed one
(measured 2026-08-18).** Step 6 of a nightly triage points `run-chunked.sh` at
`corpus/interesting`. Over tonight's 10270-input corpus that died with
`subprocess.TimeoutExpired ... timed out after 120 seconds` on `cpp`, after `c`, `rust-std`
and `rust-nostd` had each passed 7 chunkings — which reads exactly like a hang in one driver.

It is arithmetic. `feed()` hands a driver the **whole corpus in one run**, so the cap scales
with corpus size rather than with an input, and `SOFAB_CHUNK=1` turns 12.5 MB into 12.5M
single-byte feeds. Measured on the `cpp` driver, quiet machine:

| inputs | whole-message | `SOFAB_CHUNK=1` |
|---|---|---|
| 500 | 0.13 s | 6.34 s |
| 1000 | 0.11 s | 12.69 s |
| 2000 | 0.17 s | 35.94 s |
| 4000 | 0.32 s | 79.08 s |

Linear, ~12500 inputs/s whole against ~50/s at one byte at a time; 10270 extrapolates to
~200 s against a 120 s cap. No input hangs — the same corpus completes whole in under a
second.

CI never meets this: `replay.yml` runs the chunked gate over `corpus/regression` and the
seeds, which are small. Only the manual step-6 pass over a fuzzed corpus does, and there the
fixed cap turned a legitimate long run into a traceback. `CHUNK_FEED_TIMEOUT` (and
`ENCODE_FEED_TIMEOUT` for the encode twin) now override it, default unchanged at 120.

*With the cap sized, the pass ran, and it is green:* **10270 inputs x 7 chunkings x 14
drivers, `TOTAL: 0 chunk-invariance mismatch(es)`** — the first time this gate has been run
over a fuzzed corpus. It took **1220 s**, not the "roughly two hours" this entry first
predicted: that extrapolated from `SOFAB_CHUNK=1` on the slowest driver, and the larger chunk
sizes are far cheaper than the one-byte cut. `py-cython` and `py-pure` report the scrub config
*not applicable* — their pull Decoder copies bytes on arrival, so no borrow is observable —
counted as neither pass nor fail.

**Nightly 32096008437 (2026-08-18) triaged — the camps are quiet.** CI's own clustering
reported `baseline: 1/1 camp(s) accounted for`: the benign `I:… | I:java` payload axis that
is the single live row in `known-clusters.txt`. The artifact carried **no crashes**. CI's
corpus 10148 → 10270; merged into the local union corpus **17870 → 19157** (+1287, the local
accumulation being the larger of the two). Nothing was filed and the baseline is unchanged.

*One camp had to be chased down before it could be dismissed, and the procedure is what sent
it.* A local re-cluster at `TIMEOUT=5` — the value the `check-nightly` skill prescribed —
reported a NEW camp: `TIMEOUT:py-pure`, 2 inputs of 19157. It is the spurious class
`results/CLUSTERS.md` already describes, and this session added two more measurements of it:

- the accused input decodes in **1 ms** through *both* Python profiles, rejecting like
  everyone else, and all 15 drivers agree on it at a longer budget;
- a **second pass at the same `TIMEOUT=5` accused a disjoint set** — two different inputs,
  the first no longer among them — while the machine's 15-minute load average sat at ~19.

*The other two nets over the same corpus.* The materialized-value oracle is **green**:
10270 inputs x 15 drivers, **0 divergences** (0 crash, 0 timeout). The encode gate reports a
single counted failure for `go`, and it is not an encoder defect — it is the gate saying the
string/blob **pass-through** permission was granted and never exercised (`0 handovers over
10270 input(s)`), because nothing in this corpus carries a payload above the port's
threshold. A configuration that asserts nothing is counted as a failure by design; the
corpus, not `corelib-go`, is what does not reach it.

Always `py-pure`, which is simply the slowest driver in the roster. The same corpus at
`TIMEOUT=30` — the nightly's own budget — reports **`1/1 camp(s) accounted for`, no new
camp**: the timeout camps disappear completely rather than moving. So the skill now
prescribes `TIMEOUT=30` (the nightly's own value, for the reason CLUSTERS.md records) and
says to replay an accused input on its own before believing a `TIMEOUT` camp. A tight budget
measures the machine, not the drivers.

**The chunk-boundary findings are now guarded against chunk boundaries (2026-08-18).**
F-0058, F-0060 and F-0061 were promoted into `corpus/regression` on 2026-08-16, and every
gate replaying that corpus feeds each record **whole** — so what stood guard was their
one-shot verdict, not the behaviour they were filed for. The write-ups and the corpus README
said so in as many words rather than implying a guard they did not have, which is why this
was a known gap and not a discovered one. `replay.yml` now runs the chunked gate over that
corpus as a second step.

*Measured before wiring, not after:* **239 inputs x 6 chunkings x 14 drivers, 0 mismatches**,
about ten seconds once the drivers are built — and they already are by that point in the
workflow, so the step is nearly free.

*`--modes chunk` only, and the reason is arithmetic.* The split sweep is O(maxlen) **per
driver**; over 239 inputs it does not fit the budget, which is the separate scaling item in
`TODO.md`. Fixed-size chunking still crosses every internal boundary at six different
offsets, which is what these three findings need.

*The guard was proven able to fail.* Appending one byte to a driver's output **only when
`SOFAB_CHUNK` is set** turned the new step red with **522 mismatches**, naming
`F0058_r2_realloc_rebases_first.bin` among them. That is the difference between a corpus a
step points at and a corpus a step actually re-feeds — worth establishing, because a green
gate over vectors it silently skipped would read exactly like a green gate that guards them.

**corelib-py#96 merged, verified — and the first verification was wrong (2026-08-18).**
The `SofaStateError` split filed yesterday landed upstream the same evening, in the shape
the write-up proposed: a deprecated alias of `SofaRangeError` for the caller-mistake half,
and the four type-mismatched reads now returning `None` and skipping the field per §7.3.
Re-measured here rather than taken from the merge — the rule that a closed upstream issue
is a reason to re-measure, never a substitute for it, which this repo has now learned three
times (generator#293 → #295, generator#300, and this).

*The first measurement said the fix had not worked.* All four reads still raised. The cause
was not the fix: a compiled `_speedups` artifact from **before** it was still sitting in
`vendor/corelib-py/src/`, where a `git checkout` does not remove it, and `sys.path` order
made it win over the freshly checked-out sources. Removing it and rebuilding gave the
correct answer on both engines. **The stale-build rule reaches further than the drivers'
own outputs** — a corelib's build products live inside the vendored checkout and survive
exactly the operation one performs to get new code.

*Crucible's own dead row went with it.* `drivers/python/driver.py` mapped `SofaStateError`
to the `usage` class; with the alias in place `type(e).__name__` can never spell it again,
and mapping it would now be wrong in the other direction — an alias of `SofaRangeError` is
§6.3's `InvalidArgument`, i.e. `argument`. **No source of `usage` remains in the roster.**
The per-line check added yesterday therefore guards a class nothing can emit, which is the
point of keeping it: it makes the state unreachable rather than merely absent, including
for a driver added later.

*One stale citation found while editing:* `canonical.md` still said the receiver-limit
"heap note is pending upstream (generator#102)". CORELIB_PLAN §6.2.1 closed that hole, and
`policy.yaml` was corrected yesterday while this copy was not — the same
description-in-two-places drift CLAUDE.md warns about, caught only because the paragraph
happened to be under the cursor.

**A forbidden reject class cannot be caught by comparing drivers (2026-08-17).**
The "finer reject-class taxonomy" item had been open since 2026-07-17 asking for a
two-tier grade to be *invented*. Re-read against the spec, the taxonomy turned out to be
already decided — CORELIB_PLAN §6.3 fixes it at five codes and **abolishes one category
outright**: *"a type-mismatched read is not an error at all […] there is no result code
for 'invalid usage'."* So the work was to enforce a decision, not to design one.

The mechanism is the part worth recording. `reject_class` has been a **hard** axis since
2026-08-16 and fires zero times — but it compares drivers, so it only ever fires on
**disagreement**. A class the spec says cannot exist is invisible to it: if every
implementation named the same forbidden class, the run would be unanimous, and unanimity
is what green looks like everywhere else. **Agreement is the wrong instrument for a
question about a single line.** The class of each line is therefore judged on its own,
whatever the others said.

Three groups, owned by `oracle/canonical.md`: `invalid_msg` / `limit_exceeded` expected;
`argument` / `buffer_full` / `other` legal but **reported** (§6.3 permits
language-specific conditions, yet on the decode path each means a generated layer erred
where the family cleanly rejects — the F-0003 / F-0008 shape); `usage` **forbidden**.

*Measured before the check existed, not after:* across `corpus/interesting` (6000 inputs),
`crashes`, `regression`, `conformance`, `seeds`, `union` and `structured`, over all fifteen
drivers, **every reject is `invalid_msg`**. The check starts green and exists to keep it
so. Proven able to fail with fake drivers rather than argued: unanimous `usage` exits 1,
mixed `usage` exits 1, `other` warns at exit 0, `invalid_msg` is silent.

*One live source — measured, then filed.* `corelib-py` still defines
`SofaStateError` ("API misuse, e.g. reading a value of the wrong type for the current
field") and `drivers/python/driver.py` maps it to `usage` — a code for precisely the case
§6.3 says is not an error at all. It never fires: the generated §7.3 guards skip a
mis-typed field before any read reaches it, which is what the spec says should happen. So
the fuzzer cannot reach the path at all — this came from reading the clause, not from a
failing run, and the first move was to build the reproducer the repo's own rule demands: 4
wire bytes, identical on both engines. **corelib-py#96** followed, splitting the seven throw
sites into three encoder ones that rename to `SofaRangeError` (already §6.3's
`InvalidArgument`) and four decoder ones that must not raise at all; `_take_scalar` guards
both conditions in one place and has to be split. corelib-cpp/-java/-cs removed the code
years-equivalent ago and skip per §7.3, so py is the last port carrying it.

**The pass-through axis, and what a one-port feature is worth testing (2026-08-17).**
The §5.1 permission found in the spec re-check below is now gated. The decision worth
recording is what to do when a survey says **one port of eleven** implements a feature.

The survey came first, by reading each corelib rather than guessing: only `corelib-go`
has it (`WithPassThrough(bool)`); eight ports say "no pass-through" in their own README,
and `cs`/`java` do not mention it because a UTF-16 port has nothing to hand over — its wire
bytes do not exist until the encoder transcodes them. That is now `meta`'s `pass_through`
key, asserted by `driver-audit.sh`: an absent declaration fails, `no` does not. **An absent
key is nobody having looked; `no` is somebody having checked.**

*Built it anyway, for a reason that is not "completeness".* The permission is
**wire-neutral** — §5.1 says the output is byte-identical either way — so both existing
oracles are structurally blind to it by construction, not by omission. That is the same
class as the chunk-lifetime question, which is what produced F-0058 and F-0060. A path
nothing can observe is exactly where a defect survives, and the axis costs one extra run.

*The half that makes it real.* Asserting only "the bytes match" would be vacuous: a port
that accepted the permission and quietly copied anyway satisfies it trivially. So the
driver reports `passthrough handovers=<n>` at EOF and **zero fails the gate**. Both failure
modes were provoked rather than assumed — corrupting one passed-through byte turned it red
on exactly the two vectors that hand a run over, and running it over a corpus with no
payload above the threshold turned it red with "0 handovers".

*Two measurements worth keeping.* corelib-go passes a **blob** run through once it exceeds
the output buffer but a **string** only past 4096 bytes, so at `probe`'s scale only blobs
reach the path — legal, since §5.1 lets a port ignore the permission entirely. And the
corpus triggered it **once in 110 vectors** until `ba_maxlen_full` (five maxlen-64 blob
elements) was added; the wire-order rule — buffered bytes drained before the passed-through
run — is now exercised five times per input rather than once.

*What is deliberately not covered, and said out loud on the gate's own output.* The
fourteen ports declaring `no` are not exercised: they do not recognise the variable and
would exit 0 having ignored it, which is indistinguishable from honouring it when the bytes
are identical either way. Their rows read "pass-through declared absent (not exercised)"
rather than implying coverage. Making the refusal assertable is per-driver work, filed in
`TODO.md` — until then `pass_through=no` is believed, not verified.

**Every open spec question re-read at the tip; three were stale and one clause is new
(2026-08-17).** Both spec documents were read in full at documentation `main@dd2866b`
(`MESSAGE_SPEC.md` at `4a517b5`, `CORELIB_PLAN.md` at `e34c78d`) rather than trusted from
notes, and the spec repo has **zero** open issues — every question Crucible ever filed is
answered. Four results, in the order they matter:

- **A finding was nearly filed against conformant behaviour.** Measuring WP-08(c) (an
  explicit `[]` against a non-empty declared array `default`) produced what looked like a
  defect: an empty wrapper frame at `def_arr` decoded to the declared `[7, 9]` on all ten
  heap drivers instead of `[]`. It is **MESSAGE_SPEC §7.3** — the field is a *compact*
  numeric array, so a `SEQ_BEG` frame is a wire-type mismatch, which MUST be skipped, MUST
  NOT be `INVALID`, and MUST NOT be decoded into the declared field. The explicit-empty
  spelling for that field is **§3's compact `M = 0`**, which every driver does preserve.
  Two clauses, both normative, both missed on the first pass. The vectors are committed and
  the two mis-typed ones kept deliberately, since a §2-shaped reading expects `[]` there.
- **`policy.yaml` carried a spec hole that had been closed.** Its `limit_exceeded` note read
  "not yet in MESSAGE_SPEC — SPEC HOLE to file upstream". **CORELIB_PLAN §6.2.1**
  ("Receiver-side technical limits", normative) names the three `max_dyn_*` caps, makes
  exceeding one a policy rejection distinct from `INVALID`, forbids reporting it as
  `InvalidMessage`, gives it the error code `LimitExceeded` (§6.3), and states that
  conformance testing compares implementations configured *identically* — a description of
  what limit mode already does. Two further citations in the same file were stale in the
  same direction: the lazy-hold-back clause is in `main`, not on the POC branch, and the
  embedded-NUL note was adopted — deliberately as **non-normative** interop text, which is
  as far as F-0018's carve-out will ever be blessed.
- **The two "unspecified streaming contracts" had been answered twelve days earlier**
  (documentation#36/#37, closed 2026-08-05), and neither answer was a compromise. Chunk
  lifetime went **against borrowing** (§6: a fed chunk is borrowed only for the duration of
  `feed`), which corelib-zig had already complied with via generator#296. The minimum caller
  buffer became a **declared constant** rather than a fixed floor: §5.1 explicitly *retires*
  the one-byte rule and requires `MIN_OUTPUT_BUFFER` (1, or the largest reserved run, capped
  at 20). Crucible's encode gate had already tracked that rewrite on 2026-08-11; the TODO
  entry describing the questions had not.
- **One clause is genuinely new and untested.** §5.1 gained *"Pass-through of a divisible
  run"* on 2026-08-08 — an encoder MAY hand a `string`/`blob` payload straight to the sink.
  The term appears **nowhere** in this repo. It is wire-neutral, so both oracles are
  structurally blind to it; what is assertable is the borrow lifetime (the encode-side twin
  of `SOFAB_CHUNK_SCRUB`) and its mutual exclusion with taking the buffer. Filed in
  `TODO.md`, first step static: find out which backends implement the permission at all.
  Related: §6.3 now states there is **no** result code for "invalid usage", while
  `oracle/canonical.md` still admits `usage` and `other` reject classes — states the spec
  says cannot occur, and a family-wide one would be unanimous and therefore green.

**Two of the three soft axes were legacy, and the union pass had never been promoted — both
measured, then fixed (2026-08-16, last).**
The deliberate leniencies were reviewed the same way the carve-outs were: by measuring whether the
reason still holds, not by re-reading it.

*Three comparison axes were soft because "the per-language error taxonomies are not aligned yet" —
a Phase-1 statement nobody had re-checked.* Counted across `corpus/interesting` (17870 inputs),
regression, structured, conformance, seeds and limit mode:

| axis | occurrences | verdict |
|---|---|---|
| `reject_class` | **0** | soft protected nothing → **hard** |
| `limit_class` | **0**, including in limit mode itself | **hard** |
| `incomplete_value` | **5471** | stays soft — and now for a measured reason |

Every one of the 5471 is the same thing: java hands back what it had already read when the stream
ended mid-field, where the other fourteen hand back nothing. The verdict is unanimous (`I`
everywhere); only the payload differs. Hardening it would mean 5471 red lines for one catalogued
behaviour. The other two were the opposite: leniency for a disagreement that no longer happens, and
which would have hidden the first real one — the same bytes cannot be broken for two different
reasons, so a split there means one side is wrong.

*The union pass was report-only, and the project's own rule says it should not have been.* Ground
rule 4: an axis is report-only **until it is green or every divergence it surfaces is catalogued**.
It has been green for weeks — `wiretype` 77 vectors, `reserved_subtype` 28, `truncation` 13,
`repeated_id` 8, `empty_frame` 6, `overbound` 4, `tolerance` 7, all zero — while `sweep.sh`'s own
comment called promotion "a follow-up". Three sibling axes were promoted the day they went green;
this one was forgotten, and a test that cannot fail is not a test. The `|| echo "REPORT-ONLY"` is
gone.

**Every gate re-run on the tightened policy: seeds, regression, conformance, the 17870-input corpus,
limit mode, and the sweep family including the now-blocking union pass — all green**, 0 divergences.
Which is the expected result and also the point: the tightening costs nothing today and catches the
first case tomorrow.

**The cluster baseline survives a roster change now — rows match on the drivers they name
(2026-08-16, last).**
The stamp shipped earlier the same day made the report honest; this makes the file keep working. A
baseline row and the current partition are both projected onto the drivers they have **in common**,
so a signature written before a driver existed still matches, and adding a driver no longer forces a
re-record. The `# roster:` line stays as context and is no longer a gate.

*The loosening is bounded on purpose, and the boundary is where the value is.* Two things still turn
a camp NEW: a driver the row **does** name landing on the other side of the split — real movement,
which is exactly what the baseline exists to catch — and a driver the row does **not** name sitting
**alone** in a camp, agreeing with nobody.

**The first cut got that second case wrong, and the test caught it.** Projection alone let a
brand-new driver alone in a camp match a row that had never heard of it, and the run announced that
it "joined an existing camp" — about a driver agreeing with no one. That is precisely the masking
the open item had warned about, produced within an hour of writing the code that was supposed to
avoid it. An unknown driver now counts as accounted for only where it shares a camp with a driver
the row names.

*Verified on four cases:* unchanged baseline → accounted; a baseline predating three drivers that
joined existing camps → accounted, with a per-camp note naming them; a driver moved between camps →
NEW; a driver alone in a new camp → NEW.

**The cluster baseline now says "roster changed" instead of inventing nine findings (2026-08-16,
earlier).**
Every signature in `results/known-clusters.txt` names every driver, so adding one invalidates all of
them at once. On 2026-08-05 that produced **"9 NEW CAMPS, 0/9 accounted for"** — six were the old
rows with two new names inside them, three were a driver changing camp for a catalogued reason, and
zero were new root causes. Maximum alarm from the mechanism that exists *because* nine genuinely
unexplained camps once accumulated unread; a cry-wolf failure on the one check whose whole job is to
be believed.

**Decision: record the roster, and check it before comparing anything.** The baseline carries a
`# roster:` line naming the drivers its signatures were recorded against. When that disagrees with
the drivers running, the run reports the difference and stops rather than listing every camp as new.
A baseline with no stamp is refused for the same reason: without it there is no way to tell which of
the two situations you are in.

*This does not make the baseline survive a roster change — nothing here does, and the file still has
to be re-recorded.* What changed is that the run now states the truth about itself. The useful half —
comparing camps modulo drivers absent from the baseline, so a driver *joining* a camp does not
invalidate the row and only a driver *moving* does — is in `TODO.md` at roughly four
hours, because it needs care not to mask real movement.

*The test found a bug in the test's own subject, which is the point of writing tests before
believing code.* The first parser accepted a wrapped roster line and swallowed every ordinary
comment containing a comma, inventing driver names out of prose — the run then reported a roster
change against a roster made of sentence fragments. Continuation support is gone: one line, no
wrapping.

**`results/FINDINGS.md` is generated from the write-ups now, and the checker that policed it shrank
by a quarter (2026-08-16, last).**
The index was maintained by hand beside the write-ups and carried **no fact of its own**: the id is
the folder name, the title the write-up's heading, the state its `**Status:**` line. Two copies of
the same facts drift, and on 2026-08-03 they had drifted 46 times. The answer then was a checker —
241 lines of Python parsing a markdown table to police a copy. Asked plainly whether a tool that
validates a markdown file is a sensible thing to own, the honest answer is no: it is a symptom of
keeping structured data in prose.

**Decision: remove the copy instead of automating its supervision.** `scripts/gen-findings.py`
renders the index from `findings/*/NOTES.md`. Two fields moved into the write-ups to make that
possible — `**Issue:**` (the upstream ticket, previously only in the index) and `**Codegen:**` (a
`G-00NN` that is the generator side of this finding). The codegen entry is *stored*, not derived:
11 of the 21 paired rows carry a ticket different from their finding's and 6 phrase their title
independently, so a derivation rule would have been a rule plus six exceptions.

*The migration was verified as a round-trip, not by reading the result.* Same **99** ids, same
pairings, same states, same ticket cells before and after. Only the title text changed, by
intention: the index now shows each write-up's heading instead of a separately maintained summary
that had been truncated by hand at anywhere between 219 and 229 characters.

**What this deletes rather than automates.** The index can no longer disagree with a write-up about
a state, a pairing or a ticket, because it no longer holds those facts. The tally line — wrong by
eight entries this morning, and the one number a reader sees first — is counted, not typed, so the
open item asking for it to be checked is closed by construction. `check-catalog.py` is down from 241
to 176 lines and asserts only what generation cannot: that the committed index is current
(regenerate-and-compare, the shape `materialize.sh` already uses for the schema table), that every
write-up declares a state, and the `**Guard:**` rule. Both failure paths were exercised on purpose —
edit a heading and the index reads stale; delete a `Guard:` line and that finding fails.

**The allow list is enforced, and the divergence it describes is now exercised instead of avoided
(2026-08-16, last).**
`oracle/policy.yaml` has always had two halves: five axes saying which kinds of difference fail a
run, and a list of specific inputs allowed to differ for a documented reason. Only the first half
was read. The second was a note.

*What that cost, concretely.* The list's one active entry covers F-0018: a text may contain a zero
byte, and every language that stores a length gives it back whole, while C ends a text **at** the
zero byte and returns the first part. That is what a C string is. But because nothing read the
entry, the input had to be kept out of every gate corpus — feeding it would have turned a gate red
next to a file explaining that the difference is legal. So the one finding whose behaviour is
understood best was the only one nobody could guard.

**Decision: keep the list and enforce it, rather than delete it.** A difference on the named axis
for the named input now prints `[allowed] <input> (<axis>) <id>` and does not fail the run.
Everything else about that input is still compared, so an entry legalises one known difference, not
the input.

*Matching is by the input's bytes, never by the path in `applies_to`.* A path-bound allowance would
stop applying the moment the file is promoted into a corpus — which is exactly what one wants to do
with a divergence known to be legal, and the file gets renamed on the way. The same mistake was
made and caught twice today, in the `Guard:` check an hour earlier. A path that no longer resolves
is now reported on stderr: a stale allowance legalises nothing and hides that it was meant to.

F-0018's reproducer is in `corpus/regression` (239 inputs, gate green: 0 divergences, 12 allowed),
and its `Guard:` line changed from `none` to the corpus. The dormant second entry stays as it is,
matching nothing on purpose — it exists so the first person to hit that case recognises it as legal
instead of hunting a bug that is not there.

**Every closed finding now declares what re-checks it, and 13 that declared nothing got a guard
(2026-08-16, last).**
The audit found 19 resolved findings whose reproducers were never promoted out of `findings/<id>/`,
so nothing replayed them. Closed, but unguarded.

*Why that step is the one that fails.* It is the third of three, and the only one without a
mechanism: minimizing happens at the find, filing happens the same day, and **promotion happens
weeks later, usually while several findings go green at once in a family bump** — precisely when
per-finding follow-through drops. Worse, it produces no visible result: adding a converged vector to
a green gate leaves it green, so doing it and forgetting it look identical afterwards. The
promotion step has been written in `corpus/regression/README.md` from the start and was skipped
anyway, 13 times. *I did it myself this morning* — F-0043 closed with every claim verified, its 17
reproducers left where they were.

**The repo had already learned this exact lesson once.** On 2026-08-03, 46 write-ups were found
contradicting the index, and the entry recording it is titled "the point at which intent was
replaced by a check". That produced `check-catalog.py`. The same disease, on a different artifact,
went unchecked for two more weeks.

**Decision: the guard is declared, and the declaration is verified.** Every finding that is not open
and carries reproducers now needs a `**Guard:**` line naming a gate corpus, a sweep axis or an
oracle — or `none — <reason>`. `check-catalog.py` asserts it, in the same driver-free blocking job.
A named corpus must hold **either those bytes or a vector named for the finding**: both promotion
styles are legitimate and neither test alone covers both — F-0027's bytes were promoted under a
descriptive name (content matches, name does not), while F-0003's guard is a cleaner isolate built
for the gate (name matches, content does not). What must never pass is neither.

*What the check found the moment it existed:* five findings that only looked unguarded (F-0027,
F-0030, F-0049, F-0057, F-0059 — already replayed, under names that say what they test), and 13
genuinely unguarded. **50 vectors promoted, `corpus/regression` 188 → 238 inputs, gate green** — 0
divergences across all fifteen drivers, which the 243-reproducer pass earlier the same day had
already predicted.

*Two honest limits, written into the artifacts rather than left implied.* F-0018 stays unguarded on
purpose: its divergence is by design, so promoting it would turn a gate red while `policy.yaml`'s
`allow:` block is unenforced — its `Guard:` line says exactly that. And F-0058/F-0060/F-0061 are
chunk-boundary findings whose vectors now sit in a corpus the **chunked** gate does not replay: the
promotion holds their one-shot verdict and no more. Both the write-ups and the corpus README label
that half a guard, and the follow-up is in `TODO.md`.

**Participation is now derived, the announcement is now checked, and every roster entry gets a
ledger (2026-08-16, last).**
Three changes aimed at one failure mode: the one that let `go` sit outside the encode gate for
eleven days without anything turning red.

*The gate rosters are derived, not typed.* `scripts/roster.sh` gained `caps {encode|chunked}`,
which reports the roster entries whose `drivers/<builder>/meta` declares the capability;
`run-encode.sh` and `run-chunked.sh` call it instead of carrying a hand-written list. **The derived
lists matched the hand-written ones exactly** — encode 15, chunked 14 with `go` absent by its own
`chunked_decode=none` — so this changed the mechanism without changing who runs. The point is what
it makes impossible: a driver can no longer be *forgotten* out of a gate, only *declared* out, in
the file that owns the declaration. Note the mapping is deliberately not one-to-one — the four
`cpp` rows share one `meta`, because the surfaces belong to the backend, not the build variant.

*The stderr announcement is asserted.* It was required by `CONTRACT.md` from the day the axes were
written, captured by both gates, and then thrown away — a mechanism that existed to prove a driver
honoured a variable, proving nothing. Both gates now fail when the line is missing. **It found a
real one on its first run:** the C driver announced nothing for `SOFAB_ENCODE=to`, because its
condition was "announce when not on my default" and `to` *is* its default (C has no allocating
encode). Indistinguishable from a driver ignoring the variable — exactly the hole the announcement
exists to close. Fixed by announcing whenever the variable is present, and `CONTRACT.md` now states
that rule: announce for any named surface, including one that is your own default. `new` stays
exempt, being the one case where honouring and ignoring are the same run.

*Every roster entry gets a ledger.* `scripts/driver-audit.sh` prints, per driver, what its `meta`
declares and which gates that places it in, and fails when a declaration is missing or malformed —
an absent `chunked_decode` is the dangerous state, while `none` is somebody having written down
that the backend cannot do it. It also fails a quarantine that names no finding. Static only, so it
runs in the `catalog` job in seconds, before anything is built. Verified by breaking a `meta` on
purpose and watching it exit 1: a check nobody has seen fail is not a check.

**`go` joins the encode gate — the whole roster is now on that axis, and no corelib change was
needed (2026-08-16, later still).**
`drivers/go/driver.go` called `m.Encode()` unconditionally and never read `SOFAB_ENCODE`, so the Go
driver sat outside `run-encode.sh` — the last roster entry missing from either streaming gate. The
expectation going in was a capability gap like the chunked one; it was not. corelib-go has all three
surfaces (`Encode`, `EncodeTo(w)`, and `Serialize` into a `NewEncoderSink`), exports
`MinOutputBuffer` (`2 × maxVarintLen` = 20), and `drivers/go/meta` already restated that as
`min_output_buffer=20`. **Everything was in place except the forty lines that read the variable** —
the backend had been prepared for this axis and then never wired to it.

Plumbed per `CONTRACT.md`: surface dispatch (`new` → allocating `Encode`, `to` → `EncodeTo(w)` where
the caller owns the destination, `stream` → `Serialize` into an encoder built with the `SOFAB_FLUSH`
window), the §5.1 floor **refused with exit 3** below the declaration, and the stderr announcement
without which honouring the variable is indistinguishable from ignoring it. Green on the first run:
**108 inputs × 5 configs, 0 mismatches**, and the gate now covers all fifteen drivers. Seeds and the
regression corpus re-run clean afterwards (188 inputs × 15 drivers, 0 divergences).

*One thing the run made visible, filed rather than fixed:* `flush_sizes()` offers the declaration
plus every standard size **above** it, so a port declaring 20 gets a sweep of exactly `{20}` while
every port declaring 1 gets six sizes. The thinnest coverage on the axis lands on the port with the
highest floor, which is backwards.

**Full-repo cleanup pass: every closed finding re-verified, three dead exceptions removed, five real
gaps filed (2026-08-16, later).**
A sweep of *everything that can hide work*: the catalog's upstream tickets, every special case in the
test code (active or not), the counts restated across the docs, and all eleven gates.

*The catalog is sound.* All **106** upstream tickets cited by `results/FINDINGS.md` are closed, and
every cited **PR is actually merged** (checked one by one via the API, not by reading states off the
rows); no issue was closed as `not_planned`. Then the stronger check: all **243 reproducers from
every finding folder**, fed through all fifteen drivers — **212 agree, 31 diverge, 2 camps**. One is
the benign baselined java `incomplete_value` row (verdict unanimous). The other is a single input:
**F-0018**, the C NUL-terminated-string projection, which is the one divergence in the whole catalog
that is by design. So no resolved finding regressed, and the 17 `G-*` folders without a `.bin` are
codegen defects whose reproducer is generated source, not a wire input — not a gap.

*Three questions that had been open for ten days answered by measuring them.* The two unattributed
cluster camps from nightly 31074707585 and F-0061's set-aside `r1` are all **0 divergences across
fifteen drivers** today; the camps were the verdict-timing shape F-0043 owned, and F-0043 closed
this morning. All three items are checked off in `TODO.md` with the measurement, not with
an argument.

*The dead exceptions.* `oracle/policy.yaml`'s entire `allow:` block **is not read by anything** —
`comparator.py:load_policy` parses the `comparison:` axes and stops. So the two documented tolerated
divergences grant nothing, and the input an entry names must be kept out of every gate corpus or the
gate goes red *despite* the entry — which is exactly why F-0018's reproducer is the one resolved
finding deliberately absent from `corpus/regression`. The block is now marked NOT ENFORCED at the
top, with the decision (teach the comparator to match by content hash, or delete it) in `TODO.md`.
Two stale `[ ]` items whose bodies asserted things that were no longer true (the `cpp-c-cpp-dyn`
quarantine, `py-pure`'s absence from the encode gate) are closed.

*The counts had drifted everywhere.* "all 13" / "13 drivers" appeared in **36 places** across the
as-built docs and the sweep sources while the roster carried fifteen — README said 14 in one place,
`CI.md` said 12. Rewritten to roster-neutral wording ("all drivers", "every driver") rather than to
`15`, because the number belongs to `drivers/roster` and any restatement of it drifts again on the
next roster change. The one place a literal count is right — the sample `run.sh` output in the
README — now shows the real fifteen, `cpp-c-cpp-dyn` included.

*Newly filed, because they are real gaps rather than untidiness:* the unenforced `allow:` block;
**19 resolved findings with no standing regression guard** (their reproducers are fuzzer seeds, but
no gate replays them); `engine/structured/audit_canonical.py` wired to nothing (run by hand here —
`corpus/structured` and `corpus/structured-union` are clean, the other corpora light it up by
design, which is why it can only gate the canonical ones); the two streaming gates keeping hand-written
driver lists beside the roster; and `go` being the last driver outside the encode gate while its
`meta` advertises three encode surfaces its driver never reads.

*All eleven gates green on this state* — seeds, regression, conformance via the sweep family, twelve
blocking sweep axes (`wiretype_sweep` 363 vectors, `truncation` 179, `repeated_id` 159, …), the
report-only union pass, cross-encode, limit mode, materialize, encode invariance. `CLUSTERS.md` got
the 72h corpus snapshot it was missing (it still led with 2026-08-03: 8512 inputs, 17 camps).

**F-0043 closed — the catalog has no open finding left (2026-08-16).**
[generator#267](https://github.com/sofa-buffers/generator/issues/267) closed upstream on 2026-08-11
with the fixlen-header hook F-0043's attribution addendum asked for: the five push/visitor corelibs
now expose the length at the *word*, and the backends consume it, so a schema-bound violation is
`INVALID` at the word instead of only once payload bytes arrive. **Verified here by deleting the
carve-out, not by reading the upstream diff** — `engine/structured/sweep_malform_truncate.py` grows
**43 → 96 vectors** (the exact growth that surfaced the finding on 2026-08-01) and comes back
`0 divergence(s), 0 conformance failure(s)` across all 15 drivers, one soft hit on
`incomplete_value`/`reject_class`. The scope caveat in the addendum — the wrapper-element rows whose
camp differed, go and dart on the wrong side — is *discharged*: those are vectors of this same axis
and they are green, so they never needed the separate analysis the note reserved for them.

*The three F-0043 rows are deleted from `results/known-clusters.txt`, not relabelled*, per that
file's own rule: a repaired camp must read as NEW if it returns, and this family has been caught
regressing before (F-0054, twice). Independent corroboration that they are gone: none of the three
appeared in any of four full clustering passes over the 17870-input corpus from the 08-11 72h run.

**Tally: 99 entries — 97 resolved, 0 open, 2 by-design/withdrawn**, and `check-catalog.py` agrees
with every write-up. The index's summary line had drifted (it read "91 entries — 87 resolved" while
99 rows existed) — the checker asserts each row's state token against its NOTES but never the
totals, so the one number nobody verifies is the one people read first. Refreshed here; making it
checked is worth a follow-up.

**Two sweep carve-outs outlived the findings that justified them; both lifted, both axes green
(2026-08-16).**
An inventory of every exception in the suite — `policy.yaml`'s soft axes and `allow` entries,
`known-clusters.txt`, the roster's quarantine tag, the per-cell carve-outs in the sweeps, and the
non-blocking CI steps — turned up three entries that no longer had a basis.

*Two were live carve-outs suppressing vectors on BLOCKING axes.* `sweep_overbound.py` still held
back the element-width vectors for F-0052 (generator#279), and `sweep_repeated_id.py` still skipped
the `struct_array` element position `(202,)` for F-0035 (G-0020) — both findings closed (generator
PR #281, sofabgen 0.21.0), and in the F-0035 case the sibling axis `sweep_empty_frame.py` had
already rejoined the same position while this one did not. **Decision: both removed.** Verified by
running each axis against the pre-change state as a control, because a green run proves nothing on
its own — it is equally consistent with a flag that no longer gates anything. The counts show the
vectors were really suppressed: `sweep_overbound` **49 → 67** vectors, `sweep_repeated_id`
**158 → 159** (`merge=3 → merge=4`), and both report 0 divergences and 0 conformance failures
across all 15 drivers.

*The third was documentation drift.* `ARCHITECTURE.md` claimed in two places that `cpp-c-cpp-dyn`
was quarantined for F-0057; the quarantine was lifted when corelib-c-cpp#132 closed it and
`drivers/roster` has carried `blocking` on all fifteen rows since. Corrected — an as-built document
that describes a gate roster it no longer has is worse than none.

*The pattern worth keeping:* a carve-out names the condition for its own removal, but nothing
re-reads that condition when the upstream issue closes. Both of these were removable for days. The
cheap check is to walk the carve-outs whenever a finding flips to ✅, not to wait for someone to
audit the suite.

**A 72h fuzz run doubled the corpus and found nothing — but the clustering step's own timeout
manufactured two phantom camps per run (2026-08-16).**
The C pacemaker ran 2026-08-11 20:27 → 08-14 20:27 UTC (`FUZZ_TIME=259200 FUZZ_JOBS=3`, 3 parallel
workers, ~10–14k exec/s) against `main`: corelib-c-cpp at `e93e4cd`, sofabgen `0.0.0-20260811165755`.
`corpus/interesting` grew **9502 → 17870** inputs (+88 %). **No new crash artifacts** (the 6 in
`corpus/crashes` are the pre-existing ones) and **no new divergence camp** — the round-trip oracle
reports the single baselined java camp, and the materialized oracle over the same 17870 inputs is
`0 divergence(s)` across all 15 drivers with `0/108` conformance mismatches against the C anchor. Its
5463 warnings are all `incomplete_value`, which `oracle/policy.yaml:29` declares soft (partial-value
materialization on a truncated stream is not aligned across languages in Phase 2).

*The interesting part is the alarm that was not real.* The closing clustering pass came back **red**
with two unexplained `TIMEOUT` camps (`py-pure` ×2 inputs, `cpp` ×1). They did not survive triage:
replaying those exact inputs in isolation produced no timeout at all — not at the 5s budget, and not
at 1s — and a second full-corpus pass produced two *different* phantom camps on two *different*
inputs. Three passes, three disjoint sets of accused inputs, and at `TIMEOUT=30` the effect vanishes
completely (`rc=0`, 1/1 camps). Swap was never involved (0 B configured). So these are sporadic
multi-second scheduling stalls on a 6-core box, not hangs, and **the accused driver is an artifact of
which input the stall lands on** — attribution to any corelib or to the generator would have been
wrong in all three cases.

**Decision: `nightly.yml`'s clustering step moves from `TIMEOUT=5` to `TIMEOUT=30`.** 30 is the floor
`scripts/run.sh` already documents for its own default (`max(30, 0.25 × corpus size)`); the explicit
`5` undercut it sixfold and made a non-blocking step report one to three false camps per run. A step
that is routinely red for no reason stops meaning "something new broke" — the same reasoning that
justifies `results/known-clusters.txt` and the quarantine tag. A genuine hang still fails it.

*A second defect fell out of the same triage, and it is the more dangerous one.* `oracle/minimize.py`
is contracted to shrink an input "while its camp partition holds", but a `TIMEOUT` camp is not a
property of the bytes: the stall stops reproducing after the first deletion and the minimizer then
drifts onto whatever camp the residue still lands in. Both phantom reproducers (2534 B, 8461 B)
minimized to the *same* 1-byte input `06` — the representative of the long-known java camp. A
minimizer that silently returns an artifact for a *different* bug than the one it was given is worse
than one that fails; filed in `TODO.md` under engine & oracles.

**Full box against the 08-11 family: eleven gates green, two drivers repaired for upstream API breaks, the encode gate re-based on the rewritten §5.1, F-0061 down to one input (2026-08-11).**
Run against sofabgen `0.0.0-20260811122938-1a44ef44d5fe` (a main CI build, no release) with every
corelib at its main tip and the spec at `dd2866b`. **All eleven gates green**, warm-up pass green
too — so the second reading is not masking a stale-build artifact after the vendor reset.

*Most of the upstream movement was benchmarks, not wire code.* Eight of the eleven corelibs
advanced by a single BENCH_SPEC commit. Only three touched behaviour: corelib-rs made the
`OStream` installation precondition a status rather than a panic (#86), corelib-zig raised a
varint comptime branch quota (#64), corelib-c-cpp added a lazy-seq CMake option (#137). sofabgen
carried two fixes — array element declared-width latching for go/dart/python (#321, the #267
follow-through) and the matching Rust fallible-`OStream` install (#328).

*Two drivers did not build, and that is Crucible's own maintenance, not a finding.*
`drivers/rust/driver.rs` called `OStream::with_flush` as infallible and `drivers/dart/driver.dart`
passed the removed `bufferSize:` instead of a caller-supplied `buffer:`. Both now report a refused
buffer as exit 3 per CONTRACT.md rather than panicking. Worth recording as a pattern: the whole box
was red for a reason that was not a divergence at all, and the seed gate cannot distinguish "the
family disagrees" from "our driver no longer compiles" — the build log can.

**Decision: the encode gate now reads each port's declared `MIN_OUTPUT_BUFFER` instead of assuming
one byte.** documentation#45/#46/#48 rewrote CORELIB_PLAN §5.1 between 08-06 and 08-11: the
universal one-byte floor is gone, replaced by a per-port constant a corelib MUST expose — `1` if it
splits atomic units across a flush, otherwise the largest run it reserves as one piece, and never
above `20`. A port MAY now require atomic units to land contiguously, which is precisely what the
old rule forbade.

That left `oracle/encode_invariance.py` and `drivers/common/CONTRACT.md` enforcing a clause that no
longer existed — both written five days earlier, in the 08-06 entry below, and both quoting "down
to a single byte". The gate was still green only because every port in the encode roster declares
`1`; `corelib-go` declares `2 × maxVarintLen` = **20**, legally and documented against the new
text, and is not in that roster. So this was latent rather than red — and would have surfaced as a
false conformance failure the day go was added.

The rework gates **both** halves of the new clause, rather than simply relaxing the old one: sizes
at or above the declaration must work (the sweep is `{declaration} ∪ {1,2,3,5,8,16 above it}`, so
it always contains the declaration and can never be empty), and a size one byte below it must be
refused. That second half is what stops the declaration from being an escape hatch — a port cannot
declare 20 to dodge the hard sizes and still accept 1. `min_output_buffer` joins `meta` as the
third declarative key, and is required: defaulting it to 1 would reinstate the assumption being
removed. Coverage is unchanged for all fourteen encode drivers — 108 inputs × 9 configs, zero
inapplicable, zero mismatches.

*Note this is the fourth position §5.1 has occupied in a week*, after the three F-0054 went
through. The rule that keeps paying off is the one in `verify-clauses-at-tip-before-filing`:
re-read the clause at the documentation tip before acting on it, never from a write-up.

**Third pass: F-0061 resolved and generator#300 closed for real (2026-08-11, evening).**
`corelib-ts@57515ad` (#141, *"a fixlen subtype needs a complete word, not its first byte"*) with
sofabgen `0.0.0-20260811165755-e1655b562522`. The fix lands exactly on the `peekFixSub` half of
the attribution posted on the reopen, and the generated `count`-bound ordering was not touched —
with `peekFixSub` returning `-1` on an incomplete word the generated cursor takes its `c.skip`
branch and reaches `INCOMPLETE` correctly. Eleven gates green plus warm-up.

`corpus/interesting` goes **5 mismatches over 1 input → 0**, all three reproducers pass, and the
control holds: `r3` plus one byte completing the `fixlen_word` is still unanimously
`R invalid_msg`. That control is the reason this close is trustworthy where three previous ones
were not — a fix that had merely dropped the §7.1 bound would also have shown `r3` green, and
nothing in the axis alone distinguishes the two.

`typescript` returns to `scripts/run-chunked.sh`, verified before re-adding rather than on the
ticket; the gate is green with all fourteen. Its neighbouring comment still claimed `zig` was
held out for F-0058, which closed some time ago — corrected in the same change. **Nobody is held
out of the chunked gate any more**, the first time that has been true.

*The pattern this finding was really about is worth keeping.* Four closes, three of them
premature, each with a repaired reproducer and a red axis behind it. What broke the run was not
more scrutiny of the fixes but a cheap standing habit: re-measure on the corpus, and carry a
control that would fail if the fix were a relaxation rather than a repair.

**Second pass the same day, against sofabgen `0.0.0-20260811163628-a5ae20c7756a`** (CI run
31513295408; corelibs unchanged, `corelib-ts` still `699f01e`). Eleven gates green again. The
build carries generator#329, a breaking "the caller owns the encode buffer" change for
go/python/typescript/dart — it did not break the drivers, since they reach encode through the
generated API rather than constructing the buffer themselves.

*generator#300 was closed at 16:37 UTC and reopened here with the corpus measurement.* The
closing note asked for exactly that check ("a Crucible re-run is the authoritative confirmation
… reopen without hesitation if the corpus disagrees"), and it does: 5 mismatches over
`corpus/interesting`, all `r3`, against the build made one minute before the close. The
divergence from their result is explained rather than contested — they measured a different
direction-B vector (`c6 0c 2a c2`) and ran corelib-ts directly with an empty visitor, not
generated code.

**Decision: F-0061's direction-B mechanism is the reverse of what this log and the write-up
said this morning.** documentation#43 → #44 make `INCOMPLETE` correct, so TypeScript's *chunked*
path is right and its *whole-message* path invents an `INVALID` — the chunk-invariance flip is
the symptom, not the defect. Pinned with a control: `r3` splits 14-vs-1, and `r3` plus one byte
completing the `fixlen_word` is unanimous `R invalid_msg` across all fifteen, so the bound check
is correct everywhere and only its timing is wrong. Attribution is **both** — corelib-ts
`cursor.ts:490` `peekFixSub` reads a subtype out of an incomplete varint (wire mechanics, and the
likely root fix), while the generated `count` bound fires before the length word completes
(schema-only, so this repo's half). CORELIB_PLAN §4.1 names the case outright.

*Method note, twice earned today.* Two measurements had to be thrown away before this one held.
The vendored corelibs are **depth-1 clones**, so `git log OLD..HEAD` in `vendor/` reports one
commit per repo regardless of the real delta — the "mostly benchmark work" characterisation
earlier in this entry came from that and is not evidence; use the GitHub compare API instead. And
a control run against a driver binary snapshotted while `run-limits`/`sweep` were rebuilding
reported `I` where the same input had just given `R invalid_msg`. Neither was a behaviour change.
Both are the standing footgun: **rebuild through `run.sh` and re-measure before believing a
number**, which is the same rule that caught F-0054's two regressions.

*F-0061 / generator#300 stays open, on one input.* Re-measured over `corpus/interesting` (9502,
unchanged since 08-06, so the counts compare directly): **179 mismatches over 30 inputs → 5 over
1**. Direction A is at 0; direction B is at 5 and is exactly `r3`, confirmed by content against
`corpus/interesting/647f8d0d…` rather than by name. Direction A's disappearance is *not* news from
this build — the generator's TypeScript backend was last touched by `dec1e42` itself, the commit
the 08-06 table was measured against, and generator#300's own 08-07 comment already reported A
closed. The NOTES table was simply stale; it is corrected now, and the G-0038 row no longer names
the refuted `_str` hypothesis. The issue cannot be closed: direction B is bit-for-bit where it was.

**Full box against the fixed family: eleven gates green, F-0054 closed again, F-0043 down to its two addenda (2026-08-06, later).**
Run against sofabgen `0.0.0-20260806101130-dec1e42049cd` (a main CI build, no release) with every
corelib at its main tip and the spec at `bec1fa8`. Sixteen steps — the eleven replay gates, the
three open findings re-measured, and the cluster pass. **All eleven gates green**, including
`regression` and `sweep`, which had been red on F-0054 in two consecutive runs.

*F-0054 is resolved again* — corelib-java#67 (`9befe46`) reverts the Option A merge that
corelib-java#68 asked for, matching corelib-zig's revert the night before. Five `F0054_*` vectors
unanimous, tolerance axis green at all seven positions. Its two regression sections are kept in the
write-up deliberately: the cause was the same both times — 2026-08-03 Option-A branches that
outlived the rule — so the third occurrence, if it comes, should be recognised rather than
re-derived.

*F-0043 lost its whole body.* The fixlen header hook landed in all five push/visitor corelibs and
the backends now consume it, so **all five catalogued vectors are unanimous** and the finding's
corpus went 30 → 6 divergences. What remains is exactly the two addenda posted to generator#267 on
08-05, and they have **disjoint camps**: the declared-integer-width bound (dart, go, py×2,
typescript late) and the one-byte-finer offset (typescript alone correct). Neither is touched by
the hook — the width bound is not a fixlen length, and the finer offset is about reading a subtype
out of the first byte of an unfinished varint. The F-0042 shape held exactly as the 08-02
attribution addendum predicted.

*F-0061 is still red, and its two halves are now visibly different problems.* 305 → **179**
mismatches over 30 inputs; direction A fell 300 → 174 while **direction B did not move at all** —
still exactly `r3`'s five. Successive generator builds are eating one half and not the other.
Also worth recording: **`r3` lost the unanimous whole-message baseline it was promoted for.** The
family moved around it (it is now the whole-message camp of F-0043's finer-offset row, where
typescript is the correct one), so the "no spec latitude" argument posted to generator#300 on
08-05 is stale. The reproducer still demonstrates the intra-driver break; it no longer carries the
argument alone. Correction owed upstream.

*Baseline pruned rather than grown.* The cluster pass over 9502 inputs found **4 camps, all
accounted**, down from 9. Nine rows were **deleted** from `results/known-clusters.txt` — seven
F-0043 rows whose cause is repaired, the §6.4 mid-payload row (documentation#40 turned that `MAY`
into a `MUST NOT`, so its return would be a conformance bug rather than latitude), and the two
unattributed camps from nightly 31074707585, which no longer occur. **Decision: a fixed camp is
deleted, not kept**, and the file now says so at the top — a retained row would match a returning
regression and report it as "known", which is precisely how F-0054's return was caught twice
(its row had been removed when it closed). The baseline shrinks when the family improves.

**F-0054 regressed a second time, in a second repo — and the encode carve-out was retired (2026-08-06).**
Eight corelib issues closed overnight, so the box was re-run against the new tips (cs, java, rs,
rs-no-std, ts, zig all moved). `regression` and `sweep` are red again on the **same rule as
yesterday, one repo over**: corelib-java merged #66 (`1eb6f12`, "stop applying ID_MAX to a
sequence-end header") at 06:05, and java is now the lone accepter across the two regression
vectors and all seven tolerance positions. corelib-zig's revert landed correctly the night before,
so this is not a spread — it is the same stale branch resurfacing.

*What makes this one different from zig's, and worth recording as a mechanism.* zig's arrived
inside a PR whose body said "README only, no code". java's argues explicitly from the spec and
quotes §4.9 and §6.2 — but the quoted wording is `f52e51e` (documentation#34, Option A), removed
the same day it landed by `872d479`/`acd27a4`. The commit is authored 2026-08-03 15:37, before
Option B merged, and the PR says so itself: *"restores a commit that never got a PR and whose
branch was pruned from origin."* So the failure mode is not carelessness in either case — it is
that **the Option-A branches from 2026-08-03 are still reachable and still read as current**,
because the argument they carry is internally consistent against the spec revision they were
written for. Filed as corelib-java#68, which asks for the branch deletion alongside the revert;
a sweep of all eleven corelibs found no other such branch and no open PR touching it.

*The encode-oracle tightening landed*, the blocker having cleared: corelib-ts#94 closed, and the
flush sweep came back with **zero** inapplicable sizes across all 14 encode drivers, so making a
refused size a failure reddens nothing. `oracle/encode_invariance.py` no longer carries the exit-3
escape hatch for `SOFAB_FLUSH` (it keeps it for a missing *surface*, which is a genuine
backend difference), the two counters and their guard are deleted, and
`drivers/common/CONTRACT.md` states the §5.1 one-byte floor. **Decision: the hatch went rather
than being narrowed to `n=1`** — a per-size exception would have re-created the thing that hid
corelib-ts#94, namely a green line that had skipped most of its sweep.

*F-0043 is unmoved* — the fixlen header hook is now in all five push corelibs, but the camps are
byte-identical to 2026-08-05 and the count is still 30/17. The corelib blocker is gone; the
backends do not consume the hook yet, so generator#267 stays open on the codegen side alone.

**Full-box re-run on fresh tips: a resolved finding came back, and a closed one was not closed (2026-08-05).**
All eleven gates run against freshly bootstrapped corelibs (three tips moved: go `08f196e`, ts
`792af26`, zig `26bab0c`; spec pulled separately to `bec1fa8`, since `bootstrap.sh` does not fetch
it) and sofabgen CI build `0.0.0-20260805161231-f5457b755f53`. Nine green; **`regression` and
`sweep` both red on one cause**, and the two open findings re-measured.

*The regression gate did exactly the job it was built for.* `F0054_r1`/`_r2` diverged, and the
sweep's tolerance axis lit up all seven `*_end_id_over_ID_MAX` positions — `zig` alone accepting.
corelib-zig had merged the **abandoned Option A** of F-0054, two days after the family settled on
Option B and after the issue asking for A was closed `not planned`. Evidence in the finding.

**Decision: F-0054 is reopened, not renumbered.** The precedent for a fix-induced regression in this
log is F-0011, which took a new number — but that was a *different* defect introduced alongside a
fix. This is the same rule, the same isolate, the same controls and literally the same `F0054_*`
vectors, with one implementation moving between the camps the finding already documents. Splitting
it would put one rule in two write-ups, which is the shape `CLAUDE.md` forbids and the reason the
catalog was restructured on 2026-08-03. The write-up carries a dated regression section; the
resolution trail for go/py/ts is left standing, because it is still true.

*Worth naming separately from the finding:* the change arrived inside a PR whose body reads
"Changes (README only, no code)" while its first commit rewrites 61 lines of `src/istream.zig` and
adds a test pinning the wrong behaviour. No review of that repo's diff would have been prompted to
look. That is an upstream process observation, not a Crucible one — but it is why the gate, not a
human, caught it.

*F-0061 re-measured, and the measurement axis was swapped mid-run.* The first attempt used
`run-chunked.sh`'s default `split` mode, which sweeps every byte offset — after 63 minutes it had
covered 3511 of 9038 inputs and was projecting ~100 more, on an axis the finding's numbers do not
come from. Killed and re-run with `--modes chunk` (the six fixed chunk sizes the write-up used),
which finished in minutes and is directly comparable: **609 → 305 mismatches**. Both filed
reproducers now pass and direction B collapsed 182 → 5, so the fix is real; the class is not gone.
A new 11-byte isolate (`r3`) was promoted from the fuzz corpus — unanimous `R invalid_msg` whole,
`I` under every chunking, and it accounts for all five remaining direction-B cases, so the half
that previously had only an entangled reproducer now has a clean one. F-0061 stays 🔴.

*F-0043's verdict count is unchanged* — 30 divergences over its 17 vectors — but its **camps
converged**: py-cython/py-pure were fixed on the blob rows, go/dart on the wrapper rows, and all
four fixlen/wrapper rows now show the same five push/visitor implementations. That discharges the
scope note left open on 2026-08-02, which had asked whether the element-id half needed its own
analysis: it does not. Both held-back addenda (the declared-integer-width bound, and the
one-byte-finer truncation offset where only typescript is correct) were posted to generator#267,
the review having settled.

**Upstream filed the same day:** corelib-zig#38 (the F-0054 regression), generator#300 **reopened**
rather than succeeded by a new issue — the reported path is repaired but the defect the issue names
still stands — and the two addenda onto generator#267.

*One measurement lesson, worth more than the numbers.* Comparing zig's blob-row behaviour across
tips meant `git checkout` inside `vendor/corelib-zig`, and the run immediately after reported
java, rust-std and rust-nostd — whose corelibs had not moved — in the *correct* camp where the
clean run has them late. Chasing that as a possible corpus-composition dependency (a driver
contract violation, and the kind of thing that would invalidate every camp table in the catalog)
cost most of an hour before three identical runs settled and reproduced the baseline exactly. The
cause is prosaic: a vendor checkout perturbs the mtimes the per-driver incremental builds key on,
so the **first** run after one is not trustworthy. Run any vendor-checkout comparison twice and
read the second. Recorded here because the false alarm was indistinguishable from a real and much
worse finding right up to the moment it wasn't.

**All fourteen drivers are wired, and the encode axis found a defect nobody was looking for (2026-08-04).**
Python was the last, and the only **pull-shaped** backend: there is no push `feed`, so the driver
expresses chunking by handing the `Decoder` a reader that returns **short reads**. That is faithful
rather than a workaround — the Decoder's `_need` loop treats a short read as "more to come" and only
an empty return as end-of-input, which is exactly the distinction the axis is about.

*And the encode side turned up **F-0059** (corelib-py#61), which is a different kind of find from the
rest.* It is not a divergence between languages: it is a split **inside one corelib**, between its
two engines. `Encoder._put` caches the buffer view before the loop that may drain; `_drain()` calls
the sink, the sink calls `buffer_set()` and replaces `self._fixed`, and `_put` keeps writing through
the stale `mv` — the old, already-drained buffer. Everything past the first flush lands in an
orphaned buffer and the fresh one is emitted zeroed. The Cython accelerator implements `_put`
separately and is correct.

*The reproducer is nine lines of corelib-py with no codegen, no generated message and no harness*,
which is worth noting because the finding arrived through a 108-input differential and left as a
unit test. `u8 = 1` encodes to `0001` in memory and `0000` over a 1-byte caller buffer.

*What makes this the axis's own catch:* every other gate in this repo re-encodes with one call into
an unbounded buffer, so no flush ever happens mid-message. corelib-py's own parity tests appear to
exercise `over_buffer` only where the message fits. `py-pure` is held out of the encode gate while
it is open, `py-cython` stays in — the split between them is the finding.

**The two unspecified contracts now have counted camps, not estimated ones.** With all fourteen
wired: **zig alone borrows** a whole-chunk payload (ten copy; python cannot alias at all, so
`SOFAB_CHUNK_SCRUB` is inapplicable there for the opposite reason — and the driver says which).
**corelib-ts alone** cannot encode through a buffer below its largest contiguous write; every other
backend streams the same 108 values through **one byte**. Both are ready to go to `documentation`.

**The chunked axis found its first defect, in the backend crucible#132 predicted (2026-08-04).**
Twelve of the fourteen drivers are wired for both streaming axes. Eleven are chunk-invariant over
every cut the oracle applies; **zig is not**, and the mechanism is worth recording because it is
the exact shape a differential oracle cannot see.

`_reassemble` in the **generated** `message.zig` keeps one `ArrayListUnmanaged(u8)` on the visitor
and returns `self.acc.items` — a slice into it — which `setElem` stores as the array element.
Deliberately, because the neighbouring *borrow* branch depends on storing a slice as-is. So the
next split payload calls `clearRetainingCapacity()`, appends over the same memory, and every
element stored earlier is looking at the new content. Eleven bytes are enough:
`string_array = ["ab","cd"]` decodes to `["cd","cd"]` when fed one byte at a time, and
`blob_array` does the same through the same helper.

*Two things make it worse than a wrong value.* A slice stored when the buffer held 60 bytes keeps
length 60 after a 2-byte payload replaces it, so reading it walks past the live content — visible
in the seed corpus as a 5-byte string read out of the 4-byte `five`, with one byte of adjacent
memory. And a payload larger than any before it **reallocates**, rebasing the earlier slices; under
an arena the old block stays mapped and the read is merely stale, but under a freeing allocator the
same pattern is a use-after-free. That last step is reasoned from the code, not observed — the
driver uses an arena by design.

*The control is what pins it:* a message with a **single** split element decodes correctly. The
defect needs two or more, which is why byte-at-a-time feeding finds it immediately and a two-way
split usually does not — and why the oracle implements both cuts rather than only the sweep.

Filed as generator#293 (F-0058 / G-0036), attributed to **generated code**: `_reassemble` and the
`setElem` call are both emitted, the corelib delivers `(total, offset, chunk)` faithfully, and
whether an element's destination needs its own copy is a storage question only the generated side
can answer. `zig` is kept out of `run-chunked.sh`'s opt-in roster meanwhile — same reasoning as the
F-0057 quarantine, and recorded in TODO.md so it goes back when the finding closes.

**Two unspecified contracts also surfaced, and neither is a wire question.** The differential oracle
is structurally blind to both, because they are differences in what the *API* promises rather than
in what the bytes mean. corelib-zig **borrows** a payload that arrives whole in one chunk and
documents that a fed chunk must outlive the message; the other ten copy. corelib-ts's `OStream`
cannot encode through a buffer smaller than its largest contiguous write (`SOFAB_FLUSH` 1–8 all
inapplicable, 16 works); the other ten stream the same 108 values through **one byte**. Both stand
at 10-to-1, both are recorded in TODO.md, and both wait for the last two backends before becoming
a `documentation` question — the camp sizes should be counted, not guessed.

**Both streaming oracles exist before any driver does, and that ordering is the point (2026-08-04).**
`chunk_invariance.py` gained the two cuts the contract specifies beyond its original two-chunk
sweep — `SOFAB_CHUNK=n` (fixed size; `n=1` splits every varint, length word and payload, so it
cannot straddle the boundary that breaks) and `SOFAB_CHUNK_SCRUB=1` (a *lifetime* check, not a
boundary one: a decoder that borrows from a fed chunk reads back scrubbed bytes). The
encode-side twin, `encode_invariance.py` + `scripts/run-encode.sh`, is new: the family is
byte-canonical, so one implementation's three encode surfaces must emit identical bytes for the
same value, and an `n`-byte `OStream` buffer must not change them either.

*Both are wired into `replay.yml` now, with no driver implementing either.* That looks
premature and is not: the gates skip **loudly** while their opt-in roster is empty, so landing
the first driver turns the gate on with no CI edit, and the interval between "oracle exists" and
"driver exists" cannot be mistaken for coverage. The alternative — wire it when the first driver
lands — is how a gate ends up quietly never being added.

*Two design decisions worth recording.* The encode oracle's baseline is the driver's **own
default path**, not `SOFAB_ENCODE=new`: comparing the surfaces only against each other would
pass a driver that read the variable and wired all three to the same call. And it asserts the
contract's hard-fail — asking for a surface the backend lacks must exit non-zero — because a
silent fallback reports a mode as passing that never ran, which is the exact failure the gate
exists to prevent, so it is checked rather than trusted.

*What running it today proves, and what it does not.* `typescript` fails the hard-fail
assertion, correctly: its `meta` declares only `stream`, and the untaught driver exits 0 when
asked for `new`. `cpp` reports **0 mismatches — a vacuous pass**, because it declares all three
surfaces, ignores the variables, and therefore agrees with itself everywhere. That is the whole
argument for the opt-in roster in one line: the assertion catches a driver that lacks a surface,
and nothing but an explicit roster catches one that has them all and drives none.

**The C++ matrix went from two configurations to four, and found a bug on the first run (2026-08-04).**
`allow_dynamic` used to be a `corelib: c-cpp` knob; generator#289 extended it to `corelib: cpp`,
and corelib-cpp#70 made `readString`/`readBlob`/`StringSeq`/`BlobSeq` storage-agnostic so the
heap-free containers work there too. crucible#129 asked for the resulting matrix to be covered
once the generator side landed. It had landed — the issue was filed the day before the merge —
so the four configurations are now `cpp` / `cpp-fixed` / `cpp-c-cpp` / `cpp-c-cpp-dyn`.

*It cost almost nothing to add*, which is worth recording because it was not obvious in advance:
`driver.cpp` and `materialize_gen.py` needed **no change at all**. Both had been written against
only the member API the two storage flavours share, a discipline adopted when the c-cpp variant
was first added, and it paid off exactly here. `build.sh` grew two cases; nothing else differs.

*The point of running them side by side is that the wire format is byte-identical across all
four*, so a divergence between them is a bug by construction rather than a question of
interpretation. That is not a theoretical argument: **F-0057** turned up on `cpp-c-cpp-dyn`'s
first run. Every zero-length array aborts an asserts-enabled build — `IStreamImpl::readArray`
resizes the growable destination to 0 and then hands `std::span{value}.data()`, which is
`nullptr` for an empty `std::vector`, to a C core that asserts `var != NULL`. Five bytes
(`a6 06 03 00 07`), a valid message, accepted by the other fourteen. The sibling that differs in
exactly one setting is what pinned it: `cpp-c-cpp` uses `InlineVector`, whose `data()` always
points at inline storage, so it never sees the null. Filed as corelib-c-cpp#131 — corelib, not
codegen: generated code passed the right count and the right bound, and every link in the chain
is corelib code.

*Decision: quarantine rather than a red gate, and a mechanism rather than an exception.* A
crashing driver takes its process down and poisons every subsequent record in the batch, so
`sweep_empty_frame` would have stayed red until upstream fixed it — and a permanently red gate
stops meaning "something new broke", which is the same reasoning `results/known-clusters.txt`
was built on. `drivers/roster` therefore carries a `blocking` tag: a driver without it is still
built and still runs under `ROSTER_TAG=` (the full roster), but stays out of the gates that
block. A quarantine entry **must name the finding**, so it is removable the moment that finding
closes and cannot decay into a silent exclusion.

*A refactor fell out of it that was overdue on its own.* The roster had been copied into five
places (`run.sh`, `materialize.sh`, `run-limits.sh`, `sweep_run.py`, `chunk_invariance.py`), so
adding two drivers meant editing six lists — and the streaming-encode oracle would have created
a seventh. It is now one file, `drivers/roster`, read by `scripts/roster.sh` on the shell side
and `oracle/roster.py` on the Python side. The limit-mode subset became a tag rather than a
hand-maintained second list, and reproduces the previous ten drivers exactly. One consequence
worth noting: `materialize.sh` broke on the first run of the refactor because its C-anchor step
still referenced a variable the old loop had set. That is the failure mode a five-way copy
hides — the sixth consumer nobody remembered.

**The generated API was realigned, and the hole that exposed got a contract (2026-08-04).**
sofabgen `cfe5250b` (generator#290/#291/#292) renamed `marshal`/`unmarshal` out of existence
and gave nearly every backend a chunked decoder. Rebuilding the whole roster against it cost
**one line** — `drivers/ts/driver.ts` was the only caller of a name that did not survive; every
other driver already spelled `encode` / `try_decode` / `tryDecode` / `decode`. All seven gates
are green on the new generator with no other edit.

*The interesting part is not the rename, it is what the rename made visible.* Each driver makes
exactly two calls into the generated code — one one-shot decode, one one-shot `encode()`. The
API now has a streaming surface on **both** sides of that, and the replay protocol can reach
neither: it hands every record over whole and re-encodes with a single call. So chunked decode
is untested in every implementation, and of the three encode surfaces (`encode()`,
`encodeTo()`, `serialize(os)`) the round-trip oracle exercises one. crucible#132 reports three
TypeScript bugs found while building its chunked decoder — a visitor callback that was simply
not implemented (an unimplemented optional callback is a **no-op** in TS, so the field silently
vanished), a Zig decoder that dropped every payload piece after the first *and* borrowed the
chunk, and 64-bit arrays the chunked visitor could not write. None crashed, none failed to
compile, and the conformance suite was green through all three.

*Decision: write the contract before writing any driver.* Eleven backends implementing a
streaming axis from eleven readings of "feed it in pieces" would produce eleven dialects, and
the resulting divergences would be harness artifacts rather than findings. `CONTRACT.md` now
specifies all five variables — `SOFAB_SPLIT`, `SOFAB_CHUNK`, `SOFAB_CHUNK_SCRUB` on the decode
side, `SOFAB_ENCODE`, `SOFAB_FLUSH` on the encode side — with the parts that would otherwise
drift made normative:

- **The verdict comes from the decoder's `status`, never from `finish()`.** Most backends throw
  there when the stream ended mid-field; Dart returns null instead. Routing the verdict through
  `finish()` would bake that difference into the canonical line and read as a family divergence.
- **Never synthesize an empty chunk** (`k<=0`, `k>=len`, `n>=len` all mean one whole chunk), and
  a zero-length record is still not fed at all — corelib-c-cpp asserts `datalen>0`.
- **A driver asked for an encode surface its backend lacks exits non-zero**, rather than falling
  back to another surface and reporting a mode as passing that never ran.

*Two mechanisms for declaring support, because one cannot cover both cases.* A driver that has
never heard of a variable emits byte-identical output and would pass vacuously — that is what the
gate's explicit roster (`SOFAB_SPLIT_DRIVERS`, `SOFAB_ENCODE_DRIVERS`) is for. A driver that knows
the variable but cannot honour it is a different failure, and hard-fails itself. `meta` records
the same facts declaratively in two new keys: `chunked_decode=push|pull|none` and
`encode_surfaces`. The notable entries are **go: none** — corelib-go has no resumable push decoder
at all, so it must be declared absent rather than silently skipped — and **python: pull**, whose
`deserialize(Decoder(reader))` needs the driver to wrap its chunks in a reader.

**The tolerance axis reached the union, and a false green was caught on the way (2026-08-03).**
`sweep_tolerance` gained an `emit_union` and joined the union pass. A union is an ordinary
sequence on the wire, so §4.9 binds its closing marker exactly as it binds a struct's — but it
lives in `schema/probe-union.sofab.yaml`, which the probe pass cannot reach. That is the same
product cell F-0044, F-0048, F-0053 and F-0054 all came out of: two axes each correct, the place
they meet untested.

*The first run of it was green for the wrong reason.* Invoking the axis directly leaves the
drivers built against `probe`, where the union id is simply unknown and every vector is skipped —
green, and meaningless. Only `scripts/sweep.sh` rebuilds the roster against `probe-union`, which
is what the runner's own banner says and what the re-run used.

*That prompted a guard the axis should have had from the start.* A `same:<twin>` vector now fails
if the twin re-encodes to the **empty** message: "same payload" is otherwise satisfied by any
driver that also produces nothing, proving no normalization whatsoever. That is precisely the
blind spot F-0054's isolate had, and an axis built to close it must not be able to reintroduce it
silently. Both passes stay green with the guard in place, so the twins carry real values.

**The tolerance axis, and an oracle that can see something the others cannot (2026-08-03).**
`sweep_tolerance` (CORELIB_PLAN §7.2 class **5b**) is blocking: 49 vectors over all 7 sequence
positions, green on all 13 drivers.

*Why it needed a new kind of assertion.* Every existing axis asks "do they agree?" and then
"is the verdict right?". Neither question can catch a family that is **uniformly** too strict,
because 13 rejects is unanimous and unanimity is what green looks like. It also cannot catch a
family that accepts a non-canonical form and echoes it straight back. So the runner gained
`expect="same:<twin>"` — accept **and** re-encode to the same bytes as the named canonical
vector. That is the contract change; the axis is its first user, and `sweep_varint`'s
non-minimal vectors are the obvious second.

*The axis was verified by breaking it.* A green new test that cannot fail is worth nothing, and
the first attempt at a negative test proved the point: putting an extra field id 7 inside the
`nested` struct changed nothing, because id 7 is undeclared there and §7.3-skipped — the test
was wrong, not the check. Making the canonical twin an empty frame instead produced **28
conformance failures**, four per position. The check fails when it should.

*Scope, deliberately.* Class 5b names two families; the non-minimal **varint** half is already
swept exhaustively by `sweep_varint` (WP-03) with the same `expect="accept"` reasoning, so it is
cross-referenced rather than duplicated — a second copy would only be a second place for the two
to disagree. This axis owns the sequence-end half, which is where F-0054 lived. Had all 13
implementations applied `ID_MAX` to wire type 7 — nine of them did — that finding would never
have surfaced at all.

**One finding, one folder, one write-up (2026-08-03).** The catalog was restructured rather than
patched again. Every entry — `F-00NN` **and** `G-00NN` — now has a folder under `findings/` whose
`NOTES.md` owns everything about it: the defect, the reproducer, the attribution and a
`## Resolution` chapter. `results/FINDINGS.md` is reduced to a single index table — link, upstream
ticket, state — and went from **917 lines to 113**.

*What moved.* The 60 kB of resolution prose that lived in the catalog's status column was migrated
into the write-ups as `## Resolution`, cut at the changelog marker where one had accreted (only
F-0010 genuinely had); the 19 `## G-00NN` detail sections became folders. Five codegen entries —
G-0014 through G-0018 — turned out to exist **only** as sections, in no table at all, which is its
own answer to how well two representations track each other. The "Phase 1 note" moved to this log,
where narrative belongs.

*Paired entries deliberately do not get a second folder.* Where a `G-00NN` is the generator side of
an `F-00NN`, its row points at that finding's folder. One defect, one write-up — creating
`findings/G-0027/` beside `findings/F-0043/` would have rebuilt the duplication this whole exercise
removed. The check enforces that their states agree instead.

Folders: **72** (55 findings + 17 standalone codegen defects). Index rows: **90**.

**F-0056 closed, and the harness gap it exposed written down (2026-08-03).** corelib-cpp#72
merged the same day; the fix names the mechanism more precisely than the finding did — a nested
`read()` that runs out of bytes returns *unconsumed*, exactly as a **declined** field does, and
the two were conflated. Verified against `48f06db`: all seven reproducers join the
12-implementation consensus, full suite green (nine gates, 1104 sweep vectors, materialize
0/108). Promoted to the regression gate (181 → **188**), camp signature deleted.

*The interesting part is what the fix deliberately left open.* Its author flagged that
`read(void *, size_t)` — the raw blob read — sets `error_` rather than `incomplete_`, and filed
it as [crucible#130](https://github.com/sofa-buffers/crucible/issues/130). I had probed that path
and reported "no split", which was **wrong**: my vectors declared a length of 20 against a
`maxlen` of 4, so they were over-bound and correctly `INVALID` rather than merely truncated. A
direct API probe against `48f06db` reproduces the issue's table line for line — `INVALID` then
unrecoverable, the buffered tail dropped, `blob=0 B` even after the rest arrives, while
`readBlob()` is correct in every row.

*Why this suite cannot see it, twice over.* Generated code calls `readBlob()`, so the broken
overload is never reached; and the replay driver feeds every record **whole**, while the defect
lives at a chunk boundary. The corpus can be as large as it likes and will never contain a
chunk boundary.

*So the gate was built and the drivers were not.* `oracle/chunk_invariance.py` +
`scripts/run-chunked.sh` implement both of #130's asks — sweeping every split point covers the
metadata/payload boundaries without the harness knowing where they are, and comparing the final
line against the whole-message line asserts that an `I` resumes. **No driver implements
`SOFAB_SPLIT` yet**, because every one of them decodes one-shot; the gate therefore skips
loudly rather than passing vacuously, which is the one thing it must not do — a driver ignoring
the variable produces byte-identical output. Landing one driver at a time is enough: alone among
these oracles, chunk invariance compares a driver *against itself*.

**The third strand, and the point at which intent was replaced by a check (2026-08-03).**
Reviewing the catalog from the outside — opening `findings/<id>/NOTES.md` the way a reader
arriving from an issue link does — showed the rot had a third strand, the largest of them:
**46 mismatches**. Four write-ups declared `**Status:** 🔴 OPEN` for findings the catalog had
marked resolved (F-0022, F-0027 through F-0034 among them), and **22 carried no status line at
all**, so every one of them read as unresolved to anyone who landed there directly.

*Two false alarms worth recording, because both would have caused damage if acted on.* The
F-0023 and F-0025 rows looked like broken markdown with unescaped pipes; they are correctly
escaped as `\|` and it was the *checker's* naive split that was wrong. And F-0018 has no
resolution because it is by-design — an allowed divergence, not an open item — so it now
carries a distinct ⚪ token rather than being forced into ✅ or 🔴.

*The fix is `scripts/check-catalog.py`, wired into `replay.yml` as a first, driver-free job.*
It asserts the **state token** agrees across the catalog row, `NOTES.md`, the `G-00NN` tracking
row and the `## G-00NN` section — and that every catalog row has a directory and vice versa. The
prose is not compared: it lives with exactly one owner per fact. Three strands of the same
duplication rotted in a single day while everyone involved intended to keep them current, which
is the argument for a gate rather than a resolution to be more careful. All 55 findings and 30
codegen entries now agree.

**The same rot on the other strand — the standalone codegen entries (2026-08-03).** Repairing the
paired `G-00NN` rows raised the obvious question about the twelve **standalone** ones, which carry
their state in a table row *and* a `## G-00NN` section. Checked rather than assumed, and three had
drifted the *opposite* way from the paired rows: **G-0011, G-0012 and G-0013** read `**Status:**
open` in their sections while their table rows said fixed — for generator#126 and #128, closed
2026-07-15, and #142/#149, closed 2026-07-17. Nearly three weeks stale. **G-0006** contradicted
itself on the release (section 0.15.2, row 0.15.1) and **G-0008** had no `**Status:**` line at all.

*The version question was settled rather than picked.* PR generator#90 merged 2026-07-08 20:22 UTC
and v0.15.1 was cut 21:43 the same day; `compare/v0.15.1...<merge sha>` confirms containment, so
the row was right and the section wrong.

*Ownership assigned the other way round from the paired case, and deliberately.* A standalone entry
has no finding row, so the **section** owns the detail and the table row shrinks to a state plus a
pointer. For G-0011/G-0012/G-0013 the table cell had grown to hold the entire write-up — several
hundred words duplicating the section beneath it — which is precisely why the two could disagree
for weeks without anyone noticing. The table header now states both directions of ownership.

**F-0055 closed 2026-08-03 — one open finding left.** generator#283 landed as `bd67d2b`
("stack only live scopes, so a deep skip can't lose") at 16:53, and its CI artifact arrived
shortly after. Verified on sofabgen `0.0.0-20260803165303-bd67d2b2f84c`, the **first build
carrying it**: an earlier sweep the same afternoon still showed the camp because the vendored
generator was 67 minutes older. The closed ticket was deliberately not taken as the resolution —
the isolate was.

*Read out per driver, because this finding is the reason that rule exists.* F-0055 was silent
**loss**: rust-no-std accepted a message and returned it empty. Had the fix gone the other way
and every implementation returned empty, the differential oracle would have reported the same
unanimous "0 divergences". It now re-encodes `5602200000c03f07` (`nested.f32 = 1.5`) like the
other twelve, with `r3_depth9_wrapper_lost` at `c60c020a4107`; both controls unchanged, and
`materialize.sh` 108 × 13 clean.

Reproducers promoted (`F0055_*`, gate 176 → **181**, green), camp deleted from
`known-clusters.txt`. **Tally: 53 resolved, 1 open** — F-0043 / generator#267, which still
produces seven clusters and is the last finding waiting on the generator.

**The tracking table had rotted, and that is a structural fault not a slip (2026-08-03).**
`results/FINDINGS.md` then carried two tables: the findings catalog and *"Tracking issues (generator
repo)"*. Nine of the ten `G-00NN` rows read **open** while their generator issues were closed —
G-0026, G-0028 through G-0035 — and in most cases the paired `F-00NN` row above had said
**resolved** for a day. Only G-0027 (generator#267) was genuinely open.

*The cause is duplicated ownership, not forgetfulness.* A paired entry stated its resolution
twice, in the F row and again in the G row, and closing a finding touched one of them. That is
the same failure CLAUDE.md's single-source rule describes, occurring **inside one file** rather
than across two — which is why it went unnoticed. Fixed by making the F row the owner: a paired
G row now carries the ticket and its state plus a pointer, and the table says so in a header
note.

*One row is deliberately amber rather than green.* G-0035 (= F-0055) — generator#283 is closed,
the fix `bd67d2b` landed at 16:53, but its generator CI run was still building, so no sofabgen
artifact carries it. Bootstrap correctly stayed on the last green build, F-0055 is therefore
**not** verifiable yet and stays open. A closed upstream ticket is not a resolution here; the
isolate is.

**Catalog swept 2026-08-03 — F-0052 and F-0053 closed, two findings left open.** After F-0054
landed, the four open findings were re-measured together against the current family: corelibs at
`main` and sofabgen refreshed to the CI build `0.0.0-20260803154628-1e4359a8a1c0` (the vendored
one was a day old, which matters when the finding *is* a codegen defect).

*Result: 33 reproducers, 8 clusters — and all eight belong to the two findings that are still
open upstream.* F-0043 (generator#267) accounts for seven, F-0055 (generator#283) for the eighth,
still the silent-loss form where rust-no-std alone returns the empty message. F-0052 and F-0053
produce **no cluster at all**.

*Closed, each verified by verdict rather than by agreement.* F-0052 — generator#279 armed the C++
backend's `readArray` element bound; `cpp` no longer masks 5208 to 88, and the `ctl_u8_array_inrange`
control still round-trips `c801`, so the bound was armed without over-tightening. F-0053 —
corelib-go#68 and corelib-ts#84 moved the element-varint check ahead of the count-vs-remaining
short-circuit; `r1_count11_overlong_elem` is `R invalid_msg` where those two said `I`, and count 11
with enough bytes still accepts. Both were checked on `materialize.sh` too (108 × 13, 0 divergences,
0/108 C-anchor mismatches), which for F-0052 is not ceremony: it is a *value* defect, and a masked
element that still round-trips is what the round-trip oracle can miss.

*Housekeeping in the same sweep.* Eleven reproducers promoted to `corpus/regression/` (165 → **176**,
gate green), and **three** camp signatures deleted from `known-clusters.txt` — F-0052 had two, its
accept form and its truncated-`I` second symptom. F-0010's status cell was normalized: it has been
resolved since 2026-08-02 but opened with the historical *"spec-RESOLVED, corelibs converging"*, so
it counted as open to anything parsing the catalog. Tally is now **50 resolved, 2 open**.

**F-0054 closed 2026-08-03 — fixed in all three repos the same day it was specified.**
corelib-go#70, corelib-py#60 and corelib-ts#86 landed within the hour: go deleted its
`t != TypeSequenceEnd` exception (a removal, and it reconciled go's two decode surfaces as a side
effect, so that sub-finding never needed filing), py bounded the id in both engines, ts on all
three surfaces. The five reproducers are in the green `corpus/regression/` gate as `F0054_*`,
**controls included**, and the camp signature is *deleted* from `known-clusters.txt` — a resolved
camp left in the baseline would match a regression as "known" and hide it.

*The verification is the part worth remembering.* `run.sh` reported `5 agree, 0 diverge`, and
that is exactly the signal Option C would have produced too: over-tighten everywhere and the
three controls flip to `R` **together**, so the oracle sees unanimity. The verdicts were
therefore read out per driver — isolate `R invalid_msg` ×13, controls `A` ×13 — confirming that
exactly one test point moved. This is the same class §7.2's new tolerance tests exist for, and
Crucible's own gap on it is still open in `docs/TODO.md`.

**F-0054 settled 2026-08-03 — documentation#35 merged as `acd27a4`, Option B is normative.** The
provisional wording is out of the catalog, the finding and `docs/TODO.md`; the `ID_MAX` ×
sequence-end sweep cell is pinned to **`reject`**, with the at-or-below-`ID_MAX` and
over-64-bit-varint cells pinned alongside it. Upstream is clean: the eight Option-A issues, their
eight draft PRs **and** their eight branches are gone, and F-0054 stands on three issues —
corelib-go#69, corelib-py#59, corelib-ts#85.

*The cost of getting this wrong twice, recorded plainly:* three positions on one clause in a day,
19 issues/PRs opened and 16 of them withdrawn, and three repos that received two contradictory
instructions each before the right one. What made it recoverable was that the isolate and its
three controls never moved — only the question of which camp they indicted. A finding whose
*evidence* is stable survives its own attribution being wrong.

**F-0054 turned back 2026-08-03 — Option B raised, and the spec inversion below is being
reverted.** Reading the eight draft PRs the re-filing produced made the cost of the merged
Option A concrete: each of the nine rejecters carries **one unconditional** `if (id > ID_MAX)`
between splitting the header and dispatching on the wire type, and A makes every one of them
grow a per-wire-type exception there — nine drivers, eight repos, several with two or three
decode surfaces apiece, in the header hot path.

*Decision: propose Option B — bound the id's value like every other header's, then discard it.*
The §4.1 objection that killed Option C does not reach B: C constrained the **spelling** (it
would have made `0x87 0x00`, a non-minimal id 0, `INVALID`), while B constrains the **value** and
leaves §4.1 untouched. Behavioural cost is identical to A — exactly one test point moves, the
isolate itself; only C would have moved three. And B is the only option that *removes* branching:
the nine stay untouched and `corelib-go` deletes the exception it already carries
(`cursor.go:272`). Filed as
[documentation#35](https://github.com/sofa-buffers/documentation/pull/35), which reverts #34 and
keeps its tolerance test class 5b.

*What the code archaeology showed, and it corrected the earlier write-up.* The three accepters do
**not** share one gap: `corelib-ts` never computes the id for an end marker, `corelib-py`
computes it and checks it after the seq-end branch, and `corelib-go` carries a written-out
`t != TypeSequenceEnd` exception — it had coded Option A before Option A existed. That is the
strongest evidence for A, and it is recorded in the finding rather than argued away. It also
turned up a separate defect: go's two decode surfaces **disagree** with each other
(`cursor.go:272` has the exception, `decoder.go:65` does not), which is a finding under either
option.

*Housekeeping.* F-0054's directory now carries an outcome-neutral slug — the attribution moved
twice in one day and the slug moved with it, which is churn the id already prevents. The eight
issues and their draft PRs are held, not closed, until #35 is decided; the finding records that
it reverts to the nine if #35 is rejected.

**F-0054 inverted 2026-08-03 — the spec settled the question against the way we filed it.** The
finding reported the four impls that *accept* an over-`ID_MAX` id on a sequence-end header. The
merged `CORELIB_PLAN.md` (`main@51c777d`) now says accepting is required: §4.9 — a decoder *"MUST
accept a sequence-end header (wire type `0b111`) carrying **any** id, discard that id, and
re-encode the marker as `0x07`"*, a non-zero id being *"**not** `INVALID`"* but normalized away as
a non-minimal varint is; §6.2 adds that `ID_MAX` bounds *"the id of a **value-bearing** field
header"* and not the end marker; §5.2/§6.3 never listed the case. So the divergence stands, the
attribution flips: the four accepters are conformant, the **nine rejecters** are the defect —
8 corelib repos, and the fix is a *removal* (drop the `ID_MAX` guard on wire type 7).

*Decision: the merged document is the only authority.* The three issues we filed were closed the
same day "resolved-by-decision" on a proposed rule — a seq-end id fixed at 0, non-zero `INVALID` —
that **never became normative**; the spec change they deferred to landed the opposite rule. That
comment also announced flipping the two `ctl_seqend_*` controls to `R`, which the merged text
contradicts. Neither an issue comment nor a PR's commit rationale is a clause: F-0054 was rewritten
from §4.9/§6.2/§5.2/§7.2 as merged, and the stale closures are recorded in the finding's *History*
so nobody re-derives the rule from them. Re-filing against the eight repos is still open.

*What it exposes about the harness.* §7.2 gained test class **5b, tolerance tests** — a decoder
must not be *stricter* than the format allows — and Crucible has no axis for it. An implementation
that is uniformly too strict yields **no divergence**, so the differential oracle is structurally
blind; F-0054 surfaced only because the family happened to split 4-vs-9. Sweep vectors carry an
absolute expectation, so the class is testable; two `docs/TODO.md` items now cover it (the
tolerance axis, and a vector for the normalization half — the present isolate closes a *skipped*
subtree, so the discarded id is unobservable and only the verdict is proven).

**F-0055 found 2026-08-03 — silent data loss in rust-no-std, and the first finding this week
reached by reading source rather than by probing.** Chasing the two large `rust-nostd`-only camps
refuted four hypotheses in a row (message size, large skipped payloads, the §6.4 mid-payload
`MAY`, repeated sequence re-opens). The fifth attempt read the generated visitor instead, and the
defect was one line:

    stack: heapless::Vec<_Loc, 8>,
    let _ = self.stack.push(self.cur);

`MAX_DEPTH` is **255** (§6.2), so nine levels is legal — and the discarded `Result` means that
past eight the push does nothing, the matching `pop` restores the wrong scope, and a field
written after the unwind **binds nowhere**. rust-no-std accepts the message and returns it empty:
no error, no rejection, a field the sender wrote simply gone. Of the three possible outcomes that
is the worst.

*Threshold exactly at the capacity*, 24-byte isolate, `rust-std` correct with the same schema and
generator (growable `Vec`) — so codegen, **G-0035**.

*Why the existing depth vectors could not see it.* Nesting **only** unknown sequences is
unaffected to depth 14: every scope is `Dead`, the dropped pushes are the deepest, and the
surplus pops return `unwrap_or(Root)` — accidentally the right answer. The corruption needs a
**real scope underneath the overflow**. F-0050's vectors nest 255/256 deep and set no field, so
they pass. Two correct-looking tests, and the cell between them empty — the same shape as F-0044,
F-0048, F-0053 and F-0054 before it.

*What it does not close.* The two camps that led here still show `rust-nostd` **rejecting**, and
F-0055's proven form is silent loss. The mechanism plausibly explains both — a desynchronised
scope can trip `inv` — but that is stated as unproven in `docs/TODO.md` rather than assumed. Four
refuted hypotheses in one session is a good reason not to accept the fifth on plausibility.

**Minimizer rebuilt batched 2026-08-03 — ~80× on the case that mattered.** Triaging the
nightly corpus stalled on two large representatives: the delta-minimizer ran for over half an
hour on a 1132-byte input at **~3 % CPU** and produced nothing.

*The profile explains it, and it is not computation.* Measured across the 13 drivers: a 1-input
corpus costs **1507 ms**, a 100-input corpus **10 ms per input**. Java alone is 441 ms of JVM
boot, python/csharp/typescript ~200 ms each. Checking a hundred candidates is therefore *cheaper*
than checking one, and the old minimizer paid the 1.5 s for **every** shrink attempt — spending
its entire run in process teardown while the CPU idled.

*Rebuilt to batch every candidate of a round into one corpus*, plus an optimistic step: deletions
that each hold alone are first tried together (back to front so indices stay valid), falling back
to one at a time only if the combination fails. Result on the same inputs — 25 B: 57 s → 16 s
with byte-identical output; **1132 B: >35 min with no result → 2 min 15 s, down to 150 B**.

*It replaced the old one rather than joining it*, and moved from a scratch directory into
`oracle/` beside `comparator.py` and `cluster.py`. It takes the driver roster as `--driver
name:path` the way `cluster.py` does and is reached via `MINIMIZE=<file> ./scripts/run.sh`, so
the roster stays defined in exactly one place instead of a fourth copy.

*What it unblocked.* `7f7060b8` — the 22-input camp where `rust-nostd` alone rejects — is now a
150-byte reproducer where no single-byte deletion holds the partition. That is a genuine minimum
for byte deletion and consistent with the accumulation signature the two-sided binary search
found earlier (shortest prefix 1132, latest start 0: nothing can be stripped from the front). The
case is analysable for the first time.

**Nightly-corpus triage 2026-08-03 — four of seven unknown camps explained, two new findings.**
The first review of CI's accumulated corpus (8512 inputs, 17 camps) produced **F-0053** (an array
count outrunning the input short-circuits to `INCOMPLETE` before the element varint is validated
— corelib-go, corelib-ts; threshold measured exactly at count 11) and **F-0054** (`ID_MAX` not
applied to a sequence-end header's id — corelib-go, -py, -ts), plus addenda to **F-0052** (second
symptom: masking degrades a truncated message to `I`) and **F-0043** (a finer truncation offset
that moves five impls out of its "correct" camp).

*Both new findings sit in the corelib, which is a shift.* Everything filed in the previous two
days was codegen. These are wire mechanics in a skip path, where no schema knowledge exists and
generated code is not consulted at all.

*Three camps are left open on purpose.* `c5d8b383` (cpp alone) and the pair `7f7060b8` /
`8e989f1f` (rust-nostd alone) resisted the cheap isolates. For the rust pair, message size, a
large *skipped* payload and the §6.4 mid-payload `MAY` are each ruled out by explicit controls —
which is worth more than a guess, because the `MAY` isolate splits **zig**, not rust-nostd, and
would have been an easy misattribution. They are on `docs/TODO.md` with what has been eliminated.

*Two refuted hypotheses were worth the time.* An overlong varint inside a skipped array, and an
over-`ID_MAX` id on a *data* header, both agree across all 13 — and each refutation narrowed the
next isolate. F-0054's final form is 6 bytes because the failed attempt established that the
ceiling *is* enforced on ordinary headers, leaving the end marker as the only candidate.

*A tooling footgun, recorded so it is not re-hit.* The minimizer spawns all 13 drivers per
candidate, and `run.sh` rebuilds them — `cargo` briefly unlinks the rust binary while relinking.
Running a minimization concurrently with any `run.sh` kills it with a `FileNotFoundError` that
looks like a timeout. Two runs were lost to this before the pattern was clear.

**Corpus policy reversed 2026-08-03 — CI's corpus strictly dominated ours, and we had been
throwing ours away.** Reviewing the first nightly to run the Go engine (it worked: 8700 seeds,
11.3 M execs, 180 new inputs, step green) surfaced something larger than the nightly's own
result: its clustering reported **17 camps on 8512 inputs**, against 8 on our local 547.

*Measured rather than assumed.* Downloading the nightly artifact and clustering it against our
own freshly built drivers reproduced all 17 exactly, so it is not a family-version artifact. The
two corpora overlap in **21 files — 3 %**; they are near-disjoint lineages. And clustering the
**union** (9038 inputs) yields **17** — the same as CI's alone. Our corpus contributes **zero**
divergence classes CI does not already have, after far more CPU: 577 M execs last night alone.

*Why: we minimized after every round and CI never did.* The rule adopted 2026-08-02 —
coverage-minimal ∪ hard-diverging — preserves the divergences measurable **at the moment of
minimizing**. An input that only starts diverging after the next corelib rewrite is discarded
first. The STATUS-LOG entry that introduced it said hard divergences are "preserved by
construction"; that holds for the instant it is run and not for the corpus's future, which is
the property that actually matters for a corpus.

*Policy now:* the corpus is the **union**, kept whole (9038). Minimization stays a tool for
speeding up an ad-hoc triage run, never maintenance of the canonical set. The ~10× slower full
cluster run is the price, and it is small next to nine unexamined divergence classes.

*And the nightly's clustering is now read by a machine.* It has clustered and uploaded since it
was written; nobody opened the artifact, and the unexplained camps accumulated unnoticed.
`oracle/cluster.py --baseline` now diffs every camp against `results/known-clusters.txt` — a
camp is listed there only once **explained** (a catalogued finding, a legal divergence, a benign
soft axis) — and exits non-zero otherwise, turning that step red inside an otherwise green run.
Ten camps are accounted for today; **seven are not**, and they are the triage queue. An unread
artifact is not a signal.

**4-hour pacemaker round 2026-08-03 — 577 M execs, one new cluster, which decomposed into two
defects.** Corpus 878 → **2609**, 0 ASan/UBSan hits, crashes unchanged at 6, all three jobs
converged on `cov: 666 ft: 4786`. Run at **3 jobs deliberately**: libFuzzer caps `-workers` at
`ncores/2` on this box, so a fourth would have queued and doubled the wall clock — the trap from
the 2026-08-02 round, now avoided rather than re-learned.

*Seven of the eight clusters are the known state.* The new one minimized to an `arrays.i8`
element of 5208 with the array truncated after it — and rebuilding it as a clean isolate with
controls showed it was **not one finding**:

- **F-0052 / G-0034** — on the *complete* form, cpp alone accepts and re-encodes the element as
  **88** (5208 mod 256). corelib-cpp shipped the check in #67, but as an **opt-in**
  (`readArray(…, ElemBound elem = {})` behind `if (elem.armed)`), and the C++ backend passes two
  arguments at all ten call sites — `grep -c ElemBound` on the generated header is 0. Codegen,
  the F-0042 shape: a corelib widens a hook and the fix completes only when the backend consumes
  it. Corroborated by `cpp-c-cpp` being correct: same backend, different corelib API.
- **F-0043, third bound** — on the *truncated* form, dart/go/py×2/typescript defer to array
  completion although they reject the complete form. Same rule as the finding's `maxlen` and
  element-id rows, now on documentation#32's declared-integer-width bound.

*The mistake this avoided.* Both defects put their impls in the same `I` camp on the truncated
vector, so the obvious reading was one finding with a seven-impl camp. cpp is there for the
**opposite** reason — it never detects the violation at all — and folding it in would have
overstated F-0043 by one impl and hidden a codegen bug behind a precedence one. The separating
control is an *in-range* element, the same shape that separated F-0047 from F-0051 the day
before. Twice in two days, a camp match was a hypothesis rather than an attribution.

*Coverage gap recorded.* The declared-width bound had vectors only at **scalar** positions
(F-0033's four). Nothing tested an over-width **array element** — which is why cpp's masking
survived F-0033's closure and needed 577 M execs to surface. That is the same scalar-only blind
spot F-0049 had for fp32 raw bits, in the same week; `docs/TODO.md` now carries it as a
`sweep_overbound` extension rather than a one-off vector.

**Verification bump 2026-08-02 (late) — three corelibs moved, nothing regressed.** Re-pulled
the whole family: corelib-dart `1b83161` (**perf/word-wise-varints**), corelib-zig `29ca282`
(**perf/swar-varint-codecs**) and corelib-go `c6e0952` (tests only — fp32 NaN-bit coverage, the
go-side counterpart of F-0031/F-0049). The other eight corelibs and sofabgen were already at
tip.

*Two of the three are varint codec rewrites*, which is the change class this suite exists for —
the varint reader is the hottest path in the format and carries F-0016's 64-bit overflow check
in the tenth byte. Result: **all 8 gates green, all 11 sweep axes green** (`sweep_varint` 25/25,
`wiretype_sweep` 363/363), both oracles green (`materialize.sh` 108 × 13, C anchor 0/108), and
re-clustering the 878-input corpus reproduces the previous state exactly — 7 clusters, same
representatives, same counts. No new divergence anywhere.

*F-0043 re-checked and unchanged.* Still open (generator#267, awaiting review), and its camps
are byte-for-byte the catalogued ones across all four clusters — the corelib work did not move
it. Nothing to re-attribute.

*Catalogue state: 51 findings, exactly one open.*

**F-0049 closed 2026-08-02 — and the upstream fix was only half of it.**
[generator#275](https://github.com/sofa-buffers/generator/issues/275) landed as
`fix(dart): the fp32 raw-bits companion must be consumer-visible`: the generated field is now
the public `int? f32Fp32Bits` instead of a library-private one. Ten of eleven findings are now
resolved; only F-0043 (generator#267) remains.

*The half that was ours.* Making the bits visible does not make anything read them.
`drivers/dart/materialize_gen.py` was still formatting the widened double, so the divergence
would have survived the fix — as **Crucible's** defect rather than dart's. The walker now reads
the companion (`_f32Scalar`), mirroring the `_f32Elem` array path added earlier the same day.
Worth stating plainly because it is a recurring shape: when a fix *exposes* a channel, the
consumer side is a second piece of work, and a green upstream issue does not imply a green
oracle.

*Verified on the oracle that can see it.* `materialize.sh` — 108 × 13, 0 divergences, C anchor
0/108. `run.sh` was green before and after and proves nothing about F-0049, which is exactly why
the finding was scoped to the materialized oracle when it was filed.

*`f32_snan` is back in `corpus/structured`* after being carved out since F-0031, so the scalar
signalling NaN now sits in a **blocking** gate rather than in a finding directory. That closes
the last carve-out of the F-0031 arc: of its three original stragglers, two turned out to be
Crucible's own drivers and the third a codegen visibility gap — and it produced no upstream
issue against a corelib, correctly.

*A timing note, the mirror of this morning's.* The fix merged at 19:25 but its generator CI run
was still in flight, and `bootstrap.sh` installs the newest **green** artifact — so a bootstrap
right after the merge silently reinstalled the *pre-fix* build and the generated dart still had
the private field. Verifying then would have reported "still broken". This morning the hazard
was bootstrapping too early relative to a merge; here it is the artifact lagging the merge.
Both come down to the same rule: check what the toolchain actually is before believing a
verification result.

**Family bump 2026-08-02 (evening) — eight of eleven findings fixed and verified the same day
they were filed.** Every corelib moved plus sofabgen twice. Upstream closed, in a few hours:
generator **#266, #268, #270, #271, #272, #273**, **corelib-c-cpp#126**, **corelib-cpp#65** —
i.e. F-0033, F-0044, F-0045, F-0046, F-0047, F-0048, F-0050, F-0051.

*Verified, not assumed.* All 43 vectors from the eight findings converge across 13 drivers (the
one residual cluster is the benign java soft axis, verdict unanimous). Where a fix has a
*direction*, the direction was checked rather than the agreement: F-0033's over-width vectors
are `R invalid_msg` with the in-range control still `A`; F-0050's depth boundary now measures
`255:A 256:R` on c, cpp-c-cpp and cpp alike; F-0051's reproducers accept and re-encode to the
**empty** message, i.e. the subtree is skipped rather than rejected. Agreement alone would have
been satisfied by a family-wide wrong answer.

*All three report-only probe axes went blocking.* `sweep_framing`, `sweep_unknown_seq` and
`sweep_repeated_elem` — built earlier the same day and each red on exactly one open finding —
are green and folded into the blocking call. **Every probe axis now blocks; only the union pass
is report-only.** That is the ground-rule-4 lifecycle running to completion inside one day:
axis built red → finding filed → fix landed → axis promoted.

*Reproducers promoted* into `corpus/regression/`, 117 → **160** inputs, gate green. A
regression now fails CI instead of waiting for someone to re-run a finding by hand.

*One process note worth keeping.* The first bootstrap of the evening ran a few minutes before
corelib-cpp#66/#67 merged, so F-0050 and F-0033 were verified against a family that was already
stale — harmless here, but it is why the re-bootstrap happened before touching F-0051. When
upstream is moving this fast, "bootstrap then verify" has to be one step, not two.

*What is left, and it is a clean picture.* Re-clustering the 878-input corpus against the fixed
family gives **7 clusters, down from 17**: one benign java soft split, one legal §6.4 `MAY`
(documentation#33), and **five that are all F-0043** ([generator#267](https://github.com/sofa-buffers/generator/issues/267),
still open — expected to take longer). Every remaining *hard* divergence in the corpus is that
one finding. **F-0049** (generator#275) is open too but structurally invisible to this
clustering: it lives only in the materialized oracle. generator#239 (reserved words) is not a
finding.

*The collapse is corroboration, not proof.* A family-wide wrong answer would also show as
agreement — each of the eight fixes was verified on its reproducers' verdict **direction**
first, and the cluster collapse read afterwards.

**`cpp`'s half of the Go-found cluster resolved 2026-08-02 — it is not F-0047, it is F-0051.**
The open question from the triage was whether cpp's inclusion was codegen (add it to
generator#272) or corelib-cpp. The answer turned out to be neither: **cpp is not affected by
F-0047 at all**, and adding it would have been a misfile against a real issue.

*The control that separates them.* Take F-0047's construct — a `string_array` element opened as
a mistyped sequence — and vary only the **child id**. With an in-range child (0), cpp emits the
**empty** message: it skips the element correctly, exactly like the six conformant impls, while
F-0047's six enter it and bind the child as `string_array[0]`. So cpp never enters the subtree,
and cannot be rejecting the over-index case because it "found an over-index element". Its defect
is the mirror image: the wrapper's `count` bound stays **armed while skipping**, so a child id ≥
the count trips §7.1 from inside a subtree that §7.3 says is not the array's at all.

*Not specific to §7.3.* Replacing the mistyped element with an **unknown field id** — a
different reason to skip, same shape — reproduces it identically, and a struct-scope control
(no `count`) is unanimous on all 13. So it is the wrapper's bound leaking into any skip.

*Attribution: corelib-cpp.* The generated code passes `count` in and publishes the element type
as `StringSeq::elemWire`; enforcement is entirely the corelib's. The sibling settles it —
**`cpp-c-cpp` is correct**, same C++ backend, different corelib, so the split follows the
corelib boundary (the F-0013 / F-0050 signature). corelib-cpp's own header documents the rule it
misses: a contradicting element *"is not this array's element at all … bound or no bound"* —
which it honours for the element and not for its children. Filed as [corelib-cpp#65](https://github.com/sofa-buffers/corelib-cpp/issues/65).

*The general lesson, worth more than the finding.* Two defects with **opposite mechanisms** —
enter-and-bind versus skip-but-still-enforce — produce **identical camps** on every vector where
the child id is over the bound. Only an in-range child tells them apart. A camp match is a
hypothesis, not an attribution; this one would have survived any amount of additional
over-index evidence.

**`sweep_framing` gained MAX_DEPTH boundary vectors 2026-08-02 — and the gap was two-fold, not
one.** F-0050 existed because the axis that *owns* the `MAX_DEPTH` rule tested only depth 300
(far over) and 8 (far under), never the boundary. Fixing that alone would not have caught it.

*The second half.* The old vector nested through `hdr(0, WT_SEQ_BEG)` — root id 0, a **scalar**
(`u8`) opened as a sequence, which §7.3 says to skip. So the entire chain sat inside a skipped
subtree and exercised the **skip path's** depth counter. Measured directly: depth 256 built that
way is unanimous across all 13, while depth 256 built through the declared `nested` (id 10)
splits. Two different counters, and only one of them is off by one. The axis now sweeps both
constructions at both depths, closed and truncated — 14 → 22 vectors — and fails on exactly the
two F-0050 vectors, nothing else.

*What was deliberately not added.* `FIXLEN_MAX` and `ARRAY_MAX` get no boundary vectors. §6.2
gives them as *"up to 2,147,483,647 (may be 65,535 on constrained profiles)"* — the ceiling is
**profile-dependent**, so no single at-the-boundary value exists that the whole family must
agree on: at 65,536 a constrained profile must reject and a heap profile must accept, and that
split is legal rather than a finding. The existing over-ceiling vectors use 2³¹ precisely
because it is over on *every* profile. Only fixed format-wide ceilings can be swept at their
boundary, which leaves `ID_MAX` (already covered, plausibly why nothing has surfaced there) and
`MAX_DEPTH`. The `docs/TODO.md` item had assumed all four were addable; that was wrong, and the
reason is recorded in the axis itself so it is not re-attempted.

**Both Go-found clusters triaged 2026-08-02 — and neither was what its camp suggested.**

*Cluster 14 → **F-0050**, a new corelib finding.* At 256 bytes it looked like the familiar
INVALID-vs-INCOMPLETE precedence class (11 reject, `c` + `cpp-c-cpp` say `I`). It is not. The
input is 256 nested sequence opens, and the deciding vector was one the fuzzer never produced:
the same depth **fully closed**, with no truncation anywhere — where c and cpp-c-cpp still
**accept** and re-encode to the empty message. Sweeping depth through `c` gives
`254:A 255:A 256:A 257:R`, so it is a clean **off-by-one** against `MAX_DEPTH = 255`, not a
precedence bug and not a missing check. Attribution is **corelib-c-cpp**: depth is wire
mechanics, and the affected set is exactly the two profiles sharing the C `istream` while
`cpp`, with its own corelib, rejects correctly. Filed as [corelib-c-cpp#126](https://github.com/sofa-buffers/corelib-c-cpp/issues/126) — the first corelib issue in days; everything else open sits with the generator.

*Cluster 15 → **F-0047's second symptom**, 374 B → 5 B.* `c6 0c 26 2a 02` — a `string_array`
element opened as a mistyped sequence with a child at id 5. Sweeping the child id breaks
**exactly at 5**, which is the schema `count`: the leaked child lands in the *wrapper's index
scope*, so an id at or above the count trips §7.1's over-index check and flips the verdict
instead of corrupting a value. An in-range control (id 4) and a struct-scope control (same id,
no `count`) are both unanimous, so it is the wrapper's bound and nothing else.

*That one looked like it widened an upstream issue — and the caution paid off.* The first
reading was that cpp had joined F-0047's enterers and generator#272's impl list was incomplete.
It was **deliberately not filed** pending a check of whether cpp's half was codegen or corelib.
That check (below) showed the reading was wrong outright: cpp is **not** on F-0047 at all. Had
it been filed on the spot, it would have been the F-0008 misfile — a real impl added to a real
issue that does not own its defect, which is harder to unpick than an obviously wrong report.

*A gate gap fell out of F-0050.* `sweep_framing` owns the `MAX_DEPTH` axis and still missed an
off-by-one, because it tests only depth **300** (far over) and **8** (far under) — the boundary
is never exercised. The same shape holds for `FIXLEN_MAX` and `ARRAY_MAX` (2³¹ vs 1); only
`ID_MAX` has an at-boundary control, which is plausibly why no off-by-one has surfaced there.
Two more could be sitting in the untested boundaries. On `docs/TODO.md` as its own item.

**Second steering engine 2026-08-02 — Go, and it found two new divergence classes in 60
seconds.** `docs/TODO.md` had carried "Multi-impl coverage" as *the biggest architectural gap*
since the start: only the C corelib steered the fuzzer, so the search was rewarded solely for
reaching paths that are complex **in C**. Every finding in another language came from the
differential over a C-grown corpus, or by hand — never from a fuzzer steering on that
language's own decoder.

*Built.* `scripts/fuzz-go.sh` + `drivers/go/gocorpus.py`. Go's native `go test -fuzz` needs no
external framework and the entry point (`drivers/go/fuzz_test.go`) already existed unwired; the
work was the plumbing. Go keeps its corpus — seed corpus *and* the coverage corpus under
`$GOCACHE` — in a text format, not raw bytes, so both seeding and harvesting need conversion.
`gocorpus.py` owns that format alone. It writes every byte as `\xNN` (always a valid Go
literal, so no byte needs special-casing), and reading handles the richer set Go emits,
including `\u`/`\U`, which name a **code point** and so contribute its multi-byte UTF-8
encoding — getting that wrong would silently mangle every non-ASCII vector. Verified in both
directions before use: 206 raw files round-tripped, and all 158 files Go itself had written
parsed.

*Result on the first run.* 60 s, 2.99 M execs, 299 new inputs, corpus 579 → 878. The
differential over the grown corpus went **15 → 17 clusters** — two divergence classes the C
pacemaker had never produced across ~370 M execs over the same schema. Both are §5.2
INVALID-vs-INCOMPLETE precedence splits with camps no catalogued finding has, and in both the
**C family is the lenient side**, which is unusual enough to be worth its own triage. Filed as
a TODO item, deliberately untriaged: a 256-byte input with a suggestive camp proves nothing
until it is minimized and controlled.

*Why this is the argument for the item and not just a nice result.* The pacemaker cannot be
rewarded for reaching a path that is only complex elsewhere — that is a property of
coverage-guided search, not a tuning problem, and no amount of additional C-steered budget
fixes it. One minute of Go-steered fuzzing beat two rounds of C-steered fuzzing on this axis
because it was measuring something the other engine is structurally blind to.

*Wired into `nightly.yml`* after the C pass at a quarter of its budget, non-blocking. Four
languages remain unwired (ts / java / csharp have entry points; **rust has none and is the
most valuable next**, since six of the eight open findings involve a rust backend).

**Pacemaker round 2026-08-02 — first fuzzing against the rewritten C dispatch; no new root
cause.** ~174 M execs under ASan+UBSan against corelib-c-cpp `17f9a8e`, whose
`perf(footprint)` commit churned 265 lines of `object.c`'s per-type dispatch plus
`istream.c`/`ostream.c`. **0 sanitizer hits, crashes unchanged at 6**, corpus 5306 → 5994
(+688). Re-clustering the grown corpus gives 15 clusters again, every one mapping onto a
catalogued finding at unchanged camps; of the +300 diverging inputs, 286 are the benign java
soft axis and the remaining 14 spread over three known findings. Details in
`results/CLUSTERS.md`.

*Two operational facts worth not re-learning.* `-jobs=4` does **not** mean four concurrent
jobs: libFuzzer defaults `-workers` to `ncores/2`, so on this 6-core box three ran and the
fourth queued — a nominal "3 h, 4 jobs" is ~6 h of wall clock. And the per-job `fuzz-N.log`
files are **not** cleared between rounds: `fuzz-3.log` still held the 2026-08-01 round's
`DONE cov: 721 ft: 5215` while this round was running, which reads as a current result to
anything that just tails the logs. Both are recorded in the snapshot.

*Decision: stopped at 1 h 10 of the 3 h budget, by request.* Defensible on the evidence — all
three jobs had converged on `cov: 666 ft: 4785` to the last digit, which indicates saturation
rather than a run cut short. But stated plainly in the snapshot: "no new cluster" means *not
within this budget*, and 688 fresh coverage inputs say there was still structure to find. A
null result from 1 h 10 is weaker than one from 3 h and should not be quoted as if it were the
same.

*Corpus minimized afterwards — and the obvious method was wrong.* `corpus/interesting` had
never been minimized; `docs/TODO.md` proposed `libFuzzer -merge`. Done naively that is a
**signal-destroying** operation here: the merge gives 503 files and **6 clusters instead of
15**, silently discarding the corpus evidence for F-0045, F-0046, F-0047 and F-0048 among
others. The reason is structural — `-merge=1` minimizes by **C coverage**, while the oracle is
disagreement among **13** drivers, so two inputs indistinguishable to the C pacemaker can carry
entirely different divergences elsewhere. The coverage proxy simply does not track the thing
being minimized for.

*Rule adopted instead: coverage-minimal ∪ every hard-diverging input.* 503 ∪ 85 = **579 files,
all 15 clusters, every representative byte-identical**. Hard divergences are preserved **by
construction** rather than by trusting the proxy. Verified by clustering all three corpora and
comparing, not by assuming. Local only — the corpus is gitignored and CI gates on
`seeds`/`regression`/`conformance` — so the gain is triage speed (a full cluster run drops from
~10 min to under a minute) and the durable artifact is the rule, recorded in `CLUSTERS.md`.

*The finding that did not grow.* F-0048's cluster stayed at exactly 8 inputs. It needs a
repeated element id inside a wrapper — a shape the mutator does not stumble into. That is the
empirical argument for `sweep_repeated_elem`, added the same day: what the fuzzer cannot reach
has to be enumerated.

**Two sweep axes added 2026-08-02 — the cells F-0044 and F-0048 walked through.** Both
findings came from the fuzzer, and both sat in a cell the sweep suite structurally could not
reach. Each now has a dedicated axis, in `scripts/sweep.sh` as **report-only** (ground rule 4 —
a new axis blocks only once green, or once every divergence it surfaces is catalogued).

- **`sweep_unknown_seq`** (§5.2 / CORELIB_PLAN §4.9), 25 vectors over the root and every
  struct scope. `sweep_framing` places unknown ids only at scalar / fixlen / array wire types,
  so an unknown id opened as a **sequence with children** — the "skip the whole subtree" half
  of the rule — was never swept. 14/25 red on **F-0044** (generator#268), camp {rust-std,
  rust-nostd, java, csharp, zig}, exactly the catalogued one.
- **`sweep_repeated_elem`** (§7.4 × §5.1), 17 vectors over all three wrappers.
  `sweep_repeated_id` repeats *field* ids and re-opens wrappers, but never an **element id
  inside one wrapper opening** — §5.1 is explicit that an element id *is* a field id in the
  wrapper scope, so the gap was in the model, not the spec. 8/17 red on **F-0048**
  (generator#273), rust-nostd alone.

*Both axes discriminate, which is the point of building them rather than re-filing the
reproducers.* `sweep_repeated_elem`'s `empty_then_value` vector **passes** — an appending
decoder gets that one order right by accident, so a suite built only from F-0048's original
shape would have proved nothing — and `struct_array` (id 202) passes throughout, confining
F-0048 to the leaf-element wrappers. `sweep_unknown_seq`'s two collide-over-value vectors are
sharper than F-0044's own reproducer: by establishing the real field *before* the unknown
sequence, they show the leaked child **overwriting a live value** rather than landing in an
empty slot.

*Pattern worth naming.* Both gaps are of one kind: an axis existed for the rule, and the
position model did not reach the place the rule also applies. §7.4 was swept at field
positions but not element positions; unknown ids were swept at value wire types but not at
sequences. Neither needed a new normative reading — only a wider enumeration. That is the
cheapest class of coverage bug to fix and the most expensive to find by fuzzing, which is
exactly the trade these axes exist to change.

**F-0031 re-checked 2026-08-02 — the corelib fix was fine; two thirds of the finding was our
own measurement apparatus.** Asked to verify F-0031 against the corelibs before filing it. The
round-trip oracle is green on all 13 — the §6.5 raw-bytes path works family-wide — so the
finding lived entirely in the materialized oracle, where `go`, `typescript` and `dart` still
emitted `7fc00001` for an fp32 signaling NaN. Attribution in `FINDINGS.md` read "corelib-py +
corelib-ts + corelib-dart; corelib-only". It was wrong on all three counts.

*`go` — our driver.* `drivers/go/driver.go` read the leaf through `reflect.Value.Float()`,
which returns `float64`: reflect widens a `float32` field, and `fp32 → fp64` widening sets the
quiet bit. Isolated with a standalone Go program — `reflect .Float()` yields `7fc00001`,
`.Interface().(float32)` yields `7f800001`. corelib-go and the generated code hold the value in
a native `float32` end-to-end, which is precisely why the round-trip oracle never saw it. Go is
a native-`fp32` target and needs no raw channel at all (§6.5); we introduced the widening.

*`typescript` — our driver.* The walker repacked the widened double through `setFloat32` — the
one thing §6.5 names as forbidden — while the generated `Probe` already exposed the wire bytes
publicly as `f32Fp32Raw` and the round-trip path already re-encoded from them. Fixed by
threading the sibling raw field through the descriptor walk, scalar and array alike.

*`dart` — half ours, half real.* The **array** position was ours: a decoded fp32 array is a
`Float32List`, whose byte buffer holds the untouched wire bits, but the walker read elements
out as doubles. Fixed. The **scalar** position is not fixable from our side — the generated
bits sit in a library-private `int? _f32Fp32Bits` with no accessor, reachable only by the
type's own `marshal`. Split out as **F-0049 / G-0033** ([generator#275](https://github.com/sofa-buffers/generator/issues/275)) against the dart backend; the ts
backend, same language class and same corelib support, exposes the analogous field publicly.

*Result.* F-0031 is closed and produced **no upstream issue** — correctly. corelib-py, -ts and
-dart had all shipped their §6.5 work. **Filing it as catalogued would have been the F-0008
mistake three times over**, and the only reason it did not happen is that the attribution was
re-derived from source rather than trusted. The standing rule this reinforces: a divergence
seen through only *one* oracle deserves a check of whether the oracle itself is the defect,
before anything is filed.

*Coverage gap found on the way.* §6.5 requires bit-exactness "at **every** `fp32` position: a
**scalar** `fp32` (§4.6) **and** each element of an **`fp32` array** (§4.8)" — we had a vector
only for the scalar. `arr_fp32_nan_bits` now covers the array position (green on all 13,
including dart), which is also what pins F-0049 to the scalar field's *visibility* rather than
to Dart's float model.

**Doc audit 2026-08-02 — F-0010 and the §3/§5.1 trim/pad item were stale, not open.** Reviewing
the open-findings list surfaced a `docs/TODO.md` item asserting *"the family still ships
trim-on-encode / fill-on-decode"* with the §3/§5.1 gates *"expected red until the family
converges"*. Neither is true, and had not been for some time — the item was written when the
rollback was pending and never re-checked once it landed.

*What is actually the case.* `_trim_tail` / `_pad_to` are absent from every backend;
`corpus/conformance/b_array_*` are green. `[1,2,3,0,0]` re-encodes to
`a606 0305010203 0000 07` and `[1,2,3]` to `a606 0303010203 07`, each byte-identical to its
input — two distinct values, which is exactly documentation#31's capacity rule. The second half
of the item (corelib-c-cpp for F-0036) was equally stale: resolved in sofabgen 0.21.0 and
verified 2026-07-29, and `c` still round-trips all three F-0036 reproducers byte-identically.
Neither of the two upstream issues the item said were "still to file" is needed.

*Method worth keeping.* Both were verified on the **value**, by reading c / go / rust-nostd out
individually (C object API, heap profile, fixed-capacity profile), not on the differential's
0-divergences alone. Crucible's oracle is *disagreement*, so a family-wide wrong answer is
structurally invisible to it — "all 13 agree" is not evidence that the 13 are right. That
distinction is the whole reason a green gate did not settle this question either way.

*Third correction, the worst of the three.* `corpus/conformance/README.md` — which
`ARCHITECTURE.md` names as the owner of what those vectors assert — documented a file
`b_array_trailing_defaults_noncanonical.bin` that does not exist, and described the **old**
trim rule. The vector on disk is `b_array_trailing_defaults_kept.bin` and asserts the
**opposite**. The file was re-pointed at #31's rule on 2026-07-28 and its own README was never
updated, so the single source of truth for that gate stated the inverse of what the gate checks.

**Partial bump 2026-08-02 — corelib-c-cpp + corelib-rs-no-std refactors, and F-0038 closes.**
Only two corelibs had moved since the 2026-08-01 bump, both with footprint work: corelib-c-cpp
`d020545 → 17f9a8e` (*"collapse the repeated per-type dispatch in the object and stream paths"*,
265 lines churned in `object.c`, plus `ostream.c`/`istream.c`) and corelib-rs-no-std
`83626e4 → c2a733c` (*"shrink the decoder state to <=32 B"*, `istream.rs` rebuilt and `varint.rs`
largely absorbed). Both are green upstream, 30/30 checks each.

*Decision: bump the generator with them, not separately.* `bootstrap.sh` refuses to leave a
stale toolchain, so refreshing the two corelibs also moved sofabgen
`0.0.0-20260801075630-e8c784163810 → 0.0.0-20260801200345-619ec3c5c04b`. That is three moving
variables at once, which is normally worth avoiding — but the alternative (pinning the old
generator) would have compared corelibs from today against codegen from yesterday, and the
script's own header argues that mix produces divergences that are artifacts of the mix. Taken
deliberately, and the attribution below is unambiguous anyway because the corelib changes
produced *no* behavioral delta at all.

*Closed.* **F-0038** — the last one. Its dart residual (**G-0025**,
[generator#265](https://github.com/sofa-buffers/generator/issues/265), filed 2026-08-01) was
fixed the same day by [generator#269](https://github.com/sofa-buffers/generator/pull/269) and
rode in on the generator bump above; the issue auto-closed at 20:03 UTC. The fix is the shape
the issue asked for — the resolve-then-leave override emitted unconditionally, as
generator#258 already did for java/csharp — and it deliberately left corelib-dart's validating
`onStringBytes` default alone, which is the correct call: a hand-written visitor carries no
schema, so the id-decides knowledge exists only in generated code. That is the same
codegen-vs-corelib split CLAUDE.md's triage table encodes, and it held on the first try here.
All five vectors promoted into `corpus/regression/` (112 → 117, green). **G-0024 is now fully
resolved too** — F-0038 went six impls → one → none.

*The two corelib refactors changed no observable behavior.* All eight replay gates green
(1141 sweep vectors, 106-input materialized oracle at 0/106 anchor mismatches), no
ASan/UBSan/panic output anywhere, and a re-cluster of the unchanged 5306-input corpus gives
**17 → 15 clusters** with every survivor mapping one-to-one onto a catalogued finding at the
same camps and counts. The two clusters that vanished are exactly F-0038's; the 35 inputs of
the larger folded into the benign java soft-value cluster (1965 → 2000). For rewrites of this
size that is the intended result, but note what it does *not* cover: the footprint claims
themselves (host x86-64 instrumented builds are the opposite configuration), limit mode
(its roster excludes `c`, `cpp-c-cpp` and `rust-nostd`), and anything new — this was replay,
not search.

*Unmoved, informatively.* The `rust-nostd`-only `buffer_full` cluster (8 inputs, still the one
untriaged item from the 2026-08-01 round) survived a rewrite of the very state layout that was
the most plausible cause of a capacity bound shifting. That weakly favours reading it as a
deliberate fixed-capacity bound legal under CORELIB_PLAN §6 rather than a finding, but it is
still undecided.

**Triage 2026-08-02 (same day, later) — that cluster is F-0048, and the "unmoved" reading was
wrong.** Minimized 305 B → 11 B. It is not a capacity bound and never was: the no-std backend's
wrapper-array **element** sink appends where every sibling sink replaces (generated
`message.rs` 452 `string_array`, 475 `blob_array`, neither preceded by a `clear()`), so
MESSAGE_SPEC §7.4 last-wins is violated, and the capacity guard sitting on those lines —
`if _e.len() != _s.len()`, which presumes an empty destination — then misfires into
`Error::BufferFull` on **any** duplicate element id at **any** size. `r1` accumulates 4 bytes
into a `String<64>` and still rejects.

*Decision: codegen, filed as [generator#273](https://github.com/sofa-buffers/generator/issues/273) (G-0032), corelib untouched.* Two independent signals, both from
CLAUDE.md's triage rules: **rust-std gets the identical position right**
(`string_array[id] = _s`) — a split between two profiles of one language, which heuristic 3
says indicts the generated container — and the corelib is schema-agnostic, having delivered
every byte faithfully through `(id, total, offset, chunk)`. Chunk assembly is already done
upstream in `acc`, so each sink arm receives a complete value and appending is never right
there.

*Worth recording as a reasoning error, not just a result.* The earlier entry read "unchanged by
a rewrite of the state layout" as evidence for a deliberate bound. The inference was backwards:
the rewrite changed nothing because the defect was never in the corelib at all. A corelib-side
null result is evidence about the corelib, not about whether a finding exists — the same trap
F-0008 fell into when it was first filed against corelib-c-cpp#84.

*This closes the 2026-08-01 round.* All 17 clusters are attributed: 13 to catalogued findings,
one legal (documentation#33), one a product of two others, and this one new. A second §7.4
blind spot in the sweep suite is now on `docs/TODO.md` — F-0019 covers a repeated *sequence*
id and a repeated array *wrapper* id, but never a repeated **element** id inside a wrapper.

**Family bump 2026-08-01 — corelibs 0.10.0 + sofabgen 0.22.0: two findings closed, one
narrowed, one reshaped, one found.** Bootstrapped with the defaults on `main` (the stale POC
branches are gone, so branch-tracking no longer needs the `FAMILY_BRANCH=main` override the
2026-07-29 entry called for). All 11 corelibs land exactly on their `v0.10.0` tag; the
generator binary reports the CI pseudo-version `0.0.0-20260801075630-e8c784163810`, whose
commit is **byte-identical to the `v0.22.0` tag** — the artifact was built 16 min before the
tag was cut. All eight replay gates green, including both report-only passes.

*Closed.* **F-0039** (generator#254 + #259) and **F-0042** (all seven corelib issues + #259)
converge on all 13; their reproducers are promoted into `corpus/regression/` (103 → 112
inputs). Both had forced the same carve-out — the two `ARR_fp*`-vs-`ARR_fp*` cells in
`wiretype_sweep` — which is now retired (361 → 363 vectors, green).

*Two stale carve-outs retired with them.* F-0035/F-0036 (resolved in sofabgen 0.21.0) had
kept the whole `struct_array` **element** position out of `sweep_empty_frame`; it rejoins the
axis at 34 → 39 vectors, including two vectors for the canonical interior-gap and
trailing-default element forms that had existed only as comments.

*Narrowed.* **F-0038** is six impls down to one. The residual is `dart` and it is **codegen**:
corelib-dart shipped its half and documents (`lib/src/decoder.dart:55-60`) that generated code
must resolve the destination before validating, but the dart backend emits no `onStringBytes`
override for a **string-free scope**, so those visitors inherit the validating default at
`decoder.dart:77`. generator#258 fixed exactly this for java/csharp — `Probe.java:337` emits
`default: return;` before a byte is buffered — and was never applied to dart.

*Reshaped.* **F-0033** stopped being a spec hole: documentation#32 (`70f9123`) makes the
declared integer width a normative validity bound, so over-width is INVALID and generated
code must enforce it. The family split collapsed 3-way → 2-way (`c` + `cpp-c-cpp` correct,
11 accept) and the mask-vs-keep disagreement among the accepters closed — 33 divergences, all
`verdict`, zero `accept_value`. sofabgen 0.22.0 predates the clause, so no backend implements
it yet.

*Found — **F-0043**.* Re-enabling F-0032's carve-out (F-0032 itself is genuinely fixed) grew
`sweep_malform_truncate` 43 → 96 vectors and exposed the **boundary offset** the carve-out had
been hiding: a schema-bound violation is not decided at the length/element **word** but only
once payload bytes arrive, so a message truncated exactly at that word is `I` where §5.2
requires `R`. Two forms — an off-by-one (rust×2, java, csharp, zig; plus go/dart on the
wrapper rows) and python deferring a blob's `maxlen` to payload completion at every offset.
All 13 agree on the untruncated controls, which is what makes it an ordering defect rather
than a detection one. The carve-out stays, re-pointed from F-0032 to F-0043.

*Filed upstream, same day.* All three open findings attributable to codegen went to `generator`,
one issue each: **F-0038**'s dart residual → [#265](https://github.com/sofa-buffers/generator/issues/265)
(**G-0025**), **F-0033**'s width bound → [#266](https://github.com/sofa-buffers/generator/issues/266)
(**G-0026**), **F-0043**'s check ordering → [#267](https://github.com/sofa-buffers/generator/issues/267)
(**G-0027**). Each carries the per-backend split table, the isolate bytes, the controls that pin the
axis, and a `file:line` citation for the shape being asked for — for #265 that is the java backend's
own resolve-then-leave (`Probe.java:337`) against the five dart visitors that inherit the validating
default instead. F-0031 stays unfiled: it is corelib-side and its camp moved under us.

*Then re-validated against the spec at `70f9123`, and each issue carries the result as a comment.*
All citations held; two gained something. **#266**: §7.1's worked example turns out to be literally
our reproducer (*"a `u8` field whose value arrives as `16383`"*), and §1 also binds an `enum` by its
signed 32-bit range — which the issue's original "asked for" understated, so the enum destinations
were added (`bitfield` is deliberately not claimed). **#267**: §7.3's closing paragraph mandates
`INCOMPLETE`-not-`INVALID` for a truncation *between* a fixlen array's count and its `fixlen_word`
(CORELIB_PLAN §4.8) and reads as a counter-argument until one checks the vectors — none are in that
case, since `over_len_*` are scalar fixlen and the `*_array_over_id` rows are sequence-wrapped, not
the §4.8 count-prefixed form. Pre-empted in the issue rather than left for a maintainer to raise.
*Generalizes: re-read the clause at the tip **before** filing, not after — the spec had moved five
days earlier and the deciding sentence for the newest finding sat in a section none of us re-opened.*

*Decision: a finding is not closed until **both** oracles agree.* **F-0031** looked resolved —
`CORPUS=findings/F-0031 ./scripts/run.sh` is green on all 13, the sNaN bits survive
decode+re-encode. Putting `f32_snan` back into the structured green corpus then failed
`materialize.sh`: `c: f7f800001` vs **go, typescript, dart: `f7fc00001`**. Element access is
where the double conversion happens, so the round-trip oracle is blind to it, and the camp had
also changed under us (py-cython left, go joined). The vector stays out of `gen.py` and the
finding stays open, rescoped to the materialized oracle. Generalizes: for any value-shape
finding, re-verification means `run.sh` **and** `materialize.sh`.

**Parallel fix campaign 2026-07-29 — four clusters, two findings closed.** With the family on
`main`, the 12 real open corelib issues were six root causes, not twelve bugs, so they were worked
as clusters: one shared branch name per cluster in every affected repo, one worker per repo, and
`bootstrap.sh`'s `FAMILY_BRANCH` as the join — every fix in a cluster differentially tested
*together* before any of them merged.

*Closed.* **F-0040** (corelib-c-cpp#118) — the varint width guard now also fires on exit, so a
tenth continuation byte is INVALID instead of INCOMPLETE. **F-0041** (corelib-c-cpp#119 +
corelib-cpp#59) — the over-index reject is gated on the §7.3 wire-type test in both, via two
different edits for the two proximate causes. Both waves passed the join (split closed, controls
held, regression green) before merge; their isolates are promoted into `corpus/regression/`
(97 → 103 inputs).

*Blocked on codegen, deliberately.* **F-0038**'s corelib halves (corelib-go#59, corelib-dart#24)
and **F-0042**'s seven (go#60, java#54, cs#46, dart#25, rs#41, rs-no-std#61, zig#28) are complete
and green in their own suites, but neither closes its split alone — both are two-half changes, and
F-0042 is an outright ABI break (`ArrayKind.Fixlen` → `Fp32`/`Fp64`) that generated code cannot
even compile against until sofabgen matches. Filed as generator#257 (Class A merged as #258; the
go/dart backends remain) and **generator#259**. Every PR carries the measured evidence and a
"do not merge alone" note.

*The campaign's most valuable output was not a fix.* Four workers **stopped instead of fixing** and
proved that four of the six F-0038 issues filed that morning were misfiled: corelib-rs, -rs-no-std,
-java and -cs carry no UTF-8 code on the decode path at all — established statically *and* by
feeding the isolates through the bare corelib with a no-op visitor. That is the F-0008 misfiling
CLAUDE.md warns about, caught before a maintainer spent time on it. The four issues are closed and
redirected; `results/FINDINGS.md`'s "corelib-only" attribution is corrected. Two process rules came
out of it and are now in the runbook: the verify agent works in its own clone (it had switched the
live checkout's branch *and* `vendor/`), and a cluster argument must fail loudly rather than
default — a mistyped one silently re-ran C1 for a full wave.

**Family bump 2026-07-29 — first fully-merged sparse-array family, re-verified end to end.**
The POC branch landed everywhere: documentation `8087f1d` (PR #29 + #31), all 11 corelibs
merged to `main` and released **0.9.0**, generator `0c424ac` (#244) released **sofabgen
0.21.0**. Bootstrapped with `FAMILY_BRANCH=main SOFABGEN_VERSION=v0.21.0`; the stale
`poc/omit-all-default-sequences` branches still exist in every corelib repo (tree-identical
to `main`, 1 behind), so the default branch-tracking would have vendored refs that no longer
move — `FAMILY_BRANCH=main` is required until they are deleted.

*Decision — the materialized walkers read the length, never the capacity.* The materialize
gate opened at **1068 divergences** because four Crucible-side walkers iterated a `count: N`
array's capacity: `drivers/c/driver.c`, `drivers/go/driver.go`, and the generated walkers
from `drivers/{zig,dart}/materialize_gen.py`. MESSAGE_SPEC §3 settles it — *"a decoder
materializes exactly the M elements the wire carries … There is no fill-to-N"* — and the C
walker's wrapper branch additionally trimmed trailing defaults, which §2's last-element rule
forbids. Fixed on the spec's terms, not by matching the majority: the gate is green **and**
the C anchor now matches `engine/structured/materialize.py` 0/106, and that reference is
derived from the spec. Generated code was never at fault — every backend already exposes a
length (C's `ARRAY_SIZED` descriptor, Zig's `FixedArray(T,N).slice()`, native containers
elsewhere). `oracle/materialized.md`'s scope note was updated from "family has not converged"
to converged.

*Gates.* seeds / conformance / structured / regression / crashes / union / structured-union /
limits / materialize all green; 7 of 8 sweep axes green **including `sweep_empty_frame`** (the
§2 omission axis). `corpus/interesting` (1121 inputs) reduced from 70 clusters to **12**, no
new crash, and the previously dominant F-0012 class is gone.

*Findings.* **F-0035, F-0036, F-0037 resolved** — every reproducer agrees, generator#247/#248/
#249 closed. F-0036 was checked beyond agreement, since its direction had been inverted by
documentation#31: all three isolates round-trip byte-identically, i.e. the family converged on
the spec-correct side (the trailing empty frame is kept). **F-0031 is down to `typescript`
alone**; generator#235 stays open (PR #251 closed unmerged). Three new findings, all filed:
**F-0039** (java/cs resize a declared array from a §7.3-skipped header — generator#254,
G-0023), **F-0040** (corelib-c-cpp defers the overlong-varint verdict to INCOMPLETE —
corelib-c-cpp#116), **F-0041** (over-index reject ordered before the §7.3 skip —
corelib-c-cpp#117 + corelib-cpp#58). **F-0038 filed** at last against all six corelibs
(corelib-go#57, corelib-rs#39, corelib-rs-no-std#59, corelib-java#52, corelib-cs#44,
corelib-dart#22). F-0041 carries an explicit caveat into both issues: §7.3 argues its
precedence through the fixlen *count word*, so if the maintainers scope the clause there, the
fix belongs in `documentation` instead — the 11-vs-2 split is stated, not assumed.

*Decision — generator#232 closed as misfiled, re-filed as seven corelib issues.* It had sat in
the generator repo since 2026-07-25, first as an open spec question ("does the count bound or the
§7.3 subtype win for a fixlen array?") and then as an implementation gap. The question is settled
— CORELIB_PLAN §4.8 — and the answer makes the remaining work impossible to do in the generator:
seven array header hooks either fire before the `fixlen_word` or omit the element subtype, so no
generated guard can express the order. Assigned **F-0042** (it had never had a Crucible id, which
is why nothing in the catalog pointed at it), pinned all six vectors as reproducers, and filed
corelib-go#58, corelib-java#53, corelib-cs#45, corelib-dart#23, corelib-rs-no-std#60 (rows 2+4)
and corelib-rs#40, corelib-zig#27 (row 2 only — their hook already fires past the `fixlen_word`).
Its row 1 turned out to be the same defect as F-0039/generator#254, found independently the same
day from the other side; the two are cross-linked rather than merged, because one is codegen and
fixable today and the other is a corelib hook-signature change.

*Decision — the POC branch is not merged yet, and the sweep axis stays blocking.* With the
family bump verified, crucible#109's own failure is gone (the materialize gate is green in CI),
but `wiretype_sweep` is red on 30 of 332 vectors: F-0039, a defect of the released sofabgen
0.21.0, not of the branch. Three ways out were weighed — demote the axis to report-only, merge
red, or wait. **Waiting won.** A carve-out was explicitly rejected: `oracle/policy.yaml` records
divergences the spec *allows*, and this one it forbids, so parking it there would launder a bug
into a legal difference. Merging red would cost the "main is green" signal every later PR reads.
So the branch stays open until a sofabgen release carries generator#254; then re-run the sweep
and merge. Tracked in `docs/TODO.md`.

*Resolved the same day, and the hold was lifted.* generator#254 and #235 both merged to
generator `main` (`9c71fde`, 06:01). Measured against a source build of it: `wiretype_sweep`
**30 → 2**, and F-0031's fp32 sNaN now round-trips bit-exact on typescript, so that finding is
closed on the driver side too. The two survivors are an fp array meeting a declared fp array of
the other width — both `ArrayKind.FIXLEN`, and the array-header hook carries the kind but not the
subtype, so codegen cannot separate them. That is F-0042's root cause, not a new defect: the
codegen half went as far as codegen can.

*Decision — carve out the two cells, not the axis.* Earlier today a carve-out was rejected for
this same gate, and that judgement stands for what it was aimed at: `oracle/policy.yaml` records
divergences the spec **allows**, and putting a §7.3 violation there would launder a bug into a
legal difference. A sweep-cell exclusion is a different instrument — it asserts nothing about
legality, it names an open finding and carries its own deletion condition, and the repo already
used it for F-0034, F-0036 and F-0037. Restoring coverage made that concrete: the F-0036/F-0037
carve-outs this branch was carrying are now stale (both fixed in 0.21.0), so removing them took
`wiretype_sweep` from 332 to **363** vectors — all green. Net effect of the swap: 31 cells
gained, 2 cells parked with an issue reference. Every CI gate is green: seeds, conformance,
regression, structured, crashes, cross-encode, union, limits, materialize (106×13 → 0, C anchor
0/106) and all eight sweep axes including the union pass.

**Re-verification 2026-07-08** — after bumping **sofabgen → 0.15.1** and all 10
corelibs to latest `main`, drivers rebuilt clean and the seed corpus is green (0
divergences). Replaying the finding reproducers: **F-0002 and F-0005 are fixed**
(upstream PRs merged); **F-0003's crash is fixed but morphed** into a verdict
divergence, now tracked as generator#100 (see below); **F-0001 and F-0004 still
diverge** — expected,
they wait on the still-open epics generator#86 / #85 (the "2 issues still open").

**Toolchain + corelib bump 2026-07-15 — re-verified** — bumped
**sofabgen → 0.16.1** (`tools/sofabgen` rebuilt from generator `v0.16.1`, commit
`3bd1b37`; the vendored binary had been a stale 0.15.2) and re-cloned all 10
corelibs to their `origin/main` tips (real clones now replace the previously
broken vendor symlinks): c-cpp `4274ed6`, cpp `021902c`, cs `532c2f7`, go
`7e32c8c`, java `0a9ea4c`, py `e14e4ba`, rs `b46c1cd`, rs-no-std `84bc895`, ts
`09c1298`, zig `f5f40e6`. All **12 drivers rebuilt clean** on 0.16.1 (one snag: the
Python venv is cached across runs, so it had to be wiped — `rm -rf
drivers/python/build/venv` — to pick up the new corelib-py; the other drivers
regenerate every run). Full re-run results:

- **Seed corpus green** (12 drivers, 0 divergences); **limit mode green** all three
  dimensions.
- ✅ **generator#100 fixed** (commit `ca0fda7`; the F-0003 residual): a clean
  non-truncated over-count (8>5) scalar array now → **all 12 reject** (`R`);
  rust-std/nostd reject with the family (were the lone accepters). F-0003 **fully
  resolved**.
- ✅ **G-0009 / generator#112 fixed** (commit `7899c4b`): the C++ unbounded array is
  now `std::vector`; cpp matches the family on the arr limit vectors and on the old
  repro `03 03 07 08 09` → `[7,8,9]`. **cpp rejoins the `arr` dimension** —
  `scripts/run-limits.sh` updated (the `NO_CPP` hold-out removed) and re-run green.
- ✅ F-0001 still green (all `I`); F-0002 still clean (no left-shift UBSan).
- ⏳ F-0004 still 4-way (raw/empty/U+FFFD/reject) — expected, the
  `SOFAB_STRICT_UTF8` epic generator#85 is still open.
- 🆕 **F-0006 (new):** the corelib-py `main`@`e14e4ba` (un-eager array allocation)
  made corelib-py return `I` instead of `R` on a **truncated fixlen fp32/fp64 with a
  wrong declared length** (e.g. `56 0a 59`) — the sole `I`-vs-`R` outlier vs 10
  impls. Root-caused (fp width check deferred until payload read) and filed
  **[corelib-py#38](https://github.com/sofa-buffers/corelib-py/issues/38)**.
  (Also in the bump: generator#113/#103/#104 — no new divergence from those on the
  current corpus.)

**Second re-pull + re-run 2026-07-15 (newer `main` tips)** — pulled all corelibs
again; the tips advanced to: c-cpp `d01f109`, cpp `a3d0717`, cs `0c619e8`, go
`f28d2ee`, java `4f73558`, py `0e15785`, rs `03b44f6`, rs-no-std `67e1632`, ts
`8a6210c`, **zig `0f861e4`**. Re-ran the box (wiping the Python venv + Java jar to
pick up the moved corelibs):

- ✅ **F-0006 FIXED** — corelib-py `main` now validates fp32/fp64 fixed width at the
  FIXLEN header (decoder.py L338-341), before the payload read, so a truncated
  wrong-width fp is `R` (INVALID), not `I`. Re-verified: `56 0a 59` / `56 02 38` →
  **all drivers `R`**. **[corelib-py#38](https://github.com/sofa-buffers/corelib-py/issues/38)
  closed.** F-0007's py slice collapsed; the precedence family now narrows to the
  **C corelib only** (c + cpp-c-cpp still `I` on `56 0a 09` at small declared lengths).
- ✅ Seed differential green (11 drivers); limit mode green all dimensions (cpp in
  arr); F-0001 all `I`; generator#100 all `R`; F-0002 clean; F-0004 unchanged 4-way
  (#85).
- ⚠️ **zig held out — build broken.** corelib-zig `0f861e4` adopted the finish-less
  `decode → Error!Status` API (INCOMPLETE is a `Status`, not `error.Incomplete`).
  sofabgen 0.16.1's zig backend still generates `try sofab.decode(data,&v)` (discards
  the `Status`) and `drivers/zig/driver.zig` still switches on `error.Incomplete` →
  compile error. This is the **zig analogue of G-0008** (status surfacing): the
  corelib moved correctly to §7, the generator + Crucible driver must catch up.
  Tracked as **G-0010** ([generator#120](https://github.com/sofa-buffers/generator/issues/120)) + a driver TODO. Until fixed, `run.sh`
  aborts at the zig build; the box was run over the other 11 drivers.

**Third re-run 2026-07-15 — sofabgen 0.16.2, zig restored, full 12/12 green.**
Bumped **sofabgen 0.16.1 → 0.16.2** (`tools/sofabgen` rebuilt from generator
`v0.16.2` = commit `976e06e`; 0.16.2 is a focused release — **only** the zig fix
`26f1f4c` "zig: bind feed(chunk)→Status in generated decode()", closing G-0010 /
[generator#120](https://github.com/sofa-buffers/generator/issues/120), plus the
version bump). Corelib tips unchanged from the second re-run. The generated
`message.zig` `decode` now surfaces the terminal `Status`, mapping `.incomplete` →
`error.IncompleteMessage`; the Crucible **`drivers/zig/driver.zig`** was updated to
match (`error.Incomplete` → `error.IncompleteMessage`, two sites — the driver half
of G-0010). Full re-run:

- ✅ **zig builds and rejoins the box.** Seed differential **12/12 green**; limit
  mode green all dimensions (9 heap drivers incl zig, cpp in arr).
- ✅ **F-0001 all 12 `I`** (zig now emits `I` on `80`, confirming the finish-less
  §7 model end-to-end); **F-0006 all 12 `R`**; **generator#100 all 12 `R`**; G-0009
  holds. **F-0004** unchanged 4-way (#85). **F-0007** — `56 0a 09` (fp64) / `56 02 10`
  (fp32) → only **c + cpp-c-cpp** emit `I` (zig correctly `R`); the C corelib is the
  sole precedence outlier. **Root-caused and filed
  [corelib-c-cpp#82](https://github.com/sofa-buffers/corelib-c-cpp/issues/82)**: the
  C istream validates a fixlen fp's declared length against the destination buffer
  (`length > target_len`), not the exact width (4/8), so a wrong-width *truncated* fp
  is `I` not `R` — the direct analogue of the closed corelib-py#38.
- **G-0010 resolved** (generator side in 0.16.2 + the Crucible driver.zig fix).

**Fourth re-run 2026-07-15 — sofabgen 0.17.0, corelibs@main, full 12/12 green.**
Bumped **sofabgen 0.16.2 → 0.17.0** (`eef4d6a`; a cosmetic release — only #123
"render metadata as clean doc comments", no wire behavior) and re-pulled all
corelibs to their `main` tips. Wiped the Python venv + Java jar (corelib-java moved)
so the caches picked up the new corelibs. Results:

- **Seed 12/12 green**; **limit mode green** all dimensions.
- ✅ **F-0007 RESOLVED** — corelib-c-cpp `635966d` "reject wrong-width fixlen
  fp32/fp64 as INVALID (#82)(#83)"; `56 0a 09` / `56 02 10` → **all 12 `R`**;
  [corelib-c-cpp#82](https://github.com/sofa-buffers/corelib-c-cpp/issues/82)
  **closed**. The whole INVALID-vs-INCOMPLETE precedence family is now convergent
  (F-0006 + F-0007 both fixed).
- ✅ F-0001 all `I`; F-0002 clean; F-0006 all `R`; generator#100 all `R`; G-0009
  holds. ⏳ F-0004 unchanged 4-way (#85).
- 🆕 **F-0008 (new): a generated fixed-capacity C++ DoS hang** — a 4-byte input
  `c6 0c c6 07` (a nested `SEQUENCE_START` inside the `string_array` field) makes the
  generated `_FixedStrSeq` fill **loop forever**; `c`/`cpp`/`go`/`rust` all return `I`
  instantly. Found by the **structure-aware mutator** and localized by the new
  comparator **per-driver timeout** (the whole pipeline working end to end).
  **Correction:** first mis-filed against corelib-c-cpp (the differential symptom was
  `cpp-c-cpp`-only); the corelib maintainer showed `sofab_istream_feed` terminates
  ([corelib-c-cpp#84](https://github.com/sofa-buffers/corelib-c-cpp/issues/84) closed,
  [crucible#16](https://github.com/sofa-buffers/crucible/issues/16)). Tracing the
  generated code found the real bug: `_FixedStrSeq`/`_FixedBlobSeq` do
  `while (out->size() <= id) out->emplace_back()`, but the fixed-capacity
  `InlineVector::emplace_back` no-ops when full, so `id ≥ N` spins. Re-targeted to
  **codegen: [generator#126](https://github.com/sofa-buffers/generator/issues/126)**
  (G-0011).

Net open items: **F-0004** (spec §8 / gen#85) and **F-0008** (generator#126 / G-0011).

**Fifth re-run 2026-07-16 — sofabgen 0.17.1: F-0008 + F-0009 verified FIXED.**
Bumped `tools/sofabgen` to **0.17.1** (`fa909c7`), which lands both codegen fixes the
mutator + cross-encode oracle found this session: **generator#126** (F-0008, commit
`483c281` — bounded the fixed-capacity string/blob-seq fill loop) and **generator#128**
(F-0009, commit `25d5853` — sized blob descriptor). Rebuilt + re-ran the full box:
- ✅ **F-0008 fixed** — `c6 0c c6 07` → `I` (terminates, no hang) on `cpp-c-cpp`.
- ✅ **F-0009 fixed** — short blobs round-trip in `c`, matching the family; the
  sub-`maxlen` vectors rejoined the green cross-encode gate (`corpus/structured/`, now
  **52 inputs, 0 divergences**).
- ✅ Seed + limit-mode gates green. **crucible#16** (the F-0008 dispute) closed.

Net open now: **F-0004** only (spec §8 / gen#85). All Crucible-found codegen bugs
(G-0001…G-0012) are resolved.

**Sixth re-run 2026-07-16 — corelib bump (`main` tips), full box green, no regression.**
Pulled all 10 corelibs from origin/main; four advanced — **corelib-c-cpp** `635966d→98ab841`
(docs), **corelib-cpp** `9fd4f78→24ee297` (docs), **corelib-rs** `03b44f6→7b453d8` (docs),
**corelib-rs-no-std** `3e4a69f→29ddf42` (one real change: `perf(size)` varint push
outlining, #44). sofabgen unchanged (0.17.1). Full box:
- ✅ **Differential** (seeds) 6×12, **cross-encode** 69×12, **union** 11×12, **limit
  mode** (arr/str/blb) 9-driver roster — **all 0 divergences**.
- ✅ Resolved reproducers (F-0002/05/06/07/09) still all-agree.
- The two reproducer-level splits that appear — F-0003 `array_overflow` (rust `I` vs
  family `R`) and F-0008 `hang_min`/`hang_orig` (py `R usage` vs family `I`) — are the
  **INVALID-vs-INCOMPLETE precedence** spec-hole (documentation#15) on the *original*
  crash/hang reproducers, **not regressions**: proven by reverting corelib-rs/-rs-no-std
  to pre-pull commits (identical `I`), and corelib-py was untouched by the pull. Recorded
  as residual notes in the F-0003/F-0008 NOTES.
- F-0001/F-0004/F-0010 reproducers show their documented spec-hole behavior unchanged.

**Seventh re-run 2026-07-16 — sofabgen 0.17.2: F-0010 fixed for 11/12, NEW go regression (F-0011).**
Built sofabgen from generator `v0.17.2` (`d8d35c2`) and pulled corelibs — only
**corelib-c-cpp** advanced (`98ab841→390f237`, carries corelib-c-cpp#87, the C-path
half of the F-0010 fix). 0.17.2 lands **generator#136** (my F-0010 issue, PR #137):
- ✅ **F-0010 resolved for the trim/pad question, all 12 backends** — R1/R2 reproducers
  (`u32_count3`, `i16_count1`) now round-trip to the canonical **count 3 / count 1**; the
  systems camp trims the trailing default run (C via corelib-c-cpp#87).
- ✅ **Union** (11×12) and **limit mode** (dynamic arrays, 9-driver roster) **green**.
- ❌ **Seed gate (5/6) + entire cross-encode corpus RED — go only.** The same 0.17.2 go
  changeset (`684656d`) over-corrected: an **all-default `count:N` array field is emitted
  explicitly** (`<hdr> 00`) instead of omitted (§2). New finding **F-0011**, filed
  **[generator#139](https://github.com/sofa-buffers/generator/issues/139)**. go-only,
  `count:N`-array-specific (union + dynamic-array limit mode stay green; go's under-count
  *trim* is itself correct). **Staying on 0.17.2** (F-0010 value) with the gates red-on-go
  until generator#139 lands.

**Eighth re-run 2026-07-16 — sofabgen 0.17.3: F-0011 fixed, FULL BOX GREEN.**
Built sofabgen from generator `v0.17.3` (`0bc18e1`); corelibs unchanged (pure go codegen
fix). 0.17.3 lands **generator#139** (commit `0713b94`, "fix(go): omit an all-default
count:N array instead of emitting it"):
- ✅ **F-0011 resolved** — `empty_arrays` → all 12 omit the all-default arrays
  (`A 5607a606560707c60c07`); `undercount_siblings` → all 12 agree.
- ✅ **Full box green:** differential (seeds) 6×12, cross-encode 69×12, union 11×12, limit
  mode (arr/str/blb) 9-driver roster — **all 0 divergences**.
- ✅ **F-0010 stays canonical** (count 3 / count 1 on all 12); compliance spot-checks
  (Clause A fp-precedence, §7 over-count) all `R`.
The 0.17.2→0.17.3 round-trip (F-0010 fix → go regression → go fix) closed within the day.

**Fuzzer round 2026-07-16 (sofabgen 0.17.3) — 1 new finding, no crash.** Ran the C
pacemaker (`scripts/fuzz.sh`, `FUZZ_TIME=180`: 2.49M execs @ 13.7k/s, **no crashes**,
coverage saturated, +306 corpus units → 43.3k `corpus/interesting`). Clustered a 1-in-10
sample (4326 inputs → 70 clusters). Dominant class (~66%): **F-0012** — corelib-ts's
unknown-field **skip path** reports `INCOMPLETE` where the family reports `INVALID` for a
malformed fixlen word + truncation (§5.2 precedence), filed **[corelib-ts#49](https://github.com/sofa-buffers/corelib-ts/issues/49)**.
The rest is the precedence family (other impls' skip paths lenient/eager — the C family
shows the same gap in cluster 5, follow-up) + **F-0004** (UTF-8) + soft reject_class /
incomplete_value. Green gates unaffected (all malformed-input edge cases). See CLUSTERS.md.

**Ninth change 2026-07-16 — regression corpus committed + CI wired; F-0013 found while
building it.** Built `corpus/regression/` (the standing TODO): the reproducers of all
nine resolved findings, **18 inputs × 12 drivers, 0 divergences**, wired into
`replay.yml` on every push/PR — so a bump that reintroduces a fixed bug fails CI rather
than waiting to be spotted in a manual re-run (F-0011 was caught only because someone was
looking). Also wired the **union suite** into `replay.yml`.

- **The gate admits a reproducer only when it is green *for the reason the finding is
  about*.** F-0003's `array_overflow.bin` and F-0008's `hang_min.bin` are fixed but
  **contaminated** — each tests its own axis *and* truncation, so both still split the
  family on the open precedence hole (documentation#15). They stay in `findings/`; the
  gate gets **clean isolates** instead (`engine/structured/isolates.py`, built on
  `gen.py`'s primitives).
- 🆕 **F-0013 (new): an over-index `string_array` element is kept (heap) vs dropped
  (fixed-capacity)** — found by writing the *clean* F-0008 isolate (over-index **without**
  truncation), which the contaminated original could not express. `c6 0c c2 07 0a 78 07`
  (7 B, element index 120 ≥ the schema's `count: 5`): all 12 **accept**, but c /
  cpp-c-cpp / rust-nostd drop the element while the 9 heap profiles keep it — a pure
  value split, invisible to any accept/reject oracle. Root cause **codegen G-0013**: the
  heap backends emit an unbounded container + `while (len <= id) push(default)` fill, so
  the schema `count` is enforced nowhere. Same fill is a **memory-amplification DoS**:
  9 B at index 2,000,000 → cpp **226 MB** / go **122 MB** vs ~8 MB fixed. **The half of
  F-0008 that generator#126 left unfixed.** Filed [generator#142](https://github.com/sofa-buffers/generator/issues/142) (2026-07-17; spec target = reject per §7).
- Harness fix: `comparator.py`'s `read_corpus` now skips `*.md` + dotfiles, so a corpus
  dir can carry a README (previously *every* file was an input, incl. a `.gitkeep`).

**Tenth change 2026-07-17 — corelib bump: F-0012 (ts-skip) FIXED.** Pulled corelibs;
`corelib-ts` advanced to `0279378` ("fix(decode): validate fixlen word in the cursor skip
path (§5.2 precedence)") — the corelib-ts#49 fix for the fuzzer's F-0012. **Re-verified:**
`aa7e79` / `5df35d07` → TS now `R invalid_msg` (was `I`), aligned with the family; the
valid-skip controls stay `A`/`I`. (cs/go moved on docs/deps/test only.) PR #39 (the F-0012
write-up) had already merged; the overindex finding it collided with was renumbered
**F-0012 → F-0013**.

**Eleventh change 2026-07-17 — full box green; 1 h fuzzer round; F-0001 closed, F-0014 opened.**
Box (all 5 suites incl. the new regression gate) **green** on current tips. Ran the pacemaker
for **1 hour** (143 M execs @ 39.9k/s): **no new crash**, coverage saturated (cov 566, all
REDUCE), corpus → 44.1k. Results:
- ✅ **corelib-ts#49's effect measured:** the sample divergence rate fell **86% → 32%** and the
  dominant cluster (TS skip-path precedence, 66%) is **gone**.
- ✅ **F-0001 marked resolved** — its target ("every impl emits `I`") has been met since
  2026-07-13; re-verified. Its NOTES had been badly stale ("still diverging, 7 vs 5",
  2026-07-08). The residual java `incomplete_value` on `I` is the **soft** axis, not F-0001.
- ✅ **F-0004 config audit contributed upstream** ([gen#85 comment](https://github.com/sofa-buffers/generator/issues/85#issuecomment-5000859662)):
  **no corelib exposes the §6.4 opt-in toggle** — go+py validate unconditionally, the other 8
  never do, so 8 of 10 **cannot reach the conformance-ON configuration** §8 requires. That is
  the blocking half of that epic.
- 🆕 **F-0014 (new):** with #49's cluster gone, the residual precedence clusters (149 py / 97
  c-family / 94 ts) turned out to be **one class on the array path** — the `ARRAY_FIXLEN`
  element word isn't (fully) validated at the header. Three minimal isolates, each pinning one
  impl; filed **[corelib-c-cpp#89](https://github.com/sofa-buffers/corelib-c-cpp/issues/89)**,
  **[corelib-py#41](https://github.com/sofa-buffers/corelib-py/issues/41)**,
  **[corelib-ts#51](https://github.com/sofa-buffers/corelib-ts/issues/51)**. The array analogue
  of the fixed F-0006/F-0007/F-0012.
- **F-0013 did not surface** in fuzzing — as expected: it needs a *well-formed* over-index,
  which byte mutation practically never produces (it was found via a structured isolate).

**Twelfth change 2026-07-17 — F-0015 + spec Proposal 3 ADOPTED (ahead of the codegen bump).**
Preparing the regression for an announced sofabgen update reworking array/string/blob
`count`/`maxlen`, the audit asked which of those axes we actually cover — and found the
**`maxlen` axis untested and already divergent**:
- 🆕 **F-0015:** a `string`/`blob` over its schema `maxlen` splits **9-vs-2-vs-1** (9 heap
  profiles accept and keep the over-long value; c/cpp-c-cpp → `invalid_msg`; rust-nostd →
  `buffer_full`). Within `maxlen`: all 12 agree. The three "enforcers" enforce only because
  their fixed buffer cannot hold more — an artifact of the memory model, the F-0010/F-0013
  shape.
- **The spec never defined it.** §7's enforced-bounds enumeration listed only `M > N` and
  element id `≥ N`; MESSAGE_SPEC mentioned `maxlen` 5× but never normatively (§2 filed it
  next to docs/tooling hints; §5.1 used it as a pre-sizing hint "on heap-less profiles");
  CORELIB_PLAN mentioned it **0×**. Two adjacent holes rode along: the unbounded-field
  obligation, and the receiver-side `max_dyn_*` limits — which the generator ships
  (generator#102) and Crucible tests via the `L` verdict, while §6.2 listed only
  format-wide ceilings (`policy.yaml` has flagged that since Phase 1).
- ✅ **Proposal 3 filed *and* adopted the same day** — documentation#19 → **PR
  [documentation#20](https://github.com/sofa-buffers/documentation/pull/20) merged**
  (`49cdee9`; spec now at `85bb0be`). MESSAGE_SPEC §2/§7/**§7.1**/**§7.2** + CORELIB_PLAN
  §6.2/**§6.2.1**/§6.3 (+ the new `LimitExceeded` code). §7.1 is the crux: a declared
  `count`/`maxlen` binds **every target regardless of allocation strategy** — *"MUST NOT
  accept an over-bound value merely because its storage happens to be able to hold it"*.
  Writing the PR also surfaced that §6.3 had **no code** for a limit rejection, making the
  draft's "MUST NOT report as `InvalidMessage`" unimplementable; the PR adds
  `LimitExceeded` and raises (rather than decides) the API-shape question — fourth outcome
  vs error channel. **All three Crucible spec proposals are now adopted** (#15→#17,
  #16→#18, #19→#20).
- **Timing was the point:** the clause landed **before** the codegen bump, so the update
  implements a *defined* rule — the F-0010 order (hole → clause → adoption → codegen) that
  made that one land uniformly. F-0015's four vectors are the **pre-bump baseline**, so the
  update's effect is measurable rather than guessed.

**Thirteenth change 2026-07-17 — sofabgen 0.17.4 + 0.17.5 + corelib fixes: F-0014 & F-0015
RESOLVED, F-0013 half. Regression gate 18 → 25.** Box green throughout.
- ✅ **F-0015 fully resolved** — **0.17.5** (`b0b2832`, "reject over-maxlen strings/blobs as
  INVALID on decode (Option B)"). Measured against this morning's baseline: **9 accept / 2
  `invalid_msg` / 1 `buffer_full` → all 12 `R invalid_msg`**, on all three over-`maxlen`
  vectors; the within-`maxlen` control still accepts on all 12. Both halves landed — the 9
  heap backends enforce `maxlen`, *and* rust-nostd's `buffer_full` became `invalid_msg` (the
  class correction §7.1 implies). **The whole arc closed in one day:** hole found while
  preparing the regression → clause filed (documentation#19) → spec PR authored & merged
  (#20) → codegen (0.17.5) → verified against the baseline. Without the baseline, "fixed"
  and "never tested" would have been indistinguishable.
- ✅ **F-0014 resolved** — all three corelib issues fixed & closed the same day:
  corelib-c-cpp#89 (`ab062e3`), corelib-py#41 (`d4fe94f`), corelib-ts#51 (`7a9033f` —
  "validate fixlen element word *before truncation guard*", the exact ordering diagnosis).
  All three isolates → all 12 `R invalid_msg`.
- ⚠️ **F-0013 half fixed** — **0.17.4** (generator#142, now closed) killed the **DoS** (cpp
  **226 MB → 10 MB**) and made the 9 heap backends reject. But `c`/`cpp-c-cpp`/`rust-nostd`
  still **accept + silently drop**, so the split **flipped** from a value split to a verdict
  split (9 `R` vs 3 `A`). Traced: `b6da1ed`'s "never taken" holds for `_MsgSeq`, but
  string/blob over-index goes through `_FixedStrSeq`, still carrying #126's silent `return;`
  (c-cpp has **0** `invalidate()` calls vs cpp's **13**). Violates §7 + §7.1. Filed
  **[generator#149](https://github.com/sofa-buffers/generator/issues/149)**.
- **Regression gate 18 → 25 inputs**, still 0 divergences: promoted F-0014's 3 isolates +
  F-0015's 3 over-bound vectors + its within-bound **control** (which guards the
  counter-direction — that we don't start over-rejecting).
- ✅ No regression from `4e78b0a` (java array omit-default hoisted to a static) — F-0011's
  vectors stay green.

**Fourteenth change 2026-07-17 — sofabgen 0.17.6: F-0013 FULLY RESOLVED; regression gate 25→26.**
Installed via the reworked `bootstrap.sh` (latest release, sha256-verified). 0.17.6 lands
generator#149 → #151 (fixed-capacity C family) + #150 (rust no_std): the 3 profiles that were
still silently dropping an over-index element now **reject** it. Box green throughout.
- ✅ **F-0013 done** — `overindex_clean` + `overindex_amplify` → **all 12 `R invalid_msg`**;
  in-range elements still accepted by all 12; DoS gone. Closed over four releases in the
  right order: DoS + heap half first (0.17.4, security-critical), fixed-capacity verdict half
  last (0.17.6). Promoted `overindex_clean.bin` into the gate (now **26 inputs**).

Net open now: **F-0004** (§8 UTF-8, gen#85) — and the *unfiled* **F-0016** (overlong >64-bit
varint accepted by 8 impls, found in the 2nd 1 h fuzz round; corelib-side, not yet written up).
F-0001 + F-0010 + F-0011 + F-0012 + F-0013 + F-0014 + F-0015 resolved.

**Fifteenth change 2026-07-17 — F-0016 written up + RESOLVED; F-0017 opened; regression gate 26 → 29.**
- ✅ **F-0016 filed and resolved.** The overlong-varint divergence was written up and filed
  per-impl against the seven lenient corelibs (the varint reader caps the byte count at 10 but
  never checks the 10th byte's overflow bits): corelib-cpp#39, corelib-go#48, corelib-rs-no-std#45,
  corelib-py#43, corelib-ts#53, corelib-java#41, corelib-cs#37. All seven fixed & closed;
  **re-measured all 12 `R invalid_msg`** on both over-64-bit vectors (baseline 8A/4R), control
  still `A`. Promoted the two vectors + the control into the **regression gate (26 → 29 inputs)**.
  Also hardened `drivers/java/build.sh` to rebuild the corelib jar when the source is newer — a
  cached jar had masked this fix.
- 🆕 **F-0017 (new, open):** the generated **TypeScript** decode dispatches on the field id alone
  and calls the schema-typed reader **without checking the header wire type**, so a type-mismatched
  header desyncs it from the wire framing (isolate `05 00 01`: 11 → `R`, ts → `I`). Codegen defect
  **G-0014**, filed **generator#160** — distinct from (and upstream of) the resolved corelib-ts
  precedence family. Found by the 3 h fuzz on 0.17.7.

Net open now: **F-0004** (§8 UTF-8, gen#85) and **F-0017** (generator#160 / G-0014).

**Sixteenth change 2026-07-18 — sofabgen 0.18.0: F-0004 + F-0017 RESOLVED (crucible#55); F-0018
opened; regression gate 29 → 44; full box green.** Polled for the announced 0.18.0 release, then
integrated it via `SOFABGEN_VERSION=v0.18.0 ./scripts/bootstrap.sh` (sha256-verified) with the
corelibs at their `origin/main` tips. 0.18.0 lands two fixes Crucible had open:
- ✅ **F-0004 RESOLVED (issue #55) — strict UTF-8 ON family-wide.** 0.18.0 ships the codegen call
  sites for rust/java/cs/zig ([generator#162](https://github.com/sofa-buffers/generator/pull/162));
  c/cpp/go/py/ts enforce it corelib-internally; the Unicode-typed corelibs are always strict. Only
  the C corelib defaults OFF (footprint), so **`drivers/c/build.sh` + `drivers/cpp/build.sh` (c-cpp)
  opt in** with `-DSOFAB_ENABLE_STRICT_UTF8` and compile `corelib-c-cpp/src/utf8.c`; the **zig
  driver** now supplies the `build_options.strict_utf8=true` module its bare `zig build-exe` needs.
  New generator `engine/structured/utf8_seeds.py` embeds each malformed form (11 vectors from
  corelib-c-cpp's `invalid_utf8` group) as the `nested.str` of a valid `probe`, plus 3 valid
  controls. **Verified:** the old 4-way raw/U+FFFD/empty/reject split is gone — every malformed
  vector → **all 12 `R invalid_msg`**, every valid control → **all 12 `A`** and round-trips. 14
  seeds promoted into the gate.
- ✅ **F-0017 RESOLVED** — [generator#160](https://github.com/sofa-buffers/generator/issues/160)
  fixed in 0.18.0 ([PR #161](https://github.com/sofa-buffers/generator/pull/161), "frame each
  decoded field by header wire type"). Isolate `05 00 01` → **all 12 `R invalid_msg`** (ts was
  `I`); promoted `F0017_ts_wiretype_iso.bin` into the gate.
- 🆕 **F-0018 (new):** adding F-0004's embedded-U+0000 control surfaced that on `c` + `cpp-c-cpp`
  a `string` with an embedded NUL re-encodes `A\0B` → `A`, while the other 10 preserve it; all 12
  *accept*, so it is a pure **value** split. Initially filed as a codegen defect (G-0015);
  **reclassified same day as by-design — see the Seventeenth change below.**
- ✅ **Full box green on 0.18.0:** seeds 6×12, **regression 44×12**, cross-encode 69×12, union
  11×12, limit mode (arr/str/blb) 9-driver roster — **all 0 divergences** (3 expected soft
  `incomplete_value` warnings on the F-0001/F-0006 truncation reproducers).

Net open now: **F-0018** only.

**Seventeenth change 2026-07-18 — F-0018 reclassified: by-design, not a bug (allowed divergence).**
On review, F-0018 is **not** a codegen defect. The C object API deliberately models a `string` as a
NUL-terminated `char[]`, and a C string's length *is* `strlen` — `sofab_ostream_write_string`'s
`strlen` (`ostream.h:302`) is correct, not defective. The corelib *receives the value in full*
(istream copies all bytes + terminator, `istream.c:779`; the strict-UTF-8 check validates all of
them, `istream.c:886`); the projection to first-NUL happens only when the value is read back as a
C string. So embedded U+0000 is a **type-representation projection**, not a decode loss:
- **not INVALID** (rejecting a fully-received value would be wrong), **not a family-wide ban**
  (U+0000 is legal on the wire and the other 10 profiles preserve it), **not a codegen change**
  (that would de-idiomatize C strings for a pathological input);
- the **lossless path** is the byte/length (visitor) API, which hands the raw `{ptr,len}`.

Recorded as an **allowed divergence** in `oracle/policy.yaml` (axis `accept_value`, spec basis
MESSAGE_SPEC §8 — preservation of embedded U+0000 is implementation-defined for a NUL-terminated
profile). SOFABGEN **G-0015 withdrawn**. F-0018 stays in `findings/` as a documented by-design
record. **No open bug remains** — all 18 findings are resolved or by-design.

**Eighteenth change 2026-07-19 — sofabgen 0.18.0 → 0.19.2; corelibs re-pulled; full box green, no regression.**
Refreshed all corelibs to `origin/main` first, then polled for the announced 0.19.2 release and
integrated it via `SOFABGEN_VERSION=v0.19.2 ./scripts/bootstrap.sh` (sha256-verified). No Crucible
finding targeted this bump — installed to keep the toolchain current (the user's deliberate pin, was
0.18.0).
- **Corelib tips that advanced:** `corelib-c-cpp` 57dba4a → 56c88fa (`feat(cpp): expose delivered
  wire type on IStreamImpl`, §7.3), `corelib-cpp` bc0cb05 → 2be6fe2 (`build: --parallel job count`,
  build-only), `corelib-ts` 7bbc499 → e307a64 (`chore(devcontainer): drop CI=true`, env-only). The
  other seven corelibs + `documentation` were already at their `origin/main` tips, unchanged. Only
  the c-cpp change is wire-adjacent; py/java did not move, so their venv/jar caches needed no wipe.
- ✅ **Full box green on 0.19.2:** seeds 6×12, **regression 44×12**, cross-encode 69×12, union
  11×12, limit mode (arr/str/blb) 9-driver heap roster — **all 0 divergences** (3 expected soft
  `incomplete_value` warnings on the regression corpus). The c-cpp "delivered wire type" change did
  **not** perturb **F-0017** — its reproducer (`F0017_ts_wiretype_iso.bin`) is in the gate and stayed
  at 0 divergence.

Net open: still **F-0018** (by-design) only — no change.

**Nineteenth change 2026-07-19/20 — structural sweep framework + 8 h fuzz round; F-0019–F-0021 resolved (0.19.3), F-0022–F-0024 opened; regression gate 44 → 59.**
- **Structural sweep framework** landed (`engine/structured/sweep_*.py`, `scripts/sweep.sh`, CI gate
  in `replay.yml`): a shared schema-position model + a two-oracle runner (**agreement** — all 12 same
  line; **conformance** — accept-vs-reject matches spec, catching a family-wide-wrong answer that is
  agreement-green but conformance-red). The runner is **axis-aware** (hard verdict/accept_value splits
  vs soft incomplete_value/reject_class, per `policy.yaml`). **Six axes:** repeated-id (§7.4),
  over-bound (§7.1), reserved-subtype (§4.6), truncation (§7) — **blocking + green**; wiretype (§7.3)
  and malform×truncation (§5.2) — **report-only** (they carry the three open findings). Central lesson:
  **isolate-green ≠ axis-green** — a fixed vector can still leave the rule broken at a position it never
  tested.
- **F-0019 / F-0020 / F-0021 resolved in sofabgen 0.19.3** (2026-07-19/20): §7.4 duplicate-id
  (documentation#23 + generator#175), §7.3 mis-typed field skip (the struct-field and array-into-scalar
  positions). Verified all-12-agree, promoted into the gate.
- **F-0022 / F-0023 opened** by the wiretype sweep — the §7.3 guard still missing at the **array-fill
  arm** (F-0022, generator#188) and the **wrapper-element loop** (F-0023, generator#189). Both
  generator-only.
- **8 h C-pacemaker round** (2026-07-20, sofabgen 0.19.3): **2.24 G executions**, **0 sanitizer
  crashes, 0 timeouts, no memory leak**, seed suite green throughout. Three `slow-unit-*` artifacts
  investigated → **benign** (≤ 0.03 s isolated; transient timer flags under 3-worker load, not
  algorithmic DoS). The full differential over the divergence-enriched `corpus/interesting` surfaced one
  dominant class (63 % of sampled verdict-splits) → **F-0024** (generator#190 / G-0016): the generated
  Rust `try_decode` discards a detected INVALID (`v.inv`) via `?` when the input is also truncated,
  returning `I` where §5.2 requires `R`. Delta-debugged 146 B → 11 B; the malform×truncation sweep axis
  generalizes it (6 malformation kinds reproduce, reserved-subtype path stays green — separating the two
  malformation paths). Filed with a four-vector control set (crucible#66/#68).
- **Regression gate 44 → 59** (the §7.3 + §4.6 resolved isolates promoted); the three open findings kept
  **out** of the gate until their codegen fixes land.

Net open: **F-0022 / F-0023 / F-0024** — all **generator-only codegen**, filed generator#188/#189/#190;
each waits on a sofabgen release, then re-pull + verify its report-only sweep axis goes green + promote.
Plus **F-0018** (by-design).

**Twentieth change 2026-07-21 — sofabgen 0.19.3 → 0.19.4; corelibs re-pulled; F-0022 + F-0023 resolved; regression gate 59 → 69; full box green.**
Polled for the announced 0.19.4 release; it published as a **non-latest** asset (download live while
`/releases/latest` still pointed at 0.19.3), so integrated it via `SOFABGEN_VERSION=v0.19.4
./scripts/bootstrap.sh` (sha256-verified) rather than the plain `latest` path. Corelibs reset to
`origin/main` first: **corelib-go** 057354a → 8dd7ddb and **corelib-rs-no-std** a55d92c → 5ff6921
advanced; the other eight were already at their tips.
- ✅ **F-0022 resolved** ([generator#188](https://github.com/sofa-buffers/generator/issues/188)): the
  generated array-fill arm now carries the §7.3 guard (`if self.afill == 0 { return; }`, rust
  `message.rs:281`) and `array_begin` arms `afill` only at a real array position — a bare scalar at an
  array id falls through and is skipped, symmetric to the F-0021 `askip` fix; no corelib change. All 5
  isolates → 0 divergences across 12; **the array-field←scalar half of the wiretype sweep is now clean.**
- ✅ **F-0023 resolved** ([generator#189](https://github.com/sofa-buffers/generator/issues/189)): the
  `string_array` wrapper-element loop now emits the same §7.3 guard the struct-field dispatch had —
  TS `message.ts:372`, Py `message.py:446`, C++ `_StrSeq` — so a mis-typed element (blob / fp32 / signed
  / sequence) is skipped instead of read as the declared type. All 5 isolates → 0 divergences across 12.
- **Regression gate 59 → 69:** the F-0022 (3 mismatch + 2 control) and F-0023 (4 mismatch + 1 control)
  isolates promoted (`F0022_*` / `F0023_*`); `CORPUS=corpus/regression ./scripts/run.sh` → 69×12,
  0 divergences (3 expected soft `incomplete_value` warnings unchanged).
- ⚠️ **The wiretype (§7.3) sweep is NOT yet green — one residual remains.** After #188/#189 it drops from
  the fuller F-0022/F-0023 set to **exactly 2 vectors**: a **scalar fp field receiving an fp array**
  (`arrays.nested.fp32`/`fp64` declared `FIX_fp32`/`fp64`, fed an `ArrayFloat` of `[1.5]`). This is the
  **fp analogue of F-0021** (scalar←array), which generator#183 covered for **integers only** — the
  `askip` guard sits in `unsigned()`/`signed()` (rust `message.rs:275`/`:289`) but **not** in `fp32()`/
  `fp64()` (`:304`/`:311`), and `array_begin` arms `askip` only for `Unsigned`|`Signed` array kinds
  (`:368`), never `Float`. 7 backends skip; rust-std/rust-nostd/java/csharp/zig store the element into
  the scalar. **New finding, to be catalogued as F-0025** (generator-only, same fix shape as #183/#188).
  Kept **out** of the blocking set + the gate until it lands. `sweep.sh` comment updated to point at it
  instead of the now-resolved F-0022/F-0023.
- ✅ **Full box green on 0.19.4:** seeds 6×12, **regression 69×12**, cross-encode 69×12, union 11×12,
  limit mode (arr/str/blb) 9-driver heap roster, structural sweep blocking axes — **all 0 divergences**.

Net open: **F-0024** (generator-only, generator#190 / G-0016) + the newly-isolated **F-0025** (fp §7.3
scalar←array, pending write-up + generator issue). Plus **F-0018** (by-design). F-0022/F-0023 closed.

**Twenty-first change 2026-07-21 — F-0024 verified resolved on 0.19.4; malform×truncation sweep promoted to blocking; regression gate 69 → 73.**
Re-checking the open findings on the same 0.19.4 build (drivers already rebuilt) showed **F-0024 is
also fixed** — generator#190 landed in 0.19.4 alongside #188/#189.
- ✅ **F-0024 resolved** ([generator#190](https://github.com/sofa-buffers/generator/issues/190) /
  G-0016): the generated `try_decode` now captures `feed`'s result without `?`, reads `v.inv`, and
  returns `InvalidMsg` **before** surfacing the Incomplete — `fed = is.feed(data, &mut v); … if invalid
  { return Err(InvalidMsg); } fed?;` (rust `message.rs:235/242/246`). INVALID dominates a truncated
  tail per §5.2. 0.19.3 had `is.feed(data, &mut v)?;` (`:234`), whose `?` discarded `v.inv` under
  truncation — a pure ordering bug, now correctly ordered.
- **Verified three ways:** (1) code inspection (the exact generator#190 fix); (2) the 4 isolates → 0
  divergences across all 12; (3) the **malform×truncation sweep (§5.2)** — 20 vectors, 0 divergences,
  **0 conformance failures**, all 18 malformed×{complete,trunc} → `R` (the `_trunc` vectors that flipped
  rust to `I` on 0.19.3 are now `R`).
- **malform×truncation sweep promoted report-only → blocking** in `scripts/sweep.sh` — five blocking
  axes now, only wiretype (§7.3) remains report-only (residual F-0025). The 4 F-0024 vectors promoted
  into the gate (`F0024_*`, 69 → 73); `CORPUS=corpus/regression ./scripts/run.sh` → 73×12, 0 divergences
  (4 expected soft `incomplete_value` warnings).

Net open: only the newly-isolated **F-0025** (fp §7.3 scalar←array, pending write-up + generator issue).
Plus **F-0018** (by-design). **All 24 catalogued findings are now resolved or by-design.**

**Twenty-second change 2026-07-21 — F-0025 written up + filed (generator#193); catalog 24 → 25.**
Deep-verified the wiretype sweep's last residual before filing (the F-0022/23/24 lesson: don't trust
the label, check the build): confirmed the 2 divergences persist on the fresh 0.19.4 build, decoded
the reproducer to an ArrayFixlen at a scalar-Fixlen fp id (§7.3 mismatch → skip is correct), and traced
the identical **double gap** in all five storing backends — `arrayBegin` arms `askip` only for
`Unsigned`|`Signed` (never `Fixlen`/fp), **and** the `fp32()`/`fp64()` callbacks lack the `askip` guard
`unsigned()`/`signed()` carry. generator#183's own arrayBegin comment (*"an integer array…"*) is the
documentary proof the fp corner was out of its scope.
- **F-0025 catalogued** in `findings/F-0025-scalar-fp-field-receives-fp-array/` (NOTES + 2 reproducers +
  2 controls) and `results/FINDINGS.md`; the 4 isolates via `run.sh` → the 2 reproducers diverge
  (accept_value), the 2 controls agree.
- **Filed [generator#193](https://github.com/sofa-buffers/generator/issues/193)** (generator-only,
  rust-std/rust-nostd/csharp/java/zig; fix mirrors #183/#188 — arm `askip` for `Fixlen` in `arrayBegin`
  + add the guard to `fp32()`/`fp64()`). Kept **out** of the green gate; the wiretype sweep stays
  report-only until it lands. When it does: re-pull corelibs → sweep goes green → promote axis +
  isolates.

Net open: **F-0025** (generator-only, generator#193) + **F-0018** (by-design). **All other 23 findings
resolved.**

**Twenty-third change 2026-07-21 — blob_array added to `probe` (F-0013 blob-path follow-up); §7.1 blob path green; F-0026 opened; catalog 25 → 26.**
Added a `blob_array` (id 201, the blob analogue of `string_array` id 200) to `schema/probe.sofab.yaml` and
wired it through **all six sweep axes** (`sweep_positions.py` position + the overbound/wiretype/repeated-id
element handling), `engine/structured/gen.py` (6 value-rich blob vectors + the always-emitted wrapper), and
the truncation rich message. The 12 drivers rebuilt schema-agnostically under the round-trip canonical form —
**no driver change**. Two results:
- ✅ **The over-bound §7.1 blob path is GREEN** — blob-array over-index (id ≥ count) and over-maxlen elements
  → **all 12 reject**. This answers F-0013's long-open blob question: the 0.17.6 fixed-capacity fix hardened
  `_BlobSeq` too, not just the string path. The `docs/TODO.md` "F-0013 blob path" + "blob array schema" items
  are now done.
- 🆕 **F-0026 (new, open):** the §7.4 `blob_array` wrapper **re-open** (replace-whole) keeps a stale zeroed
  element on the **C object API** — `c` alone re-encodes `blob_array{id0=0000}` where the other 11 drop it.
  Minimal isolate `ce0c0213dead07ce0c07` (10 B). Root cause **corelib-c-cpp**, not codegen:
  `sofab_object_init` (`object.c:242-254`) zeros a sized blob's buffer via a generic `memset(offset,size)`
  but never its companion length at `offset - nested_idx` — the one function of four (`_field_is_default` /
  encode / decode all honour it) that omits the sized-blob branch, so the stale `len != 0` keeps the "cleared"
  element live. `string_array` (id 200) has no separate length → replaces correctly, so the split is
  blob-specific; `cpp-c-cpp` (C++ `FixedBytes` over the same corelib) agrees, confirming the pure-C
  `object.c` path only. Written up in `findings/F-0026-c-blob-wrapper-reopen-stale-element/` (NOTES +
  2 reproducers + 2 controls) + `results/FINDINGS.md`; filed [corelib-c-cpp#106](https://github.com/sofa-buffers/corelib-c-cpp/issues/106). Carved out of the blocking
  repeated-id sweep axis (`sweep_repeated_id.py`, `elem == "blob"` skip) and kept **out** of the gate until
  the corelib fix lands — mirroring how F-0025 keeps the wiretype axis report-only.
- ✅ **Box green:** seeds 6×12, cross-encode **75×12** (incl. the 6 new blob vectors + the +2-byte trailing
  empty `blob_array` on the existing 69), regression 73×12, all five blocking sweep axes. wiretype stays
  report-only (F-0025); repeated-id blocking-green with the blob-reopen carve-out.

Net open: **F-0025** (generator#193) + **F-0026** (corelib-c-cpp#106). Plus **F-0018** (by-design).

**Twenty-fourth change 2026-07-21/22 — the materialized-value (element-access) oracle: a second canonical form, all 12 drivers, CI-gated, schema-agnostic. Merged to `main` (PR #75), `main` CI green.**
Added a **second canonical form** (`oracle/materialized.md`) beside the round-trip re-encode, targeting the
round-trip form's *recorded* blind spot (`oracle/canonical.md` §Tradeoff — two decoders that hold different
in-memory values but re-encode to the same sparse-canonical bytes are masked, F-0010's class). Under
`SOFAB_MATERIALIZE=1` each driver emits `A <dump(decode(input))>` — a full walk of the **decoded value** (every
field + array element explicit, floats as raw bit patterns, `len:hex` strings/blobs) — reusing the comparator's
`accept_value` axis unchanged; `scripts/materialize.sh` runs it over `corpus/structured`.
- **All 12 drivers** implement it: **75×12 → 0 divergences**, each matching the `engine/structured/materialize.py`
  reference (ground truth) byte-for-byte; the default round-trip path is unchanged.
- **Wired into CI** (`replay.yml`) as a standing gate — agreement (the 12-way differential) **+** conformance
  (the schema-agnostic C anchor vs the reference, so a *family-wide-wrong* dump — agreement-green — is caught).
- **Generated schema-type table** (`engine/structured/schema.py` → `oracle/materialized-schema.json`): the
  typed field tree (kinds/ids/counts/nesting) a value walk needs is derived from the schema, not hardcoded, and
  drives the reference (schema-agnostic ground truth); `cmp`-checked each run so it can't drift.
- **All 12 walkers are schema-agnostic:** C via sofabgen's object descriptor; go/ts/java/cs/python consume the
  descriptor at runtime (reflection); rust/cpp/zig **generate their walker source** from it at build time
  (`drivers/<lang>/materialize_gen.py`, unrolled straight-line — a compile-only stub for the non-`probe`
  union/limit schemas). A schema change reflows to every walker with **zero hand-editing**.
- **Measured design note:** numeric arrays are already materialized to N in memory family-wide, so this form's
  live signal is the **wrapper arrays** + **element-level fidelity** + **regression-proofing**, not F-0010's
  exact shape (resolved). The build broke the union/limit suites once (the static generators emitted a
  default-`probe` walker for a mismatched Probe); fixed with the per-schema stub, verified across the full
  `replay.yml` sequence before merge.

Net open unchanged: **F-0025** (generator#193) + **F-0026** (corelib-c-cpp#106); **F-0018** by-design.

**Twenty-fifth change 2026-07-22 — corelib-dart integrated into every suite; roster 12→13 drivers / 10→11 corelibs (branch `dart-integration`).**
Wired sofabgen's 10th language target (crucible#77 / generator#211) into the whole harness on the
latest green sofabgen CI build (`0.0.0-20260722065611-f61a29b31c01`). New `drivers/dart/`
(`driver.dart` + `build.sh` + `meta` + `materialize_gen.py` + `fuzz.dart`), **AOT** end-to-end
(`dart compile exe`, native ELF — never `dart run`/JIT). Registered in `run.sh` (seeds/regression/
cross-encode/union), `run-limits.sh` (heap roster), `sweep_run.py` (structural sweep), `materialize.sh`
(element-access). The generated `Probe.tryDecode → DecodeStatus` maps 1:1 to `A`/`I`/`R`/`L` (sticky
`_Dec.inv` folds schema-bound violations into INVALID, the Rust/Zig model), so the schema-agnostic
round-trip form needed **zero per-field Dart code**.
- ✅ **Every suite green with 13 drivers:** seeds 6×13, regression 73×13, cross-encode 75×13, union
  11×13, limit mode (arr/str/blb) 10-heap-driver roster, structural sweep (5 blocking axes),
  materialized 75×13 + C-anchor conformance 0/75. Dart is byte-identical to Go on every seed.
- **Dart-specific care (all verified):** u64 printed unsigned via `BigInt` (`02_full` → `u18446744073709551615`,
  matches C), fp32 repacked to the 32-bit pattern, fp64 as two uint32 halves; heap profile → bakes
  `max_dyn_*` into `DecoderLimits` and emits `L` on over-cap (`over_arr → L`); §7.3/§7.4 dispatch-by-type
  skip matches the family (no desync). No Dart-attributable finding.
- 🐞 One **Crucible-side** walker bug found + fixed in Stage 4 (the `u`/`s` materialize leaves lacked
  their type-tag prefix — `0:0` vs C's `0:u0`), caught by the C-anchor conformance gate. Not a
  corelib/generator finding.
- 🔎 **Side-result (toolchain, not Dart): F-0025 is resolved on this CI build.** The wiretype (§7.3)
  sweep axis went **green** (was report-only); both F-0025 reproducers now show all 13 drivers agreeing
  (the fp array at a scalar-fp id is skipped, including the formerly-storing rust/java/csharp/zig) —
  generator#193 landed in the CI build post-0.19.4. **Promoted in the Twenty-sixth change below** (this
  branch includes the F-0025 cleanup): the wiretype axis is now blocking, F-0025 is marked resolved, and
  its isolates are in `corpus/regression/`.
- **CI:** the gates invoke the scripts (which now carry Dart), so no per-gate edit; the CI image's
  Dockerfile already installs the Dart SDK — it needs the standing one-time `image.yml` rebuild.
**Twenty-sixth change 2026-07-22 — F-0025 verified resolved; wiretype (§7.3) sweep promoted report-only → blocking; regression gate 73 → 77 (branch `f0025-cleanup`, rebased on `dart-integration`).**
Re-checking the open findings on the latest green sofabgen CI build
(`0.0.0-20260722065611-f61a29b31c01`, which carries generator#193 post-0.19.4) showed **F-0025
is fixed** — [generator#193](https://github.com/sofa-buffers/generator/issues/193) closed.
- ✅ **F-0025 resolved:** the generated `arrayBegin` now arms the discard counter (`askip`) for the
  **fp** array kinds (not only `Unsigned`/`Signed`), and the `fp32()`/`fp64()` callbacks carry the same
  `askip` guard `unsigned()`/`signed()` had — so a scalar fp field fed an fp fixlen array **skips** it
  per §7.3 instead of storing the element. Generator-only, no corelib change (mirrors #183/#188).
- **Verified two ways:** (1) the 2 reproducers → **all 13 skip** (re-encode to `5607a606560707c60c07ce0c07`),
  the 2 controls agree; (2) the **wiretype (§7.3) sweep is green** — 319 vectors, 0 divergences,
  0 conformance failures.
- **Sweep axis promoted report-only → blocking** in `scripts/sweep.sh` — **all six axes now blocking**;
  no report-only residual remains (F-0026 stays carved out of the repeated-id axis until its corelib fix).
- **Regression gate 73 → 77:** the 2 F-0025 reproducers + 2 controls promoted (`F0025_*`);
  `CORPUS=corpus/regression ./scripts/run.sh` → 77×13, 0 divergences.

Net open: only **F-0026** (corelib-c-cpp#106). Plus **F-0018** (by-design). **All 25 other catalogued
findings are resolved or by-design.**

**Twenty-seventh change 2026-07-22 — F-0026 verified resolved; last sweep carve-out dropped; regression gate 77 → 81 (branch `f0026-cleanup`). Zero open findings.**
Verifying "F-0026 is the only open finding" surfaced that it, too, is **already fixed**:
[corelib-c-cpp#106](https://github.com/sofa-buffers/corelib-c-cpp/issues/106) is closed and its fix
(`2416a2b`, "reset sized-blob used-length in `sofab_object_init` (§7.4 re-open)") has been on
`origin/main` — so it landed silently during the Dart session, masked because F-0026's sweep axis was
carved out and its reproducer kept out of the gate.
- ✅ **F-0026 resolved:** the C object API's `sofab_object_init` now resets a sized blob's companion
  length on a §7.4 wrapper replace-init, so a re-opened `blob_array` no longer keeps a stale zeroed
  element. Corelib-only, no codegen change.
- **Verified two ways:** (1) all 4 isolates (`blob_reopen_empty`, `blob_reopen_two` + 2 controls) →
  **all 13 drivers agree** (`c` now drops the re-opened element); (2) the `elem=="blob"` carve-out was
  removed from `sweep_repeated_id.py` and the **repeated-id (§7.4) sweep is green with the blob wrapper
  included** — 16 vectors, 0 divergences.
- **Last carve-out gone:** all six sweep axes are now blocking **with no exclusions**.
- **Regression gate 77 → 81:** the 2 F-0026 reproducers + 2 controls promoted (`F0026_*`);
  `CORPUS=corpus/regression ./scripts/run.sh` → 81×13, 0 divergences.

Net open: **none.** Plus **F-0018** (by-design). **All 25 catalogued findings are resolved; 1 by-design.**

| finding | what | tracked in / status |
|---|---|---|
| F-0001 | truncated input: lenient (C/C++/Rust/Java/C#) vs strict (Go/Py/TS/Zig) | spec §7 (finish-less); all 10 corelibs + all 12 drivers implement `I`. **✅ verified green 2026-07-13** — every driver emits `I` on the F-0001 seeds (0 divergences). Was 7-accept/5-reject. |
| F-0004 | invalid UTF-8 in a string: 4 behaviors, driven by the string type | spec §8 → epic **generator#85** — ✅ **RESOLVED 2026-07-18** (sofabgen 0.18.0 / crucible#55): strict UTF-8 ON family-wide, all 12 `R invalid_msg` on malformed, all 12 `A` on valid; 14 seeds in the regression gate |
| F-0002 | corelib-c-cpp encoder left-shifts a negative value (UB) | **corelib-c-cpp#70** merged — ✅ **resolved** |
| F-0003 | Rust array-fill OOB → panic (crash/DoS) | ✅ **fully resolved.** Crash fixed by **generator#87**; the residual over-count *accept* divergence (**generator#100**) is fixed in **sofabgen 0.16.1** (commit `ca0fda7`, "reject over-count scalar arrays in every backend"). **Re-verified 2026-07-15** with a *clean non-truncated* over-count(8>5) array (`a6 06 03 08 01..08 07`): **all 12 drivers reject** (`R`) — rust-std/nostd now reject with the family. (The old 145-byte reproducer is contaminated — over-count *and* truncated — so rust/zig report `I` there; the clean isolate is the correct test.) |
| F-0005 | corelib-cpp accepts malformed msgs the family rejects | **corelib-cpp#22** closed — ✅ **resolved** |
| G-0001,3,4,5,6 | codegen weaknesses (infallible Rust/C++ decode, no-std string handling, Go bytes import) | **all fixed in sofabgen 0.15.1** (PRs #88/#92/#93/#89/#90) — see results/FINDINGS.md |
| G-0002 | Rust std vs no_std UTF-8 (intra-Rust) | generator#80/#91 — ✅ **fixed** (both empty on invalid); family-wide UTF-8 is F-0004 / #85 |
| G-0008 | generated one-shot decode discards the INCOMPLETE status (C#, Java) | ✅ **fixed** — sofabgen 0.15.3 ([generator#106](https://github.com/sofa-buffers/generator/pull/106) closes #105): status-surfacing `TryDecode`/`tryDecode`. Crucible C#/Java drivers now **single-pass** on it — two-pass workaround **removed** (crucible#10, 0.16.0 bump). See results/FINDINGS.md |
| G-0009 | generated C++ emits a schema-*unbounded* array as `std::array<T, 0>` (not `std::vector<T>`) | ✅ **fixed in sofabgen 0.16.1** ([generator#112](https://github.com/sofa-buffers/generator/issues/112), commit `7899c4b` → `std::vector`). **Re-verified 2026-07-15:** repro `03 03 07 08 09` → cpp now decodes `[7,8,9]` (was `[]`), matching the family; cpp agrees on the arr limit vectors (under/at/over-cap → `L`). **cpp rejoined the `arr` dimension** of limit mode (`scripts/run-limits.sh`, `NO_CPP` hold-out removed); limit mode green with cpp in all three dimensions. See results/FINDINGS.md |

**New divergences surfaced 2026-07-13 while wiring the `I` verdict — ✅ both fixed (pre-existing corelib leniency, unrelated to truncation):**
- **corelib-cpp** classified an unterminated over-long varint (>64 bits) as `I` (INCOMPLETE) where the rest say `R` (INVALID) — the measure phase treated the over-long-but-unterminated varint as a truncated tail. **Fixed** (corelib-cpp#29, in PR #28): getVarint/skipVarint report the >64-bit overflow so the measure phase rejects it.
- **corelib-ts** accepted a top-level stray sequence-end (`0x07`) as `A`, and also accepted a truncated *known* nested sequence as `A` (COMPLETE) — the pull/Cursor decoder tracked no depth. **Fixed** (corelib-ts#42, in PR #41): a `depth` counter → stray end at root = `R` (INVALID), unclosed sequence at EOF = `I` (INCOMPLETE), matching the fast path.

Both verified: full differential over the two reproducers + the F-0001 seeds across all 12 drivers = **0 divergences**.

**Twenty-eighth change 2026-07-22 — WP-01: union under the structural sweeps; F-0027 opened; catalog 26 → 27, open 0 → 1.**
`docs/improvements.md` WP-01 (the biggest untested-feature gap): the `union` wire feature lived entirely
outside the generated sweep pipeline (`engine/structured/schema.py` raised `ValueError` on `union`), so
none of the six axes, cross-encode, or the materialized oracle ever saw it — union coverage was 11 static
seeds run as a plain differential with zero conformance assertions.
- **Schema pipeline learned `union`:** `schema.py` now emits a `union` descriptor node (`default_id` +
  typed `options`, string/blob options carrying `maxlen`); `descriptor('probe-union')` succeeds. The
  `probe` descriptor and committed `oracle/materialized-schema.json` are **byte-identical** (union branch
  only fires on a union field).
- **Schema-derived union position model:** `sweep_positions.UNION_POSITIONS` is *derived from the
  descriptor* (not a hand-maintained parallel literal — the drift `sweep_positions` exists to prevent):
  7 positions (tag, the `choice` union sequence, its 4 members, trailer). A union is a sequence carrying
  at most one child (§4.2); members are ordinary positions inside the union scope, `seq_union` marks the
  sequence itself.
- **Five axes gained a union pass** (`emit_union`): wiretype §7.3, repeated-id §7.4 (last-wins, merge,
  seq re-open, and the §7.4 "a §7.3-skipped occurrence doesn't count" cross vector), over-bound §7.1
  (as_text maxlen16 / as_blob maxlen8), reserved-subtype §4.6, truncation §7. Driven by
  `sweep_run.py --union`; **130 vectors**.
- **Report-only in `scripts/sweep.sh`** (ground rule 4 — a new axis is report-only until green or every
  divergence is catalogued): a labeled pass rebuilds the 13 drivers to `probe-union`, runs the union axes
  (non-blocking `|| echo`), then **rebuilds back to `probe`** so binaries are never left mixed
  (ground rule 3).
- **Result:** repeated-id, over-bound, reserved-subtype, truncation → **green across all 13**. The
  **wiretype** union pass surfaced **F-0027** (35 vectors): `rust-nostd` rejects a §7.3-skippable array
  or fp64 field that `probe-union` never declares. Root cause established (not inferred): sofabgen emits
  the no-std corelib's cargo features from the schema's *used* wire types (`["fixlen","sequence"]` vs
  `probe`'s `["array","fixlen","fp64","sequence","value64"]`), and corelib-rs-no-std gates wire-type
  *parsing/skip* — not just field storage — behind those features. Minimal isolate `0300` (2 B). The
  probe wiretype axis stays green (319×13), and `rust-std` (same generated code) agrees with the family —
  the two-way sibling split pinning it to the feature config, i.e. codegen. **Generator-primary → G-0017**,
  corelib-rs-no-std implicated (F-0010 "occasionally both"). Filed `results/FINDINGS.md` F-0027 +
  `results/FINDINGS.md` G-0017 with reproducers under `findings/F-0027-*`.
- **Not yet promoted / not in the gate** until the fix lands — per the F-0025/F-0026 arc.

**Twenty-ninth change 2026-07-23 — WP-11: harness hygiene (one position model, schema-derived bounds); no finding.**
(`docs/improvements.md` WP-11 — parallel ordinal, reconcile at merge.) Removes three silent-desync risks
in the sweep harness before WP-05's schema growth lands:
- **One position model.** `wiretype_sweep.py`'s private 29-entry position list (which uniquely carried the
  wrapper-**element** positions) is gone; the wrapper elements (`welem_str`/`welem_blob`) now live in
  `sweep_positions.POSITIONS` (27→29) and `wiretype_sweep` consumes it via a new `CAT_TO_CONSTRUCT` map.
  **Gap closed:** reserved-subtype (§4.6) now sweeps the wrapper elements too — 110→**118** vectors; all
  +8 reject uniformly (green). wiretype stays 319; every other axis unchanged — **no count dropped** (the
  WP-11 hard-fail guard).
- **Schema-derived bounds.** `count`/`maxlen` come from `schema/probe.sofab.yaml` (`_BOUNDS`), not literals
  `5`/`64`/`32`/`4`; `materialize.py`'s `ARR_COUNT` is derived from the descriptor + a uniform-count
  assertion. Committed `oracle/materialized-schema.json` unchanged.
- **`STRUCT_CHILDREN`** for id 100 now lists all eight arrays (was two); the §7.4 merge test still samples
  the first two (documented as sufficient). Doc drift "all 12"→"all 13" swept across `engine/structured/*.py`.
- **Verified:** all six blocking axes green; derived bounds byte-match the old literals; materialize
  reference byte-identical (ARR_COUNT still 5). Pure hygiene — no behavior change beyond the one gap closed.

**Thirtieth change 2026-07-22 — WP-03: non-minimal varint axis added (blocking, agreement-only); documentation#24 filed.**
(`docs/improvements.md` WP-03. Ordinal parallel to the WP-01 branch's own "Twenty-eighth" — reconcile at merge.)
A varint admits **non-minimal** forms — redundant `0x80` continuation bytes that add only zero high bits
(`5` = `05` = `85 00` = `85 80 00` …). `gen.varint` only emits minimal encodings, so no corpus contained
one; F-0016 covered only the **>64-bit overflow**. Whether the 13 decoders agree on a non-minimal-but-
≤64-bit varint was untested — a classic silent-divergence class.
- **New axis `engine/structured/sweep_varint.py`** places a non-minimal varint at every varint **role** —
  field-id header, fixlen length word, array element-count, array element value, and inside a skipped
  (unknown-id) field — padded +1/+3 bytes and up to the 10-byte ≤64-bit maximum, with minimal-accept
  controls and an 11-byte >64-bit overflow-reject contrast. 23 vectors. `gen.varint` left untouched (it is
  the canonical reference encoder).
- **Result: green — all 13 accept every non-minimal varint and re-encode to the identical minimal
  canonical form** (the round-trip normalizes it), and all 13 reject the overflow. Zero divergences.
- **Spec is silent** (CORELIB_PLAN §4.1 guards only overflow; MESSAGE_SPEC §2 constrains the encoder, not
  the decoder), so per ground rule 6 the axis is **blocking but agreement-only**: the 18 non-minimal
  vectors carry `expect="agree"` (only agreement + round-trip normalization asserted, not accept-vs-reject
  conformance) until the clause lands. Filed **[documentation#24](https://github.com/sofa-buffers/documentation/issues/24)**
  proposing the observed consensus as the rule; on adoption the
  vectors tighten to `expect="accept"`. **No finding** (green). Promoted to blocking + wired into
  `replay.yml` (via `sweep.sh`); the sweep gate is now **seven axes**.

**Thirty-first change 2026-07-23 — WP-04: framing & format-ceiling axis added (report-only); F-0028 + F-0029 opened.**
(`docs/improvements.md` WP-04. Ordinal parallel to the WP-01/WP-03 branches — reconcile at merge; finding
numbers skip F-0027, reserved by the WP-01 PR.) Two malformation classes had **no dedicated coverage**:
stray/unbalanced `sequence-end` (§5.2 — `sweep_truncation` only ever produces *open* sequences) and the
format-wide ceilings ID_MAX / FIXLEN_MAX / ARRAY_MAX / MAX_DEPTH (§6.2, reachable only by fuzzer luck).
- **New axis `engine/structured/sweep_framing.py`** (14 vectors): stray end at top level / after a scalar /
  as a surplus close / inside a wrapper; field id at ID_MAX (accept control) and over (reject); fixlen
  length over FIXLEN_MAX and array count over ARRAY_MAX at **unknown ids** (so the *format* ceiling is
  tested, not the schema `count`/`maxlen` nor the open documentation#15 over-schema-count corner), with
  **huge declared size but no payload** (a conformant decoder rejects at the word and never allocates —
  the F-0013 amplification guard); nesting past MAX_DEPTH. Report-only in `scripts/sweep.sh`.
- **Green:** stray-end (all forms), FIXLEN_MAX, ARRAY_MAX → all 13 reject; controls accept. **Two
  divergences → findings:**
  - **F-0028** — `cpp` + `dart` **accept** a field id > ID_MAX (skip it as unknown) where 11 reject.
    Both check ID_MAX only on **encode** (`corelib-cpp sofab.hpp:475`; `corelib-dart encoder.dart:140`);
    their **decoders** (`sofab.hpp:1410`; `decoder.dart:221`) omit it. corelib-c-cpp checks it in the
    decoder (`istream.c:485`), so `cpp-c-cpp` rejects — pinning it to the two pure decoders. Corelib, not
    codegen (ID_MAX is a format constant). → [corelib-cpp#47](https://github.com/sofa-buffers/corelib-cpp/issues/47)
    + [corelib-dart#14](https://github.com/sofa-buffers/corelib-dart/issues/14).
  - **F-0029** — `typescript` reports `I` for nesting past MAX_DEPTH where 12 reject. The `cursor` decode
    path tracks `depth` only for balancing; `fast.ts`/`state.ts` enforce MAX_DEPTH but `cursor.ts` does
    not — an internal inconsistency. → [corelib-ts#65](https://github.com/sofa-buffers/corelib-ts/issues/65).
- Both are **corelib** (wire/format checks, schema-independent), reproducers under `findings/F-0028-*`,
  `findings/F-0029-*`. Axis kept report-only; promote + gate on resolution (F-0025/F-0026 arc).

**Thirty-second change 2026-07-23 — WP-02 Part A: union cross-encode (green); Part B (materialized) scoped.**
(`docs/improvements.md` WP-02.) The union value space was never cross-encoded. `gen.py` gained
`encode_union` + `union_vectors` (18 value-rich vectors: each member at boundary values, default_id, and
tag+member+trailer combos) → `corpus/structured-union/` via `gen.py --union`; `scripts/cross-encode.sh`
runs a second **union pass** (rebuild → probe-union → differential → restore probe). **18 × 13 → 0
divergences** — the union value space round-trips identically. Blocking, gated by `replay.yml`. **Part B**
(the materialized/element-access dimension for unions) is a scoped follow-up: the C anchor materializes a
union out-of-the-box (target form `{opt_id:value}` for every member), but the other 12 walkers (6 runtime
+ 6 generated) don't yet handle the `union` descriptor node — a ~12-walker sub-project across 10 languages
+ a `materialize.py` union reference. No finding.

**Thirty-third change 2026-07-23 — WP-06: float specials + integer gaps in the cross-encode/materialized corpus; F-0031 opened.**
(`docs/improvements.md` WP-06.) `gen.py` covered only min-*normal* floats and one quiet NaN; the value
space missed subnormals, the signaling/payload/negative NaN variants, and unsigned mid values. Added (with
raw-byte fp support so exact bit patterns survive Python's float canonicalization): min/max subnormal
f32+f64, quiet-payload NaN, negative NaN, fp64 sNaN, explicit +0.0, and unsigned mid values; `materialize.py`
gained raw-bytes fp handling (element-access compares raw bits). `gen.py` now also **clears stale corpus
files** before regenerating (vector indices shift when the set grows). Corpus 75 → **90** vectors.
- **Green:** subnormals / qNaN-payload / negative-NaN / fp64-sNaN / +0.0 / int-mid all round-trip **and**
  materialize identically across 13 (cross-encode 90×13, materialized 90×13, 0 divergences).
- **F-0031** (the one split): an fp32 **signaling** NaN (`0x7F800001`) is **quieted** to `0x7FC00001` by
  `py-cython`, `typescript`, `dart` (double-backed fp32) where the other 10 — incl. `py-pure` — preserve
  it, violating §4.6 (bit-for-bit, no normalization). Corelib; →
  [corelib-py#49](https://github.com/sofa-buffers/corelib-py/issues/49) +
  [corelib-ts#66](https://github.com/sofa-buffers/corelib-ts/issues/66) +
  [corelib-dart#15](https://github.com/sofa-buffers/corelib-dart/issues/15). The `f32_snan` vector is
  carved out of the green gate (reproducer `findings/F-0031-*`) until fixed; the quiet-payload/negative/f64
  NaN variants stay in the gate (all preserve).

**Thirty-fourth change 2026-07-23 — WP-07: over-bound magnitude (mid + large) added to the §7.1 sweep.**
(`docs/improvements.md` WP-07.) `sweep_overbound` tested only bound+1 / id==count. Added per bounded
position a **mid** over (2×bound) and a **large** over-INDEX (element id 100_000 — declared, well-formed,
small input): F-0013's memory-amplification bug is the large-index class, and a decoder must reject at the
header word without sizing a container to the index. Axis **30 → 46 vectors, green, sub-second** (no
allocation/DoS). The large *over-maxlen* case (declared-huge length + short payload) is inherently
over-maxlen AND truncated — the §5.2 over-length-vs-INCOMPLETE precedence corner (it split R-vs-I in
testing) — so it is deferred to the malform×truncation axis (WP-09), not this clean-magnitude axis. No
finding.

**Thirty-fifth change 2026-07-23 — WP-08: §2/§3 canonicality conformance seeds (a)+(b); (c) blocked on WP-05.**
(`docs/improvements.md` WP-08.) New `corpus/conformance/` gate (wired into `replay.yml`) pinning two §2/§3
rules that were only incidentally covered: (a) §2:77-86 — an all-default nested struct is still framed as
an empty sequence, never dropped; (b) §3:185-195 — a decoder accepts a non-canonical trailing-default
array run and re-encodes it canonically (trailing run trimmed, the F-0010 rule). 3 seeds × 13 → green;
(b) verified re-encodes to count 3 `[1,2,3]` = the canonical control. **(c)** (explicit `[]` overrides a
non-empty field default, §2:112-121) is **blocked on WP-05** — no `probe` field has a non-zero `default:`
yet; lands when `struct_array` folds in (corelib-c-cpp#109). No finding.

**Thirty-sixth change 2026-07-23 — WP-09: broadened malform×truncation; F-0032 opened (§5.2 schema-bound precedence).**
(`docs/improvements.md` WP-09.) `sweep_malform_truncate` sampled 9 malformations × one tail byte. Added
malformations (blob_array over-id, array fixlen element-word/F-0014, reserved-subtype in each wrapper) and
broadened truncation to **every offset from each malformation's INVALID-point**. **Structural**
malformations (reserved subtype, bad array element-word — INVALID at the word) → all 13 `R` at every
truncation (blocking, green). **Schema-bound** malformations (over-maxlen/count/index) checked after
reading → **F-0032**: go/cpp/ts/dart (and more, varying by bound) report `I` where §5.2 requires `R`
(documentation#15 adopted; the F-0024 class still open for schema-bound checks). Codegen →
[generator#216](https://github.com/sofa-buffers/generator/issues/216) / **G-0018**. Their into-payload
truncations are carved out (the axis `STRUCTURAL` set); `_complete` controls + structural truncations stay
blocking (axis 20 → 43 vectors, green). Finding count 31 → 32, open 5 → 6.

**Thirty-seventh change 2026-07-23 — WP-10: UTF-8 at more positions (Part A); STRICT_UTF8=OFF audit (phase 1); phase 2 deferred.**
(`docs/improvements.md` WP-10.) **Part A:** `utf8_seeds.py` now emits each malformed-UTF-8 vector at BOTH
`nested.str` (id 2) and a `string_array` element (id 200.0) via a shared `_probe(...)` framer — the strict
reject is now proven at the wrapper element too; also fixed stale framing (the old framer predated
`blob_array`, so its gen.encode self-check would fail). 28 F0004 seeds (14×2), regression gate green
(95×13). **Part B phase-1 audit:** the byte-container profiles (c, cpp-c-cpp, cpp, zig) have explicit
strict flags → OFF reachable (raw bytes); the Unicode-string profiles validate inside corelib/codegen
(OFF-reachability unclear). Table in `docs/improvements.md` WP-10. **Phase 2** (opt-in strict-OFF suite)
**deferred** — a substantial env-gated build variant + per-profile-class policy for a non-default config,
needing the gen#85 Unicode audit first; the ON path is fully covered (F-0004 / Part A). No finding.

**Thirty-eighth change 2026-07-23 — C pacemaker fuzzing round (34 M execs); F-0033 opened (scalar over-width, spec hole).**
First fuzzing round this session (`scripts/fuzz.sh`, FUZZ_TIME=1500, ~22.6k exec/s, **0 ASan/UBSan hits** —
the C corelib stays clean). Corpus grew 388 → 439; the differential replay + `oracle/cluster.py` reduced
294 diverging inputs to 13 root-cause clusters. 12 mapped to **known** classes (java `incomplete_value`
soft; F-0028/F-0029; the F-0032 §5.2 schema-bound-vs-truncation family — incl. an old 2026-07-08
`crash-java-array-oom` artifact, now non-crashing = the F-0032 over-count facet; the 2 other old crash
artifacts no longer crash). **One new:** **F-0033** — a scalar wire value exceeding its declared width
(u8 > 255) splits 3 ways (reject / mask-to-width / keep-full-value); the spec is silent (§1 "storage hint,
wire carries the integer regardless"; §7 "value-range outside the wire clause"; §7.1 omits scalar
over-width). Spec hole → [documentation#26](https://github.com/sofa-buffers/documentation/issues/26). The
hand-built value corpus never emits an over-width scalar — only fuzzing reached it.

**Thirty-ninth change 2026-07-23 — toolchain + corelib bump re-verified; F-0034 opened (dart fixlen `maxlen`
guard ignores subtype, codegen).** Re-bootstrapped: sofabgen → CI build `0.0.0-20260723154129-241dc8f44efb`;
6 corelibs advanced to `origin/main` (c-cpp `aaba509`, cpp `3cee07f`, dart `f9e64ec`, go `05fe6c2`, py
`a20a96a`, ts `92a6e21`), 5 unchanged. Full re-run: **seeds green** (0 div), **regression green** (95, 0 div,
4 known `incomplete_value` soft), all blocking sweep axes green **except one new wiretype (§7.3) divergence**.
**F-0034 / G-0019** — the corelib-dart bump (`f9e64ec`, "INVALID dominates INCOMPLETE via header callbacks")
added `onFixlenHeader(id, subtype, length)`; the generated dart `ProbeNested.onFixlenHeader` enforces the
blob field's `maxlen 4` against an fp64 mismatch's 8-byte payload **without gating on subtype**, so it
rejects a §7.3-skippable field (12 skip → `A`, dart → `R`). **Attribution: codegen** (subtype/maxlen are
schema facts; corelib faithfully reports the header and is not implicated). Filed
[generator#224](https://github.com/sofa-buffers/generator/issues/224). **Decision:** carved the one divergent
cell (`10_id3_FIX_fp64`) out of the blocking wiretype axis via `KNOWN_OPEN` in `wiretype_sweep.py` (the
F-0032 `STRUCTURAL` carve-out precedent) — axis green-except-known (318 vectors) until fixed; isolate +
control kept **out** of the green `corpus/regression/` gate while open. (The `interesting` fuzz corpus, 439,
shows its usual raw divergences — exploration fodder, not a gate; unchanged.)

**F-0034 RESOLVED 2026-07-24** — [generator#224](https://github.com/sofa-buffers/generator/issues/224) fixed
overnight (sofabgen CI build `ff2a55e5`, commit "fix(dart,go): gate the maxlen header guard on subtype").
Re-verified against the new build: the isolate → all 13 skip → `A` (dart was the lone `R`). The `KNOWN_OPEN`
carve-out was **dropped** from `wiretype_sweep.py` (the cell is green again), and the isolate + control
**promoted** into the `corpus/regression/` gate (`F0034_*`). The same build closed **F-0032/go** (the
`(dart,go)` commit); the F-0032/cpp residual was separately fixed in the Crucible driver (PR #107).

**Fortieth change 2026-07-25 — bootstrap + full test: five more findings resolved, family converging.**
Re-bootstrapped: corelib-cpp `3cee07f → 80ec210` ("gate the measure-phase maxlen check on the declared fixlen
subtype", = generator#229), corelib-ts `92a6e21 → a6f31d6` ("preserve fp32 sNaN on the cursor pull path",
adds `Cursor.readFp32Raw`), sofabgen → `a2a88d0e` (2026-07-25). **Full suite green:** structural sweep (7
blocking axes incl. wiretype §7.3, 319 vectors), framing (report-only), union pass, limit mode, regression
(97, incl. promoted `F0034_*`), seeds — all **0 divergences**. **Newly RESOLVED (re-verified against the
fresh build):** **F-0028** (id>ID_MAX decode — framing green), **F-0029** (ts MAX_DEPTH skip path — framing
green), **F-0031/dart** (fp32 sNaN — dart no longer quiets), **F-0032/cpp** (the cpp measure-schema now gates
the maxlen check on subtype, so `try_decode` skips a mismatched fixlen correctly — crucible#107's §7.3
regression is fixed upstream, **no revert needed**). **Still open:** **F-0031/ts** — corelib-ts fixed its raw
channel but the **generated** ts still decodes via `readFp32()`/stores a JS `number`/re-emits `writeFp32`, so
it quiets → codegen residual, filed **generator#235** (ts analogue of dart's generator#226); **F-0033**
(scalar over-width, spec hole documentation#26); **F-0030** (struct_array, not in-tree reproducible until it
lands in `probe`). FINDINGS.md table rows + G-0018 updated to resolved.

**Also this session — F-0027 / G-0017 RESOLVED by the same bump.** [generator#215](https://github.com/sofa-buffers/generator/issues/215)
(no-std Cargo features derived from the schema's used wire types → decoder can't §7.3-skip an array/fp64
field) was **closed 2026-07-23**; the CI build `0.0.0-20260723154129-241dc8f44efb` carries the fix (sofabgen
now provisions the full wire-type decoder feature set regardless of schema). **Re-verified in Crucible:** the
wiretype (§7.3) **union** pass — 13 drivers built against `probe-union`, the schema that omits the
array/fp64 features — is now **green (77 vectors, 0 divergences)** across two sweep runs, where rust-nostd
previously rejected. FINDINGS.md F-0027/G-0017 moved to resolved.

**One-hour fuzz round (C pacemaker, post-bump) — 0 new signal.** 38.55 M execs, ~10.7k exec/s, **0 ASan/UBSan
hits**, no new crash artifact (`corpus/crashes/` unchanged — its files pre-date this run). Corpus grew
439 → 546 (coverage only). Differential + `oracle/cluster.py` over 546 inputs → 12 root-cause clusters, the
**same set as before the round** (matching representative inputs), all mapping to catalogued classes (the
F-0032 §5.2 family, F-0033 scalar over-width, F-0029 ts MAX_DEPTH, java `incomplete_value` soft) — **no new
finding**. Confirms the corelib bump introduced nothing beyond F-0034; the well-formed-wrong-subtype needle
F-0034 sits on is reached by the structured sweep, not byte-mutation fuzzing (wiretype_sweep.py docstring).

**Forty-first change 2026-07-26 — bootstrap + full test: two corelib API removals absorbed, suite green.**
Re-bootstrapped across three upstream tips in one session: corelib-c-cpp `aaba509 → 705fe95 → b49c353`,
corelib-cpp `80ec210 → d14b8ca → 733c107`, sofabgen `a2a88d0e → b898ab4e → 42a45893`; the other nine corelibs
unchanged. **Crucible adaptation — two driver edits**, both forced by an enum constant that no longer exists:
`drivers/c/driver.c` dropped `case SOFAB_RET_E_USAGE` (removed in corelib-c-cpp#111) and
`drivers/cpp/driver.cpp` dropped `case sofab::Error::UsageError` (removed in corelib-cpp#54). Both arms fell
through to the pre-existing `default: "other"`, so nothing else moved: the canonical `usage` reject class
**stays** in `oracle/canonical.md`, because rust, cs, java, zig and python still surface it. `policy.yaml`
grades `reject_class` soft, so even a driver whose class shifted could not redden a gate on that axis alone.

**The intermediate corelib-cpp tip `d14b8ca` broke the `cpp` driver outright, and it was upstream's break,
not codegen's.** That commit ("OStreamView, a sticky write-failure flag") also moved `Wire`/`Fix` from
namespace `sofab` into `sofab::detail` (private class aliases, explicitly commented "without re-exporting the
names") and deleted `namespace sofab::schema` (`FieldBound`, `SeqNode`) — all three named by
sofabgen-generated code, which stopped compiling. The API surface was left incoherent in passing:
`IStreamImpl::wire()`/`fixType()` stayed public and `[[nodiscard]]` while no external caller could name their
return type. Attribution was settled by bisect rather than inspection, per the CLAUDE.md rule: sofabgen
`b898ab4e` + corelib-cpp `80ec210` had run the full suite green an hour earlier, and the same sofabgen against
`d14b8ca` failed to compile — corelib-cpp was the only variable, so this was never a G-00NN. **No Crucible
change was warranted and none was made**; the next sofabgen CI build (`42a45893`) resolved it by emitting the
corelib's own `sofab::StringSeq`/`BlobSeq` helpers instead of the hand-rolled `_StrSeq`/`_BlobSeq` structs
that had carried their own guards. The §7.3 wire-type/subtype guard (generator#189, the F-0034/G-0019 family)
therefore **moved from generated code into the corelib** — which is precisely what let `Wire`/`Fix` become
internal — while the schema-only facts it needs (element cap, maxlen) are still passed in by the generated
call site (`sofab::StringSeq _r0{string_array, 5, 64}`). Recorded because the same shape will recur: a
corelib may absorb a guard that generated code used to own, and during the window between the two tips the
break looks exactly like a codegen defect.

**Full suite green — all eight gates, 13/13 drivers**, numbers identical to the 2026-07-25 run: seeds (6),
regression (97, 4 known soft `incomplete_value` warnings), conformance (3), cross-encode (90 probe + 18
union), union (11), limit mode (arr 3 / str 2 / blb 2 across the heap-only 10), structural sweep (744 vectors
over 7 blocking axes incl. wiretype §7.3 at 319), materialize (90 + 0/90 C-anchor mismatches) — **0
divergences** throughout; report-only framing (14) and the union pass (130 over 5 axes) likewise clean.
**Open findings unchanged:** **F-0031/ts** still quiets fp32 sNaN (generator#235 not in `42a45893`),
**F-0033** still splits the family three ways on scalar over-width (documentation#26), **F-0030** still not
in-tree reproducible.

**corelib-c-cpp#111 read properly — the §7.3 change is covered, a §7.3 × §7.4 product was not.** An earlier
draft of this entry claimed the change might be untested here. That was written off the commit *subject* and
is **wrong**: "a contradicting field is skipped, not an error" replaces a `SOFAB_RET_E_USAGE` abort with the
§7.3 skip, which is exactly what `wiretype_sweep` enumerates over 319 vectors — the green axis is a real
convergence result for `c`, not an absence of evidence. Reading the commit body did surface a genuine gap, and
upstream names it themselves: the same PR fixed a second bug where a wrapper sequence, which resets its slots
on open (§7.4 replace-whole), was **emptied by a contradicting occurrence it should have skipped** (`["A"]` →
`[]`), plus the same shape on a sized blob via `used_len` — "caught by the generator's C conformance run, **not
by this suite**".

**Gap closed — `sweep_repeated_id` gains the §7.3 × §7.4 product (16 → 136 vectors; sweep 744 → 864).** The
two rules were each swept alone and never together: this axis repeated only *validly typed* fields, and
`wiretype_sweep` mistypes only a *lone* field, so no vector ever gave a position a value and then re-sent its
id with a contradicting wire type. The new family does exactly that, in both orders, over the positions whose
destination is touched **before** the read is bound (`_PRE_BIND_CATS`: wrapper sequences, sized/`welem`
strings and blobs) — a scalar is bound and nothing more, so the istream can unbind it after the fact with no
trace, which is the same reasoning `object.c`'s own comments give for guarding these two branches and not the
others. Constructs come from `wiretype_sweep.CONSTRUCTS` rather than a second literal list, per WP-11's
one-model rule; the runner learned the `skip` expectation label (accept-equivalent, like `merge`/`replace`).

**Validated by mutation, not by a green light.** A new test that passes proves nothing when the bug it targets
is already fixed, so both guards in `vendor/corelib-c-cpp/src/object.c` were disabled in turn and the c driver
rebuilt: the sequence guard yields **20 divergences** (`c` alone against the other 12 — `c` re-encodes the
wrapper as `c6 0c 07`, empty, where the family keeps `c6 0c 02 …`), and the sized-blob guard another **20** at
`10_id3`, with the `used_len` corruption visible in the re-encoding (`561a23dead0000…`). Only the
`valid_then_skip` order fires, which is the discriminating result: with the valid occurrence last the clobber
is overwritten and invisible. Both mutations reverted, corelib clean, full sweep green.

**Second bump wave, same session — the whole family drops its usage error; four more drivers follow.** A
re-bootstrap a few hours later moved eight corelibs (c-cpp `eb663d7`, cs `101c025`, dart `b1107ab`, java
`ab419ad`, rs `8e5a374`, rs-no-std `a180676`, ts `fee1f9f`, zig `56f11e0`; cpp/go/py unchanged, sofabgen still
`42a45893`). What corelib-c-cpp#111 started is now family-wide: corelib-cs#42, corelib-rs#35,
corelib-rs-no-std#55, corelib-zig#23, corelib-java#49, corelib-dart#20 and corelib-ts#73 all remove the
`usage` error as unreachable. Four drivers referenced it and stopped compiling — `drivers/rust/driver.rs`
(`Error::Usage`, one source for both variants), `drivers/cs/Driver.cs`, `drivers/java/Driver.java`,
`drivers/zig/driver.zig` — treated exactly like c/cpp above, except that zig's `switch` is exhaustive over the
error set, so there the arm had to *go* rather than merely fall through. `drivers/python/driver.py`'s
`"SofaStateError": "usage"` is left alone: it is a different corelib concept and corelib-py has not moved.
Six of eleven corelibs now cannot produce the class; it stays in `oracle/canonical.md` while any can.

**The dart/java/ts "unbalanced sequence end" change is invisible to this harness by construction — it is
encode-side.** Three of the eight commits read "stop rejecting an unbalanced sequence end", which looks
verdict-relevant from the subject alone; the full suite showed 0 divergences and the report-only framing axis
(§5.2 stray-end, 14 vectors) was unchanged. The commit bodies explain why, and it is structural rather than
lucky: *"the **encoder** no longer rejects an unbalanced sequence end … Every other port writes the byte and
lets the decoder judge the bytes; only dart, java, ts and py refused it at encode time."* Crucible decodes and
re-encodes an already-decoded value, which is always balanced, so it never asks a corelib to *write* an
unbalanced sequence. This is the standing encoder-side gap in `docs/TODO.md` ("the pacemaker is decode-only"),
now with a concrete instance attached. Note corelib-py was named as the fourth hold-out and has not moved yet.

**One-hour pacemaker round after the second wave — 0 new signal.** 84.17 M execs at 23,373 exec/s (the
2026-07-25 round managed 38.55 M at 10.7k/s, so roughly double the coverage for the same wall clock), cov 621
/ ft 4434, 453 new units, **0 ASan/UBSan hits**, `corpus/crashes/` unchanged at 6 files that all pre-date the
round. Corpus 546 → 890. Differential + `oracle/cluster.py` over 890 inputs: 362 agree, 528 diverge → **10
root-cause clusters** (12 before, consistent with F-0028/F-0029/F-0032 having been resolved). Exactly one is a
hard `accept_value` split, and it was checked rather than assumed: cluster 7's representative is `00 ff 7f`,
**byte-identical** to `findings/F-0033-…/u8_over_16383.bin`, with F-0033's three camps intact (c/cpp-c-cpp
reject; cpp/cs/go/rust×2/zig mask to width; dart/java/py×2/ts keep the full value). The other nine are
`I`-vs-`R` verdict splits — the INVALID-vs-INCOMPLETE precedence hole — plus the 489-input java
`incomplete_value` soft cluster that also surfaces as the regression gate's four warnings; those nine were
mapped **by shape, not byte-verified** against their catalogued reproducers. **No new finding.**
`results/CLUSTERS.md` was *not* rewritten by this run and still holds the 2026-07-17 snapshot.

**The spec checkout is not bootstrapped — and reading it retired a carve-out and opened a spec PR.**
`scripts/bootstrap.sh` refreshes only its `CORELIBS` list plus `tools/sofabgen`; **`vendor/documentation` is
in neither**, so while eleven corelibs were pulled to same-day tips the spec sat at `0894035` (2026-07-19),
five commits behind `f512349` (2026-07-24). That is the one input the repo's own rules depend on most —
`CLAUDE.md` requires every `oracle/policy.yaml` entry to cite a clause, and sweep axes carry carve-outs worded
"until the upstream clause lands" — so a landed clause can sit unnoticed while the suite reports green. Two of
the five commits were exactly that: **documentation#25** (`c77f72a`, varint minimality §4.1) and
**documentation#27** (`2e5bc40`/`33f2259`, fp32 sNaN bit-exactness §6.5, which strengthens F-0031 — it now
requires bit-exactness at *every* fp32 position and on *every* decode surface, naming the double-only
languages). documentation#26, F-0033's hole, is still open.

**`sweep_varint` hardened: agreement-only → conformance-asserting (23 → 25 vectors).** §4.1 now mandates
accept-and-normalize for a non-minimal-but-≤64-bit varint, so the ground-rule-6 carve-out
(`expect="agree"`, filed as documentation#24) is retired: those vectors carry `expect="accept"` and the runner
asserts accept-vs-reject on them — a family that agreed on *reject* would have been green before and is a
finding now. §4.1 also sharpened the 64-bit bound into two **encoding-level** halves, and the axis gained the
case the old one structurally could not build: its `pads()` capped padding at `MAX64_BYTES = 10`, so an
**11-byte encoding of a representable value** (`5` padded, every surplus bit zero — `INVALID` anyway, because
the test is on the encoding) was unreachable, as was a **10-byte encoding whose tenth byte carries payload
above `0x01`** (bits at position ≥ 64, inside the byte-count limit). A decoder bounding by accumulated value
rather than byte count passes the old axis and fails both. All 13 conform. Sensitivity checked the same way as
the §7.3 × §7.4 work: flipping one non-minimal vector's expectation to `reject` produces three
`NONCONFORM … expected R, all 13 emit A` — the assertion is live, not decorative.

**documentation#28 opened — `UsageError` removed from CORELIB_PLAN §6.3.** Reading §6.3 surfaced a
spec-vs-implementation inversion: the table still lists `UsageError` ("a type mismatch on read"), but that case
is not an error at all any more — MESSAGE_SPEC §7.3 makes it a skip — and nine ports removed the code as
unreachable on 2026-07-25/26, corelib-cpp#54 going as far as renumbering rather than leave a hole. The spec was
the only place it still existed. The PR drops the row, moves its two surviving conditions (a scalar width that
is not 1/2/4/8, a nonexistent descriptor field type) into `InvalidArgument`, and states where a
type-mismatched read now lands. If it lands, the `usage` reject class can leave `oracle/canonical.md` too —
the reason it is still there is that this table still listed it.

---

# Decision log & deviations (moved from ARCHITECTURE.md)

These dated decisions, PLAN-deviations, and the first-finding narrative used to live
in `ARCHITECTURE.md`. Per the SSOT split (ARCHITECTURE describes only the current as-built state),
the *when/why* history belongs here with the rest of the chronological log; the
resulting *what-is* stays in ARCHITECTURE.

## Key decisions (decision log)

- **2026-08-18 — the Kotlin target lands as TWO drivers, because "multiplatform" is the
  thing worth testing.** sofabgen grew a `kotlin` backend (generator#340, its 11th) and
  `corelib-kotlin-mp` joined the family, so `drivers/kotlin/` was built and the roster went
  from fifteen rows to **seventeen**. The decision was how many rows, not whether to have any.
  A Kotlin Multiplatform library is one `commonMain` codec compiled for several platforms;
  registering only `jvm` would have tested it as "a second Java port" and left the entire
  reason the library exists — that the same source produces the same bytes on unlike
  runtimes — outside the harness. The little-endian word access is an `expect`/`actual`
  (byte-array `VarHandle`s on the JVM, indexed shifts through LLVM on Kotlin/Native), so the
  two legs are genuinely different machine code over one design: the `drivers/rust/`
  situation (one `driver.rs`, two corelibs) one level up, and the same answer — one source,
  two roster rows, and any divergence between them a bug by construction. **What that cost,
  concretely:** exactly one file per target, the IO shim (`io_jvm.kt` / `io_native.kt`),
  because common Kotlin has no API for the environment, for binary stdin or for stdout and
  nothing else in a replay driver is platform-bound. The verdict mapping, the chunking, the
  three encode surfaces and the materialized walk are shared verbatim.
  **Two build decisions worth recording.** (1) The *corelib* is built by its own Gradle build
  (`jvmJar` / `linuxX64MainKlibrary`), never by hand-compiling its sources with `kotlinc`,
  which was the tempting shortcut: `build.gradle.kts` pins the JVM target, `-jvm-default=no-compatibility`
  and the native target list, and a driver linked against a differently-compiled corelib is
  not testing the artifact the project ships. The *driver* is compiled directly with
  `kotlinc`/`kotlinc-native`, for the reason `drivers/java/build.sh` calls `javac` — a
  driver is a handful of files against a built library and should not carry a build system.
  (2) `kotlinc-native` is **not** in the standalone `kotlinc` (its `bin/` is jvm/js/wasm
  only); it lives in the separate Kotlin/Native distribution, which Gradle will provision on
  demand. The image now carries it — and, separately, warms the LLVM + sysroot dependencies
  it fetches *lazily on first compile* by building a hello-world — because otherwise the
  first CI gate to touch the native leg downloads ~2 GB mid-run.
  **The materialized walker is generated, not reflected**, joining the rust/cpp/zig/dart camp
  rather than java's. Kotlin has property reflection only on the JVM (`kotlin-reflect`), so
  reflecting would have meant a second walker for the native leg — the one thing having a
  shared driver is for.
  **Validation (PLAN §13.6), all green on the first run, no divergence anywhere:** seeds 6,
  structured 111, conformance 8, regression 239, union 11 and all four limit dimensions ×
  17 drivers; the materialized oracle 111 × 17 with the C anchor still 0/111 against the
  reference; every sweep axis on both the probe and the union schema; the encode gate 111 ×
  9 configs on both legs; chunk invariance 6 × 311 chunkings on seeds and 239 × 6 on the
  regression corpus, `SOFAB_CHUNK_SCRUB` included (nothing borrows from a fed chunk). Then
  the real test for a new implementation — the **19157-input fuzzed corpus**, clustered
  against `results/known-clusters.txt`: 8898 agree, 10259 diverge into **one** root-cause
  camp, the known benign `incomplete_value` split, with both Kotlin legs **inside** the
  existing camp. No new camp. That last point is the finding of the day and it is a
  negative one: a brand-new independent implementation, dropped into a corpus grown by
  fuzzing eleven others, produced not one novel disagreement.
  **The one behaviour it did change** is a soft axis: on `INCOMPLETE` the Kotlin ports hand
  back the partial value they had already read, as `java` does, so the `incomplete_value`
  camp is now three drivers wide rather than one. Both names were written into the baseline
  row — not required (cluster.py matches a row on the drivers it names), but a row that
  under-describes its own camp produces a per-run note nobody can act on, and recording them
  arms the check that matters: a Kotlin leg *leaving* that camp now reads as NEW.
  **Not done, and deliberately:** the `js` and `linuxArm64` legs (docs/TODO.md). The JS one
  is the interesting remainder — Kotlin/JS has neither a native 64-bit integer nor an fp32
  value type, the shape that has produced findings in every other double-only port.

- **2026-08-18 — the image's JVM is Temurin 21, and the Kotlin toolchain rides on it.**
  `.devcontainer/Dockerfile` gained the toolchain for **corelib-kotlin-mp**, the new Kotlin
  Multiplatform corelib: Gradle 8.14.5, `kotlinc` 2.4.10 and `KONAN_DATA_DIR`. The part worth
  logging is not the additions but the JDK swap they forced. That repo is built by Gradle
  (its wrapper pins **8.14.5**), and Gradle 8.x **refuses to start** on the JDK the image had —
  Ubuntu 26.04's `default-jdk` is **JDK 25**. Two ways out: a second JDK used only by Gradle,
  or one JDK for the whole image. **One JDK, and it is Temurin 21** — the LTS corelib-kotlin-mp's
  own devcontainer and CI leg use. A side JDK would have to be selected by every entry point,
  and the canonical one is `./gradlew`, which reads `JAVA_HOME`/`PATH` like everything else: the
  "only for Gradle" split would have been one env var away from silently building on 25 again.
  Making it image-wide costs nothing measurable on the other side — corelib-java compiles to
  `release 17`, so `drivers/java/` cannot tell 25 from 21, and **Jazzer**, the fuzzing framework
  both JVM drivers share, tracks the LTS line rather than the newest release. One trap found
  while verifying: the Temurin package does **not** win `update-alternatives` against the distro
  JDK, so `/usr/bin/java` still reports 25 and only the explicit `JAVA_HOME`/`PATH` (at
  `/opt/java-current`, the arch-suffix symlink) decides what a build actually gets — a version
  check that reads `java -version` from a login shell without that PATH would report the wrong
  answer. `kotlinc` is installed next to Gradle for the same reason `drivers/java/build.sh` calls
  `javac` directly: Gradle builds the corelib, a driver is a couple of files compiled against its
  jar and should not carry a Gradle project of its own. Both versions are pinned to what that repo
  declares (wrapper version, `kotlin("multiplatform")` version) — a driver compiled by a newer
  `kotlinc` than the corelib fails on metadata version, which reads like a corelib bug and is not
  one. **Verified by running it, not by reading it:** the Dockerfile's steps were executed on the
  same `ubuntu:26.04` base and `./gradlew build` on corelib-kotlin-mp@main went green across all
  three legs it configures on Linux — JVM, JS on Node, and Kotlin/Native `linuxX64` (which pulls
  its own ~2 GB LLVM into `KONAN_DATA_DIR` on first use, which is why that cache is pinned out of
  the mounted workspace). **No Kotlin driver yet, and it cannot exist today**: `sofabgen --lang`
  offers `c|cpp|csharp|dart|docs|go|java|python|rust|typescript|zig` — there is no `kotlin`
  backend, so the roster, `drivers/roster` and the gates are untouched by this change.

- **2026-07-28 — `count` is a capacity: the spec contradiction I found, and the suite
  re-pointed at the answer.** The static audit against the POC branch surfaced that
  `oracle/materialized.md` and §5.1 disagreed about a `count: N` wrapper's length. Tracing it
  showed the disagreement was *inside the spec family*: `sofabuffers-schema-v1.json` has always
  defined `count` as *"Capacity (maximum element count) … the wire may carry 0 .. count
  elements"*, while MESSAGE_SPEC §3 declared a `count: N` array "fixed-length with exactly N
  logical elements" and compensated with trim-on-encode / fill-on-decode. The owner confirmed
  capacity as the intent; **documentation#31** (merged into #29 as `ad8c9d0`) rewrites §2/§3/§5.1
  around one idea — *the wire carries the length, and nothing that carries it may be elided*:
  the compact form's `M` **is** the length (no trim, no fill), a wrapper's length is *highest
  present id + 1* whether or not a `count` is declared, and one sparse rule covers both element
  kinds (interior default → id gap; **last** element always written, as an empty frame for a
  sequence element). Crucible was re-pointed the same day, deliberately **ahead of the corelibs
  and the generator**, so the suite can measure their convergence instead of ratifying whatever
  they happen to do: `gen.py` (leaf + struct wrappers, `_leaf_elements`), `materialize.py` (no
  padding anywhere), 9 new `cap_*` value vectors, the `b_*` conformance pair inverted (the two
  array forms are now *different values*, each round-tripping to itself) plus three `e_wrapper_*`
  vectors, and `sweep_empty_frame`'s element expectations. **The affected gates are expected red
  until the family follows** — that is the point, and `corpus/conformance/README.md` says so.
  Two consequences worth their own note: **F-0010's shipped resolution is superseded** (the
  `_trim_tail`/`_pad_to` pair of generator#136 / sofabgen 0.17.2 must be rolled back), and
  **F-0036 inverted** — keeping a trailing all-default element is now correct, so the 12
  implementations that keep it are right and `c` alone is wrong (corelib-c-cpp's
  `_field_is_default` elision over-reaching from §2 fields into array elements); generator#248
  was filed against the wrong side and is corrected in-thread. `engine/structured/audit_canonical.py`
  joins the repo as the static property checker that found the original contradiction — it
  re-derives canonicality from the bytes rather than from `gen.py`, so it can catch a reference
  encoder that is itself wrong, and it carries a negative control (an interior empty element is
  reported, a gap and a last-index empty are not).
- **2026-07-27 — POC spec audit: the suite retargeted to `omit-all-default-sequences` §2,
  and WP-05 completed.** The POC spec inverted §2's sequence rule (an all-default
  sequence-typed *field* is omitted; an empty frame there is non-canonical, accepted,
  normalized away; the all-default message is zero bytes) and made the empty frame's
  meaning position-dependent (array wrapper = explicit empty; struct/union field =
  absence; array *element* = present, counted). Coverage added against each rule:
  `gen.py`'s reference encoder is POC-canonical (it framed unconditionally — the old
  §2; `000_00_defaults.bin` is now the empty byte string; corpora regenerated, three
  wire-duplicate vectors retired: `arr_empty`, union `u16_zero`/`text_empty`), a new
  **blocking sweep axis `sweep_empty_frame.py`** enumerates the §2 denotations at every
  sequence position (empty frame / frame-only→0-byte re-encode / §7.4 empty-merge /
  default-element-only wrappers / zero-count compact arrays / a frame between real
  fields, plus the union §4.2 identity-loss corners in the union pass), and
  `corpus/conformance` gained the byte-exact pairs (`a_ctl_omitted`, `d_empty_frame_only`)
  with its README rewritten to the POC meaning (the `a` vector's bytes are unchanged;
  its assertion flipped with the spec). **WP-05 landed**: F-0030's fix is in the poc
  corelib-c-cpp, so `struct_array` (id 202) joined `probe` — the `struct_wrapper` walk
  in all 9 driver walkers + the reference, new positions in the ONE position model, 8
  `sw_*` value vectors, and the three sequence-ELEMENT vectors (interior empty frame
  kept; trailing trimmed; interior gap restored) that §2's most dangerous rule (element
  presence carries length) had no coverage for. A dormant policy carve-out
  (`bounded-lazy-seq-depth-noncanonical-frames`, CORELIB_PLAN §6) records the legal
  bounded-hold-back divergence before anyone trips it (`SOFAB_LAZY_SEQ_DEPTH` = 8 vs
  `probe`'s depth 3). Deferred with corrected analysis in `TODO.md`: WP-08(c) needs a
  *dynamic* defaulted array (probe-dyn, not `struct_array` — a fixed-count array has no
  empty value), the §5.1 dynamic trailing-element rule likewise, and a lazy-depth sweep
  needs a deeper schema.
  **The new element-position coverage found three real POC-family defects on its first
  run** — **F-0035** (10 backends append struct-array elements id-blind, corrupting the
  decoded value on id gaps/reopens; the generated leaf-element path places by id in the
  same file), **F-0036** (12 of 13 never trim a trailing all-default sequence element on
  re-encode, §3/§5.1; only `c` normalizes via its F-0030 fix), **F-0037** (the generated
  C++ decode leaves a phantom default element after a §7.3 mistyped-skip inside the
  wrapper; once F-0036 lands this is only visible to the materialized oracle) — all
  three codegen (G-0020/21/22), minimal reproducers + controls in `findings/`, the
  affected sweep cells carved out per the F-0034 pattern with the finding id at each
  carve. One Crucible-side fix fell out: the **C materialize walker** projected a
  struct wrapper at its fixed capacity (5 all-default objects) where the family
  reports container length — `md_slot_empty` in `drivers/c/driver.c` now recurses
  into SEQUENCE slots (mirroring the corelib's `_field_is_default`), and the
  materialized gate is green at 97×13 with the C anchor at 0/97.
- **2026-07-27 — the vendored family follows *this checkout's branch*, not `main`.**
  The `omit-all-default-sequences` change lands family-wide on a same-named branch in
  every corelib and in the generator before it lands on `main` (spec side:
  `documentation@spec/omit-all-default-sequences`). Comparing Crucible's branch against
  `main` corelibs would measure the transition, not the family, so `scripts/bootstrap.sh`
  now resolves a **`FAMILY_BRANCH`** — defaulting to Crucible's own branch
  (`GITHUB_HEAD_REF`/`GITHUB_REF_NAME` first, since Actions checks out detached) — and
  fetches every corelib and the generator to it, falling back to `main` per repo,
  announced, when a repo lacks it. On `main` behaviour is unchanged, so the gates keep
  their conformance meaning. Two supporting rules: each corelib is moved with `checkout
  -B <ref>` so `vendor/<lib>` never *names* a branch other than the one it holds, and on
  a non-`main` branch the **release fallback is suppressed** — the generator publishes
  its `sofabgen-<os>-<arch>` artifacts on `main` only, so bootstrap builds the branch
  from source (Go) instead of silently pairing `main` codegen with branch corelibs, a mix
  whose divergences would all be artifacts of the mix. First run: 11 corelibs at the poc
  tips, sofabgen built from generator `d694117`.
- **2026-07-27 — a cached venv is a stale corelib: `drivers/python/build.sh` reinstalls
  corelib-py when the vendored source moves.** The venv was created behind an `if [ ! -x
  venv/bin/python ]` guard, and `pip install <path>` is a *copy*, so the Python drivers
  kept testing whichever corelib-py was vendored when the venv was first built. The
  branch switch exposed it: both Python drivers rejected all 6 seeds
  (`Encoder has no attribute write_sequence_begin_lazy` — poc codegen against a
  pre-poc corelib-py), i.e. 12 "divergences" that were a stale build, not a family
  disagreement. This is the same trap the 2026-07-15 bump hit and cleared by hand with
  `rm -rf drivers/python/build/venv`. The install is now stamped and refreshed when
  `src/`, `pyproject.toml`, or `setup.py` is newer — the rule the Java driver already
  applied to its jar. Every other driver regenerates and rebuilds per run.
- **2026-07-22 — `SOFABGEN.md` moved `docs/` → `results/`.** The G-00NN codegen-defect
  log is the generator-side sibling of `results/FINDINGS.md` (corelib bugs); Crucible's
  triage splits every finding into exactly those two catalogs by owning repo, so they now
  live together under `results/` (the "what the fuzzer surfaced" tree), leaving `docs/` for
  harness design/plan/status. All references rewritten in the same change (README, CLAUDE.md
  incl. the triage table, ARCHITECTURE/STATUS/TODO, FINDINGS, and the `findings/*/NOTES.md`
  that cite G-numbers).
- **2026-07-18 — drivers build with strict UTF-8 ON (F-0004 / crucible#55).** The
  fuzzer runs the §8 `SOFAB_STRICT_UTF8` check ON so an invalid-UTF-8 `string` is
  rejected family-uniformly. Most drivers are strict by default (go/zig/cpp default
  ON; py/ts/java/cs/rs Unicode types always strict); the **C corelib defaults OFF**
  for footprint, so the two corelib-c-cpp-based drivers opt in: `drivers/c/build.sh`
  and `drivers/cpp/build.sh` (`c-cpp`) add `-DSOFAB_ENABLE_STRICT_UTF8` and compile
  `corelib-c-cpp/src/utf8.c` (defines `sofab_utf8_valid`). The **zig** driver builds
  the corelib as a bare module with `zig build-exe` (no `build.zig`), so it
  synthesizes the `build_options` module corelib-zig's `utf8.zig` imports
  (`strict_utf8 = true`). Seeds: `engine/structured/utf8_seeds.py`.
- **Separate repo, arena-cloned structure.** Instrumented (sanitizer+coverage)
  vs arena's optimized builds; opposite configs → own repo. See PLAN §2, §11.
- **One coverage pacemaker (C), N differential oracles.** PLAN §3.
- **Purpose-built driver ABI, not the generator CLI.** Persistent + canonical
  diff form, not process-per-input JSON. PLAN §7.
- **The oracle is disagreement, not the crash.** PLAN §1, §6.
- **Name:** `crucible` (`corelib-*` is reserved).
- **2026-07-08 — comparator has no driver registry.** Drivers are passed to
  `comparator.py` as `name:path`; adding a language needs no central edit, only a
  `--driver` flag in `run.sh` (mirrors arena's "impls discovered from output").
- **2026-07-08 — bring up on a minimal schema, not full-scale.** Fastest path to
  a proven loop, canonical form, and comparator. See Deviation 2026-07-08a.
- **2026-07-08 — Rust: capture the corelib's verdict, not the generated API's.**
  The generated Rust `decode` was infallible; testing it verbatim would make Rust
  ACCEPT everything and flood the comparator with codegen-artifact divergences.
  The driver originally read the corelib's true `feed` result via a two-pass
  (null-visitor verdict + `decode` value), isolating wire semantics from the
  codegen's error-handling gap (results/FINDINGS.md G-0001). **Superseded
  2026-07-14 (crucible#10):** G-0001 is fixed — the driver is now single-pass on
  the fallible `try_decode`, which surfaces the verdict directly *and* runs the
  real generated per-field checks the null-visitor pass had skipped (e.g. the
  over-count-array check; F-0003 / generator#100 — **fixed in sofabgen 0.16.1**,
  re-verified 2026-07-15: clean over-count array → rust `R`).
- **2026-07-08 — generated-code weaknesses go to results/FINDINGS.md.** Building the
  Rust drivers surfaced four (G-0001 infallible decode; G-0002 std/no-std invalid
  UTF-8; G-0003 std/no-std chunked strings; G-0004 no-std silent capacity drop);
  the C++ drivers a fifth (G-0005 infallible C++ decode). Crucible tests corelibs,
  but codegen ships to users, so codegen defects are tracked as generator changes,
  not worked around silently. (Python's generated `decode` *raises* — the
  fallible model G-0001/G-0005 propose for Rust/C++.)
- **2026-07-08 — comparator is crash-isolating.** A driver that dies mid-stream
  (fewer output lines than inputs) is reported as `[CRASH] driver X on input N`
  and the run continues comparing the survivors, instead of aborting the whole
  differential. Necessary once the pacemaker feeds adversarial inputs — a
  crashing implementation (F-0003) is itself a finding, not a harness failure.
- **2026-07-15 — comparator is hang-isolating (per-driver timeout).** Companion to
  crash isolation: a per-driver wall-clock budget (`--timeout`, default
  `max(30s, 0.25s × corpus size)`; `TIMEOUT=` env through `run.sh`/`run-limits.sh`).
  `run_driver` sends the driver's stdout/stderr to temp files (not pipes) so that on
  a `subprocess` timeout — which on POSIX does *not* carry the killed process's
  partial output — the flushed lines are still recovered; the culprit is the input
  at index `len(lines)`, reported `[TIMEOUT] driver X hung … culprit ≈ input N`.
  `cluster.py` recovers past it exactly like a crash. A driver that takes unbounded
  time on a small malformed input is a **DoS finding**, not a wedged run (the
  gap the structure-aware mutator surfaced: maxed array counts / deep nesting made
  the replay loop crawl). Precision note: exact for flush-per-line drivers; a
  slurp-then-emit driver (ts) yields 0 partial lines, so it reports "hung, produced
  0/N" without a precise index — bisection to localize those is a follow-up.
- **2026-07-08 — canonical form v1: round-trip re-encoding.** Replaced the v0
  per-field text form with `A <hex(encode(decode(input)))>`. Reason: the full-scale
  message (arrays, nested structs, unions) makes per-field walking in 12 languages
  intractable and error-prone; re-encoding the decoded value is schema-agnostic
  (drivers reference no fields) and identical across the family because the
  encoders are sparse-canonical (the arena reference-wire invariant). Also gives
  the round-trip oracle for free. Tradeoff (benign masking of encode-equivalent
  differences) recorded in `oracle/canonical.md`. This is what surfaced F-0002.
- **2026-07-13 — canonical form v2: three-valued verdict (`A`/`I`/`R`).** Added a
  third verdict line `I` (INCOMPLETE) alongside `A`/`R`, tracking the finish-less
  MESSAGE_SPEC §7 decode model (documentation PR #12). Truncated input is
  INCOMPLETE — a distinct, non-error outcome — not accept and not reject. Touched
  the canonical-form triad together (the CLAUDE.md invariant): the grammar +
  three-verdict table in `oracle/canonical.md`, the `parse()`/compare logic in
  `oracle/comparator.py` (new `incomplete_value` axis, soft), and the driver
  contract in `drivers/common/CONTRACT.md`. `policy.yaml` gains
  `incomplete_value: soft` and resolves the PLAN §8 truncated-input question
  (SPECIFIED as INCOMPLETE). Drivers emit `I` only once their corelib exposes the
  state (generator#86 + per-corelib issues); until then F-0001 stays red — the
  correct signal. Verification tracked in crucible#8. See Deviation 2026-07-13a.
- **2026-07-08 — Python: build the Cython extension per interpreter.** The
  prebuilt `_speedups.so` is version-specific; a mismatched CPython silently falls
  back to pure, so "cython" mode would be a false label. build.sh compiles the
  extension for the venv's interpreter and asserts `sofab.IMPL` matches the
  requested mode.
- **2026-07-16 — the regression corpus admits an input only when it is green *for
  the reason the finding is about*.** The tempting rule is "a finding is fixed →
  its reproducer joins the gate." That is wrong here, because several reproducers
  are raw fuzzer inputs that trip **two** axes: F-0003's `array_overflow.bin` is
  over-count *and* truncated, F-0008's `hang_min.bin` is over-index *and*
  truncated. Both findings are fixed, yet both inputs still split the family on the
  *open* INVALID-vs-INCOMPLETE precedence hole (documentation#15). Admitting them
  would force a choice between a red gate and a policy exception that mutes a real
  open divergence. So a contaminated reproducer stays in `findings/` and the gate
  gets a **clean isolate** (`engine/structured/isolates.py`) testing the one axis —
  the F-0004 lesson ("characterize with a minimal isolate, not a raw fuzzer input")
  applied to the gate. Corollary: **never weaken the gate to admit an input.** The
  exclusions and their reasons are listed in `corpus/regression/README.md`, so an
  excluded reproducer is visibly deferred rather than silently forgotten.

## Deviations from PLAN

### 2026-07-23d — float bit-pattern specials + integer gaps in the value corpus (WP-06)
- **PLAN says:** the cross-encode + materialized oracles run valid, value-rich messages so encoders and
  decoders are cross-checked on the value space wire-mutation misses (PLAN §6).
- **Change (docs/improvements.md WP-06):** `gen.py` gained **raw-byte fp support** (`fp32`/`fp64` accept
  bytes; `f32b`/`f64b` pin an exact 32/64-bit pattern — a Python float round-trip would canonicalize a NaN)
  and vectors for the previously-missing value corners: min/max **subnormal** f32+f64, **quiet-payload**
  NaN, **negative** NaN, **fp64 sNaN**, explicit **+0.0**, and unsigned **mid** values. `materialize.py`
  handles raw-byte fp (the element-access oracle already compares floats by raw bits). `gen.py` now clears
  stale `*.bin` before regenerating (vector indices shift as the set grows, and the committed corpus is
  replayed with `REGEN=0`). Corpus 75 → **90** vectors; cross-encode + materialized green (90×13 each).
- **F-0031 carved out:** an fp32 *signaling* NaN (`0x7F800001`) is quieted to `0x7FC00001` by
  `py-cython`/`typescript`/`dart` (double-backed fp32) where the other 10 (incl. `py-pure`) preserve it —
  §4.6 requires bit-for-bit, no normalization. Filed corelib-py#49 / corelib-ts#66 / corelib-dart#15; the
  `f32_snan` vector is held out of the green gate (`findings/F-0031`) until fixed.


### 2026-07-23c — union value space cross-encoded (WP-02 Part A)
- **PLAN says:** the cross-encode oracle (PLAN §6) runs valid, value-rich messages through the
  round-trip + decode-agreement oracle; `schema/` is the single source of the fuzzed message.
- **Change (docs/improvements.md WP-02 Part A):** `gen.py` gained `encode_union` + `union_vectors`
  (18 value-rich union vectors — each member at boundary values, `default_id`, tag+member+trailer
  combos) written to `corpus/structured-union/` via `gen.py --union`. `scripts/cross-encode.sh` runs a
  second **union pass** over `schema/probe-union.sofab.yaml` (rebuild the roster → probe-union →
  differential → restore probe binaries, the SCHEMA-switch discipline), gated by `replay.yml` (which runs
  `cross-encode.sh`). **18 × 13 → 0 divergences** — the union value space round-trips identically; blocking.
- **Part B deferred:** the union *materialized* (element-access) oracle is a scoped follow-up — the C anchor
  materializes a union out-of-the-box (form `{opt_id:value}` for every member), but the 6 runtime walkers
  (go/py×2/java/ts/cs) and 6 generated walkers (rust×2/cpp/cpp-c-cpp/zig/dart) plus `materialize.py` need
  `union`-node support (a ~12-walker sub-project). `oracle/materialized.md` gets the union form then.


### 2026-07-23b — harness hygiene: one position model, schema-derived bounds (WP-11)
- **PLAN says:** `schema/` is the single source of the fuzzed message; the sweep family
  enumerates a rule across every position of it.
- **Change (docs/improvements.md WP-11):** removes three silent-desync risks in the
  sweep harness — no coverage change beyond one gap closed:
  - **One position model.** `wiretype_sweep.py` carried its own parallel position list
    (29 entries, including the wrapper-**element** positions the shared
    `sweep_positions.POSITIONS` lacked — so wrapper elements were swept for §7.3 but not
    §4.6). The wrapper-element positions (`welem_str`/`welem_blob`) now live in
    `sweep_positions.POSITIONS` (27→29), and `wiretype_sweep` consumes it via a new
    `CAT_TO_CONSTRUCT` map. A schema change is mirrored **once**. Consequence:
    reserved-subtype (§4.6) now also sweeps the wrapper elements — its vector count rose
    110→**118** (+2 positions × 4 reserved subtypes), a **gap closed**; wiretype stays 319,
    every other axis unchanged (no count dropped — the WP-11 hard-fail guard).
  - **Schema-derived bounds.** `sweep_positions` read `count`/`maxlen` from bare literals
    (`5`/`64`/`32`/`4`); they now come from `_BOUNDS`, read from `schema/probe.sofab.yaml`
    (the single source). `materialize.py`'s `ARR_COUNT = 5` is now derived from the schema
    descriptor with a uniform-count assertion (fails loudly on a non-uniform schema
    instead of silently mis-padding). Committed `oracle/materialized-schema.json` unchanged.
  - **`STRUCT_CHILDREN`** for the `arrays` (id 100) scope now lists all eight numeric
    arrays (was two); the §7.4 merge-vs-replace test still samples the first two (two
    distinct child ids suffice to distinguish merge from replace — documented, not left
    ambiguous), the rest available for wider reopen tests.
  - **Doc drift:** the "all 12"/"12 drivers" mentions across `engine/structured/*.py`
    (13 since Dart) are swept.
- **Verified:** all six blocking sweep axes green post-refactor (reserved-subtype's +8
  wrapper-element vectors reject uniformly); emit counts identical or higher than before;
  derived bounds byte-match the old literals. Lands **before** WP-05's schema growth so
  the new composite-array field enters one position model, not two.

### 2026-07-23a — framing & format-ceiling sweep axis added (WP-04, report-only)
- **PLAN says:** the sweep family (PLAN §6) enumerates each normative rule across every
  schema position; a divergence is a finding.
- **Change (docs/improvements.md WP-04):** a seventh axis
  `engine/structured/sweep_framing.py` covering two malformation classes with no
  dedicated coverage — stray/unbalanced `sequence-end` (§5.2; `sweep_truncation` only
  emits *open* sequences) and the format ceilings ID_MAX / FIXLEN_MAX / ARRAY_MAX /
  MAX_DEPTH (§6.2). Over-ceiling values sit at **unknown field ids** and use **2³¹**
  (over the ceiling on every profile), and declare a huge size with **no payload** so a
  conformant decoder rejects at the header word and never allocates (the F-0013
  amplification discipline). Registered via `scripts/sweep.sh` **report-only** (the axis
  is not green — see below); `gen.varint`/`gen.py` primitives only, hand-built vectors.
- **Report-only, not blocking:** the axis found two divergences (ground rule 4 keeps a
  non-green axis report-only until every divergence is a catalogued finding):
  - **F-0028** — `cpp` + `dart` decoders accept a field id > ID_MAX (skip it) where 11
    reject; both check ID_MAX only on encode. → corelib-cpp#47 + corelib-dart#14.
  - **F-0029** — `typescript`'s `cursor` decode path reports INCOMPLETE for nesting past
    MAX_DEPTH (its `fast.ts`/`state.ts` paths enforce it; `cursor.ts` does not).
    → corelib-ts#65.
  Both corelib (format ceilings are schema-independent wire checks), not codegen. The
  stray-end, FIXLEN_MAX and ARRAY_MAX vectors are green across all 13. Promote the axis
  to blocking + gate the reproducers once the findings resolve (the F-0025/F-0026 arc).

### 2026-07-22d — non-minimal varint sweep axis added (WP-03; sweep gate 6→7 axes)
- **PLAN says:** the sweep family (PLAN §6) enumerates each normative rule across every
  schema position; a divergence is a finding, a spec-silent case is a spec hole (§8).
- **Change (docs/improvements.md WP-03):** a seventh sweep axis
  `engine/structured/sweep_varint.py` (§2 varint canonicality). A varint admits
  non-minimal forms (redundant continuation bytes adding zero high bits); `gen.varint`
  emits only minimal ones, so no corpus reached this class (F-0016 covered only the
  >64-bit overflow). The axis places a non-minimal varint at every varint **role**
  (field-id header, fixlen length word, array count, array element, and inside a skipped
  field) with minimal-accept controls and an overflow-reject contrast. Registered in
  `sweep_run.py` `AXES`, blocking in `scripts/sweep.sh`, gated by `replay.yml` (which runs
  `sweep.sh`). `gen.varint` is left untouched — it is the canonical reference encoder;
  the non-minimal forms are hand-built in the axis.
- **Blocking but agreement-only:** the spec is **silent** on a non-minimal-but-≤64-bit
  varint (CORELIB_PLAN §4.1 guards only overflow; MESSAGE_SPEC §2 constrains the encoder,
  not the decoder). Per ground rule 6 the 18 non-minimal vectors carry `expect="agree"` —
  the runner asserts only that all 13 agree (and, for free, that the round-trip normalizes
  them to the one canonical form), **not** accept-vs-reject conformance — until a clause
  lands. Filed [documentation#24](https://github.com/sofa-buffers/documentation/issues/24)
  proposing the observed consensus (accept + normalize; reject
  overflow). On adoption the vectors tighten to `expect="accept"` and the axis becomes a
  conformance gate.
- **Result:** green — all 13 accept every non-minimal varint and re-encode identically to
  the minimal canonical form; all 13 reject the overflow. 23 vectors, 0 divergences. No
  finding.

### 2026-07-22c — union pulled under the structural sweeps (WP-01)
- **PLAN says:** the sweep family (PLAN §6) enumerates each normative rule across every
  position of the fuzzed message; `schema/` is the single source of the fuzzed message.
  Union coverage was a separate differential suite (`run-union.sh`) over 11 static seeds.
- **Change (docs/improvements.md WP-01):** the `union` wire feature — previously invisible
  to the generated pipeline (`engine/structured/schema.py` raised `ValueError` on `union`) —
  is now swept. `schema.py` learned the `union` kind; `sweep_positions.UNION_POSITIONS` is
  **derived from that descriptor** (not a second hand-maintained position literal); five axes
  (wiretype §7.3, repeated-id §7.4, over-bound §7.1, reserved-subtype §4.6, truncation §7)
  gained an `emit_union` pass; `sweep_run.py` gained `--union`; `scripts/sweep.sh` runs a
  **report-only** union pass that rebuilds the 13 drivers to `probe-union`, runs the axes, and
  rebuilds back to `probe` (the SCHEMA-switch discipline, so binaries are never left mixed).
- **Why a second schema, not folded into `probe`:** `probe` is byte-canonical and stable;
  a union member selected by id does not fit the fixed-shape `probe` cleanly, so the union
  lives in its own `probe-union` schema (the same reasoning `run-union.sh` already used). The
  sweep now parameterizes the position model *by schema* to reach it — a step toward WP-11's
  one-position-model goal, taken here rather than adding a third parallel literal.
- **Report-only, not blocking:** ground rule 4 (a new axis is report-only until green or every
  divergence is catalogued). 4 of 5 axes are green over 13; the wiretype pass surfaced
  **F-0027** (`rust-nostd` cannot §7.3-skip an array/fp64 field `probe-union` never declares —
  sofabgen provisions the no-std corelib's cargo features from the schema's *used* wire types).
  Primary attribution **generator (G-0017)**, corelib-rs-no-std implicated. The pass is not
  promoted to blocking and its vectors are not in `corpus/regression/` until the fix lands.
- **Result:** 130 union vectors; `probe` sweeps unchanged (still six blocking axes, green).
  `replay.yml` unchanged (the union pass is report-only, wired only into `sweep.sh`).

### 2026-07-22b — Dart added as the 11th corelib / 13th driver (roster 12→13)
- **PLAN says:** `drivers/` lists c/rust/go/java/python + cpp/cs/ts/zig (PLAN §11);
  onboarding a new language follows the §13 checklist.
- **Change:** `drivers/dart/` added (crucible#77 / generator#211, sofabgen's 10th
  language target). Roster is now **13 drivers / 11 corelibs**. Registered in every
  suite: `run.sh` (seeds/regression/cross-encode/union), `run-limits.sh` (heap
  roster), `engine/structured/sweep_run.py` (structural sweep), `materialize.sh`
  (element-access). No PLAN revision — this is the §13 checklist executed; PLAN's
  "N drivers" abstraction is unchanged.
- **Why it slots in cleanly:** the schema-agnostic round-trip form means the replay
  driver needs zero per-field code; the generated `Probe.tryDecode → DecodeStatus`
  maps 1:1 to `A`/`I`/`R`/`L`. Only the materialized oracle needs schema knowledge,
  supplied by a build-time-generated walker (AOT Dart has no `dart:mirrors`).
- **AOT, never JIT** — the suite runs the native `dart compile exe` binary, not
  `dart run`/VM (operator constraint).
- **CI:** the gates invoke the scripts (which carry Dart), so **no per-gate edit**;
  the CI image already installs the Dart SDK (`.devcontainer/Dockerfile`), so it only
  needs the standing one-time `image.yml` rebuild to carry it into `replay`/`nightly`.
- **Result:** all suites green — seeds 6×13, regression 73×13, cross-encode 75×13,
  union 11×13, limit mode (arr/str/blb) 10-heap-driver roster, structural sweep
  (5 blocking axes), materialized 75×13. No
  Dart-attributable finding. (One Crucible-side walker bug found+fixed during
  Stage 4; one toolchain-bump side-result: F-0025 now resolved on the CI build.)

### 2026-07-22a — bootstrap installs the latest sofabgen *CI build*, not the latest *release*
- **PLAN/prior as-built:** `scripts/bootstrap.sh` installed the latest published
  sofabgen **release** binary (checksum-verified) — see the `bootstrap.sh` row above
  as it was before this entry.
- **Change:** bootstrap now installs the binary the generator's `ci.yml` attaches to
  its latest **green run on `main`** (still sha256-verified, via the `.sha256` shipped
  in the same artifact). The tagged-release path is preserved but demoted to an
  explicit opt-in (`SOFABGEN_VERSION=vX.Y.Z`); it is also the **loud fallback** when no
  cross-repo token is present or the artifact is missing, so the tree never wedges and
  every run says which build it used.
- **Why:** the release cadence lagged behind merged generator work. The trigger was
  **Dart** (crucible#77): `corelib-dart` + the `dart` backend (generator#211) landed on
  generator `main` and CI began attaching a `dart`-capable `sofabgen` (target list now
  `…|dart|…`) and a `generated-dart` artifact — but no *release* carried it yet. Pulling
  the CI build lets Crucible exercise the newest family members as they merge, which is
  the whole point of a conformance fuzzer, without pinning to an *unmerged* PR (rejected
  — that would violate the "never lie about what it compiled" invariant).
- **Cost / caveat:** workflow-run artifacts are not anonymously downloadable, so CI needs
  a PAT secret (`SOFABGEN_TOKEN`, `actions:read` on `sofa-buffers/generator`) — wired into
  `replay.yml`/`nightly.yml`; absent it, CI degrades loudly to the latest release. CI
  builds carry a pseudo-version (`0.0.0-<ts>-<sha>`) rather than a semver tag.

### 2026-07-08a — Phase 1 used a minimal `probe` schema (RESOLVED in Phase 3)
- **PLAN says:** the fuzzed message is the "full scale" message (every width,
  arrays, nested structs, unions, unicode) — PLAN §13/§14.
- **Phase 1–2:** shipped a 4-field `probe` (u32/i32/fp32/string) to prove the
  loop, driver ABI, canonical form, and comparator without the full canonical-form
  surface area.
- **Resolved (Phase 3):** `schema/probe.sofab.yaml` is now the full-scale message
  (8 scalar widths, fp32/fp64, string, blob, 8 numeric arrays, nested fp arrays,
  string array). The switch to the round-trip canonical form (decision
  2026-07-08) made this a **schema+seeds-only change with zero driver edits** —
  the drivers reference no fields. Loop green across all 12 drivers on 6
  full-scale seeds. Kept the message key `probe` so generated type names are
  stable. Unions are the one full-scale feature not in this message (the family's
  full-scale example has none) — **covered separately** via
  `schema/probe-union.sofab.yaml` + `scripts/run-union.sh` rather than folded into
  `probe` (keeping the main message's type names stable). The schema-agnostic
  round-trip form pays off again: pointing the oracles at the union schema needs
  only a rebuild, no driver edits. All 12 backends generate + agree on every
  variant and the one-of/unknown-member edge cases — green, no finding.

### 2026-07-08b — absent/default/value collapsed to two states
- **PLAN says:** canonical form distinguishes *absent* / *present-but-default* /
  *value* (PLAN §7).
- **Reality:** the C object API and Go visitor API both materialize values with
  the schema default for omitted fields; on the sparse-canonical wire
  `absent == default`, so the two are equal and indistinguishable. Canonical form
  emits the value (default when absent).
- **Why:** both Phase-1 decoders are value-materializing; neither tracks presence.
- **Impact:** documented in `oracle/canonical.md`. When a presence-tracking
  decoder joins, the canonical form gains a presence marker and the comparator
  learns cross-model compatibility. No PLAN revision — PLAN §7's three-way
  distinction remains the target for models that support it.

### 2026-07-08c — C libFuzzer pacemaker not built in the bare workspace
- **PLAN says:** C pacemaker built with libFuzzer + sanitizers (PLAN §3, §12).
- **Reality:** the bare workspace has gcc but no clang, so only the gcc replay
  driver (with ASan/UBSan) is built/verified here. The libFuzzer front-end exists
  in `driver.c` behind `CRUCIBLE_LIBFUZZER` and builds in the devcontainer.
- **Why:** libFuzzer is a clang/LLVM feature; the devcontainer ships clang.
- **Impact:** none to the differential loop (which runs on the replay drivers).
  Coverage-guided pacemaker runs live in the devcontainer/CI.

### 2026-07-13a — canonical verdict is three-valued (`A`/`I`/`R`), not binary
- **PLAN says:** the canonical form's verdict axis is accept-vs-reject (PLAN §6/§7
  frame decode as a binary outcome).
- **Reality:** MESSAGE_SPEC §7 (finish-less, documentation PR #12) makes decode
  three-valued — COMPLETE / **INCOMPLETE** / INVALID — where INCOMPLETE (truncated
  but well-formed-so-far) is an explicit non-error outcome. The canonical form
  gained a third line `I` (`oracle/canonical.md` v2), the comparator a third
  verdict + a soft `incomplete_value` axis, and the driver contract an `I`
  mapping.
- **Why:** collapsing INCOMPLETE into accept (`A`) or reject (`R`) is exactly the
  F-0001 bug; the loop cannot verify the family's convergence on INCOMPLETE
  without a distinct verdict for it.
- **Impact:** verdict comparison now ranges over `A`/`I`/`R` (all hard). Drivers
  emit `I` only after their corelib exposes INCOMPLETE (generator#86 +
  per-corelib issues); until then their `A`/`R` on a truncated seed is a real
  verdict divergence. No PLAN revision needed — this refines §7's outcome model to
  match the now-settled spec. Verification: crucible#8.

### Pacemaker (as built)

`scripts/fuzz.sh` builds the C driver's `CRUCIBLE_LIBFUZZER` entry with clang
(`-fsanitize=fuzzer,address,undefined`) and runs it, seeded from `corpus/seeds` +
`corpus/interesting` + the findings reproducers; new coverage-increasing inputs
grow `corpus/interesting/`, crashes land in `corpus/crashes/`. Measured ~41k
exec/s, ~1M runs in 26s. It only decodes (coverage over the C decoder); the
discovered inputs then go through the differential loop
(`CORPUS=corpus/interesting ./scripts/run.sh`) where decode+re-encode across all
12 drivers finds the divergences. On its **first** run over 309 discovered inputs
it produced F-0003 (2 crashes) and a large divergence cluster dominated by F-0004
(string UTF-8) and F-0001 (truncated input) — findings 8 hand-seeds never reached.

Needs clang + `libclang-rt-dev` (in the devcontainer image); the comparator
(`oracle/comparator.py`) is **crash-isolating** — a driver that dies mid-stream is
reported as `[CRASH] driver X on input N`, not a bare harness abort, so the
pipeline survives a crashing implementation.

### Clustering (as built)

`oracle/cluster.py` (`CLUSTER=1 ./scripts/run.sh`) reduces the divergence firehose
to root causes: for each divergent input it partitions the drivers into
equivalence classes by identical output, drops the exact bytes, and keys the
cluster by the *shape* (which driver-set landed in each class, with its verdict).
Inputs sharing a shape share a root cause; clusters rank by size with a minimal
representative. It recovers past crashes (re-runs a crashed driver on the
remaining inputs). First run: 256 divergences → 47 clusters, top 12 ≈ 208, mapping
to F-0001/F-0004/F-0005 (+ the F-0003 crash cluster). Snapshot +
finding-mapping in `results/CLUSTERS.md`.

## Phase 1 note (moved from results/FINDINGS.md, 2026-08-03)

The loop found F-0001 on its **first run** over hand-written seeds — before any
coverage-guided or structure-aware fuzzing. That is the differential oracle
working as designed: a divergence no single-implementation fuzzer could report,
because no impl crashes — they simply disagree. Phase 2 (adding Rust, C++,
Python, Java, TypeScript, C#, and Zig) grew it from 1-vs-1 into a
7-accept-vs-5-reject **two-camp** split — four independent lineages (Go, Python,
TypeScript, Zig) reject where the C/C++/Rust/Java/C# camp accepts. That is exactly
the extra signal more implementations buy: a lone outlier is ambiguous; four
independent rejects point firmly at the answer — and the split cuts across the
systems/managed line, so it is a genuine per-decoder design difference.

## First finding

The Phase-1 loop found **F-0001** on its first run: a truncated trailing varint
(`80`, `ff ff ff`). Phase 2 grew it to a **7-accept vs 5-reject camp split** — the
C/C++/Rust/Java/C# camp (c-cpp, cpp, c-cpp wrapper, rs, rs-no-std, java, cs)
accepts it as the all-defaults message; **four independent lineages — Go, Python
(cython and pure), TypeScript, and Zig — reject it**. Real, hand-verified against
all twelve drivers. Notably Zig (a systems language) rejects while C/C++/Rust
accept, so the split is per-decoder-design, not systems-vs-managed. Four
unrelated implementations rejecting is strong evidence the lenient camp is wrong —
exactly the pressure the PLAN §8 spec decision needs.
See `results/FINDINGS.md` and `findings/F-0001-truncated-trailing-varint/`.

## Spec decisions (adopted MESSAGE_SPEC clauses)
- **§7** (finish-less, documentation PR #12) — decode is three-valued
  COMPLETE/INCOMPLETE/INVALID, returned identically by one-shot `decode` and every
  streaming `feed`. **There is no `finish`/`finalize`/`end`**, and **INCOMPLETE is
  an explicit non-error outcome** — whether a trailing INCOMPLETE is a truncation
  error is the caller's decision (its own framing: length prefix, datagram, EOF).
  A truncated message (e.g. a lone `0x80`) is INCOMPLETE, not INVALID. Family
  implementation: epic **generator#86** + 10 per-corelib issues; Crucible-side
  verification (third verdict `I`): **crucible#8**.
- **§8** — `string` is UTF-8, `blob` is opaque bytes; strict-reject is conformant but
  gated behind a corelib flag (`SOFAB_STRICT_UTF8`) that may default OFF; conformance
  + the fuzzer run it ON.
