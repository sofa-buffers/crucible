// Crucible Dart driver — persistent replay front-end for the differential loop.
//
// Speaks drivers/common/CONTRACT.md: reads length-prefixed records from stdin
// (a stream of <u32 little-endian len><N payload bytes>), decodes each into the
// probe message via the generated corelib-dart code, and writes one canonical
// line per record (oracle/canonical.md) to stdout, in input order.
//
// Decode is status-returning (MESSAGE_SPEC §7): Probe.tryDecode fills the message
// and returns the terminal DecodeStatus, with schema-bound violations (over-count,
// over-index, over-maxlen) folded into `invalid` via the generated sticky flag.
// The mapping to the canonical verdict is 1:1 — complete→A, incomplete→I,
// invalid→R, limitExceeded→L — the same shape as the Go driver.
//
// There is no Dart coverage front-end (meta: framework=none): Dart has no
// first-party libFuzzer. This file is the replay path only.
import 'dart:io';
import 'dart:typed_data';

import 'package:sofa_buffers_corelib/sofa_buffers_corelib.dart' as sofab;
import 'message.dart';
import 'materialize_gen.dart';

// SOFAB_MATERIALIZE=1 selects the materialized-value dump (oracle/materialized.md)
// on a COMPLETE decode instead of the round-trip hex; unset keeps the default
// round-trip path. Only the `A` payload changes.
final bool _materialize = Platform.environment['SOFAB_MATERIALIZE'] == '1';

const _hexDigits = '0123456789abcdef';

String _hex(Uint8List b) {
  final sb = StringBuffer();
  for (final x in b) {
    sb.write(_hexDigits[(x >> 4) & 0xf]);
    sb.write(_hexDigits[x & 0xf]);
  }
  return sb.toString();
}

// ---- the streaming axes (drivers/common/CONTRACT.md) -------------------------
//
// The replay protocol hands each record over whole and re-encodes it with one call,
// so neither streaming surface of the generated API is reachable through it. Unset,
// every variable below is today's behaviour byte for byte.
//
// Dart is the backend the contract's finish() rule was written for: ProbeDecoder's
// finish() returns NULL where the others throw, so routing the verdict through it
// would put a backend difference into the canonical line. The verdict is what the
// last feed() returned instead — dart was the last backend still carrying a `status`
// accessor beside feed, which §5.2.1 forbids ("no second place to ask"), and
// generator#555 took it off.
int _envInt(String name) => int.tryParse(Platform.environment[name] ?? '') ?? 0;

final int _split = _envInt('SOFAB_SPLIT');
final int _chunk = _envInt('SOFAB_CHUNK');
final int _flush = _envInt('SOFAB_FLUSH');
// SOFAB_ENCODE_FAIL=n: the destination handed to the encoder takes n bytes.
final int _encodeFail = _envInt('SOFAB_ENCODE_FAIL');
final bool _scrub = (Platform.environment['SOFAB_CHUNK_SCRUB'] ?? '').isNotEmpty &&
    Platform.environment['SOFAB_CHUNK_SCRUB'] != '0';
final String _encode = (Platform.environment['SOFAB_ENCODE'] ?? '').isEmpty
    ? 'new'
    : Platform.environment['SOFAB_ENCODE']!;
final bool _chunking = _split != 0 || _chunk != 0 || _scrub;

// SOFAB_REUSE=1 (CONTRACT.md, "Reused destination"): every record decodes into ONE
// destination held for the whole run; tryDecode(data, out) resets it first, so each
// line must equal the fresh-destination one. null = a fresh Probe per record.
final Probe? _reused = () {
  final s = Platform.environment['SOFAB_REUSE'] ?? '';
  if (s.isEmpty || s == '0') return null;
  stderr.writeln('crucible-dart: reuse=1');
  return Probe();
}();

void _checkCfg() {
  if (_encode != 'new' && _encode != 'to' && _encode != 'stream') {
    stderr.writeln('crucible-dart: unknown SOFAB_ENCODE=$_encode '
        '(this backend has new, to, stream)');
    exit(2);
  }
  // Announce on stderr (never parsed). A driver that silently ignored these would
  // be indistinguishable from one that honours them — stdout is identical either
  // way — so this makes "it really re-feeds" checkable rather than asserted.
  if (_split != 0 ||
      _chunk != 0 ||
      _scrub ||
      _flush != 0 ||
      _encode != 'new' ||
      _encodeFail != 0) {
    stderr.writeln('crucible-dart: streaming cfg split=$_split chunk=$_chunk '
        'scrub=${_scrub ? 1 : 0} enc=$_encode flush=$_flush fail=$_encodeFail');
  }
}

// How the record is cut on its way in. Never an empty chunk, except that a 0-byte
// record is exactly one empty chunk, fed once like any other (CONTRACT rule 4).
List<Uint8List> _chunksOf(Uint8List data) {
  final len = data.length;
  if (_chunk > 0 && len > 0) {
    final out = <Uint8List>[];
    for (var o = 0; o < len; o += _chunk) {
      out.add(Uint8List.fromList(data.sublist(o, o + _chunk > len ? len : o + _chunk)));
    }
    return out;
  }
  if (_split > 0 && _split < len) {
    return [
      Uint8List.fromList(data.sublist(0, _split)),
      Uint8List.fromList(data.sublist(_split)),
    ];
  }
  return [Uint8List.fromList(data)];
}

// How often the sink was handed memory outside the installed output buffer, which
// CORELIB_PLAN §5.1.6 forbids (CONTRACT.md, "The sink never receives foreign memory").
int _foreign = 0;

// Re-encode through the surface SOFAB_ENCODE selects. All three must emit identical
// bytes, and SOFAB_FLUSH must not change them either: it gives the Encoder an
// n-byte buffer draining to a sink, so the encoder crosses a buffer boundary at
// every offset.
Uint8List _encodeVia(Probe m) {
  // SOFAB_ENCODE_FAIL=n (CONTRACT.md): a destination of n bytes with NO sink
  // (`Encoder.overBuffer`), so a message that does not fit is REFUSED
  // (invalidArgument / bufferFull) rather than truncated, and the `E` mapping runs for
  // real — from the wire that branch is unreachable, because every value re-encoded
  // here came out of this driver's own decoder and is in-bounds by construction.
  if (_encodeFail > 0) {
    final enc = sofab.Encoder.overBuffer(Uint8List(_encodeFail));
    m.serialize(enc);
    return Uint8List.fromList(enc.written);
  }
  if (_encode == 'new') return m.encode();
  final builder = BytesBuilder(copy: true);
  // corelib-dart#62 dropped `bufferSize:`: per CORELIB_PLAN §5.1 the corelib
  // allocates no output buffer, so the caller supplies one. A buffer below
  // `minOutputBuffer` is refused at the handover with `invalidArgument` — report
  // that as exit 3 ("cannot operate at this configuration") rather than letting
  // the exception escape, so the oracle sees the size the port declined.
  // Unset SOFAB_FLUSH means one buffer big enough for any conformant value, and the
  // generated code states what that is — `Probe.maxSize`, the schema's worst case, the
  // same number `encode()` allocates. It was a hardcoded 4096 until 2026-10-12: a magic
  // number that happened to be larger than this schema's 1231 and would quietly start
  // flushing mid-message on a bigger one, turning the no-flush baseline into a flushing
  // run that nothing announced.
  final cap = _flush > 0 ? _flush : Probe.maxSize;
  final installed = Uint8List(cap);
  final sofab.Encoder enc;
  try {
    enc = sofab.Encoder((chunk) {
      // `installed` is the whole of its backing store, so a view over the same store
      // is a window into it.
      if (chunk.buffer != installed.buffer) _foreign++;
      builder.add(chunk);
    }, buffer: installed);
  } on sofab.SofabException catch (e) {
    stderr.writeln('crucible-dart: Encoder refused a $cap-byte buffer '
        '(MIN_OUTPUT_BUFFER=${sofab.minOutputBuffer}): $e');
    exit(3);
  }
  if (_encode == 'to') {
    m.encodeTo(enc);
  } else {
    m.serialize(enc);
  }
  enc.flush();
  return builder.toBytes();
}

// The class a refused re-encode carries. corelib-dart puts the canonical category on
// the exception itself, so branch on it rather than on the message text.
String _encodeClass(sofab.SofabException e) {
  switch (e.code) {
    case sofab.SofabError.invalidArgument:
      return 'argument';
    case sofab.SofabError.bufferFull:
      return 'buffer_full';
    default:
      return 'other';
  }
}

// canonical produces the one canonical line for a single candidate input
// (oracle/canonical.md: decode -> re-encode -> hex on COMPLETE).
String canonical(Uint8List data) {
  final out = _reused ?? Probe();
  // `var`, not `final`: the chunked branch reassigns it once per fed chunk, because
  // the verdict is the last feed()'s return value (§5.2.1, generator#555).
  sofab.DecodeStatus st;
  try {
    if (_chunking) {
      // Chunked decode via the generated ProbeDecoder, taken ONLY when a chunking
      // variable is set — the default stays the one-shot tryDecode byte for byte,
      // which is what makes the gate meaningful: it then compares two genuinely
      // different code paths. Verdict from the last feed(), never from finish()
      // (CONTRACT rule 3: finish() returns null here where other backends throw).
      // There is always at least one chunk, so `st` is always a feed()'s answer.
      final d = Probe.decoder(out);
      st = sofab.DecodeStatus.incomplete;
      for (final c in _chunksOf(data)) {
        st = d.feed(c);
        // Scrub: the chunk is a copy the driver owns, so overwriting it after feed
        // exposes a decoder that borrowed instead of copying.
        if (_scrub) c.fillRange(0, c.length, 0xA5);
      }
    } else {
      st = Probe.tryDecode(data, out);
    }
  } on StackOverflowError {
    rethrow; // a crash, and the harness must see it as one
  } on OutOfMemoryError {
    rethrow;
  } catch (_) {
    // The generated tryDecode is not expected to throw on any input; if it does
    // that is itself worth surfacing, mapped to the coarse `other` reject class.
    return 'R other';
  }

  // An exhaustive switch (no `default`): a status corelib-dart adds later fails the
  // build here instead of falling through to an accept.
  switch (st) {
    case sofab.DecodeStatus.complete:
      break;
    // INCOMPLETE (MESSAGE_SPEC §7): bytes end inside a field/varint or an open
    // sequence — the third verdict, neither accept nor reject. Bare `I`.
    case sofab.DecodeStatus.incomplete:
      return 'I';
    // LIMIT_EXCEEDED (generator#102, limit mode only): a configured receiver-side
    // cap on a schema-unbounded field. A policy rejection distinct from INVALID.
    case sofab.DecodeStatus.limitExceeded:
      return 'L';
    // INVALID: malformed regardless of what follows. Reject class is coarse
    // (soft axis, see oracle/policy.yaml) — the status carries no finer code.
    case sofab.DecodeStatus.invalid:
      return 'R invalid_msg';
  }

  // COMPLETE. In materialize mode, dump the decoded value (oracle/materialized.md);
  // otherwise re-encode with the corelib's own sparse-canonical encoder and emit the
  // lowercase hex (schema-agnostic; folds in the round-trip oracle).
  if (_materialize) return 'A ${materialize(out)}';
  try {
    return 'A ${_hex(_encodeVia(out))}';
  } on sofab.SofabException catch (e) {
    // The decode ACCEPTED and the re-encode of that value was REFUSED: the `E`
    // verdict, never a reject class — the input was not malformed, this
    // implementation just will not write back what it read. Since generator#656 a
    // value past a declared maxcount/maxlen/width is refused with invalidArgument
    // (oracle/canonical.md "The fifth verdict `E`").
    return 'E ${_encodeClass(e)}';
  } on StackOverflowError {
    rethrow; // a crash, and the harness must see it as one
  } on OutOfMemoryError {
    rethrow;
  } catch (_) {
    return 'E other';
  }
}

Future<void> main() async {
  _checkCfg();
  // Read the whole framed stream (the comparator writes it all, then reads our
  // stdout after we exit — see oracle/comparator.py run_driver). The corpus fits
  // in memory; this mirrors the TypeScript driver.
  final bb = BytesBuilder(copy: false);
  await for (final chunk in stdin) {
    bb.add(chunk);
  }
  final data = bb.toBytes();
  final bd = ByteData.sublistView(data);

  final sb = StringBuffer();
  var off = 0;
  while (off + 4 <= data.length) {
    final n = bd.getUint32(off, Endian.little);
    off += 4;
    if (off + n > data.length) break; // incomplete trailing frame — stop cleanly
    final rec = Uint8List.sublistView(data, off, off + n);
    off += n;
    sb.writeln(canonical(rec));
  }
  stdout.write(sb.toString());
  await stdout.flush();
  if (_encode != 'new' && _encodeFail == 0) {
    stderr.writeln('crucible-dart: foreign sink handovers=$_foreign');
    if (_foreign > 0) {
      stderr.writeln('crucible-dart: CORELIB_PLAN §5.1.6: a sink only ever receives '
          'bytes inside the installed output buffer');
      exitCode = 1;
    }
  }
}
