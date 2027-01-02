// Crucible C# driver — persistent replay front-end for the differential loop.
//
// Speaks drivers/common/CONTRACT.md: reads length-prefixed records on stdin,
// decodes each into the probe message via the generated corelib-cs code, and
// writes one canonical line (oracle/canonical.md) per record to stdout.
//
// Verdict is three-valued (oracle/canonical.md, MESSAGE_SPEC §7): A COMPLETE /
// I INCOMPLETE / R INVALID. Single-pass decode via the generated status-returning
// `Probe.TryDecode(byte[], out Probe)` (sofabgen 0.16.0 — G-0008 fixed, see
// docs/SOFABGEN.md): it feeds the bytes AND returns the terminal `DecodeStatus`,
// so one call yields both the verdict (its returned status, or the SofabException
// it throws on malformed input) and the decoded value (`msg`, re-encoded for the
// hex on a COMPLETE decode). This replaces the earlier two-pass workaround that
// re-ran `IStream.Feed` against a null visitor because `Probe.Decode` discarded
// the status.
//
// The C# coverage engine is SharpFuzz — see Fuzz.cs.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using System.Text.Json;
using sofab;
using Message;

namespace Crucible;

internal static class Driver
{
    // Materialized value dump (oracle/materialized.md), SOFAB_MATERIALIZE=1.
    // On a COMPLETE decode this walks the DECODED value and dumps every field +
    // every array element explicitly, instead of re-encoding to wire hex. The walk
    // is SCHEMA-AGNOSTIC: it is driven entirely by the generated descriptor
    // (engine/structured/schema.py → oracle/materialized-schema.json), reflecting
    // field values out of the generated Message.cs classes by name. Nothing about
    // the message's structure is hardcoded here — only the per-kind LEAF formatting
    // is (u/s/fp32/fp64/string/blob). The engine/structured/materialize.py reference
    // is ground truth; this output must equal it byte-for-byte. fp32 is printed
    // straight from its float bit pattern (the corelib decodes it as a native float,
    // so no widen/repack fidelity caveat applies here — contrast the Python driver).
    private static readonly bool Materialize =
        Environment.GetEnvironmentVariable("SOFAB_MATERIALIZE") == "1";

    // A descriptor node (recursive): the generated schema shape, loaded at startup.
    // Leaf: id/name/kind. struct: +fields. array: +elem(u|s|bool|enum|bitfield|fp32|fp64)+count.
    // wrapper: +elem(string|blob)+count.
    private sealed class SchemaNode
    {
        public int Id;
        public string Name;
        public string Kind;
        public string Elem;
        public int Count;
        public List<SchemaNode> Fields;
        public SchemaNode Item;   // node_wrapper: the (nameless) element node
    }

    // The generated message descriptor's top-level fields, loaded only in
    // materialize mode (parsing is skipped entirely on the default hex path).
    private static readonly List<SchemaNode> Schema = Materialize ? LoadSchema() : null;

    private static List<SchemaNode> LoadSchema()
    {
        string path = Environment.GetEnvironmentVariable("SOFAB_MATERIALIZE_SCHEMA")
            ?? "oracle/materialized-schema.json";
        using var doc = JsonDocument.Parse(File.ReadAllText(path));
        var fields = new List<SchemaNode>();
        foreach (var f in doc.RootElement.GetProperty("fields").EnumerateArray())
            fields.Add(ParseNode(f));
        return fields;
    }

    private static SchemaNode ParseNode(JsonElement e)
    {
        var n = new SchemaNode
        {
            Id = e.TryGetProperty("id", out var idp) ? idp.GetInt32() : 0,
            Kind = e.GetProperty("kind").GetString(),
        };
        if (e.TryGetProperty("name", out var nm)) n.Name = nm.GetString();
        if (e.TryGetProperty("elem", out var el)) n.Elem = el.GetString();
        if (e.TryGetProperty("count", out var ct)) n.Count = ct.GetInt32();
        if (e.TryGetProperty("fields", out var fs))
        {
            n.Fields = new List<SchemaNode>();
            foreach (var c in fs.EnumerateArray()) n.Fields.Add(ParseNode(c));
        }
        if (e.TryGetProperty("item", out var it)) n.Item = ParseNode(it);
        // union: the options (ordinary nodes, sorted by id) share the Fields slot.
        if (e.TryGetProperty("options", out var os))
        {
            n.Fields = new List<SchemaNode>();
            foreach (var c in os.EnumerateArray()) n.Fields.Add(ParseNode(c));
        }
        return n;
    }

    private static string Hex(byte[] b)
    {
        var sb = new StringBuilder(b.Length * 2);
        foreach (byte x in b) sb.Append(x.ToString("x2", CultureInfo.InvariantCulture));
        return sb.ToString();
    }

    private static string U(ulong v) => "u" + v.ToString(CultureInfo.InvariantCulture);
    private static string S(long v) => "s" + v.ToString(CultureInfo.InvariantCulture);
    private static string F32(float x) =>
        "f" + ((uint)BitConverter.SingleToInt32Bits(x)).ToString("x8", CultureInfo.InvariantCulture);
    private static string F64(double x) =>
        "F" + ((ulong)BitConverter.DoubleToInt64Bits(x)).ToString("x16", CultureInfo.InvariantCulture);

    private static string T(string s)
    {
        byte[] b = Encoding.UTF8.GetBytes(s ?? "");
        return "t" + b.Length.ToString(CultureInfo.InvariantCulture) + ":" + Hex(b);
    }

    private static string B(byte[] bb)
    {
        bb ??= Array.Empty<byte>();
        return "b" + bb.Length.ToString(CultureInfo.InvariantCulture) + ":" + Hex(bb);
    }

    // Format one leaf value per its descriptor kind (oracle/materialized.md §Grammar).
    // The element declared type (u/s/fp32/fp64/string/blob) comes from the schema, so
    // array/wrapper elements reuse this exactly as scalar leaves do.
    private static string Leaf(string kind, object v) => kind switch
    {
        "u" => U(Convert.ToUInt64(v, CultureInfo.InvariantCulture)),
        // §4.4 boolean: the unsigned value it is on the wire — u1/u0. Converted rather
        // than cast, so a raw (non-normalized) numeric value would render as itself.
        "bool" => U(Convert.ToUInt64(v, CultureInfo.InvariantCulture)),
        // enum / bitfield: the integer value, like s / u (the generated API holds a
        // native enum / [Flags] type; Convert reads its underlying integer).
        "enum" => S(Convert.ToInt64(v, CultureInfo.InvariantCulture)),
        "bitfield" => U(Convert.ToUInt64(v, CultureInfo.InvariantCulture)),
        "s" => S(Convert.ToInt64(v, CultureInfo.InvariantCulture)),
        "fp32" => F32(Convert.ToSingle(v, CultureInfo.InvariantCulture)),
        "fp64" => F64(Convert.ToDouble(v, CultureInfo.InvariantCulture)),
        "string" => T((string)v),
        "blob" => B((byte[])v),
        _ => throw new InvalidOperationException("unhandled leaf kind " + kind),
    };

    // Read a message field/property by its schema name via reflection. corelib-cs's
    // generated Message.cs names members with the schema's exact casing (snake_case,
    // e.g. bytes_field / string_array) and exposes them as public fields; a property
    // is accepted too, so this survives a codegen convention change.
    private static object GetMember(object obj, string name, out Type declared)
    {
        Type t = obj.GetType();
        var f = t.GetField(name);
        if (f != null) { declared = f.FieldType; return f.GetValue(obj); }
        var p = t.GetProperty(name);
        if (p != null) { declared = p.PropertyType; return p.GetValue(obj); }
        // A union's option accessors are PascalCase (as_u16 -> AsU16): match ignoring
        // case and underscores.
        string flat = name.Replace("_", "");
        foreach (var q in t.GetProperties())
            if (string.Equals(q.Name, flat, StringComparison.OrdinalIgnoreCase))
            { declared = q.PropertyType; return q.GetValue(obj); }
        throw new MissingMemberException(t.Name, name);
    }

    // Generic, schema-driven walk of the decoded value. Structure comes entirely from
    // the descriptor node; only Leaf() is schema-specific (per-kind formatting).
    private static string Walk(SchemaNode node, object value)
    {
        switch (node.Kind)
        {
            case "struct":
                return WalkStruct(node.Fields, value);
            case "union":
            {
                // Exactly one option is held, so read the tag (Which) and emit only that
                // option; testing every option for a non-default value would lose a held
                // option that sits at its own default.
                int which = Convert.ToInt32(GetMember(value, "Which", out _), CultureInfo.InvariantCulture);
                SchemaNode opt = node.Fields.Find(o => o.Id == which)
                    ?? throw new InvalidOperationException("union tag " + which + " names no option");
                object ov = GetMember(value, opt.Name, out Type ot);
                if (opt.Kind == "struct" && ov == null) ov = Activator.CreateInstance(ot);
                return "{" + which.ToString(CultureInfo.InvariantCulture) + ":" + Walk(opt, ov) + "}";
            }
            case "array":
            {
                // Fixed-count numeric/fp array: the generated decoder allocates it at the
                // wire count M (`new T[count]`, count <= the schema's N), so every element
                // it holds is emitted and its length is the signal (oracle/materialized.md).
                // IList, not Array: the backend emits `T[]` for a numeric element type
                // but `List<bool>` for a boolean one, and both implement IList.
                var arr = (System.Collections.IList)value;
                var sb = new StringBuilder("[");
                for (int i = 0; i < arr.Count; i++)
                {
                    if (i > 0) sb.Append(',');
                    sb.Append(Leaf(node.Elem, arr[i]));
                }
                return sb.Append(']').ToString();
            }
            case "wrapper":
            {
                // string_array / blob_array: the decoded container is already grown to
                // highest-populated index + 1 with interior gaps as empty elements —
                // emit all Count elements in index order.
                var list = (System.Collections.IList)value;
                var sb = new StringBuilder("[");
                for (int i = 0; i < list.Count; i++)
                {
                    if (i > 0) sb.Append(',');
                    sb.Append(Leaf(node.Elem, list[i]));
                }
                return sb.Append(']').ToString();
            }
            case "node_wrapper":
            {
                // Dynamic array whose elements are walked through the item node (a union
                // or another node_wrapper); container length as-is, nothing padded.
                var list = (System.Collections.IList)value;
                var sb = new StringBuilder("[");
                for (int i = 0; i < list.Count; i++)
                {
                    if (i > 0) sb.Append(',');
                    sb.Append(Walk(node.Item, list[i]));
                }
                return sb.Append(']').ToString();
            }
            case "struct_wrapper":
            {
                // struct_array (WP-05): elements are generated objects — an obj walk
                // per element, container length as-is (like `wrapper`).
                var list = (System.Collections.IList)value;
                var sb = new StringBuilder("[");
                for (int i = 0; i < list.Count; i++)
                {
                    if (i > 0) sb.Append(',');
                    sb.Append(WalkStruct(node.Fields, list[i]!));
                }
                return sb.Append(']').ToString();
            }
            default:
                return Leaf(node.Kind, value);
        }
    }

    private static string WalkStruct(List<SchemaNode> fields, object value)
    {
        var sb = new StringBuilder("{");
        for (int i = 0; i < fields.Count; i++)
        {
            SchemaNode c = fields[i];
            if (i > 0) sb.Append(';');
            object cv = GetMember(value, c.Name, out Type ct);
            // A nested struct member is initialized non-null by the generated code, but
            // guard defensively (mirrors the old `?? new` walk) so a null never NREs.
            if (c.Kind == "struct" && cv == null) cv = Activator.CreateInstance(ct);
            sb.Append(c.Id.ToString(CultureInfo.InvariantCulture)).Append(':').Append(Walk(c, cv));
        }
        return sb.Append('}').ToString();
    }

    // Dump the decoded value per oracle/materialized.md: a single-line object, fields
    // in ascending id order (the descriptor's order), no field ever omitted.
    private static string MaterializeValue(Probe m) => WalkStruct(Schema, m);

    private static string RejectClass(SofabException e) => e.Error switch
    {
        SofabError.InvalidMessage => "invalid_msg",
        SofabError.Argument => "argument",
        // SofabError.Usage was removed in corelib-cs#42; the canonical "usage"
        // class stays in oracle/canonical.md for the corelibs that still have it.
        // Anything unmapped falls through to "other".
        SofabError.BufferFull => "buffer_full",
        _ => "other",
    };

    // Map a decode exception to its canonical line prefix. LIMIT_EXCEEDED
    // (generator#102, limit mode only) is a policy rejection distinct from INVALID
    // and gets its own verdict `L`; everything else is an `R <class>` reject.
    private static string ErrLine(SofabException e) =>
        e.Error == SofabError.LimitExceeded ? "L" : "R " + RejectClass(e);

    // ---- the streaming axes (drivers/common/CONTRACT.md) ------------------------
    //
    // The replay protocol hands each record over whole and re-encodes it with one
    // call, so neither streaming surface of the generated API is reachable through
    // it. Unset, every variable below is today's behaviour byte for byte.
    //
    // The verdict is what the LAST Feed() returned (CONTRACT.md: the feed return IS
    // the status), never Finish(), which throws when the stream ended mid-field.
    private static int EnvInt(string name) =>
        int.TryParse(Environment.GetEnvironmentVariable(name), out var v) ? v : 0;

    private static readonly int Split = EnvInt("SOFAB_SPLIT");
    private static readonly int Chunk = EnvInt("SOFAB_CHUNK");
    private static readonly int Flush = EnvInt("SOFAB_FLUSH");
    // SOFAB_ENCODE_FAIL=n: the destination handed to the encoder takes n bytes.
    private static readonly int FailAfter = EnvInt("SOFAB_ENCODE_FAIL");
    private static readonly bool Scrub =
        !string.IsNullOrEmpty(Environment.GetEnvironmentVariable("SOFAB_CHUNK_SCRUB")) &&
        Environment.GetEnvironmentVariable("SOFAB_CHUNK_SCRUB") != "0";
    private static readonly string Encode0 = InitEncode();
    private static readonly bool Chunking = Split != 0 || Chunk != 0 || Scrub;

    // SOFAB_REUSE=1 (CONTRACT.md, "Reused destination"): every record decodes into ONE
    // destination held for the whole run, through TryDecode(data, msg), which resets it
    // first. Each line must equal the fresh-destination one. null = a fresh decode.
    private static readonly Probe Reused = InitReuse();

    private static Probe InitReuse()
    {
        var s = Environment.GetEnvironmentVariable("SOFAB_REUSE");
        if (string.IsNullOrEmpty(s) || s == "0") return null;
        Console.Error.WriteLine("crucible-cs: reuse=1");
        return new Probe();
    }

    private static string InitEncode()
    {
        var e = Environment.GetEnvironmentVariable("SOFAB_ENCODE");
        if (string.IsNullOrEmpty(e)) e = "new";
        if (e != "new" && e != "to" && e != "stream")
        {
            Console.Error.WriteLine($"crucible-cs: unknown SOFAB_ENCODE={e} " +
                "(this backend has new, to, stream)");
            Environment.Exit(2);
        }
        return e;
    }

    // Announce on stderr (never parsed). A driver that silently ignored these would
    // be indistinguishable from one that honours them — stdout is identical either
    // way — so this makes "it really re-feeds" checkable rather than asserted.
    private static void AnnounceCfg()
    {
        if (Split != 0 || Chunk != 0 || Scrub || Flush != 0 || Encode0 != "new"
            || FailAfter != 0)
        {
            Console.Error.WriteLine($"crucible-cs: streaming cfg split={Split} " +
                $"chunk={Chunk} scrub={(Scrub ? 1 : 0)} enc={Encode0} flush={Flush} " +
                $"fail={FailAfter}");
        }
    }

    /// How the record is cut on its way in. A 0-byte record is ONE empty chunk, fed
    /// once like any other (CONTRACT.md); otherwise no chunk is empty.
    private static List<byte[]> ChunksOf(byte[] data)
    {
        var outp = new List<byte[]>();
        int len = data.Length;
        if (Chunk > 0 && len > 0)
        {
            for (int o = 0; o < len; o += Chunk)
            {
                int n = Math.Min(Chunk, len - o);
                var c = new byte[n];
                Array.Copy(data, o, c, 0, n);
                outp.Add(c);
            }
            return outp;
        }
        if (Split > 0 && Split < len)
        {
            var a = new byte[Split];
            var b = new byte[len - Split];
            Array.Copy(data, 0, a, 0, Split);
            Array.Copy(data, Split, b, 0, len - Split);
            outp.Add(a);
            outp.Add(b);
            return outp;
        }
        var whole = new byte[len];
        Array.Copy(data, 0, whole, 0, len);
        outp.Add(whole);
        return outp;
    }

    /// How often the sink was handed memory outside the installed output buffer, which
    /// CORELIB_PLAN §5.1.6 forbids (CONTRACT.md, "The sink never receives foreign memory").
    private static long _foreign;

    /// Re-encode through the surface SOFAB_ENCODE selects. All three must emit
    /// identical bytes, and SOFAB_FLUSH must not change them either: it gives the
    /// OStream an n-byte buffer draining to a sink, so the encoder crosses a buffer
    /// boundary at every offset.
    private static byte[] EncodeVia(Probe m)
    {
        // SOFAB_ENCODE_FAIL=n (CONTRACT.md): a destination of n bytes with NO sink, so
        // a message that does not fit is REFUSED (SofabError.BufferFull) rather than
        // truncated, and the `E` mapping runs for real — from the wire that branch is
        // unreachable, every value re-encoded here came out of this driver's decoder.
        if (FailAfter > 0)
        {
            var small = new byte[FailAfter];
            var sos = new OStream(small);
            m.Serialize(sos);
            sos.Flush();
            return small[..sos.BytesUsed];
        }
        if (Encode0 == "new") return m.Encode();
        int cap = Flush > 0 ? Flush : Probe.MaxSize;
        var acc = new List<byte>();
        var installed = new byte[cap];
        var os = new OStream(installed, 0, (buf, off, len) =>
        {
            if (!ReferenceEquals(buf, installed)) _foreign++;
            for (int i = 0; i < len; i++) acc.Add(buf[off + i]);
        });
        if (Encode0 == "to")
        {
            m.EncodeTo(os);          // Serialize + flush, per the generated doc
        }
        else
        {
            m.Serialize(os);
            os.Flush();
        }
        return acc.ToArray();
    }

    private static string Canonical(byte[] data)
    {
        // One pass: TryDecode fills `m` and returns the corelib's real §7 outcome
        // (or throws SofabException on malformed input).
        DecodeStatus status;
        Probe m;
        try
        {
            if (Chunking)
            {
                // Chunked decode via the generated Decoder, taken ONLY when a chunking
                // variable is set — the default stays the one-shot TryDecode byte for
                // byte, which is what makes the gate meaningful: it then compares two
                // genuinely different code paths. The verdict is the last Feed()'s
                // return value, never Finish(). It used to be read from a Status
                // property beside Feed; CORELIB_PLAN §5.2.1 closed that door ("no
                // second place to ask"), so the generated Decoder no longer has one.
                // The chunk plan is never empty, so the decoder always answers.
                var d = new Probe.Decoder();
                status = default;
                foreach (var c in ChunksOf(data))
                {
                    status = d.Feed(c);
                    // Scrub: the chunk is a copy the driver owns, so overwriting it
                    // after Feed exposes a decoder that borrowed instead of copying.
                    if (Scrub) Array.Fill(c, (byte)0xA5);
                }
                m = d.Message;
            }
            else if (Reused != null)
            {
                m = Reused;
                status = Probe.TryDecode(data, m);
            }
            else
            {
                status = Probe.TryDecode(data, out m);
            }
        }
        catch (SofabException e) { return ErrLine(e); }
        // OutOfMemoryException is a crash, not a verdict (a StackOverflow is uncatchable anyway).
        catch (Exception e) when (e is not OutOfMemoryException) { return "R other"; }

        // INCOMPLETE: bytes ended mid-message — the third verdict, not an error. A
        // bare `I`: the partial value is not a decode result, so it is not re-encoded.
        if (status == DecodeStatus.Incomplete) return "I";

        // COMPLETE, materialize mode (oracle/materialized.md): dump the decoded
        // value's fields/elements explicitly instead of re-encoding to wire hex.
        if (Materialize) return "A " + MaterializeValue(m);

        // COMPLETE: value via re-encode -> hex. A REFUSED re-encode (generator#656:
        // a value past a declared maxcount/maxlen/width throws SofabError.Argument) is
        // the `E <class>` verdict, never a reject class — the decode above accepted
        // these bytes, so reporting them as malformed states the opposite of what
        // happened (oracle/canonical.md "The fifth verdict `E`").
        byte[] enc;
        try
        {
            enc = EncodeVia(m);
        }
        catch (SofabException e) { return "E " + RejectClass(e); }
        catch (Exception e) when (e is not OutOfMemoryException) { return "E other"; }

        var sb = new StringBuilder("A ");
        foreach (byte b in enc) sb.Append(b.ToString("x2"));
        return sb.ToString();
    }

    private static bool ReadFully(Stream s, byte[] buf, int n)
    {
        int off = 0;
        while (off < n)
        {
            int r = s.Read(buf, off, n - off);
            if (r <= 0) return false;
            off += r;
        }
        return true;
    }

    private static void Main()
    {
        AnnounceCfg();
        Stream stdin = Console.OpenStandardInput();
        var w = new StreamWriter(Console.OpenStandardOutput(), new UTF8Encoding(false));
        w.NewLine = "\n";
        byte[] lenbuf = new byte[4];
        while (true)
        {
            if (!ReadFully(stdin, lenbuf, 4)) break; // clean EOF at record boundary
            uint n = (uint)(lenbuf[0] | (lenbuf[1] << 8) | (lenbuf[2] << 16) | (lenbuf[3] << 24));
            byte[] data = new byte[n];
            if (n > 0 && !ReadFully(stdin, data, (int)n))
            {
                Console.Error.WriteLine("crucible-cs: short payload");
                Environment.Exit(1);
            }
            w.Write(Canonical(data));
            w.Write('\n');
            w.Flush();
        }
        if (Encode0 != "new" && FailAfter == 0)
        {
            Console.Error.WriteLine($"crucible-cs: foreign sink handovers={_foreign}");
            if (_foreign > 0)
            {
                Console.Error.WriteLine("crucible-cs: CORELIB_PLAN §5.1.6: a sink only ever " +
                    "receives bytes inside the installed output buffer");
                Environment.Exit(1);
            }
        }
    }
}
