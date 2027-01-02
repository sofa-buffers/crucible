/*
 * Crucible C driver — the coverage PACEMAKER for the SofaBuffers differential
 * fuzzer.
 *
 * One decode core, three front-ends:
 *   - default build (gcc/clang): persistent replay driver speaking the protocol
 *     in drivers/common/CONTRACT.md — reads length-prefixed inputs on stdin,
 *     emits one canonical line each on stdout.
 *   - -DCRUCIBLE_LIBFUZZER (clang -fsanitize=fuzzer): LLVMFuzzerTestOneInput,
 *     the block-path coverage-guided pacemaker; exercises the same core, no
 *     stdout.
 *   - -DCRUCIBLE_LIBFUZZER -DCRUCIBLE_FUZZ_STREAM: a second LLVMFuzzerTestOneInput
 *     that steers on the STREAMING (feed/finish) path instead (crucible#178) —
 *     see the comment above decode_chunked() and the one above that
 *     LLVMFuzzerTestOneInput for the input layout and the chunk-invariance oracle.
 *
 * Canonical form: see oracle/canonical.md.
 */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>

#include "probe_sofab.h"   /* generated from schema/probe.sofab.yaml by build.sh */

/* Map a corelib return code to the canonical class (oracle/canonical.md). One
 * mapping serves both verdicts that carry a class -- the decode's "R" and the
 * re-encode's "E": it is one taxonomy (CORELIB_PLAN §6.3), and which half of the
 * stack produced the code is what the verdict letter says. */
static const char *reject_class(sofab_ret_t r)
{
    switch (r)
    {
        case SOFAB_RET_E_INVALID_MSG: return "invalid_msg";
        case SOFAB_RET_E_ARGUMENT:    return "argument";
        /* SOFAB_RET_E_USAGE was removed in corelib-c-cpp#111; the canonical
         * "usage" class stays in oracle/canonical.md for the corelibs that
         * still have it. Anything unmapped falls through to "other". */
        case SOFAB_RET_E_BUFFER_FULL: return "buffer_full";
        default:                      return "other";
    }
}

/* ---- materialized value dump (oracle/materialized.md), SOFAB_MATERIALIZE=1 ----
 *
 * The default accept path re-encodes the decoded value to wire (schema-agnostic,
 * but blind to a decode that differs only where the sparse-canonical wire elides —
 * see canonical.md §Tradeoff). This second path instead walks the decoded value via
 * the generic object descriptor (the one reflective surface in the family) and dumps
 * every field + every array element explicitly. C is the descriptor anchor; the
 * engine/structured/materialize.py reference is the ground truth every driver matches.
 *
 * The walk prints what an application would read out of the decoded struct and nothing
 * else (drivers/common/CONTRACT.md "Decode core requirements"): no normalizing, no
 * clamping, no guessing. Where the descriptor does not say how much of a field is
 * populated, or says more than the field can hold, md_fail() stops the run instead of
 * printing a plausible value. */

static uint64_t md_rdu(const uint8_t *p, unsigned sz)
{
    switch (sz) {
        case 1: { uint8_t  t; memcpy(&t, p, 1); return t; }
        case 2: { uint16_t t; memcpy(&t, p, 2); return t; }
        case 4: { uint32_t t; memcpy(&t, p, 4); return t; }
        default: { uint64_t t; memcpy(&t, p, 8); return t; }
    }
}
static int64_t md_rds(const uint8_t *p, unsigned sz)
{
    switch (sz) {
        case 1: { int8_t  t; memcpy(&t, p, 1); return t; }
        case 2: { int16_t t; memcpy(&t, p, 2); return t; }
        case 4: { int32_t t; memcpy(&t, p, 4); return t; }
        default: { int64_t t; memcpy(&t, p, 8); return t; }
    }
}
static void md_hex(FILE *o, const uint8_t *b, size_t n)
{
    for (size_t i = 0; i < n; i++) fprintf(o, "%02x", b[i]);
}

/* Field (or holder slot) count of a descriptor. corelib-c-cpp packs it into
 * `count_extent` with the default image's extent and reads it through a static
 * `_field_count()` (object.c) that is not exported — this mirrors that decoding. */
static size_t md_field_count(const sofab_object_descr_t *info)
{
    if (info->fixed_seq & SOFAB_OBJECT_SEQ_HOLDER) return (size_t)info->count_extent;
    return (size_t)(info->count_extent & SOFAB_OBJECT_DESCR_FIELD_COUNT_MAX);
}

static void md_value(FILE *o, const sofab_object_descr_t *info,
                     const sofab_object_descr_field_t *f, const uint8_t *base);
static void md_obj(FILE *o, const sofab_object_descr_t *info, const uint8_t *base);
static void md_union(FILE *o, const sofab_object_descr_t *info, const uint8_t *base);

/* A descriptor the walk cannot read faithfully. Every bounded field sofabgen emits today
 * carries a length companion (BLOB_SIZED, ARRAY_SIZED, SEQ_SIZED), and a decode that
 * accepted never leaves a companion past its capacity; either failing is a generator or
 * corelib regression. Guessing a length would turn it into a plausible dump, so abort. */
static void md_fail(const char *what, unsigned id)
{
    fprintf(stderr, "crucible-c: materialize: %s (field id %u)\n", what, id);
    abort();
}

/* The length a companion member records. The corelib static-asserts the companion to sit
 * immediately before the payload, with `nested_idx` holding its byte width. */
static size_t md_companion_len(const sofab_object_descr_field_t *f, const uint8_t *base,
                               size_t capacity, const char *kind)
{
    if (!f->nested_idx) md_fail(kind, (unsigned)f->id);
    size_t n = (size_t)md_rdu(base + f->offset - f->nested_idx, f->nested_idx);
    if (n > capacity) md_fail("length companion past the field's capacity", (unsigned)f->id);
    return n;
}

/* The element count a native `maxcount: N` array actually carries.
 *
 * MESSAGE_SPEC §3: `maxcount` is a CAPACITY, and the wire count M *is* the array's
 * length — "a decoder materializes exactly the M elements the wire carries … a
 * target pre-sized to N leaves the slots at [M, N) at their element default and
 * reports a length of M. There is no fill-to-N." The C object model is exactly such
 * a pre-sized target, so walking `f->size / element_size` slots would materialize the
 * spare capacity as trailing default elements — the removed fill-to-N.
 *
 * A sized array descriptor (SOFAB_OBJECT_FIELD_ARRAY_SIZED) carries that length in its
 * companion member, the same convention BLOB_SIZED uses. An un-sized one has no length
 * to read, so it is a hard failure, never "full capacity". */
static size_t md_array_len(const sofab_object_descr_field_t *f, const uint8_t *base,
                           size_t capacity)
{
    return md_companion_len(f, base, capacity, "array descriptor without a length companion");
}

static void md_value(FILE *o, const sofab_object_descr_t *info,
                     const sofab_object_descr_field_t *f, const uint8_t *base)
{
    const uint8_t *p = base + f->offset;
    switch (f->type) {
    case SOFAB_OBJECT_FIELDTYPE_UNSIGNED:
        fprintf(o, "u%llu", (unsigned long long)md_rdu(p, f->element_size)); break;
    case SOFAB_OBJECT_FIELDTYPE_SIGNED:
        fprintf(o, "s%lld", (long long)md_rds(p, f->element_size)); break;
    case SOFAB_OBJECT_FIELDTYPE_BOOLEAN:
        /* §4.4: a boolean is an unsigned integer on the wire, and a decode that honours
         * the rule stores only 0 or 1. Print the stored value raw, exactly as UNSIGNED
         * does (oracle/materialized.md): a decode that kept a non-0/1 spelling shows up
         * as e.g. `u2` instead of being folded into `u1` here. Read the destination as
         * bytes, never as a `bool` lvalue, which could not hold such a value at all. */
        fprintf(o, "u%llu", (unsigned long long)md_rdu(p, f->element_size)); break;
    case SOFAB_OBJECT_FIELDTYPE_FP32:
        { uint32_t b; memcpy(&b, p, 4); fprintf(o, "f%08x", b); } break;
    case SOFAB_OBJECT_FIELDTYPE_FP64:
        { uint64_t b; memcpy(&b, p, 8); fprintf(o, "F%016llx", (unsigned long long)b); } break;
    case SOFAB_OBJECT_FIELDTYPE_STRING:
        { size_t n = strlen((const char *)p); fprintf(o, "t%zu:", n); md_hex(o, p, n); } break;
    case SOFAB_OBJECT_FIELDTYPE_BLOB: {
        size_t n = md_companion_len(f, base, f->size, "blob descriptor without a length companion");
        fprintf(o, "b%zu:", n); md_hex(o, p, n);
        } break;
    case SOFAB_OBJECT_FIELDTYPE_ARRAY_UNSIGNED:
    case SOFAB_OBJECT_FIELDTYPE_ARRAY_BOOLEAN:
    case SOFAB_OBJECT_FIELDTYPE_ARRAY_SIGNED: {
        unsigned es = f->element_size;
        size_t cnt = md_array_len(f, base, es ? f->size / es : 0);
        int sg = (f->type == SOFAB_OBJECT_FIELDTYPE_ARRAY_SIGNED);
        /* an array of boolean is an array of unsigned (MESSAGE_SPEC §4.7): each element
         * prints its stored value raw, on the same rule as the scalar above */
        fputc('[', o);
        for (size_t i = 0; i < cnt; i++) {
            if (i) fputc(',', o);
            if (sg) fprintf(o, "s%lld", (long long)md_rds(p + i * es, es));
            else    fprintf(o, "u%llu", (unsigned long long)md_rdu(p + i * es, es));
        }
        fputc(']', o);
        } break;
    case SOFAB_OBJECT_FIELDTYPE_ARRAY_FP32: {
        size_t cnt = md_array_len(f, base, f->size / 4); fputc('[', o);
        for (size_t i = 0; i < cnt; i++) { if (i) fputc(',', o);
            uint32_t b; memcpy(&b, p + i * 4, 4); fprintf(o, "f%08x", b); }
        fputc(']', o);
        } break;
    case SOFAB_OBJECT_FIELDTYPE_ARRAY_FP64: {
        size_t cnt = md_array_len(f, base, f->size / 8); fputc('[', o);
        for (size_t i = 0; i < cnt; i++) { if (i) fputc(',', o);
            uint64_t b; memcpy(&b, p + i * 8, 8); fprintf(o, "F%016llx", (unsigned long long)b); }
        fputc(']', o);
        } break;
    case SOFAB_OBJECT_FIELDTYPE_SEQUENCE: {
        const sofab_object_descr_t *nested = info->nested_list[f->nested_idx];
        if (nested->fixed_seq & SOFAB_OBJECT_SEQ_HOLDER) {   /* a wrapper array */
            /* A sized holder keeps the element count in a member the corelib
             * static-asserts to sit first in the holder (object.h,
             * SOFAB_OBJECT_DESCR_SEQ_SIZED); its width is the bits above
             * SOFAB_OBJECT_SEQ_LEN_SHIFT. That count is the array's length (§5.1) and
             * is the only source that survives a default-valued LAST element, which
             * §2 requires to be present. An un-sized holder has no length to read, and
             * inferring one from the slot contents would be a guess, so it fails. */
            unsigned lw = nested->fixed_seq >> SOFAB_OBJECT_SEQ_LEN_SHIFT;
            if (!lw) md_fail("wrapper array holder without a length member", (unsigned)f->id);
            size_t n = (size_t)md_rdu(p, lw);
            if (n > md_field_count(nested))
                md_fail("wrapper array length past the holder's capacity", (unsigned)f->id);
            fputc('[', o);
            for (size_t i = 0; i < n; i++) {
                if (i) fputc(',', o);
                md_value(o, nested, &nested->field_list[i], p);
            }
            fputc(']', o);
        } else if (nested->fixed_seq & SOFAB_OBJECT_UNION) {   /* a union: the HELD option only */
            md_union(o, nested, p);
        } else {                   /* a struct: recurse as an object */
            md_obj(o, nested, p);
        }
        } break;
    default: fputc('?', o); break;
    }
}

/* A union holds exactly ONE option (MESSAGE_SPEC §4.2, generator#608). Since the tagged-union
 * rewrite its options share storage (a C union behind a `which` tag), so walking the descriptor
 * like a struct would print every option out of the same bytes. The materialized form is
 * `{<held id>:<value>}`: the held option only, read through the tag the generated API reads.
 * A `which` that names no option prints `{}` -- a visible failure, never a guessed value. */
static void md_union(FILE *o, const sofab_object_descr_t *info, const uint8_t *base)
{
    sofab_object_descr_id_t which;
    memcpy(&which, base, sizeof which);          /* the tag is at offset 0 (object.h) */
    fputc('{', o);
    for (size_t i = 0; i < md_field_count(info); i++) {
        const sofab_object_descr_field_t *f = &info->field_list[i];
        if (f->id != which) continue;
        fprintf(o, "%u:", (unsigned)f->id);
        md_value(o, info, f, base);
        break;
    }
    fputc('}', o);
}

static void md_obj(FILE *o, const sofab_object_descr_t *info, const uint8_t *base)
{
    fputc('{', o);
    for (size_t i = 0; i < md_field_count(info); i++) {
        const sofab_object_descr_field_t *f = &info->field_list[i];
        if (i) fputc(';', o);
        fprintf(o, "%u:", (unsigned)f->id);
        md_value(o, info, f, base);
    }
    fputc('}', o);
}

/* ---- the streaming axes (drivers/common/CONTRACT.md) -------------------------
 *
 * The replay protocol hands each record over whole and re-encodes it with one call,
 * so neither streaming surface of the generated API is reachable through it. Unset,
 * every variable below is today's behaviour byte for byte.
 *
 * C has no allocating encode -- `message_probe__encode` writes into a caller buffer,
 * which IS the `to` surface -- so this driver's default path is already `to` and
 * SOFAB_ENCODE=new is a hard error rather than a fallback (meta:
 * encode_surfaces=to,stream).
 *
 * Like Rust, the generated decoder has no `status`: the doc on
 * message_probe__decoder_t states the rule directly -- a feed reports only whether
 * THE BYTES ended on a field boundary (OK) or mid-field (INCOMPLETE), and "the last
 * verdict says whether it ended half-read". So the last feed's return is the status,
 * mapped exactly as the one-shot return is. */
enum enc_surface { ENC_TO, ENC_STREAM };

static struct {
    long split;
    long chunk;
    int scrub;
    enum enc_surface enc;
    int enc_set;              /* SOFAB_ENCODE was present -- see the announcement */
    long flush;
    long fail;                /* SOFAB_ENCODE_FAIL=n: the destination takes n bytes */
} g_cfg;

static long env_long(const char *name)
{
    const char *v = getenv(name);
    if (!v || !*v) return 0;
    return strtol(v, NULL, 10);
}

static void read_stream_cfg(void)
{
    const char *e;
    g_cfg.split = env_long("SOFAB_SPLIT");
    g_cfg.chunk = env_long("SOFAB_CHUNK");
    g_cfg.flush = env_long("SOFAB_FLUSH");
    g_cfg.fail = env_long("SOFAB_ENCODE_FAIL");
    e = getenv("SOFAB_CHUNK_SCRUB");
    g_cfg.scrub = e && *e && strcmp(e, "0") != 0;
    /* SOFAB_REUSE (CONTRACT.md, "Reused destination"): the generated C decode has no
     * reuse contract -- its header says to call message_probe__init first -- so there
     * is no destination it promises to reset, and the axis is refused, never answered
     * by a fresh decode. */
    e = getenv("SOFAB_REUSE");
    if (e && *e && strcmp(e, "0") != 0)
    {
        fputs("crucible-c: SOFAB_REUSE -- the generated decode has no reusable "
              "destination (init first)\n", stderr);
        exit(3);
    }
    e = getenv("SOFAB_ENCODE");
    /* Whether the variable was PRESENT, not merely which surface it named. `to` is
     * this backend's default (there is no allocating encode), so without this flag
     * the announcement below stays silent on SOFAB_ENCODE=to and the gate cannot
     * tell an honoured request from an ignored one -- the exact hole the
     * announcement exists to close. Caught by the encode gate on 2026-08-16, when
     * it started asserting the announcement instead of discarding it. */
    g_cfg.enc_set = e && *e;
    if (!e || !*e || strcmp(e, "to") == 0)      g_cfg.enc = ENC_TO;
    else if (strcmp(e, "stream") == 0)          g_cfg.enc = ENC_STREAM;
    else if (strcmp(e, "new") == 0)
    {
        fprintf(stderr, "crucible-c: SOFAB_ENCODE=new — C has no allocating encode "
                        "(it has to, stream)\n");
        exit(2);
    }
    else
    {
        fprintf(stderr, "crucible-c: unknown SOFAB_ENCODE=%s (this backend has to, "
                        "stream)\n", e);
        exit(2);
    }
    /* Announce on stderr (never parsed). A driver that silently ignored these would
     * be indistinguishable from one that honours them -- identical stdout either
     * way -- so this makes "it really re-feeds" checkable rather than asserted. */
    if (g_cfg.split || g_cfg.chunk || g_cfg.scrub || g_cfg.flush ||
        g_cfg.enc_set || g_cfg.enc != ENC_TO || g_cfg.fail)
    {
        fprintf(stderr, "crucible-c: streaming cfg split=%ld chunk=%ld scrub=%d "
                        "enc=%s flush=%ld fail=%ld\n",
                g_cfg.split, g_cfg.chunk, g_cfg.scrub,
                g_cfg.enc == ENC_TO ? "to" : "stream", g_cfg.flush, g_cfg.fail);
    }
}

/* A heap block of exactly n bytes (n > 0), a copy of `from` if given. Its end is the end of
 * the allocation, so ASan sees a read or a write one byte past it. */
static uint8_t *exact(const uint8_t *from, size_t n)
{
    uint8_t *p = malloc(n);
    if (!p) { fprintf(stderr, "crucible-c: oom (%zu bytes)\n", n); abort(); }
    if (from) memcpy(p, from, n);
    return p;
}

/* Feed the record in the given pieces through ONE decoder. k<=0, k>=len and n>=len
 * all mean one chunk holding the whole record, i.e. the one-shot feed. A length-0
 * record is ONE empty chunk, fed once as feed(NULL, 0) (CONTRACT.md rule 4), and no
 * other empty chunk is ever synthesized. Returns the last feed's verdict.
 *
 * Every chunk is a heap block of its exact size, freed after the call: a decoder that
 * reads past the chunk, or keeps a pointer into it, is caught by ASan. Inside the
 * record it would read the next bytes and nobody would notice.
 *
 * Takes its settings as arguments rather than reading g_cfg, so both the replay
 * front-end (which reads them from the environment) and the streaming fuzz
 * front-end (which reads them from the fuzz input, crucible#178) share one
 * implementation. */
static sofab_ret_t decode_chunked(message_probe_t *m, const uint8_t *buf, size_t len,
                                  long split, long chunk, int scrub)
{
    message_probe__decoder_t d;
    sofab_ret_t r = SOFAB_RET_OK;
    size_t step, off;

    message_probe__decoder_init(&d, m);

    if (chunk > 0)                                   step = (size_t)chunk;
    else if (split > 0 && (size_t)split < len)       step = (size_t)split;
    else                                              step = len;

    off = 0;
    do
    {
        size_t n = len - off < step ? len - off : step;
        /* A two-way split is two chunks, not fixed-size: after the first cut, the
         * rest goes in one piece. */
        if (chunk <= 0 && off > 0) n = len - off;
        if (n == 0)
        {
            r = message_probe__decoder_feed(&d, NULL, 0);   /* the empty record */
        }
        else
        {
            uint8_t *piece = exact(buf + off, n);
            r = message_probe__decoder_feed(&d, piece, n);
            /* without ASan, a decoder that borrowed from the chunk reads back 0xA5 */
            if (scrub) memset(piece, 0xA5, n);
            free(piece);
        }
        /* INCOMPLETE mid-stream only means THOSE bytes ended mid-field; any other
         * error is terminal. */
        if (r != SOFAB_RET_OK && r != SOFAB_RET_INCOMPLETE) break;
        off += n;
    } while (off < len);
    return r;
}

/* Accumulator for the streaming encode's flush callback. It holds
 * MESSAGE_PROBE__MAX_SIZE, the generated worst case; an encode that hands it more is
 * a defect (of that bound or of the encoder), never something to truncate. */
struct enc_acc {
    uint8_t bytes[MESSAGE_PROBE__MAX_SIZE];
    size_t len;
    const uint8_t *buf;   /* the installed output buffer */
    size_t cap;
};

/* How often the callback was handed memory outside the installed output buffer, which
 * CORELIB_PLAN 5.1.6 forbids (CONTRACT.md, "The sink never receives foreign memory"). */
static unsigned long g_foreign;

static void enc_flush_cb(sofab_ostream_t *ctx, const uint8_t *data, size_t len,
                         void *usrptr)
{
    struct enc_acc *a = (struct enc_acc *)usrptr;
    (void)ctx;
    /* as integers: comparing pointers into different objects is undefined */
    if (len > a->cap || (uintptr_t)data < (uintptr_t)a->buf ||
        (uintptr_t)data - (uintptr_t)a->buf > a->cap - len)
        g_foreign++;
    if (len > sizeof(a->bytes) - a->len)
    {
        fprintf(stderr, "crucible-c: streaming encode flushed %zu bytes past "
                        "MESSAGE_PROBE__MAX_SIZE (%zu)\n",
                a->len + len - sizeof(a->bytes), sizeof(a->bytes));
        abort();
    }
    memcpy(a->bytes + a->len, data, len);
    a->len += len;
}

/* Which generated call produces the `A <hex>` payload. Both surfaces must emit
 * identical bytes for one decoded value, and SOFAB_FLUSH must not change that: it
 * gives the ostream an n-byte buffer with a flush callback, so the encoder crosses a
 * buffer boundary at every offset -- the encode-side mirror of SOFAB_CHUNK=1. */
static sofab_ret_t encode_via(const message_probe_t *m, uint8_t *dst, size_t dstlen,
                              size_t *used)
{
    if (g_cfg.enc == ENC_TO)
    {
        return message_probe__encode(m, dst, dstlen, used);
    }
    {
        struct enc_acc acc;
        sofab_ostream_t os;
        uint8_t *small;
        size_t cap = g_cfg.flush > 0 ? (size_t)g_cfg.flush : MESSAGE_PROBE__MAX_SIZE;
        sofab_ret_t r;
        acc.len = 0;
        if (cap == 0) cap = 1;
        if (cap > MESSAGE_PROBE__MAX_SIZE) cap = MESSAGE_PROBE__MAX_SIZE;
        small = exact(NULL, cap);
        acc.buf = small;
        acc.cap = cap;
        sofab_ostream_init(&os, small, cap, 0, enc_flush_cb, &acc);
        r = message_probe__encode_to(&os, m);
        if (r != SOFAB_RET_OK) { free(small); return r; }
        /* sofab_ostream_flush has no failure code: it drains the tail through the
         * callback and returns how many bytes that was. Hold it to that -- a tail it
         * reported but did not deliver would otherwise leave a truncated `A`. */
        {
            size_t before = acc.len;
            size_t tail = sofab_ostream_flush(&os);
            if (acc.len - before != tail)
            {
                fprintf(stderr, "crucible-c: sofab_ostream_flush reported %zu bytes, "
                                "the callback received %zu\n", tail, acc.len - before);
                abort();
            }
        }
        free(small);
        if (acc.len > dstlen) return SOFAB_RET_E_BUFFER_FULL;
        memcpy(dst, acc.bytes, acc.len);
        *used = acc.len;
        return SOFAB_RET_OK;
    }
}

/* Decode one candidate input and write its canonical line to `out`
 * (oracle/canonical.md: decode -> re-encode -> hex). */
static void decode_and_report(const uint8_t *buf, size_t len, FILE *out)
{
    message_probe_t m;
    message_probe__init(&m);

    /* A length-0 record is decoded like any other (CONTRACT.md rule 4): the empty
     * byte string is the all-defaults message (MESSAGE_SPEC §2), and the decoder,
     * not the driver, is what says so. */
    {
        /* The chunked path is taken ONLY when a chunking variable is set, so the
         * default stays the one-shot message_probe__decode byte for byte -- which is
         * also what makes the gate meaningful: it then compares two genuinely
         * different code paths rather than one against itself. */
        sofab_ret_t r = (g_cfg.split || g_cfg.chunk || g_cfg.scrub)
                            ? decode_chunked(&m, buf, len, g_cfg.split, g_cfg.chunk, g_cfg.scrub)
                            : message_probe__decode(&m, len ? buf : NULL, len);
        if (r == SOFAB_RET_INCOMPLETE)
        {
            /* Decode ended mid-field or with an open sequence: valid so far but
             * not a complete message. Distinct hard verdict (oracle/canonical.md,
             * MESSAGE_SPEC §7) — must not collapse into A (accept) or R (reject). */
            fputs("I\n", out);
            return;
        }
        if (r != SOFAB_RET_OK)
        {
            fprintf(out, "R %s\n", reject_class(r));
            return;
        }
    }

    /* Accept. In materialize mode (oracle/materialized.md) dump the decoded value
     * via the object descriptor instead of re-encoding it to wire. */
    static int materialize = -1;
    if (materialize < 0)
    {
        const char *on = getenv("SOFAB_MATERIALIZE");
        materialize = on && strcmp(on, "1") == 0;
    }
    if (materialize) {
        fputs("A ", out);
        md_obj(out, &message_probe__descr, (const uint8_t *)&m);
        fputc('\n', out);
        return;
    }

    /* Accept: re-encode the decoded value and emit its canonical wire as hex. */
    uint8_t enc[MESSAGE_PROBE__MAX_SIZE];
    size_t used = 0;
    /* SOFAB_ENCODE_FAIL=n (CONTRACT.md): hand the encoder a destination of n bytes
     * with no sink behind it, so a message that does not fit is REFUSED
     * (SOFAB_RET_E_BUFFER_FULL) instead of truncated, and the `E` mapping below runs
     * for real. In C that destination is exactly what the caller-buffer encode takes,
     * so the axis is a smaller `dstlen` and nothing else: a block of exactly that size,
     * so that writing past it is seen. */
    sofab_ret_t er;
    if (g_cfg.fail > 0)
    {
        size_t room = (size_t)g_cfg.fail < sizeof(enc) ? (size_t)g_cfg.fail : sizeof(enc);
        uint8_t *dst = exact(NULL, room);
        er = message_probe__encode(&m, dst, room, &used);
        if (er == SOFAB_RET_OK) memcpy(enc, dst, used);
        free(dst);
    }
    else
    {
        er = encode_via(&m, enc, sizeof(enc), &used);
    }
    if (er != SOFAB_RET_OK)
    {
        /* The decode ACCEPTED and the re-encode of that value was REFUSED: the `E`
         * verdict, never a reject class (oracle/canonical.md "The fifth verdict
         * `E`"). In C the refusal is the corelib's own, descriptor-driven -- the
         * generated code emits no guard: sofab_object_encode answers
         * SOFAB_RET_E_ARGUMENT for a char[maxlen+1] string filled without a
         * terminator, and clamps a length/count companion past its capacity. */
        fprintf(out, "E %s\n", reject_class(er));
        return;
    }
    fputs("A ", out);
    for (size_t k = 0; k < used; k++)
    {
        fprintf(out, "%02x", enc[k]);
    }
    fputc('\n', out);
}

#ifdef CRUCIBLE_LIBFUZZER
#include "sofab_mutator.h"   /* engine/mutator: grammar-aware mutation ops */

#ifndef CRUCIBLE_FUZZ_STREAM
static void round_trip_failed(const char *what, sofab_ret_t r,
                              const uint8_t *first, size_t nfirst,
                              const uint8_t *second, size_t nsecond)
{
    fprintf(stderr, "crucible-c: ROUND TRIP VIOLATION -- %s (%d)\n", what, (int)r);
    fputs("crucible-c:   first encode:  ", stderr);
    for (size_t k = 0; k < nfirst; k++) fprintf(stderr, "%02x", first[k]);
    fputs("\ncrucible-c:   second encode: ", stderr);
    for (size_t k = 0; k < nsecond; k++) fprintf(stderr, "%02x", second[k]);
    fputc('\n', stderr);
    abort();
}

/* Block-path coverage pacemaker front-end. Sanitizers catch memory faults and the
 * differential path catches disagreement. An accepted input is also encoded, decoded
 * again and encoded again (PLAN 6, round-trip idempotence), so the encoder is steered
 * too: it must take what the decoder accepted, the decoder must take what it wrote, and
 * both encodes must be the same bytes. The first encode may differ from the input, which
 * need not be canonical. */
int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    message_probe_t m, again;
    uint8_t first[MESSAGE_PROBE__MAX_SIZE], second[MESSAGE_PROBE__MAX_SIZE];
    size_t nfirst = 0, nsecond = 0;
    sofab_ret_t r;

    message_probe__init(&m);
    if (message_probe__decode(&m, size ? data : NULL, size) != SOFAB_RET_OK)   /* size 0 included */
        return 0;
    r = message_probe__encode(&m, first, sizeof(first), &nfirst);
    if (r != SOFAB_RET_OK)
        round_trip_failed("encode refused a decoded value", r, first, 0, second, 0);
    message_probe__init(&again);
    r = message_probe__decode(&again, nfirst ? first : NULL, nfirst);
    if (r != SOFAB_RET_OK)
        round_trip_failed("decode refused the encoder's own bytes", r, first, nfirst, second, 0);
    r = message_probe__encode(&again, second, sizeof(second), &nsecond);
    if (r != SOFAB_RET_OK || nfirst != nsecond || memcmp(first, second, nfirst) != 0)
        round_trip_failed("the second encode differs", r, first, nfirst, second, nsecond);
    return 0;
}
#else
/* Streaming (feed/finish) coverage pacemaker front-end (crucible#178). Nothing
 * else steers a fuzzer on this path: every other front-end calls the one-shot
 * decode, so feed/finish is only ever REPLAYED, over a corpus the block path
 * grew. This is a second, independent target rather than a mode of the first
 * one, because libFuzzer's coverage counters are per-binary and mixing the two
 * paths in one target would blur which one the fuzzer is actually steering on.
 *
 * Input layout: a fixed 3-byte header in front of the message,
 * [mode][param_lo][param_hi], mirroring the two replay axes (CONTRACT.md
 * "Decode side") exactly so a violation this finds reproduces directly against
 * the replay driver:
 *   mode&1==0 -> split = param   (SOFAB_SPLIT=param: two chunks, [0,param) then
 *                                 the rest)
 *   mode&1==1 -> chunk = param   (SOFAB_CHUNK=param: fixed-size chunks)
 * The other 7 bits of mode are reserved and ignored, so a mutation of them is
 * harmless. param==0 or param>=len means one chunk holding the whole record,
 * same as an unset SOFAB_SPLIT/SOFAB_CHUNK (decode_chunked's own rule).
 *
 * This does not merely feed the streaming path and hope a sanitizer trips --
 * every streaming defect found so far (F-0058, F-0060, F-0061, crucible#130)
 * was a VALUE or VERDICT mismatch, not a memory fault, and nothing but this
 * oracle would notice one. So each input is decoded twice, one-shot and
 * chunked per the header, and the run aborts if the two disagree: on the
 * verdict class (A / I / R <class>), or, when both accept, on the re-encoded
 * bytes. That is exactly the invariant run-chunked.sh checks over the replay
 * driver (CONTRACT.md: "an intra-driver invariant"); this is the fuzz-time
 * form of the same check. The chunked decode always scrubs each fed buffer
 * after the corelib returns from it (0xA5), so a decoder that borrowed from a
 * chunk instead of copying out of it is caught the same way SOFAB_CHUNK_SCRUB
 * catches it in the replay driver. */
#define STREAM_HDR 3

/* Classify one decode outcome into the verdict class the differential
 * comparator would see (oracle/canonical.md): "A", "I", "R <class>" or
 * "E <class>" when the decode accepted and the re-encode was refused. Fills
 * *used (encoded length) only for "A" -- decode_and_report's re-encode step,
 * duplicated here rather than shared because that function owns writing to a
 * FILE*, not producing a comparable value. */
static void stream_verdict(sofab_ret_t r, const message_probe_t *m,
                           char *cls, size_t clscap,
                           uint8_t *enc, size_t enccap, size_t *used)
{
    *used = 0;
    if (r == SOFAB_RET_INCOMPLETE) { snprintf(cls, clscap, "I"); return; }
    if (r != SOFAB_RET_OK) { snprintf(cls, clscap, "R %s", reject_class(r)); return; }
    sofab_ret_t er = message_probe__encode(m, enc, enccap, used);
    if (er != SOFAB_RET_OK) { snprintf(cls, clscap, "E %s", reject_class(er)); *used = 0; return; }
    snprintf(cls, clscap, "A");
}

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    if (size < STREAM_HDR) return 0;
    /* A header with no message is the length-0 record, decoded like any other
     * (CONTRACT rule 4): one-shot feed(NULL, 0) against one empty chunk. */
    const uint8_t *msg = size > STREAM_HDR ? data + STREAM_HDR : NULL;
    size_t len = size - STREAM_HDR;

    long param = (long)((unsigned)data[1] | ((unsigned)data[2] << 8));
    long split = (data[0] & 1) ? 0 : param;
    long chunk = (data[0] & 1) ? param : 0;

    message_probe_t a, b;
    message_probe__init(&a);
    message_probe__init(&b);
    sofab_ret_t ra = message_probe__decode(&a, msg, len);
    sofab_ret_t rb = decode_chunked(&b, msg, len, split, chunk, /*scrub=*/1);

    char cls_a[16], cls_b[16];
    uint8_t enc_a[MESSAGE_PROBE__MAX_SIZE], enc_b[MESSAGE_PROBE__MAX_SIZE];
    size_t used_a, used_b;
    stream_verdict(ra, &a, cls_a, sizeof(cls_a), enc_a, sizeof(enc_a), &used_a);
    stream_verdict(rb, &b, cls_b, sizeof(cls_b), enc_b, sizeof(enc_b), &used_b);

    int mismatch = strcmp(cls_a, cls_b) != 0;
    if (!mismatch && strcmp(cls_a, "A") == 0)
        mismatch = used_a != used_b || memcmp(enc_a, enc_b, used_a) != 0;

    if (mismatch)
    {
        fprintf(stderr, "crucible-c: CHUNK INVARIANCE VIOLATION -- mode=%s param=%ld "
                        "len=%zu one-shot=[%s] chunked=[%s]\n",
                (data[0] & 1) ? "chunk" : "split", param, len, cls_a, cls_b);
        if (strcmp(cls_a, "A") == 0)
        {
            fputs("crucible-c:   one-shot hex: ", stderr);
            for (size_t k = 0; k < used_a; k++) fprintf(stderr, "%02x", enc_a[k]);
            fputc('\n', stderr);
        }
        if (strcmp(cls_b, "A") == 0)
        {
            fputs("crucible-c:   chunked  hex: ", stderr);
            for (size_t k = 0; k < used_b; k++) fprintf(stderr, "%02x", enc_b[k]);
            fputc('\n', stderr);
        }
        fprintf(stderr, "crucible-c:   replay: strip the %d-byte header, then "
                        "SOFAB_%s=%ld over the remaining %zu-byte message\n",
                STREAM_HDR, (data[0] & 1) ? "CHUNK" : "SPLIT", param, len);
        abort();
    }
    return 0;
}
#endif /* CRUCIBLE_FUZZ_STREAM */

/* Build with -DCRUCIBLE_NO_CUSTOM_MUTATOR to fall back to libFuzzer's byte-level
 * mutator (the A/B baseline for the coverage check in DESIGN.md). */
#ifndef CRUCIBLE_NO_CUSTOM_MUTATOR
/* libFuzzer's built-in mutator — used both as a ~40% mix-in and as the fallback
 * for the structure-aware ops (keeps libFuzzer's generic power; see DESIGN.md). */
size_t LLVMFuzzerMutate(uint8_t *data, size_t size, size_t max_size);

#ifndef CRUCIBLE_FUZZ_STREAM
/* Structure-aware custom mutator (engine/mutator/DESIGN.md). libFuzzer picks it
 * up automatically when present. Deterministic in `seed`; ~40% of the time it
 * defers to the byte-level mutator, otherwise it applies one grammar-aware op
 * (varint/header/length/count/sequence/utf8/fp) so the pacemaker reaches deep
 * TLV paths on purpose instead of by luck. */
size_t LLVMFuzzerCustomMutator(uint8_t *data, size_t size, size_t max_size,
                               unsigned int seed)
{
    uint32_t rng = (uint32_t)seed ^ 0x9e3779b9u;   /* never 0; see sofab_mutator */
    if ((rng & 7) < 3)                              /* ~37.5%: generic mutator */
        return LLVMFuzzerMutate(data, size, max_size);
    return sofab_grammar_mutate(data, size, max_size, &rng);
}
#else
/* Header-aware structure-aware mutator: mutates EITHER the 3-byte
 * mode/param header OR the message, never both in the same call, so the
 * grammar-aware ops below always see a clean message and never corrupt the
 * cut position by treating it as wire bytes. Falls back to the whole-buffer
 * generic mutator whenever there isn't room for a header, which is always a
 * valid (if header-oblivious) mutation to hand back. */
size_t LLVMFuzzerCustomMutator(uint8_t *data, size_t size, size_t max_size,
                               unsigned int seed)
{
    uint32_t rng = (uint32_t)seed ^ 0x9e3779b9u;
    if (size < STREAM_HDR || max_size < STREAM_HDR)
        return LLVMFuzzerMutate(data, size, max_size);

    rng = rng * 1103515245u + 12345u;
    if ((rng & 7) == 0)   /* ~1/8: re-roll the header only, message untouched */
    {
        size_t msg_len = size - STREAM_HDR;
        rng = rng * 1103515245u + 12345u;
        data[0] = (uint8_t)rng;   /* mode: bit 0; the rest is reserved */
        rng = rng * 1103515245u + 12345u;
        uint32_t param = (rng & 1)
            ? (rng % 16) + 1                                /* small: near-boundary cuts */
            : (msg_len > 0 ? (uint32_t)(rng % msg_len) : 0); /* anywhere inside the message */
        data[1] = (uint8_t)param;
        data[2] = (uint8_t)(param >> 8);
        return size;
    }
    /* Otherwise: mutate the message only, header untouched. Same ~37.5%
     * generic / else structure-aware split as the block pacemaker. */
    size_t msg_size = size - STREAM_HDR;
    size_t msg_max = max_size - STREAM_HDR;
    size_t new_len = ((rng & 7) < 3)
        ? LLVMFuzzerMutate(data + STREAM_HDR, msg_size, msg_max)
        : sofab_grammar_mutate(data + STREAM_HDR, msg_size, msg_max, &rng);
    return STREAM_HDR + new_len;
}
#endif /* CRUCIBLE_FUZZ_STREAM */
#endif /* CRUCIBLE_NO_CUSTOM_MUTATOR */
#else
/* Persistent replay front-end (drivers/common/CONTRACT.md). */
static int read_exact(void *dst, size_t n)
{
    return fread(dst, 1, n, stdin) == n;
}

int main(void)
{
    read_stream_cfg();

    for (;;)
    {
        uint8_t lenbytes[4];
        size_t got = fread(lenbytes, 1, 4, stdin);
        if (got == 0) break;                 /* clean EOF at record boundary */
        if (got != 4) { fprintf(stderr, "crucible-c: short length prefix\n"); return 1; }

        uint32_t n = (uint32_t)lenbytes[0] | ((uint32_t)lenbytes[1] << 8) |
                     ((uint32_t)lenbytes[2] << 16) | ((uint32_t)lenbytes[3] << 24);

        uint8_t *buf = n ? exact(NULL, n) : NULL;   /* its end is the record's end */
        if (n > 0 && !read_exact(buf, n)) { fprintf(stderr, "crucible-c: short payload\n"); free(buf); return 1; }

        decode_and_report(buf, n, stdout);
        free(buf);
        fflush(stdout);
    }

    if (g_cfg.enc == ENC_STREAM && !g_cfg.fail)
    {
        fprintf(stderr, "crucible-c: foreign sink handovers=%lu\n", g_foreign);
        if (g_foreign)
        {
            fprintf(stderr, "crucible-c: CORELIB_PLAN 5.1.6: a sink only ever receives "
                            "bytes inside the installed output buffer\n");
            return 1;
        }
    }
    return 0;
}
#endif
