# Crucible — Architecture (as-built)

> **Status: PLAN phases 1–4 are built.** The differential loop runs over the full-scale
> `probe` schema with every driver in `drivers/roster`, which is the one place the drivers and
> the corelib behind each are listed. None is held out of the blocking gates. CI is described
> in [`CI.md`](CI.md).
>
> This file describes what exists **today**, and only that. `PLAN.md` is the intended design;
> what changed when, why, and where the build deviates from PLAN is in
> [`STATUS-LOG.md`](STATUS-LOG.md).
>
> **Maintenance rule:** a change to a component boundary, a contract, a build flag or a data
> format updates this file in the *same* change. It is a map: one or two sentences per
> component, and the detail stays in the header of the file that owns it. No dates, no counts
> that grow, no history.

---

## Components

### Inputs: schemas and corpora

| component | what it is |
|---|---|
| `schema/probe.sofab.yaml` | The full-scale message: every scalar width, fp32/fp64, string, blob, numeric arrays, nested arrays, arrays of strings / blobs / structs, booleans, and two enum and two bitfield types, each at scalar, array, struct-child and wrapper-element positions. Keyed `probe`, like every other schema here, so the generated type name is stable and the drivers need no edit when the schema changes. |
| `schema/probe-union.sofab.yaml` | A union of leaf options between two scalars. |
| `schema/probe-union-deep.sofab.yaml` | The union shapes the first cannot hold: struct, array, enum, float and bitfield options with non-zero defaults, a union in a union / struct / array / array of arrays, one `$defs` union at several sites, and a six-frame chain for `MAX_DEPTH`. |
| `schema/probe-ref.sofab.yaml`, `probe-ref-inline.sofab.yaml`, `probe-ref*.defs.yaml` | One message written through every `$ref` form sofabgen accepts, and the same message written out. |
| `schema/ref-forms/` | One file per `$ref` form: pairs that must generate equivalent code, and forms sofabgen must refuse. |
| `schema/probe-matrix.sofab.yaml` | Arrays of arrays of every number type, of strings and of blobs; in a struct, an array of structs and a union, and three deep. |
| `schema/probe-dyn.sofab.yaml` | Unbounded fields, for limit mode. |
| `corpus/seeds`, `structured`, `structured-union`, `union`, `union-deep`, `ref`, `conformance`, `limits` | The committed corpora of the suites below. |
| `corpus/regression/` | The reproducer of every fixed finding. Its README owns the per-input assertion and the exclusions. |
| `corpus/interesting`, `interesting-union`, `stream`, `crashes` | What the fuzzers grow; gitignored. `stream` holds header-prefixed inputs of the C streaming target, which no driver can read; its messages are harvested into `interesting`. |

### Drivers and family

| component | what it is |
|---|---|
| `scripts/bootstrap.sh` + `scripts/sofabgen_pick.py` | Vendors every corelib and the latest green sofabgen CI build, both at Crucible's own branch (see [Which family is under test](#which-family-is-under-test)). |
| `drivers/roster` + `scripts/roster.sh` + `oracle/roster.py` | **Who is in the family**, one row per driver: name, builder, variant, tags, binary. Every consumer reads it, shell through `roster.sh`, Python through `roster.py`. Tags: `blocking` is what the CI gates run, `limits` the limit-mode subset. A driver without `blocking` is quarantined: still built, kept out of the gates, and its row names the finding that justifies it. |
| `drivers/<lang>/meta` | What a backend offers: `chunked_decode`, `encode_surfaces`, `min_output_buffer`, `reuse_decode`, `encode_fail`, `framework`. The streaming gates derive their participants from it (`roster.sh caps`), so a driver stays out of a gate only by declaring that it cannot take part. |
| `drivers/common/CONTRACT.md` | The protocol and the environment variables every driver obeys. |
| `drivers/<lang>/` | The driver source, its `build.sh` and, for some, a fuzz target. See [Per-language notes](#per-language-notes). |

`SKIP_BUILD=1` lets `roster.sh build` reuse the previous build when its stamp still matches:
the variables a build reads, the schema and materialized table, the checkout, sofabgen, and each
corelib's commit. CI sets it in every driver job.

### Oracle

| component | what it is |
|---|---|
| `oracle/canonical.md`, `oracle/materialized.md` | The two canonical forms. |
| `oracle/comparator.py` | The N-way diff. Localizes a crashing or hanging driver to one input and reports it as a finding. A non-zero exit after the last line is one too, which is how a sanitizer reports a leak. Besides disagreement it judges each line by itself: a malformed line, a forbidden reject class, a non-canonical NaN and an `E` fail even when every driver agrees. |
| `oracle/policy.yaml` | What counts as a bug: the axes, all hard, and the allow list of inputs that may differ because of a language's design. An allowance matches the input's bytes, not its path. |
| `oracle/nan.py`, `oracle/projection.py` | The NaN rule, and the relation between a value and its C string projection. |
| `oracle/cluster.py` + `results/known-clusters*.txt` | Groups divergences by who stands with whom (`CLUSTER=1`), and with `BASELINE=` fails on a camp that is not explained yet. One baseline per payload: round trip, union schema, materialized. |
| `oracle/minimize.py` | Shrinks a reproducer while its camps stay the same (`MINIMIZE=<file> ./scripts/run.sh`). |
| `oracle/chunk_invariance.py`, `encode_invariance.py`, `reuse_invariance.py` | The three oracles that compare a driver **with itself**. They need no second implementation and can see a defect the whole family shares. |

### Suites

| command | what it checks |
|---|---|
| `scripts/run.sh` | Builds the roster and compares it over one corpus. Every other suite goes through it. |
| `scripts/cross-encode.sh` | `engine/structured/gen.py` encodes value-rich messages independently of the family; all drivers must decode and re-encode them alike. |
| `scripts/sweep.sh` + `engine/structured/sweep_*.py` | One rule at every field position, per axis. `sweep_run.py` checks agreement **and** the expectation each vector carries; see [Sweep expectations](#sweep-expectations). The union axes run in a second pass against `probe-union`. |
| `scripts/materialize.sh` | The decoded value itself, over the structured corpus by default; see [Materialized form](#materialized-form). |
| `scripts/run-union.sh`, `run-union-deep.sh` | The union schemas: differential, and for the deep one also conformance, chunk, encode and reuse invariance. |
| `scripts/run-matrix.sh` | The matrix schema: differential, spec, conformance, chunk, encode and reuse invariance, and the decoded value. Its corpus is generated, not committed. |
| `scripts/run-ref.sh` | `probe-ref` against its inline twin: every driver must give the same line and the same value under both. |
| `scripts/check-ref-codegen.py` + `results/ref-codegen-baseline.txt` | Whether the generated **code** depends on `$ref`. Each pair is graded per target from IDENTICAL to DIFF, and any change against the baseline fails. Runs sofabgen only. |
| `scripts/run-limits.sh` | The receiver caps; see [Limit mode](#limit-mode-as-built). |
| `scripts/run-chunked.sh` | A message fed in pieces gives the same result as in one piece: every single cut (`split`), fixed chunk sizes (`chunk`), and chunks overwritten after use (`scrub`). On a failure it names the cut that causes it. |
| `scripts/run-encode.sh` | Every encode surface, at every swept flush size, writes the same bytes. Sizes from the port's declared minimum upwards must work, and one byte below it must be refused. |
| `scripts/run-reuse.sh` | Decoding into a used destination equals decoding into a fresh one. Drivers whose backend promises nothing there must exit 3. |
| `scripts/run-encode-fail.sh` + `oracle/encode_fail.py` | A destination that is too small is refused, and the driver reports it as `E`. Each driver is held to the length of its own message, so ignoring the setting fails. |

### Fuzzing

| component | what it is |
|---|---|
| `scripts/fuzz.sh` + `drivers/c/driver.c` | The C pacemaker (libFuzzer, ASan/UBSan). `FUZZ_STREAM=1` builds a second target that steers on chunked decoding. |
| `scripts/fuzz-go.sh` + `drivers/go/{fuzz_test.go,gocorpus.py}` | Go's native fuzzer, with the same two targets. `gocorpus.py` is the only place that understands Go's corpus format. |
| `scripts/fuzz-java.sh` + `drivers/java/FuzzProbe.java` | Jazzer, a pinned release the script fetches. |
| `scripts/fuzz-rust.sh` + `drivers/rust/fuzz_probe.rs` | libFuzzer over either Rust corelib. |
| `engine/mutator/` | The structure-aware mutator of the C targets; see its [`DESIGN.md`](../engine/mutator/DESIGN.md). |

Each engine steers by its own language's coverage and feeds what it finds into the shared
corpus, which the differential then replays through every driver. The one-shot targets
check the round trip (encode, decode, encode: the same bytes); the streaming targets, and Rust's
single target, check that chunked decoding agrees with one-shot decoding. `FUZZ_SCHEMA` and a corpus of its own point an engine at
the deep union schema.

### Structured generators and references

| component | what it is |
|---|---|
| `engine/structured/gen.py` | The reference encoder and the value vectors. Written independently of the family. |
| `engine/structured/schema.py` → `oracle/materialized-schema.json` | Turns a schema into the typed field table the materialized walkers use, `$ref`s resolved. The one place a declared enum / bitfield width is derived. |
| `engine/structured/materialize.py` | The reference for the materialized form. |
| `engine/structured/sweep_random.py` | Random messages for any schema: edge values, cut, damaged and repeated ones. A fixed seed in the gates, a new one every night. |
| `engine/structured/sweep_positions.py` | The one position model all sweep axes share, with bounds read from the schema. |
| `engine/structured/isolates.py` | Minimal vectors for findings whose original reproducer trips a second axis. |
| `engine/structured/audit_boolean.py`, `audit_canonical.py` | Hand-run audits, not gates; their docstrings say why. |

### Checks that need no driver

| component | what it asserts |
|---|---|
| `scripts/check-catalog.py` + `gen-findings.py` | `results/FINDINGS.md` is what the write-ups generate, every closed finding names the gate that re-checks it, and no relative Markdown link is dead. |
| `scripts/driver-audit.sh` | Every roster entry declares what the gates need to place it. Not whether the declaration is true; the gates do that. |
| `scripts/check-family-copies.py` | Every place Crucible reimplements family logic is listed with a reason, and every walker knows every schema kind. By signature, so it narrows the drift without proving its absence. |
| `scripts/check-oracle-verdicts.py` | The oracles react as specified, tested with stub drivers. |
| `scripts/check-encode-bounds.py` | No driver is built with an encode-bound opt-out. |
| `scripts/check-kotlin-version.py` | The image's Kotlin is not older than the one that builds the corelib; an older one ignores the library silently. |
| `scripts/check-sofabgen-pick.py`, `check-nightly-steps.py`, `check-nightly-ran.py` | The rules behind the bootstrap and the nightly. |

### Infrastructure

| component | what it is |
|---|---|
| `.devcontainer/` | All toolchains and fuzzing frameworks. The same Dockerfile is the CI image. |
| `.github/workflows/` | See [`CI.md`](CI.md). |

---

## Which family is under test

A result is a statement about the versions it compared, so `bootstrap.sh` never leaves them in
doubt:

- **Branch-matched.** `FAMILY_BRANCH` defaults to this checkout's branch, for the corelibs and
  the generator, and falls back to `main` per repository where that branch does not exist. A
  family-wide change on same-named branches is thereby compared with itself.
- **Always fetched.** There is no skip-if-present. `NO_FETCH=1` goes offline explicitly.
- **The newest green generator build**, by walking the generator's commits from the tip. A
  commit whose CI still runs makes the bootstrap wait and then abort; it does not install an
  older build silently. Without a token it falls back to the latest release and says so. On
  another branch than `main` it builds from source instead, because `main` codegen against
  branch corelibs would compare two designs.
- **Unless it is pinned.** While `scripts/sofabgen.pin` exists, its CI run is installed instead,
  in CI and locally, and the log says so. The file states the reason and when to lift it. The
  corelibs still follow their branch.
- **Local work is safe.** A symlinked `../corelib-*` and a dirty vendored checkout are left
  alone.

The script's header lists the variables that pin a build.

## Replay driver protocol

stdin: repeated records `<uint32 little-endian length N><N payload bytes>`; clean EOF at a
record boundary → exit 0. stdout: exactly one canonical line per record, in input order.
stderr: logs only. The comparator frames the whole corpus into one stream per driver.

**Every driver announces a non-default configuration on stderr.** A driver that ignored a
variable would print the same lines as one that honours it, so the gates require the
announcement. The same holds for the sink check: a driver tests what its encoder hands the
flush sink against the buffer it installed (CORELIB_PLAN §5.1.6), and the encode gate requires
its `foreign sink handovers=` line.

Exit 3 means "this backend cannot do that". On the encode side it is a failure at any size the
port declared it accepts.

## Canonical form

**Round trip** (`oracle/canonical.md`, the default). On accept a driver emits
`A <hex(encode(decode(input)))>`. That keeps the drivers schema-agnostic and covers the encoder
in the same run. The other verdicts are `I` (incomplete), `R <class>` (rejected), `L` (a
receiver cap, limit mode only) and `E <class>`.

**`E` is a contradiction inside one implementation**: its decoder accepted a value its encoder
refuses. It therefore fails on every occurrence. No input reaches it while the decoders are
right, so three checks keep it alive: `check-oracle-verdicts.py` for the comparator,
`run-encode-fail.sh` for the drivers, `check-encode-bounds.py` for the builds. Values past a
bound, set through the generated setters, are the generator's own test
(`tests/conformance/lib/check_encode_bounds.py`).

### Materialized form

Two decoders can hold different values that re-encode to the same bytes, because the wire omits
defaults. Under `SOFAB_MATERIALIZE=1` a driver prints the decoded value instead, every field and
every element (`oracle/materialized.md`).

- **The walkers are schema-agnostic.** C walks sofabgen's object descriptor; go, ts, java, cs and
  python read the schema table at run time; rust, cpp, zig, dart and kotlin generate their walker
  from it at build time (`materialize_gen.py`).
- **An array has the length it carries.** `maxcount` is a capacity, so no walker pads to it or
  trims below it.
- **Agreement is not enough**, so the C dump is also compared with the reference in
  `materialize.py`, whatever the differential said. Every driver's line is compared with the spec
  decoder as well, which is the reference for the schemas `materialize.py` does not know.
- A field kind the C walker does not know yet is reported as `ANCHOR BEHIND`, not as a
  divergence.

### Sweep expectations

What a vector may declare, as `sweep_run.py` enforces it:

| expectation | meaning |
|---|---|
| `accept` / `reject` / `incomplete` | the verdict is `A` / `R` / `I` |
| `not_reject` | a prefix of a valid message: `A` or `I` |
| `merge`, `replace`, `lastwins`, `skip` | `accept`, naming the §7.4 rule |
| `same:<twin>` | accepted, and re-encodes to the same bytes as the named canonical vector. Fails when the twin re-encodes to nothing, since that would prove nothing. |
| `identity` | accepted, and re-encodes to exactly its own bytes. Catches a rule that a vector and its twin break alike. |

| `spec` | no statement of its own (the random messages): the spec decoder judges it |

The expectation comes from the spec, never from an implementation. Besides it, every vector's
answer, value included, must equal the spec decoder's.

### Spec decoder

`oracle/spec_decoder.py` decodes and re-encodes a message for any schema, written from
MESSAGE_SPEC and CORELIB_PLAN alone. It sees what a comparison of drivers cannot: a mistake the
whole family shares. `run.sh`, `materialize.sh` and every sweep compare each line with it
(`comparator.py --spec`; `SPEC=0` turns it off). It is no driver and no corelib: it has no limits,
no chunks and no API, and its only job is to be easy to check against the text.

## Limit mode (as built)

`scripts/run-limits.sh` exercises the receiver-side decode caps (`max_dyn_array_count`,
`max_dyn_string_len`, `max_dyn_blob_len`), which bind only fields the schema leaves unbounded.
It builds the `limits` rows of the roster from `schema/probe-dyn.sofab.yaml` with the same caps
in every driver, so `A` against `L` is a real divergence. The names of the vectors state the
answer (`over_*`, `under_*`, `at_*`), because a family that applied no cap would agree as well. The corpus has one directory per cap,
plus `default` for a declared array default, which only this schema has.

A driver qualifies when its profile can hold an unbounded field **and** its corelib can report
`LimitExceeded`. That leaves out the fixed-capacity profiles, and the heap profiles of
corelib-c-cpp and corelib-rs-no-std.

## Profile variations, §6.2.2 (as built)

CORELIB_PLAN §6.2.2 lists what a footprint build may trade away: byte divergence, receive
limits, validation, whole types. **The roster builds none of them.** The four C++ rows vary the
corelib and its storage, and the fixed-capacity profiles use only what §6.2 permits outright.

That is why the §6.2.2 entries in `oracle/policy.yaml` are dormant. The day a reduced profile
joins the roster, they have to be scoped to a real corpus, and the profile's README has to state
the variation: without that it is not a permitted divergence but an undocumented
incompatibility (§9.7).

## Per-language notes

What the drivers do differently, and why. Common to all: they call the generated entry points
and nothing below them, decode once per record, take the reject class from the corelib's own
error code, and build with strict UTF-8 checking on.

### Streaming surfaces

| driver | chunked decode | encode surfaces | note |
|---|---|---|---|
| c | `_decoder_init`, `_decoder_feed` | `to`, `stream` | no allocating encode, so the default path is `to` |
| cpp | none generated: the driver feeds a stream built the way the profile's own `try_decode` builds it, receiver limits included | `new`, `to`, `stream` | built any other way it would decode under different rules |
| rust | `decoder()` → `feed`, `finish` | `new`, `stream` | `finish()` is the terminal check here and returns the same outcome as `try_decode` |
| java, csharp, kotlin | `decoder()` → `feed`, `message` | `new`, `to`, `stream` | |
| dart | `decoder(out)` → `feed` | `new`, `to`, `stream` | `finish()` returns null where others throw, so the verdict never comes from it |
| zig | `decoder(out, alloc)` → `feed` | `new`, `stream` | |
| typescript | `new Probe__Decoder()` → `feed` | `new`, `stream` | |
| python | `Probe.decoder()` → `feed` | `new`, `stream` | |
| go | `Probe__DecodeFrom` over a reader that yields the planned chunks; `Probe__NewDecoder` → `Feed` for scrubbing | `new`, `to`, `stream` | `DecodeFrom` reads into a buffer of its own that the driver could not scrub |

The verdict is what the last `feed` returned, except where `finish` or `DecodeFrom` is the call
that returns it.

### c

gcc with ASan and UBSan, both of which end the run (`-fno-sanitize-recover`). The fuzz targets are in the same `driver.c` behind
`CRUCIBLE_LIBFUZZER` (clang) and use the same corelib configuration. Its output is compared like
every other driver's.

### cpp (four rows)

One `driver.cpp` for two corelibs times both `allow_dynamic` settings. The heap-free path is a
different branch inside the corelib, which checks a payload against the container's capacity; the
wire format is the same, so any divergence between the rows is a bug. The c-cpp rows compile the C
sources with the same sanitizers.

- On the stream surface the verdict is the **stream's** latched `ok()` / `error()`. The `Result`
  of `serialize` carries only the last write's code.
- corelib-cpp takes the receiver's field-span cap as a constructor argument and has no default,
  so a stream the driver builds states the same number the generated code does.

### rust (four rows)

One `driver.rs` for two corelibs; `build.sh` prepends the import each needs. corelib-rs-no-std is
built against heapless 0.8 and 0.9 (`build.sh` checks which version it got), because in that profile heapless **is** the bound check, and
once with `allow_dynamic`, where the generator emits guards of its own, with an opt-out that
`check-encode-bounds.py` keeps off.

- `try_decode` fills a destination on corelib-rs and returns the message on corelib-rs-no-std; a
  cfg selects the form.
- Running out of bytes is `DecodeError::Incomplete`, a case of the generated error type. The
  corelib's own `Error` has none, because only the caller knows whether more bytes are coming.

### python (two rows)

One `driver.py` for both engines of corelib-py, chosen at run time by `SOFAB_PUREPYTHON`.
`build.sh` installs corelib-py with Cython present, fails when a row did not get its engine, and reinstalls it whenever the vendored sources are newer.

### java

Runs against corelib-java's jar, rebuilt when the vendored sources are newer. `u32` and the like
are widened by the backend, and the walk prints the in-range value.

### typescript

esbuild bundles the driver, the generated code and the corelib's **source**, so no built
artifact can be stale. esbuild does not check types; `build.sh` runs `tsc --strict` first, which
catches a changed corelib API at build time instead of as a divergence on some input. Numeric
arrays are typed arrays, and the walk never uses their `.map()`, which coerces the result.

### csharp

References the corelib's built DLL. A project reference into the vendored tree fails on assembly
ordering and writes into the vendored sources.

### zig

`-OReleaseSafe`, so bounds and overflow checks stay on.

### dart

Compiled ahead of time, never run under the JIT. The dependency name in the generated
`pubspec.yaml` must equal the corelib's own (`sofa_buffers_corelib`). The walk repacks fp32 from a
double, prints u64 through `BigInt`, and shows a boolean element's raw value, so a decoder that
fails to normalize it is visible.

### kotlin (three rows)

One `driver.kt` for the `jvm`, `native` and `js` targets of one corelib; only the IO shim
(`io_<target>.kt`) differs. The targets read words in different ways, so that they agree is
something to test. Gradle builds the corelib, `kotlinc` the driver.

- The JVM leg is compiled with `-jvm-target 17`, the corelib's own, because generated code
  inlines corelib functions.
- `native` needs the Kotlin/Native distribution, which the image carries.
- `js` needs a `kotlinc` at least as new as the corelib's Kotlin, and
  `kotlin-dom-api-compat.klib` beside the standard library. Without the klib the program links
  and then dies at run time on the first fp32 array, which reads like a corelib bug; `build.sh`
  refuses to build without it.
- JavaScript has no 32-bit float, so the generated code keeps the wire pattern beside the value
  and the walk prints that.

### Fuzz front-ends

C, Go, Java and Rust steer in the nightly. C# (SharpFuzz) and Kotlin/JVM (Jazzer) have a target
that is not wired (crucible#273). C++, TypeScript, Python, Zig, Dart and Kotlin/Native have none;
for the last three the likely way is libFuzzer through C interop (PLAN §14, crucible#214).
