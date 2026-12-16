/* native_paramvm.c - shared clean-room evaluator for DP/4 parameter scripts.
 *
 * This is a C reimplementation of the V1.15 parameter-script handlers.  It
 * executes only the small script bytecode and the typed action lists; no ROM
 * bank and no 6803 machine code are present.  The typed numerical tables and
 * parsed action records are supplied by native_paramvm_tables.c.
 */
#include "native_paramvm.h"

#include <math.h>
#include <string.h>

typedef struct {
    const uint8_t *script;
    unsigned len;
    unsigned pos;
    unsigned off;
    const uint8_t *block;
    uint32_t acc;
    dp4_reg_write_t *out;
    int max;
    int n;
} dp4_native_vm_t;

/* Byte view of a typed table.  The handlers use byte addresses as well as
 * element indices, so the typed arrays are reconstructed in big-endian order
 * exactly as the firmware table bytes were laid out. */
static unsigned table_byte(dp4_native_table_id_t id, unsigned off)
{
    const dp4_native_table_t *t;
    unsigned width, elem, byte;

    if ((unsigned)id >= DP4_NV_COUNT) return 0u;
    t = &dp4_native_tables[id];
    if (!t->data || t->kind == DP4_NV_KIND_ACTION) return 0u;
    width = (t->kind == DP4_NV_KIND_U8) ? 1u :
            (t->kind == DP4_NV_KIND_U16) ? 2u : 3u;
    if (off >= (unsigned)t->elements * width) return 0u;
    if (t->kind == DP4_NV_KIND_U8)
        return ((const uint8_t *)t->data)[off];
    if (t->kind == DP4_NV_KIND_U16) {
        elem = ((const uint16_t *)t->data)[off / 2u];
        return (off & 1u) ? (elem & 0xFFu) : (elem >> 8);
    }
    elem = ((const uint32_t *)t->data)[off / 3u];
    byte = off % 3u;
    return (elem >> (8u * (2u - byte))) & 0xFFu;
}

static unsigned table_u16(dp4_native_table_id_t id, unsigned elem)
{
    return (table_byte(id, 2u * elem) << 8) | table_byte(id, 2u * elem + 1u);
}

static uint32_t table_u24(dp4_native_table_id_t id, unsigned elem)
{
    unsigned p = 3u * elem;

    return ((uint32_t)table_byte(id, p) << 16) |
           ((uint32_t)table_byte(id, p + 1u) << 8) |
           (uint32_t)table_byte(id, p + 2u);
}

/* Byte-addressed variants used by handlers whose firmware operands are raw
 * table addresses rather than element indices. */
static unsigned table_u16b(dp4_native_table_id_t id, unsigned off)
{
    return ((unsigned)table_byte(id, off) << 8) |
           table_byte(id, off + 1u);
}

static uint32_t table_u24b(dp4_native_table_id_t id, unsigned off)
{
    return ((uint32_t)table_byte(id, off) << 16) |
           ((uint32_t)table_byte(id, off + 1u) << 8) |
           (uint32_t)table_byte(id, off + 2u);
}

static unsigned blk8(const dp4_native_vm_t *v, unsigned x)
{
    if (x >= DP4_BLOCK_LEN) return 0u;
    return v->block[x];
}

static unsigned blk16(const dp4_native_vm_t *v, unsigned x)
{
    return (blk8(v, x) << 8) | blk8(v, x + 1u);
}

static unsigned script8(dp4_native_vm_t *v)
{
    if (v->pos >= v->len) return 0u;
    return v->script[v->pos++];
}

static void emit_write(dp4_native_vm_t *v, unsigned gpr, uint32_t val)
{
    if (v->n >= v->max) return;
    v->out[v->n].idx = (uint8_t)gpr;
    v->out[v->n].val = val & 0xFFFFFFu;
    v->n++;
}

static void write_acc(dp4_native_vm_t *v)
{
    emit_write(v, script8(v), v->acc);
}

static uint32_t acc_byte(unsigned v)
{
    return ((uint32_t)v << 16) | (v == 0x80u ? 1u : 0u);
}

static uint32_t interp(dp4_native_table_id_t id, unsigned j, unsigned f)
{
    uint32_t a, delta, mag, p;

    a = table_u24(id, j);
    delta = (table_u24(id, j + 1u) - a) & 0xFFFFFFu;
    if (delta & 0x800000u) {
        mag = (~delta) & 0xFFFFFFu;
        p = (f * mag) >> 8;
        return (a - p - 1u) & 0xFFFFFFu;
    }
    p = (f * delta) >> 8;
    return (a + p) & 0xFFFFFFu;
}

static void pair(dp4_native_vm_t *v, dp4_native_table_id_t id, unsigned b)
{
    unsigned w = table_u16(id, (b & 0xFFu) >> 1);

    v->acc = (uint32_t)w << 8;
    write_acc(v);
    w = table_u16(id, ((-b - 2u) & 0xFFu) >> 1);
    v->acc = (uint32_t)w << 8;
    write_acc(v);
}

static uint32_t op10_companion(unsigned v, unsigned nx)
{
    unsigned r = (v + nx) & 0xFFu;
    int overflow = (((~(v ^ nx)) & (v ^ r) & 0x80u) != 0);
    unsigned b;

    if (!(r & 0x80u)) b = r;
    else if (!overflow) b = 0u;
    else b = 0x7Fu;
    b = (b - v) & 0xFFu;
    return (uint32_t)b << 16;
}

/* Execute one typed action list.  Codes 1..3 use `gpr + entry` and 1..3 u24
 * values per entry; code 4 carries an explicit GPR index per entry.  Entries
 * whose index lands in 0x4F..0x55 are skipped, as in the firmware handler. */
static void action_exec(dp4_native_vm_t *v, const dp4_nv_action_list_t *list)
{
    unsigned i, j;

    if (!list) return;
    for (i = 0; i < list->count; i++) {
        const dp4_nv_action_record_t *r = &list->records[i];
        unsigned per = (r->code == 1u) ? 3u :
                       (r->code == 2u) ? 2u : 1u;

        for (j = 0; j < r->count; j++) {
            unsigned idx;
            const uint32_t *val;

            if (r->code == 4u) {
                idx = r->indices[j];
                val = &r->values[j];
            } else {
                idx = (r->gpr + j) & 0xFFu;
                val = &r->values[per * j];
            }
            if (idx >= 0x4Fu && idx <= 0x55u) continue;
            if (r->code == 1u) {
                emit_write(v, idx, val[0]);
                emit_write(v, (idx + 1u) & 0xFFu, val[1]);
                emit_write(v, (idx + 2u) & 0xFFu, val[2]);
            } else if (r->code == 2u) {
                emit_write(v, (idx + 1u) & 0xFFu, val[0]);
                emit_write(v, (idx + 2u) & 0xFFu, val[1]);
            } else {
                emit_write(v, idx, val[0]);
            }
        }
    }
}

/* Native-speed action branch: the generated dispatch struct holds the
 * threshold and the resolved indices of its two lists. */
static void action_branch(dp4_native_vm_t *v, unsigned value)
{
    const dp4_nv_action_branch_t *b = &dp4_nv_action_branch_dispatch;
    unsigned target;

    if (value >= b->threshold || value >= b->count) return;
    target = b->targets[value];
    if (target >= dp4_nv_action_records_count) return;
    action_exec(v, &dp4_nv_action_records[target]);
}

/* Opcode 0x2B: the threshold and pointer array live in the record script at
 * the current cursor, unlike the dispatch struct used by the native-speed
 * path.  The script still supplies a firmware pointer; the generated lookup
 * resolves it to a typed list. */
static void action_branch_script(dp4_native_vm_t *v, unsigned value)
{
    unsigned threshold, ptr;
    const dp4_nv_action_list_t *list = NULL;

    if (v->pos >= v->len) return;
    threshold = v->script[v->pos];
    if (value >= threshold) return;
    if (v->pos + 2u + 2u * value >= v->len) return;
    ptr = ((unsigned)v->script[v->pos + 1u + 2u * value] << 8) |
          v->script[v->pos + 2u + 2u * value];
    if (dp4_nv_action_lookup((uint16_t)ptr, &list))
        action_exec(v, list);
}

static void native_speed(dp4_native_vm_t *v, unsigned target)
{
    unsigned shift = (target == 0x3833u) ? 3u :
                     (target == 0x383Du) ? 2u : 1u;
    unsigned x = (v->off - shift) & 0xFFu;
    unsigned z = blk8(v, x + 1u);
    unsigned value = blk8(v, z == 0u ? x + 2u : x + 3u);

    emit_write(v, 0x6Cu, (uint32_t)value << 8);
    if (target == 0x3847u) action_branch(v, blk8(v, v->off));
}

/* 0x3872 / 0x3879 / 0x387F / 0x3884: tempo/delay coefficient into r1F.  The
 * handlers first move the block cursor down by 0..3 bytes, so all four
 * variants read the same tempo fields.  sel != 0 reads unit RAM at
 * $4FDE/$4FE5, which the emulator leaves zero. */
static void native_tempo(dp4_native_vm_t *v, unsigned target)
{
    unsigned shift = (target == 0x3872u) ? 3u :
                     (target == 0x3879u) ? 2u :
                     (target == 0x387Fu) ? 1u : 0u;
    unsigned x = (v->off - shift) & 0xFFu;
    unsigned tb = blk8(v, x);
    unsigned idx = blk8(v, x + 1u);
    unsigned sel = blk8(v, x + 2u);
    unsigned delta = blk8(v, x + 3u);
    unsigned m = table_byte(DP4_NV_TEMPO_MULTIPLIER_U8, tb);
    unsigned base = 0u;
    uint32_t prod, d, f;
    unsigned w;

    if (sel == 0u)
        base = table_u16(DP4_NV_TEMPO_BASE_U16, (idx - 0x32u) & 0xFFu);
    /* ASLD is 16-bit: base << 2 wraps. */
    prod = (uint32_t)m * (((uint32_t)base << 2) & 0xFFFFu);
    d = (((prod >> 8) & 0xFFFFu) +
         (uint32_t)(int32_t)(int8_t)(uint8_t)delta) & 0xFFFFu;
    f = ((uint32_t)142u * d) >> 2;
    if (f & 0xFF0000u)
        f = 0xFFE0u;                 /* firmware saturation */
    w = (f + 7u) & 0xFFFFu;
    emit_write(v, 0x1Fu, (uint32_t)w << 8);
}

static void native_inertia(dp4_native_vm_t *v)
{
    unsigned value = blk8(v, v->off);
    unsigned low = (5u * value + 0xFD00u) & 0xFFFFu;

    emit_write(v, 0xB1u, 0x7F0000u | low);
}

static void volmix(dp4_native_vm_t *v, unsigned x,
                   dp4_native_table_id_t tbl)
{
    unsigned vol = blk8(v, x);
    unsigned mix = blk8(v, x + 1u);
    unsigned a, s, partial, d, idx, dval, b2, idx2, dval2;
    unsigned n, m;

    a = table_byte(DP4_NV_MIX_LEVEL_BASE_U8, vol) +
        table_byte(DP4_NV_MIX_LEVEL_BASE_U8, 0);
    a = (a > 0xFFu) ? (a & 0xFFu) : 0u;
    partial = a;
    d = table_byte(tbl, mix);
    s = a + d;
    a = (s > 0xFFu) ? (s & 0xFFu) : 0u;
    idx = a;
    dval = table_u16(DP4_NV_MIX_OUTPUT_LEVEL_U16, idx);
    n = script8(v);
    m = script8(v);
    v->acc = (uint32_t)dval << 8;
    emit_write(v, n, v->acc);

    b2 = (0x7Fu - mix) & 0xFFu;
    d = table_byte(tbl, b2);
    s = partial + d;
    idx2 = (s > 0xFFu) ? (s & 0xFFu) : 0u;
    dval2 = table_u16(DP4_NV_MIX_OUTPUT_LEVEL_U16, idx2);
    v->acc = (uint32_t)dval2 << 8;
    emit_write(v, m, v->acc);
}

static void delay_time(dp4_native_vm_t *v, unsigned x)
{
    unsigned coarse = blk16(v, x);
    unsigned fine = blk8(v, x + 2u);
    unsigned n = script8(v);
    unsigned hi = script8(v);
    unsigned lo = script8(v);
    unsigned word = (((142u * coarse) >> 2) + ((fine * 0x5Bu) >> 8) +
                     ((hi << 8) | lo)) & 0xFFFFu;

    v->acc = (uint32_t)word << 8;
    emit_write(v, n, v->acc);
}

/* Byte-addressed table writers shared by the remaining V1.15 handlers. */
static void tbl24_write(dp4_native_vm_t *v, dp4_native_table_id_t id,
                        unsigned off)
{
    v->acc = table_u24b(id, off);
    write_acc(v);
}

static void tbl_wdup_write(dp4_native_vm_t *v, dp4_native_table_id_t id,
                           unsigned off)
{
    unsigned w = table_u16b(id, off);

    v->acc = ((uint32_t)w << 8) | (w & 0xFFu);
    write_acc(v);
}

static void tbl_w16_write(dp4_native_vm_t *v, dp4_native_table_id_t id,
                          unsigned off)
{
    v->acc = table_u16b(id, off);
    write_acc(v);
}

/* Opcodes 0x0C / 0x0D: gain-taper x scale-curve product pair. */
static void op0c_one(dp4_native_vm_t *v, unsigned a, unsigned b)
{
    unsigned w = table_u16b(DP4_NV_SCALE_CURVE_U16, b);
    unsigned p = a * (w & 0xFFu);
    unsigned sum = a * (w >> 8) + (p >> 8);

    v->acc = ((uint32_t)(sum & 0xFFFFu) << 8) | (p & 0xFFu);
    write_acc(v);
}

static void op0c(dp4_native_vm_t *v, unsigned off)
{
    unsigned v8 = blk8(v, off);
    unsigned k = blk8(v, off + 1u);
    unsigned w = table_u16b(DP4_NV_GAIN_TAPER_U16, 2u * v8);
    unsigned a = ((w << 1) & 0xFFFFu) >> 8;
    unsigned b = (k + 0x80u) & 0xFEu;

    op0c_one(v, a, b);
    op0c_one(v, a, (0u - b - 2u) & 0xFFu);
}

/* Opcodes 0x30 / 0x31: three product/add writes. */
static void op30_one(dp4_native_vm_t *v, unsigned factor)
{
    unsigned n = script8(v);
    unsigned hi = script8(v);
    unsigned lo = script8(v);
    unsigned addhi = script8(v);
    unsigned addlo = script8(v);
    unsigned word = (hi << 8) | lo;
    unsigned word2 = (addhi << 8) | addlo;
    uint32_t prod = (uint32_t)factor * word;

    v->acc = (uint32_t)((((prod >> 8) & 0xFFFFu) + word2) & 0xFFFFu) << 8;
    emit_write(v, n, v->acc);
}

static void op30(dp4_native_vm_t *v, unsigned off)
{
    unsigned v8 = blk8(v, off);
    unsigned v2 = (v8 + blk8(v, off + 2u)) & 0xFFu;

    op30_one(v, v8);
    op30_one(v, v2);
    op30_one(v, v2);
}

/* Opcodes 0x27..0x2A: quirked interpolation with the firmware's index rules. */
static void interp276a(dp4_native_vm_t *v, dp4_native_table_id_t id,
                       unsigned off)
{
    unsigned v8 = blk8(v, off);
    unsigned f = blk8(v, off + 1u);
    unsigned j = (v8 + 0x0Cu) & 0xFFu;

    if (f & 0x80u) {
        j = (j - 1u) & 0xFFu;
        if (j & 0x80u) {
            j = 0u;
            f = 0u;
        }
    }
    if (j >= 0x18u) {
        j = 0x18u;
        f = 0u;
    }
    f = (f << 1) & 0xFFu;
    v->acc = interp(id, j, f);
    write_acc(v);
}

/* Opcode 0x3C: a script-supplied 16-bit table base plus 3*v.  The complete
 * set of bases in the V1.15 descriptor records is fixed; each base is
 * emitted as its own named data table. */
static int script_u24(unsigned addr, uint32_t *out)
{
    static const struct {
        unsigned base;
        dp4_native_table_id_t id;
    } bases[] = {
        { 0x305Fu, DP4_NV_SCRIPT_BASE_1_U24 },
        { 0x30E3u, DP4_NV_SCRIPT_BASE_2_U24 },
        { 0x3143u, DP4_NV_SCRIPT_BASE_3_U24 }
    };
    unsigned i, best = 0, found = 0;

    /* The three firmware bases overlap.  Pick the closest base at or below
     * the script address so each trimmed semantic table is used directly;
     * the overlapping ROM bytes are identical. */
    for (i = 0; i < sizeof bases / sizeof bases[0]; i++) {
        if (addr >= bases[i].base && addr + 3u <= bases[i].base + 0x300u &&
            (!found || bases[i].base > bases[best].base)) {
            best = i;
            found = 1;
        }
    }
    if (found) {
        *out = table_u24b(bases[best].id, addr - bases[best].base);
        return 1;
    }
    return 0;
}

static void op3c(dp4_native_vm_t *v, unsigned off)
{
    unsigned v8 = blk8(v, off);
    unsigned n = script8(v);
    unsigned hi = script8(v);
    unsigned lo = script8(v);
    unsigned addr = (((hi << 8) | lo) + 3u * v8) & 0xFFFFu;
    uint32_t entry = 0;

    if (script_u24(addr, &entry)) {
        v->acc = entry;
    } else {
        v->acc = 0;
    }
    emit_write(v, n, v->acc);
}

static int vm_op(dp4_native_vm_t *v, unsigned op)
{
    unsigned idx = op & DP4_PVM_OPMASK;
    unsigned v8, f, w, n, b, t, ti, x;
    unsigned b1, b2, m, c;
    int8_t sv, s1, s2;

    switch (idx) {
    case DP4_PVM_JMPI: {
        unsigned target = (script8(v) << 8) | script8(v);

        if (target == 0x37E5u) {
            native_inertia(v);
        } else if (target == 0x3833u || target == 0x383Du ||
                   target == 0x3847u) {
            native_speed(v, target);
        } else if (target == 0x3872u || target == 0x3879u ||
                   target == 0x387Fu || target == 0x3884u) {
            native_tempo(v, target);
        }
        return 1;
    }
    case DP4_PVM_BTOQ:
        v->acc = acc_byte(blk8(v, v->off));
        write_acc(v);
        break;
    case DP4_PVM_TWINP:
        v8 = blk8(v, v->off);
        f = (2u * v8) & 0xFFu;
        v->acc = ((uint32_t)v8 << 16) | ((uint32_t)f << 8) | f;
        write_acc(v);
        break;
    case DP4_PVM_TWINN:
        v8 = blk8(v, v->off);
        t = (0u - v8) & 0xFFu;
        f = (2u * t) & 0xFFu;
        v->acc = ((uint32_t)t << 16) | ((uint32_t)f << 8) | f;
        write_acc(v);
        break;
    case DP4_PVM_TAPER:
        v8 = blk8(v, v->off);
        w = table_u16(DP4_NV_GAIN_TAPER_U16, v8);
        v->acc = ((uint32_t)w << 8) | (w & 0xFFu);
        write_acc(v);
        break;
    case DP4_PVM_GAINIDX:
        v8 = blk8(v, v->off);
        if (v8 < 0x82u) {
            v->acc = table_u16(DP4_NV_INDEXED_GAIN_LOOKUP_B_U16, v8);
        } else {
            b = (v8 - 0x66u) & 0xFFu;
            w = table_u16(DP4_NV_INDEXED_GAIN_LOOKUP_B_U16, b);
            v->acc = ((uint32_t)w << 8) | (w & 0xFFu);
        }
        write_acc(v);
        break;
    case DP4_PVM_SCPAIR:
        pair(v, DP4_NV_SCALE_CURVE_U16,
             (2u * blk8(v, v->off)) & 0xFFu);
        break;
    case DP4_PVM_PCPAIR:
        pair(v, DP4_NV_PAIR_CURVE_U16,
             (blk8(v, v->off) + 0x80u) & 0xFEu);
        break;
    case DP4_PVM_SCPAIRH:
        pair(v, DP4_NV_SCALE_CURVE_U16,
             (blk8(v, v->off) + 0x80u) & 0xFEu);
        break;
    case DP4_PVM_COMPL:
        v8 = blk8(v, v->off);
        v->acc = acc_byte(v8);
        write_acc(v);
        v->acc = (uint32_t)((0x7Fu - v8) & 0xFFu) << 16;
        write_acc(v);
        break;
    case DP4_PVM_ANTIQ:
        v8 = blk8(v, v->off);
        v->acc = acc_byte(v8);
        write_acc(v);
        v->acc = (uint32_t)((0u - v8) & 0xFFu) << 16;
        write_acc(v);
        break;
    case DP4_PVM_COND:
    case DP4_PVM_CONDP:
        x = (idx == DP4_PVM_COND) ? v->off : (v->off - 1u);
        v8 = blk8(v, x);
        v->acc = acc_byte(v8);
        write_acc(v);
        if (v->pos < v->len && v->script[v->pos] != 0u) {
            n = script8(v);
            emit_write(v, n, op10_companion(v8, blk8(v, x + 1u)));
        }
        break;
    case DP4_PVM_CLPAIR:
        b1 = script8(v);
        b2 = script8(v);
        n = script8(v);
        m = script8(v);
        v8 = blk8(v, v->off);
        sv = (int8_t)(uint8_t)v8;
        s1 = (int8_t)(uint8_t)b1;
        s2 = (int8_t)(uint8_t)b2;
        c = v8;
        if (!(sv >= s1)) { c = b1; sv = s1; }
        if (!(sv <= s2)) c = b2;
        v->acc = (uint32_t)c << 16;
        emit_write(v, n, v->acc);
        v->acc = (uint32_t)((0u - c) & 0xFFu) << 16;
        emit_write(v, m, v->acc);
        break;
    case DP4_PVM_DELAY:
        w = blk16(v, v->off);
        f = (142u * w) >> 2;
        n = script8(v);
        b = script8(v);
        m = script8(v);
        v->acc = ((uint32_t)((((b << 8) | m) + f) & 0xFFFFu)) << 8;
        emit_write(v, n, v->acc);
        break;
    case DP4_PVM_MIXA:
        volmix(v, v->off, DP4_NV_MIX_SHAPE_A_U8);
        break;
    case DP4_PVM_MIXAP:
        volmix(v, v->off - 1u, DP4_NV_MIX_SHAPE_A_U8);
        break;
    case DP4_PVM_MIXB:
        volmix(v, v->off, DP4_NV_MIX_SHAPE_B_U8);
        break;
    case DP4_PVM_MIXBP:
        volmix(v, v->off - 1u, DP4_NV_MIX_SHAPE_B_U8);
        break;
    case DP4_PVM_MADD:
        v8 = blk8(v, v->off);
        m = (2u * v8) & 0xFFu;
        n = script8(v);
        b = script8(v);
        w = (b << 8) | script8(v);
        b = script8(v);
        t = (b << 8) | script8(v);
        v->acc = (uint32_t)((((m * w) >> 8) + t) & 0xFFFFu) << 8;
        emit_write(v, n, v->acc);
        break;
    case DP4_PVM_MULSH:
        v8 = blk8(v, v->off);
        n = script8(v);
        b = script8(v);
        w = (b << 8) | script8(v);
        v->acc = (((v8 + 8u) * w) >> 5) & 0xFFFFFFu;
        emit_write(v, n, v->acc);
        break;
    case DP4_PVM_SLVL:
        v8 = blk8(v, v->off);
        if (!(v8 & 0x80u)) {
            v->acc = (uint32_t)table_u16(DP4_NV_SIGNED_LEVEL_LOOKUP_U16, v8) << 8;
        } else {
            ti = (v8 + 0x30u) & 0xFFu;
            v->acc = (uint32_t)table_u16(DP4_NV_SIGNED_LEVEL_LOOKUP_U16, ti);
        }
        write_acc(v);
        break;
    case DP4_PVM_NEG:
        v->acc = (0u - v->acc) & 0xFFFFFFu;
        write_acc(v);
        break;
    case DP4_PVM_INTA:
        v8 = blk8(v, v->off);
        f = blk8(v, v->off + 1u);
        if (v8 > 5u) v8 = 5u;
        v->acc = interp(DP4_NV_INTERP_SMALL_A_U24, v8, f);
        write_acc(v);
        break;
    case DP4_PVM_INTB:
        v8 = blk8(v, v->off);
        f = blk8(v, v->off + 1u);
        if (v8 > 0x28u) v8 = 5u;
        v->acc = interp(DP4_NV_INTERP_SMALL_B_U24, v8, f);
        write_acc(v);
        break;
    case DP4_PVM_LUTC:
        v8 = blk8(v, v->off);
        if (v8 > 0x10u) v8 = 0x10u;
        v->acc = table_u24(DP4_NV_DIRECT_LOOKUP_C_U24, v8);
        write_acc(v);
        break;
    case DP4_PVM_SLVL2:
        v8 = blk8(v, v->off);
        ti = (v8 + 0x30u) & 0xFFu;
        if (!(ti & 0x80u)) {
            v->acc = (uint32_t)table_u16(DP4_NV_SIGNED_LEVEL_LOOKUP_U16, ti) << 8;
        } else {
            ti = (v8 + 0x60u) & 0xFFu;
            v->acc = (uint32_t)table_u16(DP4_NV_SIGNED_LEVEL_LOOKUP_U16, ti);
        }
        write_acc(v);
        break;
    case DP4_PVM_LUTD:
        v8 = blk8(v, v->off);
        if (v8 > 0x1Cu) v8 = 0x1Cu;
        v->acc = table_u24(DP4_NV_DIRECT_LOOKUP_D_U24, v8);
        write_acc(v);
        break;
    case DP4_PVM_DELAYF:
        delay_time(v, v->off);
        break;
    case DP4_PVM_DELAYFP:
        delay_time(v, v->off - 2u);
        break;
    case DP4_PVM_ACT:
        action_branch_script(v, blk8(v, v->off));
        return 1;
    case DP4_PVM_PROD2:
        op0c(v, v->off);
        break;
    case DP4_PVM_PROD2P:
        op0c(v, v->off - 1u);
        break;
    case DP4_PVM_LUTF2:
        v8 = blk8(v, v->off);
        if (v8 > 0x23u) v8 = 0x23u;
        tbl_wdup_write(v, DP4_NV_WORD_LOOKUP_F_U16, 2u * v8);
        break;
    case DP4_PVM_LUTB1:
        tbl24_write(v, DP4_NV_DIRECT_LOOKUP_BANK_1_U24, 3u * blk8(v, v->off));
        break;
    case DP4_PVM_LUTB2:
        tbl24_write(v, DP4_NV_DIRECT_LOOKUP_BANK_2_U24, 3u * blk8(v, v->off));
        break;
    case DP4_PVM_LUTB3:
        tbl24_write(v, DP4_NV_DIRECT_LOOKUP_BANK_3_U24, 3u * blk8(v, v->off));
        break;
    case DP4_PVM_QINTAP:
        interp276a(v, DP4_NV_INTERP_QUIRKED_A_U24, v->off - 1u);
        break;
    case DP4_PVM_QINTA:
        interp276a(v, DP4_NV_INTERP_QUIRKED_A_U24, v->off);
        break;
    case DP4_PVM_QINTBP:
        interp276a(v, DP4_NV_INTERP_QUIRKED_B_U24, v->off - 1u);
        break;
    case DP4_PVM_QINTB:
        interp276a(v, DP4_NV_INTERP_QUIRKED_B_U24, v->off);
        break;
    case DP4_PVM_LUTF:
        tbl_w16_write(v, DP4_NV_WORD_LOOKUP_F_U16, 2u * blk8(v, v->off));
        break;
    case DP4_PVM_LUTA:
        v8 = blk8(v, v->off);
        if (v8 == 0u) {
            tbl_wdup_write(v, DP4_NV_INDEXED_WORD_LOOKUP_A_U16, 0u);
        } else {
            v->acc = table_u16b(DP4_NV_INDEXED_WORD_LOOKUP_A_U16, 2u * v8);
            write_acc(v);
        }
        break;
    case DP4_PVM_MADD3:
        op30(v, v->off);
        break;
    case DP4_PVM_MADD3P:
        op30(v, v->off - 2u);
        break;
    case DP4_PVM_INTD:
        v8 = blk8(v, v->off);
        if (v8 > 5u) v8 = 5u;
        v->acc = interp(DP4_NV_INTERP_D_U24, v8,
                        blk8(v, v->off + 1u));
        write_acc(v);
        break;
    case DP4_PVM_BOOL:
        v8 = blk8(v, v->off);
        b = (v8 == 0u) ? 0u : 0xFFu;
        v->acc = ((uint32_t)(b >> 1) << 16) | ((uint32_t)b << 8) | b;
        write_acc(v);
        break;
    case DP4_PVM_LUTE:
        v8 = blk8(v, v->off);
        if (v8 > 0x23u) v8 = 0x23u;
        tbl_wdup_write(v, DP4_NV_WORD_DUP_LOOKUP_E_U16, 2u * v8);
        break;
    case DP4_PVM_LUTG:
        v8 = blk8(v, v->off);
        if (v8 > 0x23u) v8 = 0x23u;
        tbl_wdup_write(v, DP4_NV_WORD_DUP_LOOKUP_G_U16, 2u * v8);
        break;
    case DP4_PVM_LUT60:
        ti = (blk8(v, v->off) + 0x60u) & 0xFFu;
        tbl24_write(v, DP4_NV_DIRECT_LOOKUP_OFFSET60_U24, 3u * ti);
        break;
    case DP4_PVM_LUTBASE:
        op3c(v, v->off);
        break;
    case DP4_PVM_END:
        return 1;
    default:
        return -1;
    }
    return 0;
}

int dp4_native_vm_eval(const dp4_native_param_desc_t *d,
                       const uint8_t block[DP4_BLOCK_LEN],
                       dp4_reg_write_t *out, int max)
{
    dp4_native_vm_t vm;
    int steps;

    if (!d || !d->script || !block || !out || max <= 0) return 0;
    memset(&vm, 0, sizeof vm);
    vm.script = d->script;
    vm.len = d->script_len;
    vm.off = d->off;
    vm.block = block;
    vm.out = out;
    vm.max = max;
    for (steps = 0; steps < 64 && vm.pos < vm.len; steps++) {
        unsigned op = script8(&vm);

        if (vm_op(&vm, op) != 0) break;
    }
    return vm.n;
}

int dp4_native_vm_expand(const dp4_native_param_desc_t *table, int count,
                         const uint8_t block[DP4_BLOCK_LEN],
                         dp4_reg_write_t *out, int max)
{
    int i, total = 0;

    if (!table || !block || !out || count < 0 || max < 0) return -1;
    for (i = 0; i < count; i++) {
        dp4_reg_write_t scratch[32];
        int cap = (int)(sizeof scratch / sizeof scratch[0]);
        int n;

        if (table[i].max_writes > cap) return -1;
        n = dp4_native_vm_eval(&table[i], block, scratch, cap);
        if (n < 0 || n > cap) return -1;
        if (n > max - total) return -1;
        if (n > 0)
            memcpy(out + total, scratch, (size_t)n * sizeof scratch[0]);
        total += n;
    }
    return total;
}

static int clamp_i(int v, int lo, int hi)
{
    if (v < lo) return lo;
    if (v > hi) return hi;
    return v;
}

static int round_clamp(double v, int lo, int hi)
{
    long l = (long)(v < 0.0 ? v - 0.5 : v + 0.5);

    return clamp_i((int)l, lo, hi);
}

int dp4_native_vm_value_index(const dp4_native_param_desc_t *d, double value)
{
    int i, n, have = 0, best = 0;
    double bestd = INFINITY;

    if (!d || d->step_count <= 0 || !d->steps) return -1;
    n = d->step_count;
    if (d->ui == DP4_NATIVE_UI_ENUM) {
        if (value == (double)(int)value && value >= 0.0 && value < (double)n)
            return (int)value;
        return -1;
    }
    if (d->inf_step >= 0 && (value == INFINITY || value >= 1e30))
        return d->inf_step;
    for (i = 0; i < n; i++) {
        double v = d->steps[i].value;
        double diff;

        if (v == value) return i;
        diff = fabs(v - value);
        if (!isnan(diff) && (!have || diff < bestd)) {
            best = i;
            bestd = diff;
            have = 1;
        }
    }
    return have ? best : 0;
}

static int nearest_raw(const dp4_native_param_desc_t *d, double value)
{
    int idx = dp4_native_vm_value_index(d, value);

    if (idx < 0) return d->min_raw;
    return clamp_i(d->min_raw + idx, d->min_raw, d->max_raw);
}

static int apply_value(const dp4_native_param_desc_t *d, double value,
                       int raw_mode, uint8_t block[DP4_BLOCK_LEN],
                       dp4_reg_write_t *out, int max)
{
    int raw;

    if (!d || !block || !out || max <= 0) return 0;
    if (d->off >= DP4_BLOCK_LEN || d->nbytes < 1 ||
        d->off + d->nbytes > DP4_BLOCK_LEN) return 0;
    if (raw_mode) {
        raw = clamp_i((int)value, d->min_raw, d->max_raw);
    } else if (d->kind == 0) {
        if (d->value_step > 0.0 && d->value_step != 1.0 &&
            d->value_step == d->value_step) {
            /* Scaled continuous class (Dual Delay fine time 0.00..0.99 ms). */
            raw = round_clamp((value - d->min_value) / d->value_step,
                              0, d->max_raw - d->min_raw) + d->min_raw;
        } else {
            if (!d->panel_to_raw) return 0;
            raw = round_clamp(value, d->min_panel, d->max_panel);
            raw = d->panel_to_raw[raw - d->min_panel];
        }
    } else if (d->kind == 1) {
        /* The OS edit handler clamps the panel range (type 0x12 starts at
         * 100 Hz); set_raw still uses the block range. */
        int lo = (int)d->min_value;
        int hi = (int)d->max_value;

        if (hi < lo) { lo = d->min_raw; hi = d->max_raw; }
        raw = round_clamp(value, lo, hi);
    } else if (d->kind == 2) {
        raw = nearest_raw(d, value);
    } else {
        return 0;
    }
    raw = clamp_i(raw, d->min_raw, d->max_raw);
    if (d->nbytes == 1) {
        block[d->off] = (uint8_t)raw;
    } else {
        block[d->off] = (uint8_t)((unsigned)raw >> 8);
        block[d->off + 1u] = (uint8_t)raw;
    }
    return dp4_native_vm_eval(d, block, out, max);
}

int dp4_native_vm_writes(const dp4_native_param_desc_t *d, double value,
                         const uint8_t block[DP4_BLOCK_LEN],
                         dp4_reg_write_t *out, int max)
{
    uint8_t tmp[DP4_BLOCK_LEN];

    if (!d || !block) return 0;
    memcpy(tmp, block, sizeof tmp);
    return apply_value(d, value, 0, tmp, out, max);
}

uint32_t dp4_native_vm_convert(const dp4_native_param_desc_t *d,
                               double value,
                               const uint8_t block[DP4_BLOCK_LEN])
{
    dp4_reg_write_t w[1];

    if (!dp4_native_vm_writes(d, value, block, w, 1)) return 0;
    return w[0].val;
}

void dp4_native_vm_set(void *engine, dp4_native_vm_apply_fn apply_live,
                       const dp4_native_param_desc_t *d, double value,
                       int raw_mode, uint8_t block[DP4_BLOCK_LEN])
{
    dp4_reg_write_t writes[DP4_BLOCK_LEN];
    int n;

    if (!engine || !apply_live || !d || !block) return;
    n = apply_value(d, value, raw_mode, block, writes, DP4_BLOCK_LEN);
    if (n > 0) apply_live(engine, writes, n);
}

/* Presentation names for the script opcodes.  These are documentation names,
 * not firmware strings: the V1.15 records store only the opcode bytes.  The
 * table covers DP4_PVM_END..DP4_PVM_LUTBASE; 0x3D..0x3F are not valid opcodes
 * (the OS stops the script for idx==0 or idx>DP4_PVM_LUTBASE).  Naming
 * convention: P = the handler reads the block at $FE-1, P2 = $FE-2, H = table
 * offset biased by +0x80, 2 = an alternate encoding of the same handler.  Keep
 * in sync with §5 of dp4/research/OS_PARAMETER_VM.md and ParamOp in
 * dp4/tools/lib/firmware/opcodes.py. */
static const char *const vm_mnemonic[DP4_PVM_OPMASK + 1] = {
    [DP4_PVM_END] = "END",
    [DP4_PVM_JMP] = "JMP",
    [DP4_PVM_JMPI] = "JMPI",
    [DP4_PVM_NOP] = "NOP",
    [DP4_PVM_BTOQ] = "BTOQ",
    [DP4_PVM_TWINP] = "TWINP",
    [DP4_PVM_TWINN] = "TWINN",
    [DP4_PVM_TAPER] = "TAPER",
    [DP4_PVM_GAINIDX] = "GAINIDX",
    [DP4_PVM_SCPAIR] = "SCPAIR",
    [DP4_PVM_PCPAIR] = "PCPAIR",
    [DP4_PVM_SCPAIRH] = "SCPAIRH",
    [DP4_PVM_PROD2] = "PROD2",
    [DP4_PVM_PROD2P] = "PROD2P",
    [DP4_PVM_COMPL] = "COMPL",
    [DP4_PVM_ANTIQ] = "ANTIQ",
    [DP4_PVM_COND] = "COND",
    [DP4_PVM_CONDP] = "CONDP",
    [DP4_PVM_CLPAIR] = "CLPAIR",
    [DP4_PVM_ANTI] = "ANTI",
    [DP4_PVM_ANTIS] = "ANTIS",
    [DP4_PVM_DELAY] = "DELAY",
    [DP4_PVM_SETW] = "SETW",
    [DP4_PVM_MIXA] = "MIXA",
    [DP4_PVM_MIXAP] = "MIXAP",
    [DP4_PVM_MADD] = "MADD",
    [DP4_PVM_MULSH] = "MULSH",
    [DP4_PVM_JMPI2] = "JMPI2",
    [DP4_PVM_SLVL] = "SLVL",
    [DP4_PVM_NEG] = "NEG",
    [DP4_PVM_INTA] = "INTA",
    [DP4_PVM_INTB] = "INTB",
    [DP4_PVM_LUTC] = "LUTC",
    [DP4_PVM_SLVL2] = "SLVL2",
    [DP4_PVM_LUTF2] = "LUTF2",
    [DP4_PVM_LUTB1] = "LUTB1",
    [DP4_PVM_LUTB2] = "LUTB2",
    [DP4_PVM_LUTD] = "LUTD",
    [DP4_PVM_LUTB3] = "LUTB3",
    [DP4_PVM_QINTAP] = "QINTAP",
    [DP4_PVM_QINTA] = "QINTA",
    [DP4_PVM_QINTBP] = "QINTBP",
    [DP4_PVM_QINTB] = "QINTB",
    [DP4_PVM_ACT] = "ACT",
    [DP4_PVM_NOP2] = "NOP2",
    [DP4_PVM_DELAY2] = "DELAY2",
    [DP4_PVM_LUTF] = "LUTF",
    [DP4_PVM_LUTA] = "LUTA",
    [DP4_PVM_MADD3] = "MADD3",
    [DP4_PVM_MADD3P] = "MADD3P",
    [DP4_PVM_DELAYF] = "DELAYF",
    [DP4_PVM_DELAYFP] = "DELAYFP",
    [DP4_PVM_INTD] = "INTD",
    [DP4_PVM_INTE] = "INTE",
    [DP4_PVM_BOOL] = "BOOL",
    [DP4_PVM_LUTE] = "LUTE",
    [DP4_PVM_LUTG] = "LUTG",
    [DP4_PVM_LUT60] = "LUT60",
    [DP4_PVM_MIXB] = "MIXB",
    [DP4_PVM_MIXBP] = "MIXBP",
    [DP4_PVM_LUTBASE] = "LUTBASE",
};

const char *dp4_native_vm_mnemonic(unsigned int op)
{
    const char *name = vm_mnemonic[op & DP4_PVM_OPMASK];

    return name ? name : "???";
}
