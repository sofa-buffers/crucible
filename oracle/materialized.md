# Materialized value form (the element-access oracle)

A **second** canonical form, alongside the round-trip form (`canonical.md`). Where
the round-trip form emits `A <hex(encode(decode(input)))>` — the *re-encoded wire* —
this form emits `A <dump(decode(input))>`: a full walk of the **decoded in-memory
value**, every field and every array element made explicit.

## Why a second form exists

The round-trip form has a **recorded blind spot** (`canonical.md` §"Tradeoff"): two
decoders that hold *different* in-memory values but re-encode to the *same*
sparse-canonical bytes look identical. The sparse-canonical wire **elides trailing
default runs** (arrays) and **omits default fields**, so anything a decoder
mis-materializes that the encoder then normalizes away is invisible. F-0010 (the
managed camp keeping `M` elements vs filling to `N`) was exactly this class — masked
whenever the two encoders' trailing-trim heuristics agreed.

This form makes the decoded value **directly observable**: it never omits a field
and never trims an array, so a decode that produced a different value is a payload
divergence on the `accept_value` axis, whether or not the re-encoding would have hid
it. It is PLAN §7's original canonical intent ("explicit distinction … type tags …
floats as bit patterns"), resurrected as an *added* oracle — not a replacement (the
round-trip form stays the default, and remains the schema-agnostic path).

**Converged (2026-07-29).** The gate is green on the first family that carries the merged
sparse-array rewrite (corelibs 0.9.0 @ main, sofabgen 0.21.0): all drivers agree with
each other *and* with the reference. The reference was already on the new rule while the
family was not — the disagreement that state produced was the point of the gate, and it
resolved on the family's side, not the reference's.

Closing it needed four Crucible-side walkers to stop reading a `maxcount: N` array's
**capacity** as its length: `drivers/c/driver.c` (`md_array_len`, plus the sized wrapper
holder's own count), `drivers/go/driver.go`, and the generated walkers from
`drivers/{zig,dart}/materialize_gen.py`. Generated code was never the problem — every
backend hands the walker a length (C's `ARRAY_SIZED` descriptor and its companion
`*_len` member, Zig's `FixedArray(T,N).slice()`, Dart/Go/Java/… their native containers).
The form's other signals are unchanged: **wrapper-array lengths**, **element-level value
fidelity**, and regression-proofing. See `docs/ARCHITECTURE.md`.

## Wiring (reuses the comparator unchanged)

A driver emits this form **instead of** the round-trip hex when `SOFAB_MATERIALIZE=1`
is set in its environment; otherwise it emits the round-trip form as before. The
verdict prefix and the whole protocol (`drivers/common/CONTRACT.md`)
are identical — only the `A` payload changes from wire-hex to a value dump. The
comparator (`oracle/comparator.py`) compares the `A` payload across drivers exactly as
it does the hex, on the same hard `accept_value` axis. `scripts/materialize.sh` sets
the env and runs the differential. `I`/`R`/`L` are unaffected (a materialized value
exists only for a COMPLETE decode), and `E` — a refused re-encode (`canonical.md`) —
cannot occur in this mode at all, because this mode runs no encode: the round-trip gate
is where that verdict lives.

## Grammar

One line per input, `\n`-terminated, produced only for a COMPLETE (`A`) decode:

```
line    := "A" SP value
value   := obj | uni | u | s | fp32 | fp64 | text | blob | arr
obj     := "{" [ field *( ";" field ) ] "}"     ; a struct/message — fields in ASCENDING id order
uni     := "{" field "}"                         ; a union — EXACTLY ONE field: the HELD option
field   := id ":" value                          ; id = decimal field id in this scope
u       := "u" 1*DIGIT                            ; unsigned integer, decimal
s       := "s" [ "-" ] 1*DIGIT                    ; signed integer, decimal (leading "-" if negative)
fp32    := "f" 8HEXDIG                            ; the IEEE-754 32-bit pattern, 8 lowercase hex, MSB-first
fp64    := "F" 16HEXDIG                           ; the IEEE-754 64-bit pattern, 16 lowercase hex, MSB-first
text    := "t" 1*DIGIT ":" *(2HEXDIG)            ; a UTF-8 string: byte length, then the raw bytes as hex
blob    := "b" 1*DIGIT ":" *(2HEXDIG)            ; an opaque blob: byte length, then bytes as hex
arr     := "[" [ value *( "," value ) ] "]"      ; an array — every element present in memory, in index order
```

Rules that make it byte-reproducible in every language:

- **Every schema field is emitted, always**, in ascending field-id order — a field at
  its default is emitted with its default value, not omitted. (The family carries no
  presence bit, so *absent* and *present-but-default* are indistinguishable in memory;
  this form deliberately does **not** try to separate them — it dumps the materialized
  value.)
- **Arrays emit exactly the elements the value has** — `maxcount` is a **capacity**, not a
  length (MESSAGE_SPEC §3, documentation#31), so there is **no fill-to-N** for any array
  form. A compact numeric/fp array materializes its `M` wire elements; a wrapper array
  materializes *highest present id + 1* elements, interior gaps as element defaults.
  **The length is itself the signal**, so an impl holding a different element count shows
  a different element list — which is exactly how a decoder that still pads to `N`, or an
  encoder that still trims a trailing default, becomes visible here.
- **Floats are raw bit patterns**, never a decimal or `"NaN"`/`"inf"` rendering — so
  `-0.0`, subnormals and every rounding are compared exactly. fp32 is the 32-bit pattern
  (a decoder that widened through a 64-bit double MUST repack to f32 before printing).
- **All NaNs are the same value.** Which NaN bits a decoder delivers is up to the target
  (CORELIB_PLAN §6.5), so the engine reads every NaN pattern as the canonical one before it
  compares (`oracle/nan.py`). A walker prints the bits it was given and needs no raw-bits
  channel of the generated code. A NaN against any other value is still a divergence.
- **Strings and blobs are `len:hex`** — the length is explicit (distinguishing a
  1-byte NUL blob `b1:00` from an empty `b0:`), and hex sidesteps every escaping and
  encoding question. A `string` is its UTF-8 bytes; a `blob` its opaque bytes.
- Integers are decimal with no padding; unsigned and signed carry distinct tags
  (`u`/`s`) so the wire subtype is visible even when the numeric value coincides.
- **A `boolean` emits `u1` / `u0`** — no tag of its own, because it has no wire type of
  its own either (CORELIB_PLAN §4.4: a boolean *is* an unsigned integer). The descriptor
  carries it as its own kind (`bool`) all the same, so each walker can convert its
  language's native `bool` to the two values; a port whose storage is a real `bool` can
  therefore only ever produce those two. **That is the point of not normalizing in the
  walker:** a port that kept a *non-normalized* wire value prints it as-is (`u2` for the
  input `2`), which is how F-0064 surfaced. A walker that emitted `1 if v else 0` would
  have hidden exactly the defect the form exists to expose.

- **A `union` emits exactly one field: the held option**, `{<id>:<value>}`, where `<id>` is the
  option id and `<value>` is that option's value in its own kind (a leaf, a struct, an array, a
  nested union). A union *always* holds one option (MESSAGE_SPEC §4.2): a fresh one holds
  `default_id` at that option's default, so the all-default union of `schema/probe-union.sofab.yaml`
  is `{0:u0}`, never `{}`. The walker reads the option **through the generated API** (`which`
  plus the getter, the tag of a tagged union, the variant a native `enum` holds) — never by
  re-encoding and never by testing every option for a non-default value. That is what this form
  sees and the round trip cannot: an API that reports one held option while the encoder writes
  another, or a `which` that names an option whose value was discarded. Since generator#608 a
  held option other than `default_id` at its own default is still *held*: a union set to
  `as_flag = false` is `{4:u0}`, not `{0:u0}`. The options of a union share storage in C, so a
  walker that printed every option would print one option out of another's bytes. A `which`
  that names no option prints `{}` (a visible failure).
- **An `enum` emits `s<value>` and a `bitfield` emits `u<value>`** — the integer, in the same
  shape as any signed / unsigned leaf, as a scalar and as an array element alike (an `array`
  node whose `elem` is `enum` / `bitfield` is a compact signed / unsigned array, MESSAGE_SPEC
  §3). They are their own descriptor kinds only because most languages hold them as a native
  enum or flags type that a walker must convert. The bound is the declared WIDTH, not the named
  members (MESSAGE_SPEC §1): an enum holds 127 or -1 and a bitfield 255 without a declared bit,
  and the API must hand the integer back. The walker prints the **stored integer**: it never
  maps it to a constant name, never masks a bitfield to its declared bits or to its width, and
  never substitutes the default. An absent field of an enum whose declared default is non-zero
  (`code` in `probe`, default 7) prints `s7` because the decoded value **is** 7 (MESSAGE_SPEC §2
  initialization), not because the walker knows the default — the descriptor's `default` key
  on such a node is for the reference (`engine/structured/materialize.py`) only, and a walker
  that read it would hide a decode that lost the value. A sign correction such as reading a
  `u8` element held in a signed `byte` as `0..255` is a representation conversion and is
  allowed only for a container of **exactly** the declared width; narrowing a wider holder (a
  `long`, a `ULong`, a 64-bit `int`) to the declared width in a walker would be masking, and
  would hide exactly the over-width store MESSAGE_SPEC §7 forbids.
- **An array whose elements are unions, or are themselves arrays** (`node_wrapper` in the
  descriptor) emits `[` + the container's ACTUAL elements in index order + `]`, each element
  through the item node: a union element prints its held option, an array element prints its
  own `[...]`. Same rule as every wrapper: the length is the container's length, interior gaps
  are default elements (a union at `default_id` at its default), and nothing is padded to
  `maxcount`.

Example — the all-defaults `probe` (schema `schema/probe.sofab.yaml`; the empty message,
`corpus/structured/000_00_defaults.bin` — the reference's own output, not hand-written):

```
A {0:u0;1:s0;2:u0;3:s0;4:u0;5:s0;6:u0;7:s0;10:{0:f00000000;1:F0000000000000000;2:t0:;3:b0:;9:u0;10:s0;11:u0};100:{0:[];1:[];2:[];3:[];4:[];5:[];6:[];7:[];10:{0:[];1:[]}};200:[];201:[];202:[];203:u0;204:[];205:s0;206:s7;207:u0;208:u0;209:[];210:[];211:[];212:[]}
```

The `engine/structured/materialize.py` reference is the ground truth; every driver's
`SOFAB_MATERIALIZE=1` output must equal it byte-for-byte on a COMPLETE decode.
