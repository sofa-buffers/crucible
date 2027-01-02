# Structure-aware mutator

A custom mutator for the C libFuzzer targets (`scripts/fuzz.sh`). The wire format is
self-describing, so a byte-level mutation usually breaks an early header or length and is
rejected in the first parse step. This one edits **fields**: it changes the wire on purpose and
leaves the rest parseable, so the decoder gets to nested sequences, array counts and varint
boundaries.

`sofab_mutator.{h,c}` is plain C11 and depends on neither libFuzzer nor a corelib.

## How it works

`sofab_grammar_mutate()` walks the message once, as far as it parses, and records where the
headers, varints, fixlen lengths, array counts and payloads are. Then it applies **one** operator
that fits what it found:

| target | operators |
|---|---|
| varint | cut before its last byte; insert continuation bytes; flip a continuation bit; set to the maximum |
| header | another wire type; another id |
| length, count | a fixlen length that does not match the bytes; a huge array count |
| sequence | append an open or an end marker |
| payload | an invalid byte in a string; a NaN pattern in a float |
| field | duplicate it |
| any byte | flip a bit, which is also the fallback when nothing parses |

It has no operator that nests a message down to `MAX_DEPTH`; `sweep_framing` covers that
boundary.

## Hook

`LLVMFuzzerCustomMutator` in `drivers/c/driver.c` calls it and hands about three in eight
mutations to libFuzzer's own mutator. What it guarantees:

- **deterministic** in the seed: no `rand()`, no time;
- never grows past `max_size`;
- never reads or writes out of bounds, whatever the input.

The streaming target puts a 3-byte header in front of the message, so its wrapper mutates either
the header or the message, never both: the operators would take the header for wire bytes.

`test_mutator.c` checks the guarantees without libFuzzer:

```sh
cc -std=c11 -fsanitize=address,undefined -Iengine/mutator \
   engine/mutator/test_mutator.c engine/mutator/sofab_mutator.c -o /tmp/mut && /tmp/mut
```

## Two corpus tracks

The mutator feeds the **malformed** track (`corpus/interesting`): crashes, and accept against
reject. The **structured** track (`engine/structured/gen.py` → `corpus/structured`) holds valid
messages with many values: differences in the decoded value.

## What it is worth

Block coverage of the C decoder does not tell. With this mutator or with plain libFuzzer
(`-DCRUCIBLE_NO_CUSTOM_MUTATOR`) it saturates at the same number within seconds, because the
decoder is small. The gain would show in how many divergence classes the two grown corpora reach
across all drivers, and that comparison has not been made (crucible#210).
