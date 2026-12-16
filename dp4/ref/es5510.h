/* es5510.h - Ensoniq ES5510 (ESP) DSP core, 24-bit fixed point.
 *
 * Behaviour follows the ENSONIQ ES5510 "ESP" Specification Rev 2.4 and the
 * V1.15 firmware records.
 *
 * The core is deliberately small and dependency-free: 64K x 16-bit delay
 * RAM, 160 instructions, 256 GPRs, the four serial ports, and the
 * ALU/MAC/DOL pipeline.
 */
#ifndef ES5510_H
#define ES5510_H

#include <stdint.h>

#define ES5510_DRAM_WORDS   65536
#define ES5510_INSTR_WORDS  160
#define ES5510_GPRS         192   /* 0x00..0xBF; 0xC0..0xFF are SPRs */

#define ES5510_SER0R 0xEA
#define ES5510_SER0L 0xEB
#define ES5510_SER1R 0xEC
#define ES5510_SER1L 0xED
#define ES5510_SER2R 0xEE
#define ES5510_SER2L 0xEF
#define ES5510_SER3R 0xF0
#define ES5510_SER3L 0xF1
#define ES5510_MACL  0xF2
#define ES5510_MAC   0xF3
#define ES5510_MEMSIZ 0xF4
#define ES5510_DLENGTH 0xF5
#define ES5510_ABASE 0xF6
#define ES5510_BBASE 0xF7
#define ES5510_DBASE 0xF8
#define ES5510_SIGREG 0xF9
#define ES5510_CCR   0xFA
#define ES5510_CMR   0xFB
#define ES5510_ZERO  0xFF

/* Operand-path selectors, as encoded by the instruction's select field. */
#define ES5510_PATH_REG   1
#define ES5510_PATH_DELAY 2
#define ES5510_PATH_BOTH  3
#define ES5510_REG_ZERO   0xFF

enum { ES5510_RAM_READ = 0, ES5510_RAM_WRITE = 1, ES5510_RAM_DUMP = 2 };

/* Decoded instruction fields.  `a..d` are the four register/address bytes,
 * `op` the ALU opcode, `rc` the RAM-control field and `skip` the skip bit. */
typedef struct {
    uint8_t a, b, c, d;
    uint8_t op, sel, rc, skip;
    uint8_t alu_src, alu_dst, mac_src, mac_dst;  /* ES5510_PATH_* masks */
} es5510_decoded_t;

void es5510_decode_insn(const uint8_t insn[6], es5510_decoded_t *out);

typedef struct {
    int cycle;          /* ES5510_RAM_* */
    int io;
    int kind;           /* 0 delay, 1 table A, 2 table B, 3 io */
    uint32_t address;
} es5510_ram_t;

typedef struct {
    uint8_t a_reg, b_reg, op, src, dst;
    uint32_t a_value, b_value, result;
    int write_result, update_ccr;
} es5510_alu_t;

typedef struct {
    uint8_t c_reg, d_reg, src, dst;
    uint32_t c_value, d_value;
    uint64_t result;            /* guard-extended accumulator value */
    int accumulate, write_result;
    int64_t product;
} es5510_mul_t;

typedef struct {
    uint32_t gpr[ES5510_GPRS];
    uint8_t  instr[ES5510_INSTR_WORDS][6];
    uint16_t dram[ES5510_DRAM_WORDS];
    uint16_t ser[8];

    int64_t  machl;             /* unsaturated MAC with two guard bits */
    int      mac_overflow;      /* current value outside signed 48-bit range */

    uint32_t memsiz, memmask, dlength, abase, bbase, dbase, sigreg;
    int      memshift, memincrement, mulshift;

    uint8_t  ccr, cmr;
    uint16_t dil;
    uint16_t dol[2];
    int      dol_count;
    uint16_t dol_last;          /* last word written into the DOL FIFO:
                                 * an empty-FIFO RAM write stores this. */

    es5510_alu_t alu;
    es5510_mul_t mul;
    es5510_ram_t ram, ram_p, ram_pp;

    int pc;
    int program_end;            /* index of the END instruction */
    int halted;
} es5510_t;

void es5510_init(es5510_t *e);
void es5510_reset(es5510_t *e);

uint32_t es5510_read_reg(es5510_t *e, uint8_t reg);
void     es5510_write_reg(es5510_t *e, uint8_t reg, uint32_t value);

void es5510_execute_one(es5510_t *e);
/* Execute instructions from PC 0 until the next END, then reset PC to 0. */
int  es5510_run_sample(es5510_t *e, int max_instructions);

void es5510_load_code(es5510_t *e, const uint8_t *code, int n_instructions);

#endif
