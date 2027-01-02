// Crucible Kotlin Multiplatform driver — persistent replay front-end for the
// differential loop, shared by every KMP target.
//
// Speaks drivers/common/CONTRACT.md: reads length-prefixed records on stdin,
// decodes each into the probe message via the generated corelib-kotlin-mp code,
// and writes one canonical line (oracle/canonical.md) per record to stdout.
//
// ONE SOURCE, N TARGETS. corelib-kotlin-mp is a Kotlin Multiplatform library: one
// `commonMain` codec compiled for the JVM, for Kotlin/Native and for Node, with a
// per-target `expect`/`actual` for little-endian word access alone (byte-array
// VarHandles on the JVM, indexed shifts elsewhere). Those are different machine
// code paths through the same decoder, so they are different implementations to
// compare — the drivers/rust/ pattern, where one driver.rs serves corelib-rs and
// corelib-rs-no-std and both are registered in drivers/roster.
//
// Everything below is target-agnostic Kotlin. The three things a replay driver
// needs that common Kotlin has no API for — the environment, binary stdin, and
// stdout — come from `Io`, which each `io_<target>.kt` supplies for its target;
// build.sh compiles exactly one of them next to this file. That file also carries
// `main`, so this one has no entry point of its own.
//
// Single-pass decode via the generated status-returning `Probe.tryDecode(ByteArray,
// Probe)`: it feeds the bytes into the passed `Probe` and returns what `IStream.feed`
// answered, so one call yields both the three-valued VERDICT (its returned
// status, or the SofabException it throws on malformed input) and the decoded VALUE
// (the filled `Probe`, re-encoded for the A hex; an I carries no payload).
//
// The JVM coverage engine is Jazzer — see FuzzProbe.kt.
package crucible

import message.Probe
import org.sofabuffers.sofab.DecodeStatus
import org.sofabuffers.sofab.FlushSink
import org.sofabuffers.sofab.OStream
import org.sofabuffers.sofab.SofabError
import org.sofabuffers.sofab.SofabException

// Materialized value dump mode (oracle/materialized.md): when SOFAB_MATERIALIZE=1,
// an A (COMPLETE) decode emits a full walk of the decoded value instead of the
// re-encoded wire hex. I/R/L and the default (env unset) path are unchanged.
private val MATERIALIZE = Io.env("SOFAB_MATERIALIZE") == "1"

// ---- the streaming axes (drivers/common/CONTRACT.md) ------------------------
//
// The replay protocol hands each record over whole and re-encodes it with one call,
// so neither streaming surface of the generated API is reachable through it. Unset,
// every variable below is today's behaviour byte for byte.
//
// The generated Kotlin Decoder has no `status` accessor: each feed() RETURNS the
// status (CORELIB_PLAN §5.2.1), so the last feed()'s return IS the status CONTRACT.md
// rule 3 reads. Never finish() — it throws IllegalStateException when the stream
// ended mid-field, and routing the verdict through it would bake that into the
// canonical line.
private fun envInt(name: String): Int = Io.env(name)?.toIntOrNull() ?: 0

private val SPLIT = envInt("SOFAB_SPLIT")
private val CHUNK = envInt("SOFAB_CHUNK")
private val FLUSH = envInt("SOFAB_FLUSH")
// SOFAB_ENCODE_FAIL=n: the destination handed to the encoder takes n bytes.
private val FAIL_AFTER = envInt("SOFAB_ENCODE_FAIL")
private val SCRUB = Io.env("SOFAB_CHUNK_SCRUB").let { it != null && it.isNotEmpty() && it != "0" }
private val ENCODE = Io.env("SOFAB_ENCODE").let { if (it.isNullOrEmpty()) "new" else it }
private val CHUNKING = SPLIT != 0 || CHUNK != 0 || SCRUB

// SOFAB_REUSE=1 (CONTRACT.md, "Reused destination"): every record decodes into ONE
// destination held for the whole run; tryDecode(data, out) resets it first, so each line
// must equal the fresh-destination one. null = a fresh Probe per record.
private val REUSED: Probe? = Io.env("SOFAB_REUSE")
    .let { it != null && it.isNotEmpty() && it != "0" }
    .let { on -> if (on) { Io.err("crucible-kotlin: reuse=1"); Probe() } else null }

/** How the record is cut on its way in. Never an empty chunk, except that a 0-byte
 *  record is ONE empty chunk, fed once (CONTRACT.md rule 4): the decoder answers the
 *  empty message, not this driver. Each chunk is a fresh copy this driver owns, which
 *  is what makes SOFAB_CHUNK_SCRUB able to say anything. */
private fun chunksOf(data: ByteArray): List<ByteArray> {
    val out = ArrayList<ByteArray>()
    val len = data.size
    if (len > 0 && CHUNK > 0) {
        var o = 0
        while (o < len) {
            val n = if (CHUNK < len - o) CHUNK else len - o
            out.add(data.copyOfRange(o, o + n))
            o += n
        }
        return out
    }
    if (SPLIT > 0 && SPLIT < len) {
        out.add(data.copyOfRange(0, SPLIT))
        out.add(data.copyOfRange(SPLIT, len))
        return out
    }
    out.add(data.copyOf())
    return out
}

/** Growable byte sink for the two buffered encode surfaces: the OStream hands its
 *  buffer over here every time it fills, and §5.1 says a sink that returns without
 *  installing a replacement has COPIED — which is exactly what this does. */
private class ByteAcc {
    private var buf = ByteArray(256)
    private var n = 0

    fun append(data: ByteArray, off: Int, len: Int) {
        if (n + len > buf.size) {
            var cap = buf.size * 2
            while (cap < n + len) cap *= 2
            buf = buf.copyOf(cap)
        }
        data.copyInto(buf, n, off, off + len)
        n += len
    }

    fun toByteArray(): ByteArray = buf.copyOf(n)
}

/** How often the sink was handed memory outside the installed output buffer, which
 *  CORELIB_PLAN §5.1.6 forbids (CONTRACT.md, "The sink never receives foreign memory"). */
private var foreign = 0

/** Re-encode through the surface SOFAB_ENCODE selects. All three must emit
 *  identical bytes, and SOFAB_FLUSH must not change them either: it gives the
 *  OStream an n-byte buffer draining to a sink, so the encoder crosses a buffer
 *  boundary at every offset. corelib-kotlin-mp declares MIN_OUTPUT_BUFFER = 1
 *  (Sofab.MIN_OUTPUT_BUFFER), so every swept size is one it accepts. */
private fun encodeVia(m: Probe): ByteArray {
    // SOFAB_ENCODE_FAIL=n (CONTRACT.md): a destination of n bytes with NO sink, so a
    // message that does not fit is REFUSED (SofabError.BUFFER_FULL) rather than
    // truncated, and the `E` mapping runs for real — from the wire that branch is
    // unreachable, every value re-encoded here came out of this driver's own decoder.
    if (FAIL_AFTER > 0) {
        val small = ByteArray(FAIL_AFTER)
        val sos = OStream(small, 0)
        m.serialize(sos)
        sos.flush()
        return small.copyOf(sos.bytesUsed)
    }
    if (ENCODE == "new") return m.encode()
    val cap = if (FLUSH > 0) FLUSH else Probe.MAX_SIZE
    val acc = ByteAcc()
    val installed = ByteArray(cap)
    val os = OStream(
        installed,
        0,
        FlushSink { data, off, len ->
            if (data !== installed) foreign++
            acc.append(data, off, len)
        },
    )
    if (ENCODE == "to") {
        m.encodeTo(os) // serialize + flush, per the generated doc
    } else {
        m.serialize(os)
        os.flush()
    }
    return acc.toByteArray()
}

private fun rejectClass(e: SofabException): String = when (e.error) {
    // corelib-kotlin-mp carries the canonical category on the exception itself
    // (SofabError), so branch on it rather than string-matching messages. Its
    // SofabError has no USAGE member — CORELIB_PLAN §6.3 abolished that class.
    SofabError.INVALID_MSG -> "invalid_msg"
    SofabError.ARGUMENT -> "argument"
    SofabError.BUFFER_FULL -> "buffer_full"
    // LIMIT_EXCEEDED never reaches here on decode (errLine answers `L`); on the
    // encode path, and for any category a later corelib adds, it is outside the
    // canonical classes.
    else -> "other"
}

// LIMIT_EXCEEDED (generator#102, limit mode only) is a policy rejection distinct
// from INVALID and gets its own verdict `L`; everything else is an `R <class>`.
private fun errLine(e: SofabException): String =
    if (e.error == SofabError.LIMIT_EXCEEDED) "L" else "R " + rejectClass(e)

private const val HEX = "0123456789abcdef"

private fun acceptLine(m: Probe): String {
    // The A (COMPLETE) value: re-encode the decoded message -> hex (oracle/canonical.md).
    // A RE-ENCODE that was refused (generator#656: a value past a declared
    // count/maxlen/width is refused with SofabError.ARGUMENT) is the `E <class>`
    // verdict and never `R` — the decode just accepted these bytes, so calling them
    // malformed says the opposite of what happened (oracle/canonical.md "The fifth
    // verdict `E`"). The generated encoder and the corelib throw SofabException
    // directly; anything else thrown is outside the taxonomy.
    val enc: ByteArray = try {
        encodeVia(m)
    } catch (e: SofabException) {
        return "E " + rejectClass(e)
    } catch (e: RuntimeException) {
        // An Error (stack overflow, out of memory) is not caught: it is a crash, and the
        // harness must see it as one rather than as a verdict line.
        return "E other"
    }
    val sb = StringBuilder(2 + enc.size * 2)
    sb.append("A ")
    for (b in enc) {
        val v = b.toInt() and 0xff
        sb.append(HEX[v ushr 4]).append(HEX[v and 0xf])
    }
    return sb.toString()
}

private fun canonical(data: ByteArray): String {
    // One pass: tryDecode fills `m` and returns the corelib's real three-valued
    // outcome (or throws SofabException on malformed input, MESSAGE_SPEC §7).
    var m = REUSED ?: Probe()
    // `var`, not `val`: the chunked branch below reassigns it once per fed chunk,
    // because the verdict now arrives as feed()'s return value rather than from a
    // status accessor (CORELIB_PLAN §5.2.1).
    var status: DecodeStatus
    try {
        if (CHUNKING) {
            // Chunked decode via the generated Decoder, taken ONLY when a chunking
            // variable is set — the default stays the one-shot tryDecode byte for
            // byte, which is also what makes the gate meaningful: it then compares
            // two genuinely different code paths. The verdict is the last feed()'s
            // return value, never finish(), which throws mid-field (CONTRACT.md).
            // chunksOf never returns an empty list, so `status` is always a real
            // feed() answer — a zero-length record is one empty chunk.
            val d = Probe.decoder()
            status = DecodeStatus.INCOMPLETE
            for (c in chunksOf(data)) {
                status = d.feed(c)
                // Scrub: the chunk is a copy the driver owns, so overwriting it
                // after feed exposes a decoder that borrowed instead of copying.
                if (SCRUB) c.fill(0xA5.toByte())
            }
            m = d.message
        } else {
            status = Probe.tryDecode(data, m)
        }
    } catch (e: SofabException) {
        // The corelib and the generated visitor throw SofabException itself (a
        // RuntimeException in corelib-kotlin-mp), never wrapped.
        return errLine(e)
    } catch (e: RuntimeException) {
        // Any other exception out of a decode is outside the taxonomy. An Error is not
        // caught: it is a crash, and the harness must see it as one.
        return "R other"
    }
    // INCOMPLETE (MESSAGE_SPEC §7): bytes end mid-message — the third canonical
    // verdict, neither accept (A) nor reject (R). Not an error. COMPLETE emits A.
    // INCOMPLETE is a bare `I` — the partial value is not a decode result and is never
    // re-encoded (oracle/canonical.md "The `I` line has no payload").
    if (status == DecodeStatus.INCOMPLETE) return "I"
    // Materialized mode replaces the A payload with the decoded-value dump
    // (oracle/materialized.md).
    if (MATERIALIZE) return "A " + materialize(m)
    return acceptLine(m)
}

/** Announce the resolved streaming configuration on stderr (never parsed).
 *  A driver that silently ignored these would be indistinguishable from one that
 *  honours them — stdout is identical either way — so this is what makes "it really
 *  re-feeds" checkable rather than asserted. */
private fun announce() {
    if (ENCODE != "new" && ENCODE != "to" && ENCODE != "stream") {
        Io.err("crucible-kotlin: unknown SOFAB_ENCODE=$ENCODE (this backend has new, to, stream)")
        Io.exit(2)
    }
    if (SPLIT != 0 || CHUNK != 0 || SCRUB || FLUSH != 0 || ENCODE != "new" ||
        FAIL_AFTER != 0
    ) {
        Io.err(
            "crucible-kotlin: streaming cfg split=$SPLIT chunk=$CHUNK" +
                " scrub=" + (if (SCRUB) 1 else 0) +
                " enc=$ENCODE flush=$FLUSH fail=$FAIL_AFTER",
        )
    }
}

/** The replay front-end: frame stdin into records, emit one canonical line each.
 *  Reads the whole framed stream before emitting (the comparator writes all inputs
 *  then reads all output — the drivers/ts and drivers/dart pattern), which also
 *  keeps this loop free of any per-target stream API. */
fun runDriver() {
    announce()
    val input = Io.readStdin()
    val out = StringBuilder()
    var p = 0
    while (p < input.size) {
        if (input.size - p < 4) {
            Io.err("crucible-kotlin: short length prefix")
            Io.exit(1)
        }
        val n = (input[p].toInt() and 0xff) or
            ((input[p + 1].toInt() and 0xff) shl 8) or
            ((input[p + 2].toInt() and 0xff) shl 16) or
            ((input[p + 3].toInt() and 0xff) shl 24)
        p += 4
        if (n < 0 || input.size - p < n) {
            Io.err("crucible-kotlin: short payload")
            Io.exit(1)
        }
        val data = input.copyOfRange(p, p + n)
        p += n
        out.append(canonical(data)).append('\n')
    }
    Io.out(out.toString())
    if (ENCODE != "new" && FAIL_AFTER == 0) {
        Io.err("crucible-kotlin: foreign sink handovers=$foreign")
        if (foreign > 0) {
            Io.err(
                "crucible-kotlin: CORELIB_PLAN §5.1.6: a sink only ever receives bytes " +
                    "inside the installed output buffer",
            )
            Io.exit(1)
        }
    }
}
