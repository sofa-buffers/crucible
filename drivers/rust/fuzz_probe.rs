// libFuzzer target for one Rust variant, built and run by scripts/fuzz-rust.sh, which
// prepends the preamble that brings `Probe` and `DecodeError` into scope (as build.sh does
// for driver.rs).
//
// One input exercises both decode paths and both encode paths, and they have to agree:
//   * the whole-buffer `try_decode` against the incremental `Decoder`, fed in small chunks;
//   * `encode()` against `serialize()` through a small buffer with a flush sink;
//   * `encode()` against itself after another decode: the value must survive the round trip.
// The chunk size comes from the length, so an input stays a plain message and can go into
// the shared corpus unchanged.
//
// A panic is a finding: a disagreement, an encoder that refuses what its own decoder
// accepted (the `E` verdict, oracle/canonical.md), or a panic in the generated code or the
// corelib. Cross-implementation divergence is the differential run's to find, not this one's.
#![no_main]
use libfuzzer_sys::fuzz_target;

#[cfg(crucible_reuse)]
fn whole(data: &[u8]) -> Result<Probe, DecodeError> {
    let mut m = Probe::default();
    Probe::try_decode(data, &mut m).map(|()| m)
}
#[cfg(not(crucible_reuse))]
fn whole(data: &[u8]) -> Result<Probe, DecodeError> {
    Probe::try_decode(data)
}

fn chunked(data: &[u8], n: usize) -> Result<Probe, DecodeError> {
    let mut d = Probe::decoder();
    for c in data.chunks(n) {
        let _ = d.feed(c)?;   // Incomplete is not an error in mid-stream; every Err is terminal
    }
    d.finish()
}

fn streamed(m: &Probe, n: usize) -> Vec<u8> {
    let mut out: Vec<u8> = Vec::new();
    let mut buf = vec![0u8; n.max(sofab::MIN_OUTPUT_BUFFER)];
    {
        let sink = |d: &[u8]| out.extend_from_slice(d);
        let mut os = sofab::OStream::with_flush(&mut buf, 0, sink).expect("with_flush refused");
        m.serialize(&mut os).expect("serialize() refused a value try_decode() accepted");
        let _ = os.flush();   // a count on one corelib, a Result on the other
    }
    out
}

fuzz_target!(|data: &[u8]| {
    let n = data.len() % 7 + 1;
    let a = whole(data);
    let b = chunked(data, n);
    match (a, b) {
        (Ok(a), Ok(b)) => {
            let wire: Vec<u8> = a
                .encode()
                .expect("encode() refused a value try_decode() accepted")
                .iter()
                .copied()
                .collect();
            let other: Vec<u8> = b.encode().expect("encode() after chunks").iter().copied().collect();
            assert!(wire == other, "chunks of {n}: a different value\n whole:  {wire:02x?}\n chunks: {other:02x?}");
            let s = streamed(&a, n);
            assert!(wire == s, "a {n}-byte output buffer: different bytes\n encode: {wire:02x?}\n stream: {s:02x?}");
            let again: Vec<u8> = whole(&wire)
                .unwrap_or_else(|e| panic!("decode refused the encoder's own bytes: {e:?}\n {wire:02x?}"))
                .encode()
                .expect("encode() after the round trip")
                .iter()
                .copied()
                .collect();
            assert!(wire == again, "round trip: different bytes\n first:  {wire:02x?}\n second: {again:02x?}");
        }
        (Err(a), Err(b)) => {
            let (a, b) = (format!("{a:?}"), format!("{b:?}"));
            assert!(a == b, "chunks of {n}: whole says {a}, chunks say {b}");
        }
        (a, b) => panic!("chunks of {n}: whole ok={}, chunks ok={}", a.is_ok(), b.is_ok()),
    }
});
