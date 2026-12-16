/* dp4_types.h - neutral types shared by the DP/4 interpreter and library.
 *
 * Only the 34-byte Algorithm Parameter Block length, one ES5510 register write,
 * the parameter-table entry kinds and the parameter-script opcodes live here;
 * both the ROM-dependent interpreter (`dp4/ref/`) and the ROM-free native
 * library (`dp4/lib/`) use them.  Everything specific to the interpreter - the
 * firmware image and the ROM-derived parameter descriptors - lives in
 * `dp4/ref/rom.h` and `dp4/ref/param_desc.h`.
 */
#ifndef DP4_TYPES_H
#define DP4_TYPES_H

#include <stddef.h>
#include <stdint.h>

#define DP4_BLOCK_LEN 34

/* One ES5510 register write.  `idx` is 0x00..0xFF; values below 0xC0 are
 * GPRs, above are the ES5510 special registers and serial ports. */
typedef struct {
    uint8_t  idx;
    uint32_t val;      /* 24-bit, right-aligned */
} dp4_reg_write_t;

/* Parameter-table entry kinds.  Neutral (no interpreter dependency) so the
 * generated native engines and the registry can reference descriptors without
 * including program.h or frontend.h. */
enum {
    DP4_PARAM_PANEL = 0,   /* byte; panel_to_raw[panel - min_panel]        */
    DP4_PARAM_WORD16 = 1,  /* big-endian 16-bit; panel value == raw (ms)   */
    DP4_PARAM_TABLE = 2    /* byte index; raw_to_value[raw] (seconds)      */
};

/* V1.15 parameter-script opcodes; idx = opcode & DP4_PVM_OPMASK. */
typedef enum {
    DP4_PVM_END = 0x00,
    DP4_PVM_JMP = 0x01,
    DP4_PVM_JMPI = 0x02,
    DP4_PVM_NOP = 0x03,
    DP4_PVM_BTOQ = 0x04,
    DP4_PVM_TWINP = 0x05,
    DP4_PVM_TWINN = 0x06,
    DP4_PVM_TAPER = 0x07,
    DP4_PVM_GAINIDX = 0x08,
    DP4_PVM_SCPAIR = 0x09,
    DP4_PVM_PCPAIR = 0x0A,
    DP4_PVM_SCPAIRH = 0x0B,
    DP4_PVM_PROD2 = 0x0C,
    DP4_PVM_PROD2P = 0x0D,
    DP4_PVM_COMPL = 0x0E,
    DP4_PVM_ANTIQ = 0x0F,
    DP4_PVM_COND = 0x10,
    DP4_PVM_CONDP = 0x11,
    DP4_PVM_CLPAIR = 0x12,
    DP4_PVM_ANTI = 0x13,
    DP4_PVM_ANTIS = 0x14,
    DP4_PVM_DELAY = 0x15,
    DP4_PVM_SETW = 0x16,
    DP4_PVM_MIXA = 0x17,
    DP4_PVM_MIXAP = 0x18,
    DP4_PVM_MADD = 0x19,
    DP4_PVM_MULSH = 0x1A,
    DP4_PVM_JMPI2 = 0x1B,
    DP4_PVM_SLVL = 0x1C,
    DP4_PVM_NEG = 0x1D,
    DP4_PVM_INTA = 0x1E,
    DP4_PVM_INTB = 0x1F,
    DP4_PVM_LUTC = 0x20,
    DP4_PVM_SLVL2 = 0x21,
    DP4_PVM_LUTF2 = 0x22,
    DP4_PVM_LUTB1 = 0x23,
    DP4_PVM_LUTB2 = 0x24,
    DP4_PVM_LUTD = 0x25,
    DP4_PVM_LUTB3 = 0x26,
    DP4_PVM_QINTAP = 0x27,
    DP4_PVM_QINTA = 0x28,
    DP4_PVM_QINTBP = 0x29,
    DP4_PVM_QINTB = 0x2A,
    DP4_PVM_ACT = 0x2B,
    DP4_PVM_NOP2 = 0x2C,
    DP4_PVM_DELAY2 = 0x2D,
    DP4_PVM_LUTF = 0x2E,
    DP4_PVM_LUTA = 0x2F,
    DP4_PVM_MADD3 = 0x30,
    DP4_PVM_MADD3P = 0x31,
    DP4_PVM_DELAYF = 0x32,
    DP4_PVM_DELAYFP = 0x33,
    DP4_PVM_INTD = 0x34,
    DP4_PVM_INTE = 0x35,
    DP4_PVM_BOOL = 0x36,
    DP4_PVM_LUTE = 0x37,
    DP4_PVM_LUTG = 0x38,
    DP4_PVM_LUT60 = 0x39,
    DP4_PVM_MIXB = 0x3A,
    DP4_PVM_MIXBP = 0x3B,
    DP4_PVM_LUTBASE = 0x3C,
    DP4_PVM_OPMASK = 0x3F
} dp4_param_vm_op_t;

#endif /* DP4_TYPES_H */
