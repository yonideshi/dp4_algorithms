/* es5510.c - Ensoniq ES5510 (ESP) DSP core, 24-bit fixed point. */
#include "es5510.h"
#include <string.h>

#define PATH_REG   1
#define PATH_DELAY 2
#define PATH_BOTH  3

#define FLAG_N  0x80
#define FLAG_C  0x40
#define FLAG_V  0x20
#define FLAG_LT 0x10
#define FLAG_Z  0x08
#define FLAG_NOT 0x04
#define FLAG_MASK (FLAG_N|FLAG_C|FLAG_V|FLAG_LT|FLAG_Z)

#define REG_ZERO 0xFF

static const uint8_t OP_SEL[16][4] = {
    {PATH_REG,   PATH_REG,   PATH_REG,   PATH_REG},
    {PATH_REG,   PATH_REG,   PATH_REG,   PATH_DELAY},
    {PATH_REG,   PATH_REG,   PATH_REG,   PATH_BOTH},
    {PATH_REG,   PATH_REG,   PATH_DELAY, PATH_REG},
    {PATH_REG,   PATH_REG,   PATH_DELAY, PATH_BOTH},
    {PATH_REG,   PATH_DELAY, PATH_REG,   PATH_REG},
    {PATH_REG,   PATH_DELAY, PATH_DELAY, PATH_REG},
    {PATH_REG,   PATH_BOTH,  PATH_REG,   PATH_REG},
    {PATH_REG,   PATH_BOTH,  PATH_DELAY, PATH_REG},
    {PATH_DELAY, PATH_REG,   PATH_REG,   PATH_REG},
    {PATH_DELAY, PATH_REG,   PATH_REG,   PATH_DELAY},
    {PATH_DELAY, PATH_REG,   PATH_REG,   PATH_BOTH},
    {PATH_DELAY, PATH_REG,   PATH_DELAY, PATH_REG},
    {PATH_DELAY, PATH_REG,   PATH_DELAY, PATH_BOTH},
    {PATH_DELAY, PATH_BOTH,  PATH_REG,   PATH_REG},
    {PATH_DELAY, PATH_BOTH,  PATH_DELAY, PATH_REG},
};

/* ESP spec: 0 read delay, 1 write delay, 2 read table A,
 * 3 write table A, 4 read table B, 5 read delay/dump FIFO,
 * 6 read I/O, 7 write I/O. */
static const struct { int cycle, io, kind; } RAM_TABLE[8] = {
    {ES5510_RAM_READ,  0, 0},
    {ES5510_RAM_WRITE, 0, 0},
    {ES5510_RAM_READ,  0, 1},
    {ES5510_RAM_WRITE, 0, 1},
    {ES5510_RAM_READ,  0, 2},
    {ES5510_RAM_DUMP,  0, 0},
    {ES5510_RAM_READ,  1, 3},
    {ES5510_RAM_WRITE, 1, 3},
};

static int32_t sext24(uint32_t v)
{
    v &= 0xFFFFFF;
    return (v & 0x800000) ? (int32_t)(v | 0xFF000000u) : (int32_t)v;
}

static int64_t sext48(uint64_t v)
{
    v &= 0xFFFFFFFFFFFFull;
    return (v & 0x800000000000ull) ? (int64_t)(v | 0xFFFF000000000000ull) : (int64_t)v;
}

static int count_low_ones(uint32_t x)
{
    int n = 0;
    while (x & 1u) { n++; x >>= 1; }
    return n;
}

static uint32_t add_flags(uint32_t a, uint32_t b, uint8_t *flags)
{
    uint32_t as = a & 0x800000u, bs = b & 0x800000u;
    uint32_t r = (a + b) & 0xFFFFFFFFu;
    uint32_t rs = r & 0x800000u;
    int overflow = (as == bs) && (as != rs);
    int carry = (r & 0x1000000u) != 0;
    int negative = rs != 0;
    int less = (overflow && !negative) || (!overflow && negative);
    if (carry) *flags |= FLAG_C; else *flags &= ~FLAG_C;
    if (negative) *flags |= FLAG_N; else *flags &= ~FLAG_N;
    if ((r & 0xFFFFFFu) == 0) *flags |= FLAG_Z; else *flags &= ~FLAG_Z;
    if (overflow) *flags |= FLAG_V; else *flags &= ~FLAG_V;
    if (less) *flags |= FLAG_LT; else *flags &= ~FLAG_LT;
    return r & 0xFFFFFFu;
}

static uint32_t sub_flags(uint32_t a, uint32_t b, uint8_t *flags)
{
    uint32_t as = a & 0x800000u, bs = b & 0x800000u;
    uint32_t sum = (a & 0xFFFFFFu) + ((~b) & 0xFFFFFFu) + 1u;
    uint32_t r = sum & 0xFFFFFFu;
    uint32_t rs = r & 0x800000u;
    int overflow = (as != bs) && (as != rs);
    int carry = (sum & 0x1000000u) != 0;
    int negative = rs != 0;
    int less = (overflow && !negative) || (!overflow && negative);
    if (carry) *flags |= FLAG_C; else *flags &= ~FLAG_C;
    if (negative) *flags |= FLAG_N; else *flags &= ~FLAG_N;
    if (r == 0) *flags |= FLAG_Z; else *flags &= ~FLAG_Z;
    if (overflow) *flags |= FLAG_V; else *flags &= ~FLAG_V;
    if (less) *flags |= FLAG_LT; else *flags &= ~FLAG_LT;
    return r;
}

static uint32_t saturate(uint32_t value, uint8_t *flags, int negative)
{
    if (*flags & FLAG_V) {
        if (negative) *flags |= FLAG_N; else *flags &= ~FLAG_N;
        *flags &= ~FLAG_Z;
        return negative ? 0x800000u : 0x7FFFFFu;
    }
    return value;
}

static uint32_t asl24(uint32_t value, int shift, uint8_t *flags)
{
    uint32_t src = value & 0xFFFFFFu;
    int carry = (src >> (24 - shift)) & 1;
    int64_t shifted = (int64_t)sext24(src) << shift;
    int overflow = (shifted > 0x7FFFFFll) || (shifted < -0x800000ll);
    uint32_t result = overflow ? ((shifted < 0) ? 0x800000u : 0x7FFFFFu)
                               : ((uint32_t)shifted & 0xFFFFFFu);
    if (carry) *flags |= FLAG_C; else *flags &= ~FLAG_C;
    if (overflow) *flags |= FLAG_V; else *flags &= ~FLAG_V;
    if (result & 0x800000u) *flags |= FLAG_N; else *flags &= ~FLAG_N;
    if ((result & 0xFFFFFFu) == 0) *flags |= FLAG_Z; else *flags &= ~FLAG_Z;
    return result;
}

static uint32_t alu_op(int op, uint32_t a, uint32_t b, uint8_t *flags)
{
    uint32_t t;
    switch (op) {
    case 0x0:
        t = add_flags(a, b, flags);
        return saturate(t, flags, (a & 0x800000u) != 0);
    case 0x1:
        t = sub_flags(a, b, flags);
        return saturate(t, flags, (a & 0x800000u) != 0);
    case 0x2:
        return add_flags(a, b, flags);
    case 0x3:
        return sub_flags(a, b, flags);
    case 0x4:
        (void)sub_flags(a, b, flags);
        return a;
    case 0x5:
        a &= b;
        if (a & 0x800000u) *flags |= FLAG_N; else *flags &= ~FLAG_N;
        if (a == 0) *flags |= FLAG_Z; else *flags &= ~FLAG_Z;
        return a;
    case 0x6:
        a |= b;
        if (a & 0x800000u) *flags |= FLAG_N; else *flags &= ~FLAG_N;
        if (a == 0) *flags |= FLAG_Z; else *flags &= ~FLAG_Z;
        return a;
    case 0x7:
        a ^= b;
        if (a & 0x800000u) *flags |= FLAG_N; else *flags &= ~FLAG_N;
        if (a == 0) *flags |= FLAG_Z; else *flags &= ~FLAG_Z;
        return a;
    case 0x8: {
        int neg = (b & 0x800000u) != 0;
        *flags &= ~FLAG_N;
        if (neg) *flags |= FLAG_C; else *flags &= ~FLAG_C;
        t = neg ? (0xFFFFFFu ^ b) : b;
        if ((t & 0xFFFFFFu) == 0) *flags |= FLAG_Z; else *flags &= ~FLAG_Z;
        return t;
    }
    case 0x9:
        return b;
    case 0xA:
        return asl24(b, 2, flags);
    case 0xB:
        return asl24(b, 8, flags);
    case 0xC:
        *flags &= ~FLAG_N;
        if (b & 0x800000u) *flags |= FLAG_C; else *flags &= ~FLAG_C;
        return (b << 15) & 0x7FFFFFu;
    case 0xD:
        return sub_flags(0x7FFFFFu, b, flags);
    case 0xE:
        if (b & 0x800000u) *flags |= FLAG_N; else *flags &= ~FLAG_N;
        if (b & 1u) *flags |= FLAG_C; else *flags &= ~FLAG_C;
        return (b >> 1) | (b & 0x800000u);
    default:
        return 0;
    }
}

static void write_to_dol(es5510_t *e, uint32_t value)
{
    uint16_t d16 = (uint16_t)(sext24(value) >> 8);

    /* The most recent value is remembered even after it leaves the FIFO:
     * ESP spec 3.6.3 -- "Writing an empty FIFO to RAM will cause the last
     * word written to the DOL to be written to RAM." */
    e->dol_last = d16;

    if (e->dol_count >= 2) {
        /* Overstuffing bumps the oldest word out, preserving the last two. */
        e->dol[0] = e->dol[1];
        e->dol[1] = d16;
    } else {
        e->dol[e->dol_count++] = d16;
    }
}

uint32_t es5510_read_reg(es5510_t *e, uint8_t reg)
{
    if (reg < 0xC0) return e->gpr[reg];
    if (reg >= ES5510_SER0R && reg <= ES5510_SER3L)
        return (uint32_t)e->ser[reg - ES5510_SER0R] << 8;
    switch (reg) {
    case ES5510_MACL:
        /* ESP spec 4.3.3: ALU reads of MACH/MACL are conditionally
         * saturated when the 48-bit accumulator overflowed. */
        if (e->mac_overflow)
            return (e->machl < 0) ? 0x000000u : 0xFFFFFFu;
        return (uint32_t)(e->machl & 0xFFFFFF);
    case ES5510_MAC:
        if (e->mac_overflow)
            return (e->machl < 0) ? 0x800000u : 0x7FFFFFu;
        return (uint32_t)((e->machl >> 24) & 0xFFFFFF);
    case ES5510_MEMSIZ: return (uint32_t)e->dil << 8;
    case ES5510_DLENGTH: return e->dlength;
    case ES5510_ABASE: return e->abase;
    case ES5510_BBASE: return e->bbase;
    case ES5510_DBASE: return e->dbase;
    case ES5510_SIGREG: return e->sigreg;
    case ES5510_CCR: return (uint32_t)e->ccr << 16;
    case ES5510_CMR: return (uint32_t)e->cmr << 16;
    case 0xFC: return 0xFFFFFF;
    case 0xFD: return 0x800000;
    case 0xFE: return 0x7FFFFF;
    default: return 0;
    }
}

void es5510_write_reg(es5510_t *e, uint8_t reg, uint32_t value)
{
    value &= 0xFFFFFF;
    if (reg < 0xC0) { e->gpr[reg] = value; return; }
    if (reg >= ES5510_SER0R && reg <= ES5510_SER3L) {
        e->ser[reg - ES5510_SER0R] = (uint16_t)(value >> 8);
        return;
    }
    switch (reg) {
    case ES5510_MACL:
        e->machl = sext48(((uint64_t)e->machl & (0xFFFFFFull << 24)) | value);
        break;
    case ES5510_MAC:
        e->machl = sext48(((uint64_t)e->machl & 0xFFFFFFull) | ((uint64_t)value << 24));
        e->mac_overflow = 0;
        break;
    case ES5510_MEMSIZ:
        e->memshift = count_low_ones(value);
        e->memsiz = 0xFFFFFFu >> (24 - e->memshift);
        e->memmask = 0xFFFFFFu & ~e->memsiz;
        e->memincrement = 1 << e->memshift;
        e->dbase &= e->memmask;
        break;
    case ES5510_DLENGTH: e->dlength = value; break;
    case ES5510_ABASE: e->abase = value; break;
    case ES5510_BBASE: e->bbase = value; break;
    case ES5510_DBASE: e->dbase = value; break;
    case ES5510_SIGREG:
        e->sigreg = value;
        e->mulshift = (value & (1u << 22)) ? 1 : 2;
        break;
    case ES5510_CCR: e->ccr = (uint8_t)((value >> 16) & FLAG_MASK); break;
    case ES5510_CMR: e->cmr = (uint8_t)((value >> 16) & (FLAG_MASK | FLAG_NOT)); break;
    default: break;
    }
}

/* ESP spec 3.5.4 "Physical Address Computation".
 *
 * Delay line mode:
 *   1. ASUM = OFFSET GPR + DBASE counter
 *   2. if ASUM <= DLENGTH: ASUM is the physical address
 *      else: (ASUM - DLENGTH) modulo DLENGTH is the physical address
 *   The address presented to RAM is then masked by MEMSIZ.
 *
 * Table mode: OFFSET + ABASE/BBASE, no boundary comparison or limiting.
 * I/O mode:   the offset is the absolute physical address.
 */
static uint32_t ram_address(es5510_t *e, int kind, uint32_t offset)
{
    uint32_t asum;

    switch (kind) {
    case 0: {
        asum = offset + e->dbase;
        if (asum > e->dlength) {
            if (e->dlength != 0)
                asum = (asum - e->dlength) % e->dlength;
            else
                asum = 0;
        }
        return (asum & e->memmask) >> e->memshift;
    }
    case 1:
        return (((uint32_t)(e->abase + offset)) & e->memmask) >> e->memshift;
    case 2:
        return (((uint32_t)(e->bbase + offset)) & e->memmask) >> e->memshift;
    default:
        return offset & 0x00FFFFF0u;
    }
}

void es5510_init(es5510_t *e)
{
    memset(e, 0, sizeof(*e));
    e->memsiz = 0xFFFFFF;
    e->memmask = 0;
    e->memshift = 24;
    e->memincrement = 0x1000000;
    e->mulshift = 2;
    e->program_end = 0;
}

void es5510_reset(es5510_t *e)
{
    memset(e->gpr, 0, sizeof(e->gpr));
    memset(e->dram, 0, sizeof(e->dram));
    memset(e->ser, 0, sizeof(e->ser));
    memset(e->instr, 0, sizeof(e->instr));
    e->machl = 0;
    e->mac_overflow = 0;
    e->memsiz = 0xFFFFFF; e->memmask = 0; e->memshift = 24;
    e->memincrement = 0x1000000;
    e->dlength = 0; e->abase = 0; e->bbase = 0; e->dbase = 0; e->sigreg = 0;
    e->mulshift = 2; e->ccr = 0; e->cmr = 0;
    e->dil = 0; e->dol_count = 0; e->dol_last = 0;
    memset(&e->alu, 0, sizeof(e->alu));
    memset(&e->mul, 0, sizeof(e->mul));
    memset(&e->ram, 0, sizeof(e->ram));
    memset(&e->ram_p, 0, sizeof(e->ram_p));
    memset(&e->ram_pp, 0, sizeof(e->ram_pp));
    e->pc = 0; e->halted = 0;
}

void es5510_load_code(es5510_t *e, const uint8_t *code, int n)
{
    int i;
    if (n > ES5510_INSTR_WORDS) n = ES5510_INSTR_WORDS;
    for (i = 0; i < n; i++) memcpy(e->instr[i], code + i * 6, 6);
    e->program_end = n - 1;
}

void es5510_decode_insn(const uint8_t insn[6], es5510_decoded_t *o)
{
    uint8_t d = insn[0], c = insn[1], b = insn[2], a = insn[3];
    const uint8_t *os;

    o->d = d; o->c = c; o->b = b; o->a = a;
    o->sel = insn[4] & 0x0F;
    o->op = (insn[4] >> 4) & 0x0F;
    o->rc = (insn[5] >> 3) & 7;
    o->skip = (insn[5] & 0x80) != 0;
    os = OP_SEL[o->sel];
    o->alu_src = os[0];
    o->alu_dst = os[1];
    o->mac_src = os[2];
    o->mac_dst = os[3];
}

void es5510_execute_one(es5510_t *e)
{
    uint8_t *cur = e->instr[e->pc];
    uint8_t d = cur[0], c = cur[1], b = cur[2], a = cur[3], hi = cur[4], lo = cur[5];
    int sel = hi & 0x0F;
    const uint8_t *os = OP_SEL[sel];
    int op = (hi >> 4) & 0x0F;
    int rc = (lo >> 3) & 7;
    int skippable, skip = 0;

    e->ram_pp = e->ram_p;
    e->ram_p = e->ram;

    /* RAM cycle N-2 read -> DIL */
    if (e->ram_pp.cycle != ES5510_RAM_WRITE) {
        if (e->ram_pp.io) e->dil = 0;
        else e->dil = e->dram[e->ram_pp.address & (ES5510_DRAM_WORDS - 1)];
    }

    /* start RAM cycle N */
    e->ram.cycle = RAM_TABLE[rc].cycle;
    e->ram.io = RAM_TABLE[rc].io;
    e->ram.kind = RAM_TABLE[rc].kind;
    e->ram.address = ram_address(e, e->ram.kind, e->gpr[e->pc]);

    /* skip decode */
    skippable = (lo & 0x80) != 0;

    /* write multiplier result N-1 */
    if (e->mul.write_result) {
        int64_t prod = (int64_t)sext24(e->mul.c_value) * sext24(e->mul.d_value);
        int64_t res;
        int32_t tmp;

        prod <<= e->mulshift;
        e->mul.product = prod;
        res = prod + (e->mul.accumulate ? e->machl : 0);
        e->mac_overflow = (res < -(1ll << 47) || res >= (1ll << 47));
        e->mul.result = (uint64_t)res;
        e->machl = res;

        /* Spec 3.4: the accumulator keeps the two guard bits, but an
         * overflowed value written to the Z bus (or read as MACH/MACL)
         * substitutes a saturated value.  A 24-bit destination receives
         * the high half (MACH), i.e. bits 47..24 of the accumulator. */
        if (e->mac_overflow)
            tmp = (res < 0) ? 0x00800000 : 0x007FFFFF;
        else
            tmp = (int32_t)((res & 0x0000FFFFFF000000ll) >> 24);

        if (e->mul.dst & PATH_REG) {
            if (e->mul.c_reg != REG_ZERO)
                es5510_write_reg(e, e->mul.c_reg, (uint32_t)tmp);
        }
        if (e->mul.dst & PATH_DELAY)
            write_to_dol(e, (uint32_t)tmp);
    }

    /* start multiplier N.  Operands are fetched before ALU N-1 retires, so
     * an ALU result is not visible to the next multiplier (spec 4.3.2: the
     * programmer must leave one step between ALU generation and multiplier
     * use).  write_result is fixed up below, after the skip decision. */
    e->mul.c_reg = c;
    e->mul.d_reg = d;
    e->mul.src = os[2];
    e->mul.dst = os[3];
    e->mul.accumulate = (lo & 0x40) != 0;
    e->mul.write_result = 0;
    e->mul.c_value = (os[2] == PATH_REG) ? es5510_read_reg(e, c) : ((uint32_t)e->dil << 8);
    e->mul.d_value = es5510_read_reg(e, d);

    /* write ALU result N-1 */
    if (e->alu.write_result) {
        uint8_t flags = e->ccr;
        uint32_t res = alu_op(e->alu.op, e->alu.a_value, e->alu.b_value, &flags);
        e->alu.result = res;
        if (e->alu.op != 0x4) {
            if (e->alu.dst & PATH_REG)
                es5510_write_reg(e, e->alu.a_reg, res);
            if (e->alu.dst & PATH_DELAY)
                write_to_dol(e, res);
        }
        if (e->alu.update_ccr) e->ccr = flags;
    }

    /* Skip decision.  Spec 4.2.1: the instruction executes all phases but
     * its result writes are disabled.  Spec 3.3.3: CCR/CMR become valid at
     * the end of the ALU cycle and are active for the next microinstruction's
     * conditional execution; spec 4.3.3 says ALU N-1 completes during
     * multiplier cycle N.  So a CCR/CMR write in N-1 is visible to the skip
     * test in N.  Evaluating this before retiring N-1 made the second CMR
     * write in the gate blocks (e.g. program 13 instruction 39) one
     * instruction too late and inverted the noise gate. */
    if (skippable) {
        int cond = (e->ccr & e->cmr & FLAG_MASK) != 0;
        if (e->cmr & FLAG_NOT) cond = !cond;
        skip = cond;
    }
    e->mul.write_result = !skip;

    /* start ALU N */
    e->alu.a_reg = a;
    e->alu.b_reg = b;
    e->alu.op = (uint8_t)op;
    e->alu.src = os[0];
    e->alu.dst = os[1];
    e->alu.write_result = (!skip) || (op == 0x4);
    e->alu.update_ccr = (!skippable) || (op == 0x4);

    if (op == 0x0F) {
        /* END: advance delay base, reset PC after the sample.  ESP spec
         * 3.6.3: halting resets the DOL FIFO pointers, and DOL/RAM writes
         * cannot span sample boundaries. */
        e->dbase -= (uint32_t)e->memincrement;
        if ((int32_t)e->dbase < 0) e->dbase = e->dlength;
        e->dol_count = 0;
        e->dol_last = 0;
        e->halted = 1;
    } else {
        int nops = (op <= 0x7) ? 2 : 1;
        if (nops == 1) {
            e->alu.b_value = (os[0] == PATH_REG) ? es5510_read_reg(e, b)
                                                 : ((uint32_t)e->dil << 8);
        } else {
            e->alu.a_value = (os[0] == PATH_REG) ? es5510_read_reg(e, a)
                                                 : ((uint32_t)e->dil << 8);
            e->alu.b_value = es5510_read_reg(e, b);
        }
    }

    /* RAM cycle N-1: write / dump-eject (spec 3.6.3, 4.3.4).
     *
     * The FIFO supplies the oldest pending word; if it is empty the RAM is
     * written with the last word that was written into the DOL.  A dump
     * cycle strobes the FIFO without writing memory. */
    if (e->ram_p.cycle != ES5510_RAM_READ) {
        uint16_t data;
        if (e->dol_count > 0) {
            data = e->dol[0];
            e->dol[0] = e->dol[1];
            e->dol_count--;
        } else {
            data = e->dol_last;
        }
        if (e->ram_p.cycle == ES5510_RAM_WRITE && !e->ram_p.io)
            e->dram[e->ram_p.address & (ES5510_DRAM_WORDS - 1)] = data;
    }

    e->pc++;
    if (e->pc >= ES5510_INSTR_WORDS) e->pc = 0;
}

int es5510_run_sample(es5510_t *e, int max_instructions)
{
    int n = 0;
    e->halted = 0;
    e->pc = 0;
    while (n < max_instructions && !e->halted) {
        es5510_execute_one(e);
        n++;
    }
    e->pc = 0;
    e->halted = 0;
    return n;
}
