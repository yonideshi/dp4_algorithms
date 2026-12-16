/* paramvm.c - V1.15 OS parameter-bytecode VM (generic record expansion).
 *
 * A preset's 34-byte Algorithm Parameter Block is expanded into ES5510 GPR
 * writes by a small bytecode interpreter in the OS.  The OS resolves the
 * program slot through the 62-entry descriptor table, walks the descriptor's
 * parameter-record list, and for every record runs the script at record+8.
 * Each script handler computes a 24-bit value in $E5/$E6/$E7 and writes it to
 * the GPR named by the next script byte.
 *
 * This is a port of the handlers in ucode bank 9 (dispatch table at 0x319D).
 * All 60 opcode slots (0x01..0x3C) are implemented; an unknown opcode or
 * native tail-jump target fails loudly with its CPU address rather than
 * producing a partial write set.
 *
 * References:
 *   dp4/research/OS_PARAMETER_VM.md   opcode table, handler addresses
 *   dp4/tools/inspect/vm.py            authoritative emulator (vm_run)
 *   dp4/tools/extract/program_params.py  generic parameter-record metadata
 *
 * Cursor rule for 0x10 / 0x11 (handler 0x33F0): after the first write the
 * handler peeks at the next script byte with `LDX $FC / TST $00,X / BEQ
 * $3415`.  A zero byte is left unconsumed so the dispatcher sees it as the
 * terminator; only a non-zero byte is consumed as the companion GPR.  This is
 * what makes program 5's Decay script `10 6E 00` stop at the 0x00.
 *
 * Limitation: the top two bits of each opcode select the destination ESP in
 * the real 0x3217 write primitive (`X = $EE + 0x200*(op>>6)`).  The public
 * dp4_reg_write_t structure deliberately carries only {idx,val}, so every
 * write emitted here is recorded without a target ESP; opcode 0x2D's
 * `$503B = $40` side effect (second write to ESP1) is consequently invisible
 * to callers.  No parameter script in the supported presets relies on it.
 */
#include "paramvm.h"

#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define PV_OS_BASE          0x8000u
#define PV_DESC_TABLE       0x4ECBu
#define PV_PROGRAM_COUNT    62
#define PV_UCODE_BANK       9
#define PV_UCODE_WINDOW     0x2000u
#define PV_HANDLER_TABLE    0x319Du
#define PV_BLOCK_BASE       0x4ED6u  /* block_base used by dp4/tools/inspect/vm.py vm_run */
#define PV_MAX_SCRIPT       4096

/* bank-9 lookup tables used by the implemented opcodes */
#define PV_T2002            0x2002u   /* opcode 07 / 0C / 0D */
#define PV_T2102            0x2102u   /* opcodes 09 / 0B / 0C / 0D */
#define PV_T2202            0x2202u   /* opcode 0A */
#define PV_T2364            0x2364u   /* opcode 2F */
#define PV_T2366            0x2366u   /* opcode 08 */
#define PV_T2302            0x2302u   /* opcodes 1C / 21 */
#define PV_T246C            0x246Cu   /* opcode 1E (interpolate) */
#define PV_T247B            0x247Bu   /* opcode 1F (interpolate) */
#define PV_T24F3            0x24F3u   /* opcode 20 (u24) */
#define PV_T2526            0x2526u   /* opcode 34 (interpolate) */
#define PV_T2535            0x2535u   /* opcode 37 (word, low duplicated) */
#define PV_T2537            0x2537u   /* opcodes 22 / 2E */
#define PV_T257D            0x257Du   /* opcode 38 (word, low duplicated) */
#define PV_T25C3            0x25C3u   /* opcode 25 (u24) */
#define PV_T25FC            0x25FCu   /* opcode 23 (u24) */
#define PV_T260B            0x260Bu   /* opcode 24 (u24) */
#define PV_T26AD            0x26ADu   /* opcode 26 (u24) */
#define PV_T276A            0x276Au   /* opcodes 27 / 28 (interpolate) */
#define PV_T27B8            0x27B8u   /* opcodes 29 / 2A (interpolate) */
#define PV_T2803            0x2803u   /* opcode 17 / 18 */
#define PV_T2883            0x2883u   /* opcode 3A / 3B */
#define PV_T2903            0x2903u   /* opcode 17 / 18 (log) */
#define PV_T2983            0x2983u   /* opcode 17 / 18 (exp) */
#define PV_T2EC1            0x2EC1u   /* opcode 35 (interpolate, no clamp) */
#define PV_T2F3C            0x2F3Cu   /* opcode 39 (u24) */

typedef struct {
    const uint8_t *os;
    size_t         os_len;
    const uint8_t *uc;
    size_t         uc_len;
    const uint8_t *block;

    unsigned       blkoff;   /* literal u16 read from record+4 */
    unsigned       vp;       /* ($4ED6 + blkoff) & 0xFFFF, copied to $4F06/$4F07 */
    size_t         cur;      /* OS file offset of the next script byte */
    uint32_t       acc;      /* $E5/$E6/$E7 */
    int            slot;     /* program slot, for error messages */

    dp4_reg_write_t *out;
    int              max;
    int              n;

    char  *err;
    size_t errlen;
} pv_t;

static void set_err(char *err, size_t errlen, const char *fmt, ...)
{
    va_list ap;
    if (!err || errlen == 0)
        return;
    va_start(ap, fmt);
    vsnprintf(err, errlen, fmt, ap);
    va_end(ap);
}

static int pv_fail(pv_t *vm, const char *fmt, ...)
{
    va_list ap;
    if (vm->err && vm->errlen) {
        va_start(ap, fmt);
        vsnprintf(vm->err, vm->errlen, fmt, ap);
        va_end(ap);
    }
    return -1;
}

static int pv_os8(pv_t *vm, size_t off, unsigned *v)
{
    if (off >= vm->os_len)
        return pv_fail(vm, "script read at OS offset 0x%zX is past the image",
                       off);
    *v = vm->os[off];
    return 0;
}

static int pv_os16(pv_t *vm, size_t off, unsigned *v)
{
    if (off + 1 >= vm->os_len)
        return pv_fail(vm, "word read at OS offset 0x%zX is past the image",
                       off);
    *v = ((unsigned)vm->os[off] << 8) | vm->os[off + 1];
    return 0;
}

/* Bank 9 is mapped at 0x2000-0x3FFF; all VM tables live there. */
static int pv_uc8(pv_t *vm, unsigned addr, unsigned *v)
{
    size_t off;

    if (addr < PV_UCODE_WINDOW || addr >= 0x4000u)
        return pv_fail(vm, "ucode table address 0x%04X is outside bank %d",
                       addr, PV_UCODE_BANK);
    off = (size_t)PV_UCODE_BANK * 0x2000u + (addr - PV_UCODE_WINDOW);
    if (off >= vm->uc_len)
        return pv_fail(vm, "ucode read at 0x%04X is past the image", addr);
    *v = vm->uc[off];
    return 0;
}

static int pv_uc16(pv_t *vm, unsigned addr, unsigned *v)
{
    unsigned hi, lo;
    if (pv_uc8(vm, addr, &hi) != 0 || pv_uc8(vm, addr + 1, &lo) != 0)
        return -1;
    *v = (hi << 8) | lo;
    return 0;
}

/* Handler 0x36D3: a 3-byte big-endian bank-9 table entry. */
static int pv_uc24(pv_t *vm, unsigned addr, uint32_t *v)
{
    unsigned word, third;
    if (pv_uc16(vm, addr, &word) != 0 || pv_uc8(vm, addr + 2u, &third) != 0)
        return -1;
    *v = ((uint32_t)word << 8) | third;
    return 0;
}

/* CPU.rd() in dp4/tools/inspect/vm.py maps bank 9 and OS ROM before falling back to a
 * zero-initialised 64 KiB RAM.  Strict reads are used for pointers that must
 * identify real ROM data (action lists); value reads model $FE-relative
 * handlers and therefore return the emulator's initial zero for any other
 * RAM address instead of failing. */
static int pv_cpu8_ex(pv_t *vm, unsigned addr, unsigned *v, int strict)
{
    size_t off;

    addr &= 0xFFFFu;
    if (addr >= PV_OS_BASE) {
        off = (size_t)(addr - PV_OS_BASE);
        if (off >= vm->os_len)
            return pv_fail(vm, "CPU read at 0x%04X is past the OS image",
                           addr);
        *v = vm->os[off];
        return 0;
    }
    if (addr >= PV_UCODE_WINDOW && addr < 0x4000u)
        return pv_uc8(vm, addr, v);
    if (addr >= PV_BLOCK_BASE && addr < PV_BLOCK_BASE + DP4_BLOCK_LEN) {
        *v = vm->block[addr - PV_BLOCK_BASE];
        return 0;
    }
    if (strict)
        return pv_fail(vm, "CPU read at 0x%04X is outside bank 9, the OS image "
                       "and the parameter block", addr);
    *v = 0u;
    return 0;
}

static int pv_cpu8(pv_t *vm, unsigned addr, unsigned *v)
{
    return pv_cpu8_ex(vm, addr, v, 1);
}

static int pv_val8(pv_t *vm, unsigned addr, unsigned *v)
{
    return pv_cpu8_ex(vm, addr, v, 0);
}

static int pv_val16(pv_t *vm, unsigned addr, unsigned *v)
{
    unsigned hi, lo;
    if (pv_val8(vm, addr, &hi) != 0 ||
        pv_val8(vm, (addr + 1u) & 0xFFFFu, &lo) != 0)
        return -1;
    *v = (hi << 8) | lo;
    return 0;
}

static int pv_cpu24(pv_t *vm, unsigned addr, uint32_t *v)
{
    unsigned b0, b1, b2;
    if (pv_val8(vm, addr, &b0) != 0 ||
        pv_val8(vm, (addr + 1u) & 0xFFFFu, &b1) != 0 ||
        pv_val8(vm, (addr + 2u) & 0xFFFFu, &b2) != 0)
        return -1;
    *v = ((uint32_t)b0 << 16) | ((uint32_t)b1 << 8) | b2;
    return 0;
}

/* A block "offset" is the literal u16 read from record+4.  vm_run stores
 * vp = ($4ED6 + off) & 0xFFFF in $4F06/$4F07; handlers read $FE + delta,
 * which is (vp + delta) & 0xFFFF.  Keeping the arithmetic in 16 bits lets a
 * large off resolve into bank 9 and a negative delta wrap into zeroed RAM. */
static unsigned pv_blk_addr(pv_t *vm, unsigned off)
{
    return (vm->vp + (off - vm->blkoff)) & 0xFFFFu;
}

static int pv_blk8(pv_t *vm, unsigned off, unsigned *v)
{
    return pv_val8(vm, pv_blk_addr(vm, off), v);
}

/* Handler 0x3B02 writes the selector byte back into the parameter block in
 * the emulator's RAM.  CPU.wr() ignores writes to ROM, and the public API
 * takes a const block, so the cast is confined to this one mutation and is
 * skipped unless the resolved address lies in the caller's 34-byte block. */
static void pv_blk_set(pv_t *vm, unsigned off, unsigned v)
{
    unsigned addr = pv_blk_addr(vm, off);

    if (addr >= PV_BLOCK_BASE && addr < PV_BLOCK_BASE + DP4_BLOCK_LEN)
        ((uint8_t *)(uintptr_t)vm->block)[addr - PV_BLOCK_BASE] = (uint8_t)v;
}

static int pv_blk16(pv_t *vm, unsigned off, unsigned *v)
{
    return pv_val16(vm, pv_blk_addr(vm, off), v);
}

static int pv_emit(pv_t *vm, unsigned idx, uint32_t val)
{
    if (vm->n >= vm->max) {
        if (vm->max < 0)
            return pv_fail(vm, "negative output capacity");
        return pv_fail(vm, "output buffer full after %d write(s)",
                       vm->n);
    }
    vm->out[vm->n].idx = (uint8_t)idx;
    vm->out[vm->n].val = val & 0xFFFFFFu;
    vm->n++;
    return 0;
}

/* 0x3217: consume the GPR index operand and write the 24-bit accumulator. */
static int pv_write_reg(pv_t *vm)
{
    unsigned gpr;
    if (pv_os8(vm, vm->cur, &gpr) != 0)
        return -1;
    vm->cur++;
    return pv_emit(vm, gpr, vm->acc);
}

/* Handler 0x36D3 / 0x35AA / 0x3717 table writes.  All three read a bank-9
 * table but pack it differently; preserve the handler's byte placement. */
static int pv_tbl24(pv_t *vm, unsigned addr)
{
    uint32_t v;
    if (pv_uc24(vm, addr, &v) != 0)
        return -1;
    vm->acc = v;
    return pv_write_reg(vm);
}

static int pv_tbl_wdup(pv_t *vm, unsigned addr)
{
    unsigned w;
    if (pv_uc16(vm, addr, &w) != 0)
        return -1;
    vm->acc = ((uint32_t)w << 8) | (w & 0xFFu);
    return pv_write_reg(vm);
}

static int pv_tbl_w16(pv_t *vm, unsigned addr)
{
    unsigned w;
    if (pv_uc16(vm, addr, &w) != 0)
        return -1;
    vm->acc = w;
    return pv_write_reg(vm);
}

/* 0x3253: the byte -> Q23 path shared by 0x04, 0x0E, 0x0F and 0x10/0x11. */
static void pv_acc_byte(pv_t *vm, unsigned v)
{
    vm->acc = ((uint32_t)v << 16) | (v == 0x80u ? 1u : 0u);
}

/* Alias for 0x04 / 0x10's first write. */
static int pv_op04(pv_t *vm, unsigned v)
{
    pv_acc_byte(vm, v);
    return pv_write_reg(vm);
}

/* Opcodes 09 / 0B / 0A: symmetric table pair (n, then n-relative companion). */
static int pv_pair(pv_t *vm, unsigned tbl, unsigned b)
{
    unsigned w, b2;

    if (pv_uc16(vm, tbl + b, &w) != 0)
        return -1;
    vm->acc = (uint32_t)w << 8;
    if (pv_write_reg(vm) != 0)
        return -1;

    b2 = (0u - b - 2u) & 0xFFu;
    if (pv_uc16(vm, tbl + b2, &w) != 0)
        return -1;
    vm->acc = (uint32_t)w << 8;
    return pv_write_reg(vm);
}

/* Opcode 10 / 11 companion term for handler 0x33F0. */
static int pv_op10_companion(pv_t *vm, unsigned off)
{
    unsigned v, nx, r, b;
    int overflow;

    if (pv_blk8(vm, off, &v) != 0 || pv_blk8(vm, off + 1, &nx) != 0)
        return -1;

    r = (v + nx) & 0xFFu;
    overflow = (((~(v ^ nx)) & (v ^ r) & 0x80u) != 0);
    if (!(r & 0x80u))
        b = r;                       /* BPL */
    else if (!overflow)
        b = 0;                       /* BVC -> CLRB */
    else
        b = 0x7Fu;                   /* V set -> LDAB #$7F */

    b = (b - v) & 0xFFu;             /* SUBB $00,X */
    vm->acc = (uint32_t)b << 16;
    return pv_write_reg(vm);
}

static int pv_op10(pv_t *vm, unsigned off)
{
    unsigned v, peek;

    if (pv_blk8(vm, off, &v) != 0)
        return -1;
    if (pv_op04(vm, v) != 0)
        return -1;

    /* Handler 0x33F0: a zero next script byte is NOT consumed; it is the
     * program terminator.  Only a non-zero byte is the companion GPR. */
    if (pv_os8(vm, vm->cur, &peek) != 0)
        return -1;
    if (peek == 0)
        return 0;
    return pv_op10_companion(vm, off);
}

/* Opcode 32 / 33 (handlers 0x348C / 0x347D): delay time in addresses.
 *
 * 0x348C reads a big-endian millisecond word at block[off..off+1], a fine
 * byte at block[off+2], and a 16-bit base from the script (n,hi,lo).  The
 * 6803 helper at 0x37CA computes (142*word)>>2 as a 24-bit value, the fine
 * term contributes ((fine*0x5B)>>8) into its low 16 bits, and the base is
 * added before the result is written to GPR[n] with an 8-bit left shift.
 * 0x33 is the same handler entered with the block cursor two bytes lower,
 * so a fine parameter reuses the preceding coarse word.
 */
static int pv_delay_time(pv_t *vm, unsigned blkoff)
{
    unsigned coarse, fine, n, hi, lo, word;

    if (pv_blk16(vm, blkoff, &coarse) != 0 ||
        pv_blk8(vm, blkoff + 2u, &fine) != 0)
        return -1;
    if (pv_os8(vm, vm->cur, &n) != 0 ||
        pv_os8(vm, vm->cur + 1u, &hi) != 0 ||
        pv_os8(vm, vm->cur + 2u, &lo) != 0)
        return -1;
    vm->cur += 3u;

    word = ((142u * coarse) >> 2) + ((fine * 0x5Bu) >> 8) +
           ((hi << 8) | lo);
    vm->acc = (word & 0xFFFFu) << 8;
    return pv_emit(vm, n, vm->acc);
}

/* Opcode 17 / 18: Volume/Mix level pair (handler 0x335A, table 0x2803).
 * unit+0x32 and the unit flags are zero in the V1.15 boot state that the
 * emulator models, which makes both table indices collapse to 0. */
static int pv_volmix(pv_t *vm, unsigned off, unsigned tbl)
{
    unsigned vol, mix, a, t, s, partial, d, idx, dval, b2, idx2, dval2;
    unsigned n, m;

    if (pv_blk8(vm, off, &vol) != 0 ||
        pv_blk8(vm, off + 1, &mix) != 0)
        return -1;

    if (pv_uc8(vm, PV_T2903 + vol, &a) != 0 ||
        pv_uc8(vm, PV_T2903, &t) != 0)
        return -1;
    s = a + t;                       /* ADDA; BCS keeps the sum */
    a = (s > 0xFFu) ? (s & 0xFFu) : 0u;
    partial = a;                     /* PSHA */

    if (pv_uc8(vm, tbl + mix, &d) != 0)
        return -1;
    s = a + d;
    a = (s > 0xFFu) ? (s & 0xFFu) : 0u;
    idx = a;
    if (pv_uc16(vm, PV_T2983 + 2u * idx, &dval) != 0)
        return -1;

    if (pv_os8(vm, vm->cur, &n) != 0 ||
        pv_os8(vm, vm->cur + 1, &m) != 0)
        return -1;

    vm->acc = dval << 8;
    if (pv_emit(vm, n, vm->acc) != 0)
        return -1;

    b2 = (0x7Fu - mix) & 0xFFu;
    if (pv_uc8(vm, tbl + b2, &d) != 0)
        return -1;
    s = partial + d;
    idx2 = (s > 0xFFu) ? (s & 0xFFu) : 0u;
    if (pv_uc16(vm, PV_T2983 + 2u * idx2, &dval2) != 0)
        return -1;

    vm->acc = dval2 << 8;
    if (pv_emit(vm, m, vm->acc) != 0)
        return -1;

    vm->cur += 2;
    return 0;
}

/* Opcode 0x0C / 0x0D (handlers 0x32E3 / 0x32D6).
 *
 * A = high byte of (2 * u16(T2002 + 2*v)); the low byte of the doubled word
 * is discarded by `STD $F8 / LDAA $F8`.  Each companion multiplies A by a
 * symmetric entry in T2102: E5:E6 = A*hi + (A*lo >> 8), E7 = (A*lo)&0xFF,
 * i.e. the 24-bit product A * u16(T2102+b).  The second index is
 * (-b-2)&0xFF, as in 0x09/0x0B. */
static int pv_op0c_one(pv_t *vm, unsigned a, unsigned b)
{
    unsigned w, p, sum;

    if (pv_uc16(vm, PV_T2102 + b, &w) != 0)
        return -1;
    p = a * (w & 0xFFu);
    sum = a * (w >> 8) + (p >> 8);
    vm->acc = ((uint32_t)(sum & 0xFFFFu) << 8) | (p & 0xFFu);
    return pv_write_reg(vm);
}

static int pv_op0c(pv_t *vm, unsigned off)
{
    unsigned v, k, w, a, b;

    if (pv_blk8(vm, off, &v) != 0 || pv_blk8(vm, off + 1u, &k) != 0 ||
        pv_uc16(vm, PV_T2002 + 2u * v, &w) != 0)
        return -1;
    /* ASLD is a 16-bit shift; `STD $F8 / LDAA $F8` keeps only the high byte
     * of the wrapped 16-bit result. */
    a = ((w << 1) & 0xFFFFu) >> 8;
    b = (k + 0x80u) & 0xFEu;
    if (pv_op0c_one(vm, a, b) != 0)
        return -1;
    return pv_op0c_one(vm, a, (0u - b - 2u) & 0xFFu);
}

/* Opcode 0x30 / 0x31 (handlers 0x34C3 / 0x34B4): three writes per record.
 * Handler 0x34DE consumes five script bytes per write: n, u16 word, u16 addend.
 * acc = (((factor * word) >> 8) + addend) << 8, with the 16-bit add truncated. */
static int pv_op30_one(pv_t *vm, unsigned factor)
{
    unsigned n, hi, lo, addhi, addlo, word, word2;
    uint32_t prod;

    if (pv_os8(vm, vm->cur, &n) != 0 ||
        pv_os8(vm, vm->cur + 1u, &hi) != 0 ||
        pv_os8(vm, vm->cur + 2u, &lo) != 0 ||
        pv_os8(vm, vm->cur + 3u, &addhi) != 0 ||
        pv_os8(vm, vm->cur + 4u, &addlo) != 0)
        return -1;
    vm->cur += 5u;

    word = (hi << 8) | lo;
    word2 = (addhi << 8) | addlo;
    prod = (uint32_t)factor * word;
    vm->acc = (uint32_t)((((prod >> 8) & 0xFFFFu) + word2) & 0xFFFFu) << 8;
    return pv_emit(vm, n, vm->acc);
}

static int pv_op30(pv_t *vm, unsigned off)
{
    unsigned v, v2;

    if (pv_blk8(vm, off, &v) != 0 || pv_blk8(vm, off + 2u, &v2) != 0)
        return -1;
    v2 = (v + v2) & 0xFFu;
    if (pv_op30_one(vm, v) != 0 || pv_op30_one(vm, v2) != 0)
        return -1;
    return pv_op30_one(vm, v2);
}

/* Opcode 0x2D (handler 0x3500): delay time in addresses, two GPRs.
 * t = (142*u16(block[off..off+1]))>>3; acc = ((t + script u16)&0xFFFF)<<8.
 * The second write is made with $503B=$40 (ESP1); dp4_reg_write_t has no
 * target field, so the two writes are emitted identically. */
static int pv_op2d(pv_t *vm, unsigned off)
{
    unsigned coarse, hi, lo, n1, n2, word;
    uint32_t t;

    if (pv_blk16(vm, off, &coarse) != 0 ||
        pv_os8(vm, vm->cur, &hi) != 0 ||
        pv_os8(vm, vm->cur + 1u, &lo) != 0 ||
        pv_os8(vm, vm->cur + 2u, &n1) != 0 ||
        pv_os8(vm, vm->cur + 3u, &n2) != 0)
        return -1;
    vm->cur += 4u;

    t = ((uint32_t)142u * coarse) >> 3;
    word = ((t & 0xFFFFu) + ((hi << 8) | lo)) & 0xFFFFu;
    vm->acc = (uint32_t)word << 8;
    if (pv_emit(vm, n1, vm->acc) != 0)
        return -1;
    return pv_emit(vm, n2, vm->acc);
}

/* Shared interpolation helper at 0x3626.  Entries are 3-byte big-endian
 * values; j selects entry[j] (A) and entry[j+1].  A negative 24-bit delta is
 * negated with EORA/EORB (one's complement, no +1), so its magnitude is
 * |delta|-1.  P = floor(f*mag/256); positive deltas give A+P, negative ones
 * give A-P-1, both modulo 2^24. */
static int pv_interp(pv_t *vm, unsigned base, unsigned j, unsigned f)
{
    uint32_t a, delta, mag, p;

    if (j > 0xFFu)
        return pv_fail(vm, "interpolation index %u out of range", j);
    if (pv_uc24(vm, base + 3u * j, &a) != 0 ||
        pv_uc24(vm, base + 3u * (j + 1u), &delta) != 0)
        return -1;
    delta = (delta - a) & 0xFFFFFFu;
    if (delta & 0x800000u) {
        mag = (~delta) & 0xFFFFFFu;
        p = ((uint32_t)f * mag) >> 8;
        vm->acc = (a - p - 1u) & 0xFFFFFFu;
    } else {
        p = ((uint32_t)f * delta) >> 8;
        vm->acc = (a + p) & 0xFFFFFFu;
    }
    return pv_write_reg(vm);
}

/* Opcodes 0x27 / 0x28 (T276A) and 0x29 / 0x2A (T27B8).  The caller passes
 * the already-adjusted block offset; handler 0x377B computes the index.
 * Firmware quirks: f bit 7 decrements j again, an index that then goes
 * negative (bit 7 set) clears both j and f, j>=0x18 clamps to
 * (j=0x18,f=0), and f is finally doubled. */
static int pv_interp276a(pv_t *vm, unsigned base, unsigned off)
{
    unsigned v, f, j;

    if (pv_blk8(vm, off, &v) != 0 || pv_blk8(vm, off + 1u, &f) != 0)
        return -1;
    j = (v + 0x0Cu) & 0xFFu;
    if (f & 0x80u) {
        j = (j - 1u) & 0xFFu;
        if (j & 0x80u) {
            j = 0;
            f = 0;
        }
    }
    if (j >= 0x18u) {
        j = 0x18u;
        f = 0;
    }
    f = (f << 1) & 0xFFu;
    return pv_interp(vm, base, j, f);
}

/* Opcode 0x3C (handler 0x36B3): the script supplies a 16-bit table base;
 * the block byte indexes a 3-byte entry at (base + 3*v), wrapped to 16 bits
 * by the 6803 X register.  The base can be in bank 9 or in OS ROM. */
static int pv_op3c(pv_t *vm, unsigned off)
{
    unsigned v, n, hi, lo, addr;
    uint32_t entry;

    if (pv_blk8(vm, off, &v) != 0 ||
        pv_os8(vm, vm->cur, &n) != 0 ||
        pv_os8(vm, vm->cur + 1u, &hi) != 0 ||
        pv_os8(vm, vm->cur + 2u, &lo) != 0)
        return -1;
    vm->cur += 3u;
    addr = (((hi << 8) | lo) + 3u * v) & 0xFFFFu;
    if (pv_cpu24(vm, addr, &entry) != 0)
        return -1;
    vm->acc = entry;
    return pv_emit(vm, n, vm->acc);
}

/* Opcode 0x1C (handler 0x35C9) and 0x21 (handler 0x35B5): signed and
 * unsigned T2302 lookups with the firmware's +0x30/+0x60 quirks. */
static int pv_op1c(pv_t *vm, unsigned off)
{
    unsigned v, idx, w;

    if (pv_blk8(vm, off, &v) != 0)
        return -1;
    if (!(v & 0x80u)) {
        if (pv_uc16(vm, PV_T2302 + 2u * v, &w) != 0)
            return -1;
        vm->acc = (uint32_t)w << 8;
    } else {
        idx = (v + 0x30u) & 0xFFu;
        if (pv_uc16(vm, PV_T2302 + 2u * idx, &w) != 0)
            return -1;
        vm->acc = w;
    }
    return pv_write_reg(vm);
}

static int pv_op21(pv_t *vm, unsigned off)
{
    unsigned v, idx, w;

    if (pv_blk8(vm, off, &v) != 0)
        return -1;
    idx = (v + 0x30u) & 0xFFu;
    if (!(idx & 0x80u)) {
        if (pv_uc16(vm, PV_T2302 + 2u * idx, &w) != 0)
            return -1;
        vm->acc = (uint32_t)w << 8;
    } else {
        /* Second +0x30 is literal: the ROM adds $30 twice (0x35CF). */
        idx = (v + 0x60u) & 0xFFu;
        if (pv_uc16(vm, PV_T2302 + 2u * idx, &w) != 0)
            return -1;
        vm->acc = w;
    }
    return pv_write_reg(vm);
}

/* ------------------------------------------------------------------ *
 * Native tail-call helpers (opcodes 0x01 / 0x02 / 0x1B) and the action
 * list branch (0x2B).  These handlers discard the synthetic RTS word, so
 * every one of them terminates the parameter record after its writes.
 * ------------------------------------------------------------------ */

/* Action executor at OS 0xC2CF.  With the emulator's $5020 = 0 the gate only
 * suppresses a starting index in 0x4F..0x55; helpers C729 / C691 then write
 * consecutive GPRs B..B+2 or B+1..B+2 without rechecking each index.  A
 * configured gate ($5020 nonzero, remap B = idx-$5021+$4F) is outside
 * dp4_rom_t and is not modelled. */
static void pv_action_acc(pv_t *vm, const unsigned *e)
{
    vm->acc = ((uint32_t)e[0] << 16) | ((uint32_t)e[1] << 8) | e[2];
}

/* C3FC (codes 0x03/0x04), C691 (0x02) and C729 (0x01) pack the same entry
 * bytes into one, two or three consecutive GPR writes.  The gate is checked
 * once on the starting index B; the helpers do not recheck B+1/B+2. */
static int pv_action_write(pv_t *vm, unsigned code, unsigned idx,
                           const unsigned *b)
{
    if (idx >= 0x4Fu && idx <= 0x55u)
        return 0;
    if (code == 0x01u) {
        pv_action_acc(vm, b);
        if (pv_emit(vm, idx, vm->acc) != 0)
            return -1;
        pv_action_acc(vm, b + 3u);
        if (pv_emit(vm, (idx + 1u) & 0xFFu, vm->acc) != 0)
            return -1;
        pv_action_acc(vm, b + 6u);
        return pv_emit(vm, (idx + 2u) & 0xFFu, vm->acc);
    }
    if (code == 0x02u) {
        pv_action_acc(vm, b);
        if (pv_emit(vm, (idx + 1u) & 0xFFu, vm->acc) != 0)
            return -1;
        pv_action_acc(vm, b + 3u);
        return pv_emit(vm, (idx + 2u) & 0xFFu, vm->acc);
    }
    pv_action_acc(vm, b);              /* 0x03 / 0x04 */
    return pv_emit(vm, idx, vm->acc);
}

static int pv_action_exec(pv_t *vm, unsigned addr)
{
    int steps;

    for (steps = 0; steps < PV_MAX_SCRIPT; steps++) {
        unsigned code, count, gpr, b[9], i, j, stride, pos;

        addr &= 0xFFFFu;
        if (pv_cpu8(vm, addr, &code) != 0)
            return -1;
        if (code == 0xFFu)
            return 0;
        if (code == 0x45u || code == 0x00u) {
            /* 0xC2DF advances 3 for 0x45; 0xC2E9 advances 5 for 0x00. */
            addr = (addr + (code == 0x00u ? 5u : 3u)) & 0xFFFFu;
            continue;
        }
        if (pv_cpu8(vm, addr + 1u, &count) != 0 ||
            pv_cpu8(vm, addr + 2u, &gpr) != 0)
            return -1;
        pos = (addr + 3u) & 0xFFFFu;

        switch (code) {
        case 0x01u:                  /* E5..ED, 9 bytes per entry */
            stride = 9u;
            break;
        case 0x02u:                  /* E8..ED, 6 bytes per entry */
            stride = 6u;
            break;
        case 0x03u:                  /* E5..E7, 3 bytes per entry */
            stride = 3u;
            break;
        case 0x04u:                  /* [gpr,E5,E6,E7] per entry */
            stride = 4u;
            break;
        default:
            return pv_fail(vm, "unknown action code 0x%02X at CPU 0x%04X",
                           code, addr);
        }

        for (i = 0; i < count; i++) {
            unsigned entry = (pos + stride * i) & 0xFFFFu;
            unsigned idx;

            memset(b, 0, sizeof b);
            if (code == 0x04u) {
                if (pv_cpu8(vm, entry, &idx) != 0)
                    return -1;
                for (j = 0; j < 3u; j++)
                    if (pv_cpu8(vm, (entry + 1u + j) & 0xFFFFu, &b[j]) != 0)
                        return -1;
            } else {
                unsigned nbytes = stride;

                idx = (gpr + i) & 0xFFu;
                for (j = 0; j < nbytes; j++)
                    if (pv_cpu8(vm, (entry + j) & 0xFFFFu, &b[j]) != 0)
                        return -1;
            }
            if (pv_action_write(vm, code, idx, b) != 0)
                return -1;
        }
        addr = (pos + stride * count) & 0xFFFFu;
    }
    return pv_fail(vm, "action list at CPU 0x%04X did not terminate", addr);
}

/* Handler 0x3787: v = block[off], threshold = script byte at $FC.  When
 * v >= threshold the tail handler's RTS ends the record with no writes;
 * otherwise the pointer at (threshold+1+2*v) selects an action list.
 * Returns 1 to terminate the record (both branches do). */
static int pv_action_branch(pv_t *vm, unsigned blkoff, unsigned thr_addr)
{
    unsigned v, threshold, hi, lo, ptr;

    if (pv_blk8(vm, blkoff, &v) != 0 || pv_cpu8(vm, thr_addr, &threshold) != 0)
        return -1;
    if (v >= threshold)
        return 1;
    if (pv_cpu8(vm, thr_addr + 1u + 2u * v, &hi) != 0 ||
        pv_cpu8(vm, thr_addr + 2u + 2u * v, &lo) != 0)
        return -1;
    ptr = (hi << 8) | lo;
    if (pv_action_exec(vm, ptr) != 0)
        return -1;
    return 1;
}

/* 0x37E5: rotating-speaker inertia, rB1 = $7F0000 | (5*v + $FD00). */
static int pv_native_inertia(pv_t *vm, unsigned blkoff)
{
    unsigned v;
    uint32_t val;

    if (pv_blk8(vm, blkoff, &v) != 0)
        return -1;
    val = 0x7F0000u | ((5u * v + 0xFD00u) & 0xFFFFu);
    return pv_emit(vm, 0xB1u, val);
}

/* 0x3833 / 0x383D / 0x3847: rotating-speaker speed, r6C = v << 8.
 * 0x3847 then re-enters the dispatcher at bank-9 0x382C, which runs the
 * 0x2B action branch at 0x382C (threshold 0x02, pointers from 0x382E). */
static int pv_native_speed(pv_t *vm, unsigned target, unsigned blkoff)
{
    unsigned shift, x, z, v;

    shift = (target == 0x3833u) ? 3u : (target == 0x383Du) ? 2u : 1u;
    x = blkoff - shift;
    if (pv_blk8(vm, x + 1u, &z) != 0)
        return -1;
    if (pv_blk8(vm, z == 0u ? x + 2u : x + 3u, &v) != 0)
        return -1;
    if (pv_emit(vm, 0x6Cu, (uint32_t)v << 8) != 0)
        return -1;
    if (target == 0x3847u)
        return pv_action_branch(vm, blkoff, 0x382Du);
    return 1;
}

/* 0x3872 / 0x3879 / 0x387F / 0x3884: tempo/delay, r1F.  sel != 0 reads
 * unit RAM at $4FDE/$4FE5, which vm_run leaves zero; live hardware
 * initialises both words to 0x01F4 at OS 0x8383. */
static int pv_native_tempo(pv_t *vm, unsigned target, unsigned blkoff)
{
    unsigned shift, x, tb, idx, sel, delta, m, base, w;
    uint32_t prod, d, f;

    shift = (target == 0x3872u) ? 3u : (target == 0x3879u) ? 2u :
            (target == 0x387Fu) ? 1u : 0u;
    x = blkoff - shift;
    if (pv_blk8(vm, x, &tb) != 0 || pv_blk8(vm, x + 1u, &idx) != 0 ||
        pv_blk8(vm, x + 2u, &sel) != 0 || pv_blk8(vm, x + 3u, &delta) != 0 ||
        pv_uc8(vm, 0x2D11u + tb, &m) != 0)
        return -1;
    if (sel == 0u) {
        if (pv_uc16(vm, 0x2B7Fu + 2u * ((idx - 0x32u) & 0xFFu), &base) != 0)
            return -1;
    } else {
        base = 0u;                   /* $4FDE / $4FE5 in vm_run */
    }
    /* ASLD is 16-bit: $4060 << 2 wraps to $0180, not $10180. */
    prod = (uint32_t)m * (((uint32_t)base << 2) & 0xFFFFu);
    d = (((prod >> 8) & 0xFFFFu) + (int32_t)(int8_t)(uint8_t)delta) & 0xFFFFu;
    f = ((uint32_t)142u * d) >> 2;
    if (f & 0xFF0000u)
        f = 0xFFE0u;                 /* firmware saturation */
    w = (f + 7u) & 0xFFFFu;
    return pv_emit(vm, 0x1Fu, (uint32_t)w << 8);
}

/* Shared 0x3BCC / 0x3BE1 helper: r1F = (((142*x)>>2) + 7) << 8.
 * The two call sites write the same GPR to different ESPs; the target is
 * invisible in dp4_reg_write_t. */
static int pv_delay_f(pv_t *vm, unsigned x)
{
    uint32_t f = ((uint32_t)142u * x) >> 2;
    unsigned w = (f & 0xFFFFu) + 7u;
    return pv_emit(vm, 0x1Fu, (uint32_t)(w & 0xFFFFu) << 8);
}

/* 0x3BF6 and the MAP2 tail of 0x3B3C: two r1F writes with a clamp at
 * $072A and $0E54. */
static int pv_map2(pv_t *vm, unsigned w)
{
    if (w < 0x072Au) {
        if (pv_delay_f(vm, w) != 0)
            return -1;
        return pv_delay_f(vm, 0u);
    }
    if (w < 0x0E54u) {
        if (pv_delay_f(vm, w - 0x072Au) != 0)
            return -1;
        return pv_delay_f(vm, 0x072Au);
    }
    if (pv_delay_f(vm, 0x072Au) != 0)
        return -1;
    return pv_delay_f(vm, 0x072Au);
}

/* 0x3BB1 / 0x3BAA only load $E5:$E6; $E7 survives each write.  The three
 * destinations can receive different high bytes (selector 2 and the default
 * branch reload $E5 between 0x11 and 0x13). */
static int pv_mode_triple(pv_t *vm, unsigned hi11, unsigned hi13,
                          unsigned hi15)
{
    vm->acc = ((uint32_t)hi11 << 16) | (vm->acc & 0xFFu);
    if (pv_emit(vm, 0x11u, vm->acc) != 0)
        return -1;
    vm->acc = ((uint32_t)hi13 << 16) | (vm->acc & 0xFFu);
    if (pv_emit(vm, 0x13u, vm->acc) != 0)
        return -1;
    vm->acc = ((uint32_t)hi15 << 16) | (vm->acc & 0xFFu);
    return pv_emit(vm, 0x15u, vm->acc);
}

/* 0x3B3C: the handler first sets X = $FE-$0A, so the selector is the
 * record's block byte and the payload is block[x+1..x+2] (ten bytes below
 * the selector).  The 0x13 write uses helper 0x3BBE (other ESP), invisible
 * in dp4_reg_write_t, so it appears as a duplicate 0x13 write here. */
static int pv_native_mode(pv_t *vm, unsigned blkoff)
{
    unsigned x, sel, w;

    x = blkoff - 10u;
    if (pv_blk8(vm, blkoff, &sel) != 0)
        return -1;

    if (sel == 0u || sel == 1u || sel == 2u) {
        unsigned hi = (sel == 1u) ? 0xFFu : 0x01u;

        if (sel == 2u) {
            if (pv_mode_triple(vm, 0x01u, 0xFFu, 0xFFu) != 0)
                return -1;
            vm->acc = 0u;          /* 0x3AE7 clears E5:E6:E7 */
            if (pv_emit(vm, 0x17u, vm->acc) != 0 ||
                pv_emit(vm, 0x16u, vm->acc) != 0)
                return -1;
            vm->acc = 1u;          /* INC $E7 */
            if (pv_emit(vm, 0x17u, vm->acc) != 0)
                return -1;
            return pv_map2(vm, 0x0E54u);
        }
        if (pv_mode_triple(vm, hi, hi, hi) != 0)
            return -1;
        if (sel == 1u)
            return 0;              /* branch 0x3B73: no MAP2 tail */
        if (pv_blk16(vm, x + 1u, &w) != 0)
            return -1;
        return pv_map2(vm, w);
    }

    /* Default path: 0x3B02 reads GPR 0x39 as $000000 in vm_run, stores 1
     * back into the selector byte, calls selector 1, then MAP2s payload. */
    if (pv_mode_triple(vm, 0xFFu, 0x01u, 0x01u) != 0)
        return -1;
    vm->acc = 0u;                  /* C65A reads E5:E7 from GPR 0x39 */
    pv_blk_set(vm, blkoff, 1u);
    if (pv_mode_triple(vm, 0xFFu, 0xFFu, 0xFFu) != 0 ||
        pv_blk16(vm, x + 1u, &w) != 0)
        return -1;
    return pv_map2(vm, w);
}

/* Native tail-jump dispatch.  Returns 1 when the record terminates, -1 on
 * error; all supported targets terminate. */
static int pv_native(pv_t *vm, unsigned target, unsigned blkoff,
                     unsigned op, unsigned opcpu)
{
    if (target == 0x37E5u) {
        if (pv_native_inertia(vm, blkoff) != 0)
            return -1;
        return 1;
    }
    if (target == 0x3833u || target == 0x383Du || target == 0x3847u)
        return pv_native_speed(vm, target, blkoff);
    if (target == 0x3872u || target == 0x3879u || target == 0x387Fu ||
        target == 0x3884u)
        return pv_native_tempo(vm, target, blkoff);
    if (target == 0x3BF6u) {
        unsigned w;
        if (pv_blk16(vm, blkoff, &w) != 0 || pv_map2(vm, w) != 0)
            return -1;
        return 1;
    }
    if (target == 0x3B3Cu) {
        if (pv_native_mode(vm, blkoff) != 0)
            return -1;
        return 1;
    }
    return pv_fail(vm, "program %d: unsupported native target 0x%04X "
                   "(opcode 0x%02X) at CPU 0x%04X", vm->slot, target, op,
                   opcpu);
}

/* Run one record's bytecode. */
static int pv_run_record(pv_t *vm, size_t script_off, unsigned blkoff,
                         int slot)
{
    int steps;

    vm->cur = script_off;
    vm->acc = 0;

    for (steps = 0; steps < PV_MAX_SCRIPT; steps++) {
        size_t opoff = vm->cur;
        unsigned op, idx;

        if (pv_os8(vm, opoff, &op) != 0)
            return -1;
        idx = op & DP4_PVM_OPMASK;
        vm->cur = opoff + 1;

        if (idx == DP4_PVM_END || idx > DP4_PVM_LUTBASE)
            return 0;                /* terminator */

        switch (idx) {
        case DP4_PVM_BTOQ: {            /* 0x3253: GPR[n] = v << 16 */
            unsigned v;
            if (pv_blk8(vm, blkoff, &v) != 0)
                return -1;
            if (pv_op04(vm, v) != 0)
                return -1;
            break;
        }
        case DP4_PVM_TWINP: {           /* 0x3268: v:(2v):(2v), positive twin */
            unsigned v, f;
            if (pv_blk8(vm, blkoff, &v) != 0)
                return -1;
            f = (2u * v) & 0xFFu;
            vm->acc = ((uint32_t)v << 16) | ((uint32_t)f << 8) | f;
            if (pv_write_reg(vm) != 0)
                return -1;
            break;
        }
        case DP4_PVM_TWINN: {           /* 0x326E: (256-v):(2t):(2t) */
            unsigned v, t, f;
            if (pv_blk8(vm, blkoff, &v) != 0)
                return -1;
            t = (0u - v) & 0xFFu;
            f = (2u * t) & 0xFFu;
            vm->acc = ((uint32_t)t << 16) | ((uint32_t)f << 8) | f;
            if (pv_write_reg(vm) != 0)
                return -1;
            break;
        }
        case DP4_PVM_GAINIDX: {         /* 0x3550: T2366[v] */
            unsigned v, w;
            if (pv_blk8(vm, blkoff, &v) != 0)
                return -1;
            if (v < 0x82u) {
                if (pv_uc16(vm, PV_T2366 + 2u * v, &w) != 0)
                    return -1;
                vm->acc = w;
            } else {
                unsigned b = (v - 0x66u) & 0xFFu;
                if (pv_uc16(vm, PV_T2366 + 2u * b, &w) != 0)
                    return -1;
                vm->acc = ((uint32_t)w << 8) | (w & 0xFFu);
            }
            if (pv_write_reg(vm) != 0)
                return -1;
            break;
        }
        case DP4_PVM_SCPAIR: {          /* 0x3287: symmetric pair, T2102 */
            unsigned v, b;
            if (pv_blk8(vm, blkoff, &v) != 0)
                return -1;
            b = (2u * v) & 0xFFu;
            if (pv_pair(vm, PV_T2102, b) != 0)
                return -1;
            break;
        }
        case DP4_PVM_SCPAIRH: {         /* 0x327D: symmetric pair, T2102, +0x80 */
            unsigned v, b;
            if (pv_blk8(vm, blkoff, &v) != 0)
                return -1;
            b = (v + 0x80u) & 0xFEu;
            if (pv_pair(vm, PV_T2102, b) != 0)
                return -1;
            break;
        }
        case DP4_PVM_PCPAIR: {          /* 0x32AD: symmetric pair, T2202 */
            unsigned v, b;
            if (pv_blk8(vm, blkoff, &v) != 0)
                return -1;
            b = (v + 0x80u) & 0xFEu;
            if (pv_pair(vm, PV_T2202, b) != 0)
                return -1;
            break;
        }
        case DP4_PVM_COMPL: {           /* 0x352B: v, 0x7F-v */
            unsigned v, t;
            if (pv_blk8(vm, blkoff, &v) != 0)
                return -1;
            if (pv_op04(vm, v) != 0)
                return -1;
            t = (0x7Fu - v) & 0xFFu;
            vm->acc = (uint32_t)t << 16;
            if (pv_write_reg(vm) != 0)
                return -1;
            break;
        }
        case DP4_PVM_ANTIQ: {           /* 0x353E: v, -v */
            unsigned v, t;
            if (pv_blk8(vm, blkoff, &v) != 0)
                return -1;
            if (pv_op04(vm, v) != 0)
                return -1;
            t = (0u - v) & 0xFFu;
            vm->acc = (uint32_t)t << 16;
            if (pv_write_reg(vm) != 0)
                return -1;
            break;
        }
        case DP4_PVM_COND:              /* 0x33F0: v plus conditional companion */
            if (pv_op10(vm, blkoff) != 0)
                return -1;
            break;
        case DP4_PVM_CONDP:             /* 0x33E3: 0x33F0 with $FE-1 */
            if (pv_op10(vm, blkoff - 1u) != 0)
                return -1;
            break;
        case DP4_PVM_CLPAIR: {          /* 0x3416: signed clamp, antimetric */
            unsigned b1, b2, n, m, v, c;
            int8_t sv, s1, s2, sc;

            if (pv_os8(vm, vm->cur, &b1) != 0 ||
                pv_os8(vm, vm->cur + 1, &b2) != 0 ||
                pv_os8(vm, vm->cur + 2, &n) != 0 ||
                pv_os8(vm, vm->cur + 3, &m) != 0)
                return -1;
            vm->cur += 4;

            if (pv_blk8(vm, blkoff, &v) != 0)
                return -1;
            sv = (int8_t)(uint8_t)v;
            s1 = (int8_t)(uint8_t)b1;
            s2 = (int8_t)(uint8_t)b2;
            c = v;
            sc = sv;
            if (!(sc >= s1)) {       /* BGE */
                c = b1;
                sc = s1;
            }
            if (!(sc <= s2))         /* BLE */
                c = b2;

            vm->acc = (uint32_t)c << 16;
            if (pv_emit(vm, n, vm->acc) != 0)
                return -1;
            vm->acc = (uint32_t)((0u - c) & 0xFFu) << 16;
            if (pv_emit(vm, m, vm->acc) != 0)
                return -1;
            break;
        }
        case DP4_PVM_DELAY: {           /* 0x345E: delay-head pair */
            unsigned w, f, base, n, hi, lo;

            if (pv_blk16(vm, blkoff, &w) != 0)
                return -1;
            f = (142u * w) >> 2;
            if (pv_os8(vm, vm->cur, &n) != 0 ||
                pv_os8(vm, vm->cur + 1, &hi) != 0 ||
                pv_os8(vm, vm->cur + 2, &lo) != 0)
                return -1;
            base = (hi << 8) | lo;
            vm->cur += 3;
            vm->acc = (uint32_t)((base + f) & 0xFFFFu) << 8;
            if (pv_emit(vm, n, vm->acc) != 0)
                return -1;
            break;
        }
        case DP4_PVM_MIXA:              /* 0x335A: Volume/Mix, table 0x2803 */
            if (pv_volmix(vm, blkoff, PV_T2803) != 0)
                return -1;
            break;
        case DP4_PVM_MIXAP:             /* 0x334D: 0x335A with $FE-1 */
            if (pv_volmix(vm, blkoff - 1u, PV_T2803) != 0)
                return -1;
            break;
        case DP4_PVM_MADD: {            /* 0x34D9: (2v*W1)>>8 + W2 */
            unsigned v, m, w1, w2, prod, n, b;

            if (pv_blk8(vm, blkoff, &v) != 0)
                return -1;
            m = (2u * v) & 0xFFu;
            if (pv_os8(vm, vm->cur, &n) != 0 ||
                pv_os8(vm, vm->cur + 1, &b) != 0)
                return -1;
            w1 = b << 8;
            if (pv_os8(vm, vm->cur + 2, &b) != 0)
                return -1;
            w1 |= b;
            if (pv_os8(vm, vm->cur + 3, &b) != 0)
                return -1;
            w2 = b << 8;
            if (pv_os8(vm, vm->cur + 4, &b) != 0)
                return -1;
            w2 |= b;
            vm->cur += 5;
            prod = (uint32_t)m * w1;
            vm->acc = (uint32_t)((((prod >> 8) & 0xFFFFu) + w2) &
                                 0xFFFFu) << 8;
            if (pv_emit(vm, n, vm->acc) != 0)
                return -1;
            break;
        }
        case DP4_PVM_MULSH: {           /* 0x3574: ((v+8)*W1)>>5, 24-bit */
            unsigned v, w1, n, b;

            if (pv_blk8(vm, blkoff, &v) != 0)
                return -1;
            if (pv_os8(vm, vm->cur, &n) != 0 ||
                pv_os8(vm, vm->cur + 1, &b) != 0)
                return -1;
            w1 = b << 8;
            if (pv_os8(vm, vm->cur + 2, &b) != 0)
                return -1;
            w1 |= b;
            vm->cur += 3;
            vm->acc = (((v + 8u) * w1) >> 5) & 0xFFFFFFu;
            if (pv_emit(vm, n, vm->acc) != 0)
                return -1;
            break;
        }
        case DP4_PVM_NEG:               /* 0x35EE: negate the latch */
            vm->acc = (0u - vm->acc) & 0xFFFFFFu;
            if (pv_write_reg(vm) != 0)
                return -1;
            break;
        case DP4_PVM_DELAYF:            /* 0x348C: delay time from block[off] */
            if (pv_delay_time(vm, blkoff) != 0)
                return -1;
            break;
        case DP4_PVM_DELAYFP:           /* 0x347D: block cursor -2 for fine */
            if (pv_delay_time(vm, blkoff - 2u) != 0)
                return -1;
            break;
        case DP4_PVM_NOP:               /* 0x3238: RTS, no write */
            break;
        case DP4_PVM_TAPER: {           /* 0x35A3: T2002[v], A:B:B */
            unsigned v;
            if (pv_blk8(vm, blkoff, &v) != 0)
                return -1;
            if (pv_tbl_wdup(vm, PV_T2002 + 2u * v) != 0)
                return -1;
            break;
        }
        case DP4_PVM_PROD2:             /* 0x32E3: T2002 x T2102 product pair */
            if (pv_op0c(vm, blkoff) != 0)
                return -1;
            break;
        case DP4_PVM_PROD2P:            /* 0x32D6: 0x0C with $FE-1 */
            if (pv_op0c(vm, blkoff - 1u) != 0)
                return -1;
            break;
        case DP4_PVM_ANTI: {            /* 0x3430: v and -v, no 0x04 quirk */
            unsigned v;
            if (pv_blk8(vm, blkoff, &v) != 0)
                return -1;
            vm->acc = (uint32_t)v << 16;
            if (pv_write_reg(vm) != 0)
                return -1;
            vm->acc = (uint32_t)((0u - v) & 0xFFu) << 16;
            if (pv_write_reg(vm) != 0)
                return -1;
            break;
        }
        case DP4_PVM_ANTIS: {           /* 0x3438: (v*0xCC)>>8 and its negate */
            unsigned v, q;
            if (pv_blk8(vm, blkoff, &v) != 0)
                return -1;
            q = (v * 0xCCu) >> 8;
            vm->acc = (uint32_t)q << 16;
            if (pv_write_reg(vm) != 0)
                return -1;
            vm->acc = (uint32_t)((0u - q) & 0xFFu) << 16;
            if (pv_write_reg(vm) != 0)
                return -1;
            break;
        }
        case DP4_PVM_SETW: {            /* 0x3247: script word -> $508D, no write */
            unsigned w;
            if (pv_os8(vm, vm->cur, &w) != 0 ||
                pv_os8(vm, vm->cur + 1u, &w) != 0)
                return -1;
            vm->cur += 2u;
            break;
        }
        case DP4_PVM_SLVL:              /* 0x35C9: signed T2302 lookup */
            if (pv_op1c(vm, blkoff) != 0)
                return -1;
            break;
        case DP4_PVM_INTA: {            /* 0x3617: T246C, j=min(v,5) */
            unsigned v, f;
            if (pv_blk8(vm, blkoff, &v) != 0 ||
                pv_blk8(vm, blkoff + 1u, &f) != 0)
                return -1;
            if (v > 5u)
                v = 5u;
            if (pv_interp(vm, PV_T246C, v, f) != 0)
                return -1;
            break;
        }
        case DP4_PVM_INTB: {            /* 0x36A1: T247B, j>0x28 clamps to 5 */
            unsigned v, f;
            if (pv_blk8(vm, blkoff, &v) != 0 ||
                pv_blk8(vm, blkoff + 1u, &f) != 0)
                return -1;
            if (v > 0x28u)
                v = 5u;              /* ROM bug: not a clamp to 0x28 */
            if (pv_interp(vm, PV_T247B, v, f) != 0)
                return -1;
            break;
        }
        case DP4_PVM_LUTC: {            /* 0x36C4: T24F3[u24], j=min(v,0x10) */
            unsigned v;
            if (pv_blk8(vm, blkoff, &v) != 0)
                return -1;
            if (v > 0x10u)
                v = 0x10u;
            if (pv_tbl24(vm, PV_T24F3 + 3u * v) != 0)
                return -1;
            break;
        }
        case DP4_PVM_SLVL2:             /* 0x35B5: T2302 with double +0x30 */
            if (pv_op21(vm, blkoff) != 0)
                return -1;
            break;
        case DP4_PVM_LUTF2: {           /* 0x3700: T2537[v], j=min(v,0x23), A:B:B */
            unsigned v;
            if (pv_blk8(vm, blkoff, &v) != 0)
                return -1;
            if (v > 0x23u)
                v = 0x23u;
            if (pv_tbl_wdup(vm, PV_T2537 + 2u * v) != 0)
                return -1;
            break;
        }
        case DP4_PVM_LUTB1: {           /* 0x3733: T25FC[v] as u24 */
            unsigned v;
            if (pv_blk8(vm, blkoff, &v) != 0)
                return -1;
            if (pv_tbl24(vm, PV_T25FC + 3u * v) != 0)
                return -1;
            break;
        }
        case DP4_PVM_LUTB2: {           /* 0x373C: T260B[v] as u24 */
            unsigned v;
            if (pv_blk8(vm, blkoff, &v) != 0)
                return -1;
            if (pv_tbl24(vm, PV_T260B + 3u * v) != 0)
                return -1;
            break;
        }
        case DP4_PVM_LUTD: {            /* 0x36E1: T25C3[v], j=min(v,0x1C) */
            unsigned v;
            if (pv_blk8(vm, blkoff, &v) != 0)
                return -1;
            if (v > 0x1Cu)
                v = 0x1Cu;
            if (pv_tbl24(vm, PV_T25C3 + 3u * v) != 0)
                return -1;
            break;
        }
        case DP4_PVM_LUTB3: {           /* 0x3745: T26AD[v] as u24 */
            unsigned v;
            if (pv_blk8(vm, blkoff, &v) != 0)
                return -1;
            if (pv_tbl24(vm, PV_T26AD + 3u * v) != 0)
                return -1;
            break;
        }
        case DP4_PVM_QINTAP:            /* 0x374E: T276A, $FE-1 */
            if (pv_interp276a(vm, PV_T276A, blkoff - 1u) != 0)
                return -1;
            break;
        case DP4_PVM_QINTA:             /* 0x3757: T276A */
            if (pv_interp276a(vm, PV_T276A, blkoff) != 0)
                return -1;
            break;
        case DP4_PVM_QINTBP:            /* 0x375F: T27B8, $FE-1 */
            if (pv_interp276a(vm, PV_T27B8, blkoff - 1u) != 0)
                return -1;
            break;
        case DP4_PVM_QINTB:             /* 0x3768: T27B8 */
            if (pv_interp276a(vm, PV_T27B8, blkoff) != 0)
                return -1;
            break;
        case DP4_PVM_NOP2:              /* 0x379F: RTS, no write */
            break;
        case DP4_PVM_DELAY2:            /* 0x3500: delay time, two GPR writes */
            if (pv_op2d(vm, blkoff) != 0)
                return -1;
            break;
        case DP4_PVM_LUTF: {            /* 0x3710: T2537[v] as plain word */
            unsigned v;
            if (pv_blk8(vm, blkoff, &v) != 0)
                return -1;
            if (pv_tbl_w16(vm, PV_T2537 + 2u * v) != 0)
                return -1;
            break;
        }
        case DP4_PVM_LUTA: {            /* 0x3563: T2364, special case v==0 */
            unsigned v, w;
            if (pv_blk8(vm, blkoff, &v) != 0)
                return -1;
            if (v == 0) {
                if (pv_tbl_wdup(vm, PV_T2364) != 0)
                    return -1;
            } else {
                if (pv_uc16(vm, PV_T2364 + 2u * v, &w) != 0)
                    return -1;
                vm->acc = w;
                if (pv_write_reg(vm) != 0)
                    return -1;
            }
            break;
        }
        case DP4_PVM_MADD3:             /* 0x34C3: three product/add writes */
            if (pv_op30(vm, blkoff) != 0)
                return -1;
            break;
        case DP4_PVM_MADD3P:            /* 0x34B4: 0x30 with $FE-2 */
            if (pv_op30(vm, blkoff - 2u) != 0)
                return -1;
            break;
        case DP4_PVM_INTD: {            /* 0x3606: T2526, j=min(v,5) */
            unsigned v, f;
            if (pv_blk8(vm, blkoff, &v) != 0 ||
                pv_blk8(vm, blkoff + 1u, &f) != 0)
                return -1;
            if (v > 5u)
                v = 5u;
            if (pv_interp(vm, PV_T2526, v, f) != 0)
                return -1;
            break;
        }
        case DP4_PVM_INTE: {            /* 0x3695: T2EC1, no index clamp */
            unsigned v, f;
            if (pv_blk8(vm, blkoff, &v) != 0 ||
                pv_blk8(vm, blkoff + 1u, &f) != 0)
                return -1;
            if (pv_interp(vm, PV_T2EC1, v, f) != 0)
                return -1;
            break;
        }
        case DP4_PVM_BOOL: {            /* 0x37A0: saturate from the block byte */
            unsigned v, a;
            if (pv_blk8(vm, blkoff, &v) != 0)
                return -1;
            a = (v == 0) ? 0u : 0xFFu;
            vm->acc = ((uint32_t)(a >> 1) << 16) | ((uint32_t)a << 8) | a;
            if (pv_write_reg(vm) != 0)
                return -1;
            break;
        }
        case DP4_PVM_LUTE: {            /* 0x36F0: T2535[v], clamp 0x23, A:B:B */
            unsigned v;
            if (pv_blk8(vm, blkoff, &v) != 0)
                return -1;
            if (v > 0x23u)
                v = 0x23u;
            if (pv_tbl_wdup(vm, PV_T2535 + 2u * v) != 0)
                return -1;
            break;
        }
        case DP4_PVM_LUTG: {            /* 0x3723: T257D[v], clamp 0x23, A:B:B */
            unsigned v;
            if (pv_blk8(vm, blkoff, &v) != 0)
                return -1;
            if (v > 0x23u)
                v = 0x23u;
            if (pv_tbl_wdup(vm, PV_T257D + 2u * v) != 0)
                return -1;
            break;
        }
        case DP4_PVM_LUT60: {           /* 0x35BD: u24 at T2F3C + 3*(v+0x60) */
            unsigned v, idx;
            if (pv_blk8(vm, blkoff, &v) != 0)
                return -1;
            idx = (v + 0x60u) & 0xFFu;
            if (pv_tbl24(vm, PV_T2F3C + 3u * idx) != 0)
                return -1;
            break;
        }
        case DP4_PVM_MIXB:              /* 0x3345: Volume/Mix, table 0x2883 */
            if (pv_volmix(vm, blkoff, PV_T2883) != 0)
                return -1;
            break;
        case DP4_PVM_MIXBP:             /* 0x3338: 0x3A with $FE-1 */
            if (pv_volmix(vm, blkoff - 1u, PV_T2883) != 0)
                return -1;
            break;
        case DP4_PVM_LUTBASE:           /* 0x36B3: script-base + 3*v u24 table */
            if (pv_op3c(vm, blkoff) != 0)
                return -1;
            break;
        case DP4_PVM_JMP: {             /* 0x3241: jump to $FC itself */
            unsigned target = (PV_OS_BASE + vm->cur) & 0xFFFFu;
            if (pv_native(vm, target, blkoff, idx,
                          PV_OS_BASE + opoff) < 0)
                return -1;
            return 0;                /* tail handler terminates the record */
        }
        case DP4_PVM_JMPI:              /* 0x3239: u16 at $FC is the target */
        case DP4_PVM_JMPI2: {           /* same handler, different opcode */
            unsigned target;
            if (pv_os16(vm, vm->cur, &target) != 0)
                return -1;
            if (pv_native(vm, target, blkoff, idx,
                          PV_OS_BASE + opoff) < 0)
                return -1;
            return 0;                /* $FC is not advanced */
        }
        case DP4_PVM_ACT: {             /* 0x3787: action-list branch */
            int rc = pv_action_branch(vm, blkoff,
                                      (PV_OS_BASE + vm->cur) & 0xFFFFu);
            if (rc < 0)
                return -1;
            return 0;
        }
        default: {
            unsigned handler = 0;
            (void)pv_uc16(vm, PV_HANDLER_TABLE + 2u * idx, &handler);
            return pv_fail(vm,
                           "program %d: unimplemented opcode 0x%02X "
                           "(handler 0x%04X) at CPU 0x%04X",
                           slot, idx, handler, (unsigned)(PV_OS_BASE + opoff));
        }
        }
    }

    return pv_fail(vm, "program %d: script at CPU 0x%04X did not terminate "
                   "within %d opcodes",
                   slot, (unsigned)(PV_OS_BASE + script_off), PV_MAX_SCRIPT);
}

int dp4_param_expand(const dp4_rom_t *rom, int program_slot,
                     const uint8_t block[DP4_BLOCK_LEN],
                     dp4_reg_write_t *out, int max, int *n_out,
                     char *err, size_t errlen)
{
    pv_t vm;
    unsigned desc, plist, count, desc_off, plist_off;
    unsigned k;

    if (n_out)
        *n_out = 0;
    if (err && errlen)
        err[0] = '\0';

    if (!rom || !rom->os || !rom->ucode) {
        set_err(err, errlen, "dp4_param_expand: ROM not loaded");
        return -1;
    }
    if (!block) {
        set_err(err, errlen, "dp4_param_expand: null parameter block");
        return -1;
    }
    if (!out && max > 0) {
        set_err(err, errlen, "dp4_param_expand: null output buffer");
        return -1;
    }
    if (max < 0) {
        set_err(err, errlen, "dp4_param_expand: negative output capacity");
        return -1;
    }
    if (program_slot < 0 || program_slot >= PV_PROGRAM_COUNT) {
        set_err(err, errlen, "program slot %d out of range 0..%d",
                program_slot, PV_PROGRAM_COUNT - 1);
        return -1;
    }
    if (rom->os_len < PV_DESC_TABLE + 2u * PV_PROGRAM_COUNT) {
        set_err(err, errlen, "OS image too short for the descriptor table");
        return -1;
    }

    memset(&vm, 0, sizeof vm);
    vm.os = rom->os;
    vm.os_len = rom->os_len;
    vm.uc = rom->ucode;
    vm.uc_len = rom->ucode_len;
    vm.slot = program_slot;
    vm.block = block;
    vm.out = out;
    vm.max = max;
    vm.err = err;
    vm.errlen = errlen;

    if (pv_os16(&vm, PV_DESC_TABLE + 2u * (unsigned)program_slot,
                &desc) != 0)
        return -1;
    if (desc < PV_OS_BASE) {
        return pv_fail(&vm, "program %d: descriptor 0x%04X is outside the OS",
                       program_slot, desc);
    }
    desc_off = desc - PV_OS_BASE;
    if (desc_off + 7u > rom->os_len)
        return pv_fail(&vm, "program %d: descriptor 0x%04X is past the OS "
                       "image", program_slot, desc);

    if (pv_os16(&vm, desc_off + 4u, &plist) != 0)
        return -1;
    count = (unsigned)rom->os[desc_off + 6u] + 1u;
    if (plist < PV_OS_BASE)
        return pv_fail(&vm, "program %d: parameter list 0x%04X is outside "
                       "the OS", program_slot, plist);
    plist_off = plist - PV_OS_BASE;
    if (plist_off + 2u * count > rom->os_len)
        return pv_fail(&vm, "program %d: parameter list 0x%04X (%u entries) "
                       "is past the OS image", program_slot, plist, count);

    for (k = 0; k < count; k++) {
        unsigned rec, rec_off, blkoff;

        if (pv_os16(&vm, plist_off + 2u * k, &rec) != 0)
            return -1;
        if (rec < PV_OS_BASE)
            return pv_fail(&vm, "program %d: record %u pointer 0x%04X is "
                           "outside the OS", program_slot, k + 1u, rec);
        rec_off = rec - PV_OS_BASE;
        if (rec_off + 9u > rom->os_len)
            return pv_fail(&vm, "program %d: record %u at 0x%04X is past "
                           "the OS image", program_slot, k + 1u, rec);

        if (pv_os16(&vm, rec_off + 4u, &blkoff) != 0)
            return -1;
        vm.blkoff = blkoff;
        vm.vp = (PV_BLOCK_BASE + blkoff) & 0xFFFFu;

        if (pv_run_record(&vm, rec_off + 8u, blkoff, program_slot) != 0) {
            if (n_out)
                *n_out = 0;
            return -1;
        }
    }

    if (n_out)
        *n_out = vm.n;
    return 0;
}
