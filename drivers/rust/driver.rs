// Crucible Rust driver — shared body for BOTH corelibs (corelib-rs / corelib-rs-no-std).
//
// build.sh prepends a per-variant preamble that brings `Probe` into scope:
//   std     : `mod message; use message::Probe;`
//   no-std  : `use sofabuffers_generated::Probe;`
// The `sofab` crate (either corelib) is a dependency of both, so the imports
// below resolve unchanged.
//
// Single-pass decode via the generated fallible `Probe::try_decode` (sofabgen
// 0.16.0 — G-0001 fixed, see findings/G-0001-*/NOTES.md): it runs the real generated visitor
// AND returns the §7 outcome as a `Result`, so one call yields both the verdict
// and the value. This replaced the earlier two-pass workaround, which recovered
// the verdict by re-running `IStream::feed` against a null visitor because the old
// infallible `Probe::decode` discarded feed's Result. Because the null visitor
// skipped the generated per-field checks, that workaround also missed the
// over-count-array rejection (generator#100); try_decode runs them, so rust now
// converges with the family on those inputs (was the F-0003 residual divergence).
//
// LimitExceeded (generator#102) maps to a fourth verdict `L`, gated behind the
// `crucible_limit` cfg: the arm is std-only (corelib-rs-no-std's Error has no
// LimitExceeded variant), so build.sh passes `--cfg crucible_limit` (via RUSTFLAGS,
// leaving the generated Cargo.toml as sofabgen wrote it) for the `rs` variant only.
// It fires solely under a configured cap (limit mode); with no cap it never occurs,
// so the default conformance run is unchanged.
//
// The decode verdict comes back in TWO types since the generator adopted the §5.2.1
// IStream contract (generator#463, 2026-09-03): `IStream::feed` answers
// `Result<Status, Error>` — running out of bytes mid-field is `Ok(Status::Incomplete)`,
// an outcome rather than a failure, because only the caller's framing knows whether
// more bytes are coming — while the two whole-buffer entry points (`try_decode`,
// `Decoder::finish`) ARE that framing and fold a trailing `Status::Incomplete` into
// `DecodeError::Incomplete`. `sofab::Error` consequently has no `Incomplete` variant
// any more. `DecodeError` is generated code, so the preamble build.sh prepends brings
// it into scope from the variant's crate alongside `Probe`.
//
// Emits the canonical form (oracle/canonical.md) over the replay protocol
// (drivers/common/CONTRACT.md).
use sofab::{Error, Status};
use std::io::{Read, Write};

// ---- the streaming axes (drivers/common/CONTRACT.md, "The streaming axes") -------
//
// The replay protocol hands each record over whole and re-encodes it with one call, so
// neither streaming surface of the generated API is reachable through it. Unset, every
// variable below is today's behaviour byte for byte.
//
// Rust's generated `Decoder` has **no `status`** — crucible#132's API table says every
// chunked decoder exposes one, and at sofabgen cfe5250b this backend does not. So the
// verdict comes from `finish()`, which is sound here for the reason the contract gives:
// `finish()` returns `Result<Probe, DecodeError>`, the *same* three-valued outcome
// `try_decode` returns, so routing through it introduces no API-shape difference. It is
// also more than a formality — `finish()` feeds an empty chunk to probe end-of-input,
// which is exactly what makes a truncated stream an error rather than a half-filled
// value.
//
// This backend has no `encodeTo`, so `SOFAB_ENCODE=to` is a hard error rather than a
// fallback (meta: encode_surfaces=new,stream).
#[derive(Clone, Copy, PartialEq)]
enum EncSurface {
    New,
    Stream,
}

struct StreamCfg {
    split: usize,
    chunk: usize,
    scrub: bool,
    enc: EncSurface,
    flush: usize,
    /// SOFAB_ENCODE_FAIL=n: the destination handed to the encoder takes n bytes.
    fail: usize,
}

fn env_usize(name: &str) -> usize {
    std::env::var(name).ok().and_then(|v| v.parse().ok()).unwrap_or(0)
}

fn read_stream_cfg() -> StreamCfg {
    let enc = match std::env::var("SOFAB_ENCODE").as_deref() {
        Ok("to") => {
            eprintln!(
                "crucible-rust: SOFAB_ENCODE=to — this backend has no encodeTo \
                 (it has new, stream)"
            );
            std::process::exit(2);
        }
        Ok("stream") => EncSurface::Stream,
        Ok("new") | Err(_) => EncSurface::New,
        Ok("") => EncSurface::New,
        Ok(other) => {
            eprintln!(
                "crucible-rust: unknown SOFAB_ENCODE={other} (this backend has new, stream)"
            );
            std::process::exit(2);
        }
    };
    let cfg = StreamCfg {
        split: env_usize("SOFAB_SPLIT"),
        chunk: env_usize("SOFAB_CHUNK"),
        scrub: matches!(std::env::var("SOFAB_CHUNK_SCRUB").as_deref(), Ok(v) if !v.is_empty() && v != "0"),
        enc,
        flush: env_usize("SOFAB_FLUSH"),
        fail: env_usize("SOFAB_ENCODE_FAIL"),
    };
    // Announce on stderr (never parsed). A driver that silently ignored these would be
    // indistinguishable from one that honours them — identical stdout either way — so
    // this is what makes "it really re-feeds" checkable rather than asserted.
    if cfg.split != 0 || cfg.chunk != 0 || cfg.scrub || cfg.flush != 0
        || cfg.enc != EncSurface::New || cfg.fail != 0
    {
        eprintln!(
            "crucible-rust: streaming cfg split={} chunk={} scrub={} enc={} flush={} \
             fail={}",
            cfg.split,
            cfg.chunk,
            cfg.scrub as u8,
            if cfg.enc == EncSurface::New { "new" } else { "stream" },
            cfg.flush,
            cfg.fail
        );
    }
    cfg
}

// How the record is cut on its way into the decoder. k<=0, k>=len and n>=len all mean
// one chunk holding the whole record. A zero-length record is ONE empty chunk, fed once
// (CONTRACT.md streaming rule 4): the decoder, not the driver, answers the empty
// message. No other chunk is ever empty.
fn slices(cfg: &StreamCfg, len: usize) -> Vec<(usize, usize)> {
    if cfg.chunk > 0 && len > 0 {
        return (0..len)
            .step_by(cfg.chunk)
            .map(|o| (o, std::cmp::min(cfg.chunk, len - o)))
            .collect();
    }
    if cfg.split > 0 && cfg.split < len {
        return vec![(0, cfg.split), (cfg.split, len - cfg.split)];
    }
    vec![(0, len)]
}

// Feed the record in the configured pieces through ONE decoder, then take the verdict
// from `finish()`. A `Status::Incomplete` from a mid-stream `feed` is not terminal — it
// says only that *those bytes* ended mid-field, and it arrives in the success arm for
// exactly that reason; every `Err` is terminal.
fn decode_streamed(cfg: &StreamCfg, data: &[u8]) -> Result<Probe, DecodeError> {
    let mut d = Probe::decoder();
    let mut scratch: Vec<u8> = Vec::new();
    for (off, n) in slices(cfg, data.len()) {
        let r = if cfg.scrub {
            // Scrub needs a buffer the driver owns: feed it, then overwrite. A decoder
            // that borrowed from the chunk rather than copying out of it reads 0xA5.
            scratch.clear();
            scratch.extend_from_slice(&data[off..off + n]);
            let r = d.feed(&scratch);
            scratch.fill(0xA5);
            r
        } else {
            d.feed(&data[off..off + n])
        };
        match r {
            // Both statuses are fine mid-stream: `Complete` says these bytes ended on a
            // field boundary, `Incomplete` that they ended inside one. Neither answers
            // whether the MESSAGE is done — `finish()` below does that.
            Ok(Status::Complete) | Ok(Status::Incomplete) => {}
            Err(e) => return Err(e.into()), // terminal
        }
    }
    d.finish()
}

// `OStream::flush` is fallible on corelib-rs (`Result<usize>`, since corelib-rs#86) and
// infallible on corelib-rs-no-std (a bare `usize`), and this file is one source for both.
// This trait accepts either. A refused flush is reported like a refused `with_flush`:
// exit 3, the backend cannot operate at this configuration.
trait FlushOutcome {
    fn or_exit(self);
}

impl FlushOutcome for usize {
    fn or_exit(self) {}
}

impl<E: std::fmt::Debug> FlushOutcome for Result<usize, E> {
    fn or_exit(self) {
        if let Err(e) = self {
            eprintln!("crucible-rust: OStream::flush refused: {:?}", e);
            std::process::exit(3);
        }
    }
}

// FOREIGN counts how often the sink was handed memory outside the installed output
// buffer, which CORELIB_PLAN §5.1.6 forbids (CONTRACT.md, "The sink never receives
// foreign memory"); main() reports it.
static FOREIGN: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);

// Which generated call produces the `A <hex>` payload. Both surfaces must emit
// identical bytes for one decoded value, and SOFAB_FLUSH must not change that: it hands
// the OStream an n-byte buffer with a sink, so the encoder crosses a buffer boundary at
// every offset — the encode-side mirror of SOFAB_CHUNK=1.
//
// Both surfaces are fallible since generator#673: `encode()` reports a value filled past
// its bound instead of truncating it, and `serialize()` surfaces the corelib's write
// error. Since generator#656 the bound refusal is a real outcome rather than a theoretical
// one — a value past a declared maxcount/maxlen/width is refused with Error::Argument — so
// the failure is returned, not unwrapped, and the caller reports it as the `E` verdict
// (oracle/canonical.md "The fifth verdict `E`"), never as a reject class or a panic.
fn encode_via(cfg: &StreamCfg, m: &Probe) -> Result<Vec<u8>, Error> {
    // SOFAB_ENCODE_FAIL=n (CONTRACT.md): a destination of n bytes with NO sink, so a
    // message that does not fit is REFUSED (Error::BufferFull) rather than truncated —
    // §5.1 forbids returning partial output as if it were complete. It is also the only
    // way the `E` mapping ever runs: from the wire that branch is unreachable, because
    // every value re-encoded here came out of this driver's own decoder.
    if cfg.fail > 0 {
        let mut buf = vec![0u8; cfg.fail];
        let mut os = sofab::OStream::new(&mut buf);
        m.serialize(&mut os)?;
        let used = os.bytes_used();
        return Ok(buf[..used].to_vec());
    }
    if cfg.enc == EncSurface::New {
        // `encode()` is Vec<u8> on std and heapless::Vec<u8, MAX_SIZE> on no-std;
        // iterate rather than convert, so this one line compiles for both.
        return Ok(m.encode()?.iter().copied().collect());
    }
    let cap = if cfg.flush > 0 { cfg.flush } else { Probe::MAX_SIZE };
    let mut buf = vec![0u8; std::cmp::max(cap, 1)];
    let mut out: Vec<u8> = Vec::new();
    {
        // Addresses, because `buf` itself is mutably borrowed by the stream.
        let installed = buf.as_ptr_range();
        let (lo, hi) = (installed.start as usize, installed.end as usize);
        let sink = |data: &[u8]| {
            let got = data.as_ptr_range();
            if (got.start as usize) < lo || (got.end as usize) > hi {
                FOREIGN.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            }
            out.extend_from_slice(data)
        };
        // `with_flush` is fallible since corelib-rs#86 (it always was on
        // corelib-rs-no-std): it enforces the CORELIB_PLAN §5.1 streaming minimum,
        // `buflen - offset >= MIN_OUTPUT_BUFFER`, and refuses a smaller buffer at the
        // installation. Report that refusal as exit 3 — "this backend cannot operate at
        // this configuration" — rather than unwrapping, so the oracle sees the buffer
        // size the port declined instead of a panic.
        let mut os = match sofab::OStream::with_flush(&mut buf, 0, sink) {
            Ok(os) => os,
            Err(e) => {
                eprintln!(
                    "crucible-rust: OStream::with_flush refused a {}-byte buffer \
                     (MIN_OUTPUT_BUFFER={}): {:?}",
                    buf.len(),
                    sofab::MIN_OUTPUT_BUFFER,
                    e
                );
                std::process::exit(3);
            }
        };
        m.serialize(&mut os)?;
        os.flush().or_exit();
    }
    Ok(out)
}

// One Error -> class mapping, used by BOTH verdicts that carry a class: the decode's
// `R` and the re-encode's `E`. The codes are the same taxonomy (CORELIB_PLAN §6.3);
// which half of the stack produced it is what the verdict letter says, not the class.
fn reject_class(e: Error) -> &'static str {
    match e {
        Error::InvalidMsg => "invalid_msg",
        Error::Argument => "argument",
        // Error::Usage was removed in corelib-rs#35 / corelib-rs-no-std#55; the
        // canonical "usage" class stays in oracle/canonical.md for the corelibs
        // that still have it. Anything unmapped falls through to "other".
        Error::BufferFull => "buffer_full",
        _ => "other", // Error is #[non_exhaustive]
    }
}

// ---- materialized value dump (oracle/materialized.md), SOFAB_MATERIALIZE=1 -------
//
// The default accept path re-encodes the decoded value to wire (schema-agnostic,
// but blind to a decode that differs only where the sparse-canonical wire elides —
// canonical.md §Tradeoff). This path instead walks the DECODED value and dumps every
// field + every array element explicitly, matching engine/structured/materialize.py
// byte-for-byte. Every array — numeric/fp as well as the wrappers — is a
// length-carrying container (`Vec` / `heapless::Vec`) whose length is what the decoder
// read, and omitted scalar fp fields decode to their +0.0 default, so we dump the
// value as-is with no normalization.
//
// The walker itself is NOT hand-written: `materialize_gen.py` unrolls the schema
// descriptor (oracle/materialized-schema.json) into straight-line field-access code
// at build time, and build.sh drops it beside this file as `materialize_gen.rs`
// (Rust has no runtime reflection, so a runtime table cannot drive it — the source is
// generated instead). A schema change regenerates the walker with zero edits here.
//
// The generated `pub fn materialize(m: &Probe) -> String` compiles for BOTH corelibs:
// it touches only member APIs shared by the std and no_std container flavors
// (`.as_bytes()` on strings, slice-deref `&x[..]` on blobs, `.iter()` over the
// wrappers — the numeric/fp scalar and array fields are identical in both) and builds
// its output with `core::fmt::Write` into a `String` (the driver binary is always std
// for both corelib variants). We then write those bytes to the std::io sink exactly as
// the round-trip path does.
include!("materialize_gen.rs");

// One-shot whole-buffer decode. On rs, try_decode writes into a destination the caller
// owns (generator#755); a fresh default one per input keeps it a one-shot decode.
// rs-no-std did not take the reuse (corelib-rs-no-std#133) and still returns the value.
#[cfg(crucible_reuse)]
fn one_shot(data: &[u8]) -> Result<Probe, DecodeError> {
    let mut m = Probe::default();
    Probe::try_decode(data, &mut m).map(|()| m)
}
#[cfg(not(crucible_reuse))]
fn one_shot(data: &[u8]) -> Result<Probe, DecodeError> {
    Probe::try_decode(data)
}

// SOFAB_REUSE=1 (CONTRACT.md, "Reused destination"): every record decodes into ONE
// destination held for the whole run. try_decode resets it first and writes into the
// storage it holds, so the line must equal the fresh-destination one. The clone is
// only what the output path reads; the decode itself went into the reused value.
#[cfg(crucible_reuse)]
type Reused = Option<Probe>;
#[cfg(crucible_reuse)]
fn reuse_dest() -> Reused {
    let on = matches!(std::env::var("SOFAB_REUSE").as_deref(), Ok(v) if !v.is_empty() && v != "0");
    if on {
        eprintln!("crucible-rust: reuse=1");
    }
    on.then(Probe::default)
}
#[cfg(crucible_reuse)]
fn decode_into(dest: &mut Reused, data: &[u8]) -> Result<Probe, DecodeError> {
    match dest {
        Some(m) => Probe::try_decode(data, m).map(|()| m.clone()),
        None => one_shot(data),
    }
}
// rs-no-std has no decode into a caller-owned destination (corelib-rs-no-std#133), so
// SOFAB_REUSE is refused (exit 3) rather than answered by a fresh decode.
#[cfg(not(crucible_reuse))]
type Reused = ();
#[cfg(not(crucible_reuse))]
fn reuse_dest() -> Reused {
    if matches!(std::env::var("SOFAB_REUSE").as_deref(), Ok(v) if !v.is_empty() && v != "0") {
        eprintln!("crucible-rust: SOFAB_REUSE — this corelib's try_decode returns a new value \
                   (no reusable destination, corelib-rs-no-std#133)");
        std::process::exit(3);
    }
}
#[cfg(not(crucible_reuse))]
fn decode_into(_dest: &mut Reused, data: &[u8]) -> Result<Probe, DecodeError> {
    one_shot(data)
}

fn canonical(
    out: &mut impl Write,
    data: &[u8],
    materialize_mode: bool,
    cfg: &StreamCfg,
    dest: &mut Reused,
) {
    // The chunked path is taken ONLY when a chunking variable is set, so the default
    // stays the one-shot try_decode byte for byte — which is also what makes the gate
    // meaningful: it then compares two genuinely different code paths.
    let decoded = if cfg.split != 0 || cfg.chunk != 0 || cfg.scrub {
        decode_streamed(cfg, data)
    } else {
        decode_into(dest, data)
    };
    match decoded {
        Ok(m) => {
            if materialize_mode {
                // COMPLETE, materialize mode: dump the decoded value (materialized.md).
                let _ = write!(out, "A ");
                let _ = out.write_all(materialize(&m).as_bytes());
                let _ = writeln!(out);
                return;
            }
            // COMPLETE: re-encode the decoded value -> hex, through whichever encode
            // surface SOFAB_ENCODE selects (default: the allocating encode()).
            let bytes = match encode_via(cfg, &m) {
                Ok(bytes) => bytes,
                Err(e) => {
                    // The decode ACCEPTED and the re-encode of that value was
                    // REFUSED: the `E` verdict, not a reject class (generator#656
                    // refuses a value past a declared maxcount/maxlen/width with
                    // Error::Argument). `R` here would claim the input was
                    // malformed, which is the opposite of what the decode said.
                    let _ = writeln!(out, "E {}", reject_class(e));
                    return;
                }
            };
            let _ = write!(out, "A ");
            for b in bytes.iter() {
                let _ = write!(out, "{:02x}", b);
            }
            let _ = writeln!(out);
        }
        Err(DecodeError::Incomplete) => {
            // INCOMPLETE (MESSAGE_SPEC §7): the bytes end mid-message — the third
            // canonical verdict, neither accept (A) nor reject (R). Not an error, which
            // is why it reaches us as its own `DecodeError` arm rather than out of
            // `sofab::Error`: the corelib handed the end-of-input judgement to the
            // caller (§5.2.4) and the generated entry point, holding the whole buffer,
            // made it.
            let _ = writeln!(out, "I");
        }
        #[cfg(crucible_limit)]
        Err(DecodeError::Sofab(Error::LimitExceeded)) => {
            // LIMIT_EXCEEDED (generator#102, limit mode only): a configured
            // receiver-side cap on a schema-unbounded field was exceeded. A policy
            // rejection distinct from INVALID — its own verdict `L`, not `R`.
            let _ = writeln!(out, "L");
        }
        Err(DecodeError::Sofab(e)) => {
            let _ = writeln!(out, "R {}", reject_class(e));
        }
    }
}

fn main() {
    // Materialize mode (oracle/materialized.md): on a COMPLETE decode, emit a value
    // dump instead of the re-encoded wire hex. Read once at startup; every other
    // verdict path is unaffected. The driver binary is std for both corelib variants,
    // so std::env is available under the no_std corelib too.
    let materialize_mode = std::env::var("SOFAB_MATERIALIZE").as_deref() == Ok("1");
    let cfg = read_stream_cfg();
    let mut dest = reuse_dest();

    let stdin = std::io::stdin();
    let mut r = stdin.lock();
    let stdout = std::io::stdout();
    let mut w = std::io::BufWriter::new(stdout.lock());

    let mut lenbuf = [0u8; 4];
    loop {
        match r.read_exact(&mut lenbuf) {
            Err(ref e) if e.kind() == std::io::ErrorKind::UnexpectedEof => break, // clean EOF
            Err(e) => {
                eprintln!("crucible-rust: short length prefix: {e}");
                std::process::exit(1);
            }
            Ok(()) => {}
        }
        let n = u32::from_le_bytes(lenbuf) as usize;
        let mut data = vec![0u8; n];
        if n > 0 {
            if let Err(e) = r.read_exact(&mut data) {
                eprintln!("crucible-rust: short payload: {e}");
                std::process::exit(1);
            }
        }
        canonical(&mut w, &data, materialize_mode, &cfg, &mut dest);
        w.flush().ok();
    }
    if cfg.enc == EncSurface::Stream && cfg.fail == 0 {
        let n = FOREIGN.load(std::sync::atomic::Ordering::Relaxed);
        eprintln!("crucible-rust: foreign sink handovers={n}");
        if n > 0 {
            eprintln!(
                "crucible-rust: CORELIB_PLAN §5.1.6: a sink only ever receives bytes \
                 inside the installed output buffer"
            );
            std::process::exit(1);
        }
    }
}
