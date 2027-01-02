// Crucible Java driver — materialized value dump (oracle/materialized.md).
//
// SCHEMA-AGNOSTIC: the value walk is driven entirely by the GENERATED descriptor
// (oracle/materialized-schema.json, produced by engine/structured/schema.py) loaded
// at runtime, NOT by a hardcoded field-by-field walk. Only the per-kind leaf
// formatting is schema-specific; the structure (which fields, their ids, nesting,
// array counts, unsigned-vs-signed element types) comes from the descriptor. A
// schema change regenerates the descriptor and needs no edit here.
//
// Emits the value dump for a COMPLETE decode under SOFAB_MATERIALIZE=1, matching
// engine/structured/materialize.py byte-for-byte. Notes on fidelity:
//   * unsigned scalars/array elements are stored in a signed `long` but printed as
//     UNSIGNED decimal (Long.toUnsignedString) per the DESCRIPTOR's declared type;
//     signed use Long.toString. The u-vs-s tag comes from the descriptor `kind`/
//     `elem`, never from the storage (all integer arrays are long[]).
//   * floats are raw IEEE bit patterns (floatToRawIntBits / doubleToRawLongBits),
//     MSB-first, %x treating the int/long as unsigned hex.
//   * strings/blobs are "<tag><utf8-byte-length>:<bytes-hex>".
package crucible;

import java.io.IOException;
import java.lang.reflect.Array;
import java.lang.reflect.Field;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import message.Probe;

public final class ProbeDump {
    private ProbeDump() {}

    private static final char[] HEX = "0123456789abcdef".toCharArray();

    // The generated schema descriptor, loaded once: { "message":..., "fields":[node,...] }.
    private static final Map<String, Object> ROOT = loadSchema();

    private static Map<String, Object> loadSchema() {
        String path = System.getenv("SOFAB_MATERIALIZE_SCHEMA");
        if (path == null || path.isEmpty()) path = "oracle/materialized-schema.json";
        try {
            byte[] bytes = Files.readAllBytes(Paths.get(path));
            Object v = new Json(new String(bytes, StandardCharsets.UTF_8)).parse();
            @SuppressWarnings("unchecked")
            Map<String, Object> root = (Map<String, Object>) v;
            return root;
        } catch (IOException e) {
            throw new RuntimeException("materialized schema load failed: " + path, e);
        }
    }

    /** Materialized value string for a decoded Probe (no "A " prefix). */
    public static String dump(Probe m) {
        // The root is a struct scope (the message) whose value is the Probe itself.
        return walkStruct(fieldsOf(ROOT), m);
    }

    // --- generic descriptor-driven walk -------------------------------------
    private static String walk(Map<String, Object> node, Object value) {
        String kind = (String) node.get("kind");
        switch (kind) {
            case "struct":
                return walkStruct(fieldsOf(node), value);
            case "u":
                return u(value);
            case "bool":
                return bool(value);
            case "s":
            case "enum":      // stored as a plain long: the integer, signed
                return s(value);
            case "bitfield":  // stored as a plain long word: unsigned
                return u(value);
            case "fp32":
                return f32(value);
            case "fp64":
                return f64(value);
            case "string":
                return text(value);
            case "blob":
                return blob(value);
            case "array": {
                // Inline fixed-count numeric/fp array; declared element type is `elem`
                // (u/s distinction is descriptor-only). The storage is the NATIVE width —
                // byte[]/short[]/int[]/long[] — so an unsigned element arrives here already
                // sign-extended by Java's widening; `u()` masks it back. This said "long[]
                // either way" until 2026-08-17, when the Java array path went native-width.
                // …except for a BOOLEAN element type, where the backend emits
                // `List<Boolean>` rather than a native array (the same split C# has:
                // `T[]` for a numeric element, `List<bool>` for a boolean one). Handle
                // both shapes rather than assuming the one the schema used to produce.
                String elem = (String) node.get("elem");
                StringBuilder sb = new StringBuilder();
                sb.append('[');
                if (value instanceof java.util.List) {
                    java.util.List<?> list = (java.util.List<?>) value;
                    for (int i = 0; i < list.size(); i++) {
                        if (i > 0) sb.append(',');
                        sb.append(leaf(elem, list.get(i)));
                    }
                } else {
                    int n = Array.getLength(value);
                    for (int i = 0; i < n; i++) {
                        if (i > 0) sb.append(',');
                        sb.append(leaf(elem, Array.get(value, i)));
                    }
                }
                sb.append(']');
                return sb.toString();
            }
            case "wrapper": {
                // Dynamic wrapper array (List): its in-memory size is the signal.
                String elem = (String) node.get("elem");
                List<?> list = (List<?>) value;
                StringBuilder sb = new StringBuilder();
                sb.append('[');
                for (int i = 0; i < list.size(); i++) {
                    if (i > 0) sb.append(',');
                    sb.append(leaf(elem, list.get(i)));
                }
                sb.append(']');
                return sb.toString();
            }
            case "struct_wrapper": {
                // struct_array (WP-05): elements are generated objects — an obj
                // walk per element, container length as-is (like `wrapper`).
                List<?> list = (List<?>) value;
                StringBuilder sb = new StringBuilder();
                sb.append('[');
                for (int i = 0; i < list.size(); i++) {
                    if (i > 0) sb.append(',');
                    sb.append(walkStruct(fieldsOf(node), list.get(i)));
                }
                sb.append(']');
                return sb.toString();
            }
            case "node_wrapper": {
                // Dynamic array whose elements are unions or further wrappers: walk the
                // container's actual elements through `item`, nothing padded to `maxcount`.
                @SuppressWarnings("unchecked")
                Map<String, Object> item = (Map<String, Object>) node.get("item");
                List<?> list = (List<?>) value;
                StringBuilder sb = new StringBuilder();
                sb.append('[');
                for (int i = 0; i < list.size(); i++) {
                    if (i > 0) sb.append(',');
                    sb.append(walk(item, list.get(i)));
                }
                sb.append(']');
                return sb.toString();
            }
            case "union":
                return walkUnion(node, value);
            default:
                throw new IllegalStateException("unhandled descriptor kind: " + kind);
        }
    }

    /** A union holds exactly one option: {<held id>:<value>}. The held option is read
     *  through the generated tag accessor `which()` and that option's getter, never by
     *  testing every option for a non-default value -- a held option sitting at its own
     *  default is still held (`{4:u0}`), and a fresh union holds `default_id` (`{0:u0}`). */
    private static String walkUnion(Map<String, Object> node, Object value) {
        try {
            long held = ((Number) value.getClass().getMethod("which").invoke(value)).longValue();
            for (Object o : optionsOf(node)) {
                @SuppressWarnings("unchecked")
                Map<String, Object> opt = (Map<String, Object>) o;
                if (asLong(opt.get("id")) != held) continue;
                // getter = "get" + CamelCase(schema name): as_u16 -> getAsU16
                StringBuilder g = new StringBuilder("get");
                for (String part : ((String) opt.get("name")).split("_")) {
                    if (part.isEmpty()) continue;
                    g.append(Character.toUpperCase(part.charAt(0))).append(part.substring(1));
                }
                Object v = value.getClass().getMethod(g.toString()).invoke(value);
                return "{" + held + ":" + walk(opt, v) + "}";
            }
            throw new IllegalStateException("union which()=" + held + " names no descriptor option");
        } catch (ReflectiveOperationException e) {
            throw new RuntimeException("union access failed on " + value.getClass(), e);
        }
    }

    @SuppressWarnings("unchecked")
    private static List<Object> optionsOf(Map<String, Object> node) {
        return (List<Object>) node.get("options");
    }

    private static String walkStruct(List<Object> fields, Object value) {
        StringBuilder sb = new StringBuilder();
        sb.append('{');
        for (int i = 0; i < fields.size(); i++) {
            @SuppressWarnings("unchecked")
            Map<String, Object> child = (Map<String, Object>) fields.get(i);
            if (i > 0) sb.append(';');
            sb.append(asLong(child.get("id")));
            sb.append(':');
            sb.append(walk(child, field(value, (String) child.get("name"))));
        }
        sb.append('}');
        return sb.toString();
    }

    /** Format a single leaf value given its descriptor kind
     *  (`u|s|enum|bitfield|bool|fp32|fp64|string|blob`). */
    private static String leaf(String kind, Object value) {
        switch (kind) {
            case "u":      return u(value);
            case "bool":   return bool(value);
            case "s":      return s(value);
            // An enum / bitfield element is the stored integer as-is: never mapped to a
            // constant name, never masked to the declared bits (MESSAGE_SPEC §1). The
            // element arrives boxed from the declared-width native array (byte[]/short[]
            // for an enum, byte[]/int[] for a bitfield); `u()` only undoes Java's signed
            // reading of that exact-width storage, it does not narrow the value.
            case "enum":     return s(value);
            case "bitfield": return u(value);
            case "fp32":   return f32(value);
            case "fp64":   return f64(value);
            case "string": return text(value);
            case "blob":   return blob(value);
            default:       throw new IllegalStateException("unhandled leaf kind: " + kind);
        }
    }

    @SuppressWarnings("unchecked")
    private static List<Object> fieldsOf(Map<String, Object> node) {
        return (List<Object>) node.get("fields");
    }

    /** Reflective field access by schema name: the generated classes and their fields
     *  are public and named exactly the schema names, so no access check is bypassed. */
    private static Object field(Object value, String name) {
        try {
            Field f = value.getClass().getField(name);
            return f.get(value);
        } catch (ReflectiveOperationException e) {
            throw new RuntimeException("no schema field '" + name + "' on " + value.getClass(), e);
        }
    }

    private static long asLong(Object v) { return ((Number) v).longValue(); }

    // --- leaf encoders (unchanged formatting) --------------------------------

    /** An unsigned leaf, widened back out of Java's signed storage.
     *
     * Java has no unsigned integer type, so the generated message stores a `u8`/`u16`/`u32`
     * array in the signed type of the same width — `byte[]`, `short[]`, `int[]` — which is
     * lossless (every bit pattern fits) but makes `255` read back as `-1`. Widening that to
     * `long` sign-extends it, and `Long.toUnsignedString` then prints 2^64-1.
     *
     * So the value must be masked to the width it was actually stored in, and the runtime
     * type is what carries that width: the storage IS the declared width (MESSAGE_SPEC §1 —
     * over-width values are rejected, so native-width storage is always sufficient). The
     * descriptor cannot help here; its `kind` is just `u`/`s` and carries no width at all.
     * A `Long` needs no mask — there `toUnsignedString` is already exact, which is why
     * `071_arr_u64_max.bin` stayed green while `067_arr_u8_max.bin` did not.
     *
     * Scalars are unaffected: the generated class stores every integer scalar as `long`
     * whatever its declared width. Only the arrays hold native width, which is what
     * generator 93d34943 / corelib-java 54215f46 introduced on 2026-08-17 — before that day
     * the array storage was `long[]` too, exactly as this file's `array` case still said. */
    private static String u(Object v) {
        Number n = (Number) v;
        long x = n.longValue();
        if (n instanceof Byte)         x &= 0xFFL;
        else if (n instanceof Short)   x &= 0xFFFFL;
        else if (n instanceof Integer) x &= 0xFFFFFFFFL;
        return "u" + Long.toUnsignedString(x);
    }

    /**
     * §4.4 boolean: rendered as the unsigned value it is on the wire — u1/u0. A
     * Boolean renders as 1/0; anything numeric renders as itself, so a port that kept
     * a non-normalized raw value shows it rather than hiding behind a cast.
     */
    private static String bool(Object value) {
        if (value instanceof Boolean) {
            return ((Boolean) value) ? "u1" : "u0";
        }
        return u(value);
    }
    private static String s(Object v) { return "s" + Long.toString(((Number) v).longValue()); }

    private static String f32(Object v) {
        return "f" + String.format("%08x", Float.floatToRawIntBits(((Number) v).floatValue()));
    }
    private static String f64(Object v) {
        return "F" + String.format("%016x", Double.doubleToRawLongBits(((Number) v).doubleValue()));
    }

    private static String hex(byte[] b) {
        StringBuilder sb = new StringBuilder(b.length * 2);
        for (byte x : b) { int v = x & 0xff; sb.append(HEX[v >>> 4]).append(HEX[v & 0xf]); }
        return sb.toString();
    }
    private static String text(Object v) {
        byte[] b = (v == null ? "" : (String) v).getBytes(StandardCharsets.UTF_8);
        return "t" + b.length + ":" + hex(b);
    }
    private static String blob(Object v) {
        byte[] b = (v == null ? new byte[0] : (byte[]) v);
        return "b" + b.length + ":" + hex(b);
    }

    // --- minimal recursive-descent JSON parser (no external lib on classpath) --
    // Handles exactly the descriptor's shape: objects, arrays, strings, numbers,
    // true/false/null. Numbers with a '.'/'e' become Double, otherwise Long.
    private static final class Json {
        private final String s;
        private int i;

        Json(String s) { this.s = s; }

        Object parse() { Object v = value(); ws(); return v; }

        private void ws() { while (i < s.length() && Character.isWhitespace(s.charAt(i))) i++; }

        private Object value() {
            ws();
            char c = s.charAt(i);
            switch (c) {
                case '{': return object();
                case '[': return array();
                case '"': return string();
                case 't': i += 4; return Boolean.TRUE;
                case 'f': i += 5; return Boolean.FALSE;
                case 'n': i += 4; return null;
                default:  return number();
            }
        }

        private Map<String, Object> object() {
            Map<String, Object> m = new LinkedHashMap<>();
            i++; ws();                       // consume '{'
            if (s.charAt(i) == '}') { i++; return m; }
            while (true) {
                ws();
                String k = string();
                ws(); i++;                   // consume ':'
                m.put(k, value());
                ws();
                char c = s.charAt(i++);       // ',' or '}'
                if (c == '}') break;
            }
            return m;
        }

        private List<Object> array() {
            List<Object> l = new ArrayList<>();
            i++; ws();                       // consume '['
            if (s.charAt(i) == ']') { i++; return l; }
            while (true) {
                l.add(value());
                ws();
                char c = s.charAt(i++);       // ',' or ']'
                if (c == ']') break;
            }
            return l;
        }

        private String string() {
            StringBuilder sb = new StringBuilder();
            i++;                              // consume opening quote
            while (true) {
                char c = s.charAt(i++);
                if (c == '"') break;
                if (c == '\\') {
                    char e = s.charAt(i++);
                    switch (e) {
                        case 'n': sb.append('\n'); break;
                        case 't': sb.append('\t'); break;
                        case 'r': sb.append('\r'); break;
                        case 'b': sb.append('\b'); break;
                        case 'f': sb.append('\f'); break;
                        case '/': sb.append('/');  break;
                        case '"': sb.append('"');  break;
                        case '\\': sb.append('\\'); break;
                        case 'u': sb.append((char) Integer.parseInt(s.substring(i, i + 4), 16)); i += 4; break;
                        default:  sb.append(e);
                    }
                } else {
                    sb.append(c);
                }
            }
            return sb.toString();
        }

        private Object number() {
            int start = i;
            boolean real = false;
            while (i < s.length()) {
                char c = s.charAt(i);
                if (c == '-' || c == '+' || (c >= '0' && c <= '9')) { i++; }
                else if (c == '.' || c == 'e' || c == 'E') { real = true; i++; }
                else break;
            }
            String t = s.substring(start, i);
            return real ? (Object) Double.parseDouble(t) : (Object) Long.parseLong(t);
        }
    }
}
