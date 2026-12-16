/* program.c - generic DP/4 record image and preset loader.
 *
 * Everything here is driven by the firmware images and by the OS descriptor
 * table; nothing is specific to a particular DSP program.  The ground truth
 * for the record format is dp4/tools/extract/rom.py (parse_record,
 * parse_programs, parse_algorithms), and for the preset banks it is
 * dp4/tools/extract/params.py (scan_presets).
 *
 * Record layout (ES5510/ESP1, 48-bit instructions):
 *
 *   45 <len:16 BE>  payload[len]
 *   payload := 00 a b insn_count:16 LE
 *              ( 01 n first ( <gpr:24> <insn:6> )*n
 *              | 02 n first ( <insn:6> )*n
 *              | 03 n first ( <gpr:24> )*n
 *              | 04 n pad   ( <idx:8> <val:24> )*n
 *              )*
 *              ff
 *
 * Segments 01, 03 and 04 together are the record's load-time GPR block; the
 * loader exposes all of them through dp4_program_t.writes in ROM order.
 * (Segment 02 carries instructions only.)  A record that does not end with
 * 0xFF exactly at the declared payload end is rejected as truncated.
 *
 * Program slots come from the 62-entry descriptor pointer table in the OS
 * image (file 0x4ECB, CPU 0xCECB); names are 14 bytes each at 0x4F4B.  The
 * record is addressed through the descriptor's ucode pointer and bank:
 *
 *   record_offset = bank * 0x2000 + (ucode_ptr - 0x2000)
 *
 * Preset tables live at the start of an 8 KiB ucode bank and tile their
 * records without gaps: 1U (51 bytes), 2U (87) and 4U (158).  The scanner
 * only walks records from those bank bases, so a length byte that happens to
 * occur inside a display string is not mistaken for a preset.  The block's
 * first byte is the selected program slot for an active unit; 4U records may
 * carry 0x7F (or stale bytes) in unused unit blocks, so it is not used as a
 * record filter.  This mirrors scan_presets() in
 * dp4/tools/extract/params.py.
 */
#include "program.h"

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <strings.h>
#include <string.h>

#define DP4_OS_DESCRIPTOR_TABLE 0x4ECB   /* 62 x BE16, in DP4_V115_os.bin */
#define DP4_OS_NAME_TABLE       0x4F4B   /* 62 x 14 ASCII bytes            */
#define DP4_OS_PROGRAM_COUNT    62
#define DP4_OS_BASE             0x8000   /* OS is mapped at CPU 0x8000      */

#define DP4_ALGO_COUNT          50
#define DP4_ALGO_LEN            51       /* 1 + 16 name + 1 slot + 33 block */

#define DP4_RECORD_TAG          0x45
#define DP4_SEG_TERMINATOR      0xFF

/* The OS table loader selects ucode bank 8 (LDAA #$08; JSR $870C at 0xC948)
 * before reading the descriptor.  Its address space is the fixed 8 KiB
 * window at CPU 0x2000..0x3FFF, so the file offset is
 * bank * 0x2000 + (ptr - 0x2000). */
#define DP4_TABLE_BANK          8
#define DP4_WINDOW_BASE         0x2000
#define DP4_WINDOW_END          0x4000

/* ------------------------------------------------------------------------- */
/* small helpers                                                             */
/* ------------------------------------------------------------------------- */
static void set_err(char *err, size_t errlen, const char *fmt, ...)
{
    va_list ap;
    if (!err || errlen == 0)
        return;
    va_start(ap, fmt);
    vsnprintf(err, errlen, fmt, ap);
    va_end(ap);
}

static uint32_t be24(const uint8_t *p)
{
    return ((uint32_t)p[0] << 16) | ((uint32_t)p[1] << 8) | (uint32_t)p[2];
}

static uint32_t be16(const uint8_t *p)
{
    return ((uint32_t)p[0] << 8) | (uint32_t)p[1];
}

/* Bounded byte read: a truncated record reads as zero rather than past the
 * end of the ROM buffer.  Valid records never hit this. */
static uint8_t byte_at(const uint8_t *d, size_t len, size_t pos)
{
    return (pos < len) ? d[pos] : 0;
}

static int is_serial(uint8_t reg)
{
    return reg >= ES5510_SER0R && reg <= ES5510_SER3L;
}

/* Serial port left/right: SERxR is even (0xEA..0xF0), SERxL is odd. */
static int is_serial_left(uint8_t reg)
{
    return (reg & 1u) != 0;
}

static void port_add(uint8_t *list, int *n, int cap, uint8_t reg)
{
    int i;
    for (i = 0; i < *n; i++)
        if (list[i] == reg)
            return;
    if (*n < cap)
        list[(*n)++] = reg;
}

static void port_sort(uint8_t *list, int n)
{
    int i, j;
    for (i = 1; i < n; i++) {
        uint8_t v = list[i];
        for (j = i - 1; j >= 0 && list[j] > v; j--)
            list[j + 1] = list[j];
        list[j + 1] = v;
    }
}

static int file_exists(const char *path)
{
    FILE *f = fopen(path, "rb");
    if (!f)
        return 0;
    fclose(f);
    return 1;
}

static int read_file(const char *path, uint8_t **buf, size_t *len,
                     char *err, size_t errlen)
{
    FILE *f;
    long n;
    uint8_t *b;

    *buf = NULL;
    *len = 0;
    f = fopen(path, "rb");
    if (!f) {
        set_err(err, errlen, "cannot open %s", path);
        return -1;
    }
    if (fseek(f, 0, SEEK_END) != 0 || (n = ftell(f)) < 0 ||
        fseek(f, 0, SEEK_SET) != 0) {
        fclose(f);
        set_err(err, errlen, "cannot size %s", path);
        return -1;
    }
    b = (uint8_t *)malloc((size_t)n ? (size_t)n : 1);
    if (!b) {
        fclose(f);
        set_err(err, errlen, "out of memory reading %s", path);
        return -1;
    }
    if (n > 0 && fread(b, 1, (size_t)n, f) != (size_t)n) {
        free(b);
        fclose(f);
        set_err(err, errlen, "short read on %s", path);
        return -1;
    }
    fclose(f);
    *buf = b;
    *len = (size_t)n;
    return 0;
}

/* ------------------------------------------------------------------------- */
/* ROM loading                                                               */
/* ------------------------------------------------------------------------- */
static void rom_clear(dp4_rom_t *rom)
{
    rom->ucode = NULL;
    rom->ucode_len = 0;
    rom->os = NULL;
    rom->os_len = 0;
}

void dp4_rom_free(dp4_rom_t *rom)
{
    if (!rom)
        return;
    free(rom->ucode);
    free(rom->os);
    rom_clear(rom);
}

int dp4_rom_load(dp4_rom_t *rom, const char *dir, char *err, size_t errlen)
{
    static const char *const ucode_name = "DP4_V115_ucode.bin";
    static const char *const os_name = "DP4_V115_os.bin";
    static const char *const search[] = {".", "..", "../..", "../../.."};
    const char *env[3];
    char uc_path[1024], os_path[1024];
    int have_uc = 0, have_os = 0;
    size_t i;
    char cand[1024];

    if (!rom) {
        set_err(err, errlen, "dp4_rom_load: null rom");
        return -1;
    }
    rom_clear(rom);

    env[0] = getenv("DP4_ROM_DIR");
    env[1] = getenv("DP4_UCODE");
    env[2] = getenv("DP4_OS");

    /* 1. explicit directory, else DP4_ROM_DIR. */
    if (dir && *dir) {
        snprintf(uc_path, sizeof uc_path, "%s/%s", dir, ucode_name);
        snprintf(os_path, sizeof os_path, "%s/%s", dir, os_name);
        have_uc = have_os = 1;
    } else if (env[0] && *env[0]) {
        snprintf(uc_path, sizeof uc_path, "%s/%s", env[0], ucode_name);
        snprintf(os_path, sizeof os_path, "%s/%s", env[0], os_name);
        have_uc = have_os = 1;
    }

    /* 2. per-file environment overrides. */
    if (env[1] && *env[1]) {
        snprintf(uc_path, sizeof uc_path, "%s", env[1]);
        have_uc = 1;
    }
    if (env[2] && *env[2]) {
        snprintf(os_path, sizeof os_path, "%s", env[2]);
        have_os = 1;
    }

    /* 3. search the working directory and its parents. */
    if (!have_uc || !have_os) {
        for (i = 0; i < sizeof search / sizeof search[0]; i++) {
            if (!have_uc) {
                snprintf(cand, sizeof cand, "%s/%s", search[i], ucode_name);
                if (file_exists(cand)) {
                    snprintf(uc_path, sizeof uc_path, "%s", cand);
                    have_uc = 1;
                }
            }
            if (!have_os) {
                snprintf(cand, sizeof cand, "%s/%s", search[i], os_name);
                if (file_exists(cand)) {
                    snprintf(os_path, sizeof os_path, "%s", cand);
                    have_os = 1;
                }
            }
            if (have_uc && have_os)
                break;
        }
    }

    if (!have_uc) {
        set_err(err, errlen,
                "%s not found. Supply --rom-dir DIR or set DP4_ROM_DIR to a "
                "directory containing your DP4 ROM images (%s and %s). "
                "This repository does not include proprietary firmware ROMs.",
                ucode_name, ucode_name, os_name);
        return -1;
    }
    if (!have_os) {
        set_err(err, errlen,
                "%s not found. Supply --rom-dir DIR or set DP4_ROM_DIR to a "
                "directory containing your DP4 ROM images (%s and %s). "
                "This repository does not include proprietary firmware ROMs.",
                os_name, ucode_name, os_name);
        return -1;
    }

    if (!file_exists(uc_path)) {
        set_err(err, errlen,
                "%s not found. Supply --rom-dir DIR or set DP4_ROM_DIR to a "
                "directory containing your DP4 ROM images (%s and %s). "
                "This repository does not include proprietary firmware ROMs.",
                uc_path, ucode_name, os_name);
        return -1;
    }
    if (!file_exists(os_path)) {
        set_err(err, errlen,
                "%s not found. Supply --rom-dir DIR or set DP4_ROM_DIR to a "
                "directory containing your DP4 ROM images (%s and %s). "
                "This repository does not include proprietary firmware ROMs.",
                os_path, ucode_name, os_name);
        return -1;
    }
    if (read_file(uc_path, &rom->ucode, &rom->ucode_len, err, errlen) != 0)
        return -1;
    if (read_file(os_path, &rom->os, &rom->os_len, err, errlen) != 0) {
        dp4_rom_free(rom);
        return -1;
    }
    return 0;
}

/* ------------------------------------------------------------------------- */
/* record parsing (mirror of dp4/tools/extract/rom.py parse_record)         */
/* ------------------------------------------------------------------------- */
static int parse_record(dp4_program_t *p, const uint8_t *d, size_t len,
                        uint32_t off, char *err, size_t errlen)
{
    uint32_t declared;
    size_t start, end, x;
    int max_index = -1;
    int i, terminated;
    static const uint8_t zero_insn[6] = { 0, 0, 0, 0, 0, 0 };

    if ((size_t)off + 3 > len || d[off] != DP4_RECORD_TAG) {
        set_err(err, errlen, "slot %d: no record tag 0x45 at 0x%06X",
                p->slot, (unsigned)off);
        return -1;
    }
    declared = be16(d + off + 1);
    start = (size_t)off + 3;
    end = start + declared;
    if (end > len) {
        set_err(err, errlen,
                "slot %d: record 0x%06X declares %u bytes past end of ROM",
                p->slot, (unsigned)off, (unsigned)declared);
        return -1;
    }
    p->declared_len = (int)declared;

    x = start;
    if (x >= end || d[x] != 0x00) {
        set_err(err, errlen, "slot %d: record 0x%06X has no info header",
                p->slot, (unsigned)off);
        return -1;
    }
    /* 00 a b insn_count:16 LE -- the OS ignores this header. */
    x += 5;

    memset(p->code, 0, sizeof p->code);
    p->nwrites = 0;
    p->has_memsiz = p->has_dlength = p->has_abase = 0;
    p->has_bbase = p->has_dbase = p->has_sigreg = p->has_cmr = 0;
    p->memsiz = p->dlength = p->abase = p->bbase = 0;
    p->dbase = p->sigreg = p->cmr = 0;

    terminated = 0;
    while (x < end) {
        uint8_t t = d[x];

        if (t == 0x00) {                            /* stray info header */
            x += 5;
        } else if (t == 0x01) {                     /* gpr + instruction */
            int n = byte_at(d, end, x + 1);
            int first = byte_at(d, end, x + 2);
            for (i = 0; i < n; i++) {
                size_t o = x + 3 + 9 * (size_t)i;
                int idx = first + i;
                if (o + 9 > end) {
                    set_err(err, errlen,
                            "slot %d: segment 01 at 0x%06X runs past the "
                            "record end 0x%06X",
                            p->slot, (unsigned)x, (unsigned)end);
                    return -1;
                }
                if (idx >= DP4_MAX_INSTR) {
                    set_err(err, errlen,
                            "slot %d: instruction index %d exceeds %d",
                            p->slot, idx, DP4_MAX_INSTR);
                    return -1;
                }
                if (p->nwrites >= DP4_MAX_WRITES) {
                    set_err(err, errlen, "slot %d: too many register writes",
                            p->slot);
                    return -1;
                }
                /* The 24-bit value is the instruction's delay-RAM offset GPR;
                 * it is part of the record's load-time GPR block. */
                memcpy(p->code[idx], d + o + 3, 6);
                p->writes[p->nwrites].idx = (uint8_t)idx;
                p->writes[p->nwrites].val = be24(d + o);
                p->nwrites++;
                if (idx > max_index)
                    max_index = idx;
            }
            x += 3 + 9 * (size_t)n;
        } else if (t == 0x02) {                     /* instruction only */
            int n = byte_at(d, end, x + 1);
            int first = byte_at(d, end, x + 2);
            for (i = 0; i < n; i++) {
                size_t o = x + 3 + 6 * (size_t)i;
                int idx = first + i;
                if (o + 6 > end) {
                    set_err(err, errlen,
                            "slot %d: segment 02 at 0x%06X runs past the "
                            "record end 0x%06X",
                            p->slot, (unsigned)x, (unsigned)end);
                    return -1;
                }
                if (idx >= DP4_MAX_INSTR) {
                    set_err(err, errlen,
                            "slot %d: instruction index %d exceeds %d",
                            p->slot, idx, DP4_MAX_INSTR);
                    return -1;
                }
                memcpy(p->code[idx], d + o, 6);
                if (idx > max_index)
                    max_index = idx;
            }
            x += 3 + 6 * (size_t)n;
        } else if (t == 0x03) {                     /* gpr values */
            int n = byte_at(d, end, x + 1);
            int first = byte_at(d, end, x + 2);
            for (i = 0; i < n; i++) {
                size_t o = x + 3 + 3 * (size_t)i;
                if (o + 3 > end) {
                    set_err(err, errlen,
                            "slot %d: segment 03 at 0x%06X runs past the "
                            "record end 0x%06X",
                            p->slot, (unsigned)x, (unsigned)end);
                    return -1;
                }
                if (p->nwrites >= DP4_MAX_WRITES) {
                    set_err(err, errlen, "slot %d: too many register writes",
                            p->slot);
                    return -1;
                }
                p->writes[p->nwrites].idx = (uint8_t)(first + i);
                p->writes[p->nwrites].val = be24(d + o);
                p->nwrites++;
            }
            x += 3 + 3 * (size_t)n;
        } else if (t == 0x04) {                     /* sparse gpr writes */
            int n = byte_at(d, end, x + 1);
            for (i = 0; i < n; i++) {
                size_t o = x + 3 + 4 * (size_t)i;
                if (o + 4 > end) {
                    set_err(err, errlen,
                            "slot %d: segment 04 at 0x%06X runs past the "
                            "record end 0x%06X",
                            p->slot, (unsigned)x, (unsigned)end);
                    return -1;
                }
                if (p->nwrites >= DP4_MAX_WRITES) {
                    set_err(err, errlen, "slot %d: too many register writes",
                            p->slot);
                    return -1;
                }
                p->writes[p->nwrites].idx = d[o];
                p->writes[p->nwrites].val = be24(d + o + 1);
                p->nwrites++;
            }
            x += 3 + 4 * (size_t)n;
        } else if (t == DP4_SEG_TERMINATOR) {
            x += 1;
            terminated = 1;
            break;
        } else {
            break;                                  /* unknown segment byte */
        }
    }

    /* A record is only trusted when the 0xFF terminator is present and the
     * declared payload was consumed exactly.  Truncated records must not
     * read into whatever follows them in the ROM. */
    if (!terminated || x != end) {
        set_err(err, errlen,
                "slot %d: record 0x%06X is truncated (parsed to 0x%06X, "
                "declared end 0x%06X, 0xFF terminator %s)",
                p->slot, (unsigned)off, (unsigned)x, (unsigned)end,
                terminated ? "seen" : "missing");
        return -1;
    }

    p->parsed_len = (int)(x - start);
    p->ninstr = max_index + 1;

    /* Special-register values: later writes win, as in the extractor dict. */
    for (i = 0; i < p->nwrites; i++) {
        uint32_t v = p->writes[i].val;
        switch (p->writes[i].idx) {
        case ES5510_MEMSIZ:  p->has_memsiz = 1;  p->memsiz = v;  break;
        case ES5510_DLENGTH: p->has_dlength = 1; p->dlength = v; break;
        case ES5510_ABASE:   p->has_abase = 1;   p->abase = v;   break;
        case ES5510_BBASE:   p->has_bbase = 1;   p->bbase = v;   break;
        case ES5510_DBASE:   p->has_dbase = 1;   p->dbase = v;   break;
        case ES5510_SIGREG:  p->has_sigreg = 1;  p->sigreg = v;  break;
        case ES5510_CMR:     p->has_cmr = 1;     p->cmr = v;     break;
        default: break;
        }
    }

    /* Exactly one END (ALU op 0x0F); instruction holes read as zero. */
    p->end_index = -1;
    for (i = 0; i < p->ninstr; i++) {
        es5510_decoded_t f;
        const uint8_t *w = (i < DP4_MAX_INSTR) ? p->code[i] : zero_insn;
        es5510_decode_insn(w, &f);
        if (f.op == 0x0F) {
            if (p->end_index >= 0) {
                set_err(err, errlen,
                        "slot %d: more than one END (indices %d and %d)",
                        p->slot, p->end_index, i);
                return -1;
            }
            p->end_index = i;
        }
    }
    if (p->end_index < 0) {
        set_err(err, errlen, "slot %d: no END instruction", p->slot);
        return -1;
    }
    return 0;
}

/* ------------------------------------------------------------------------- */
/* port discovery                                                            */
/* ------------------------------------------------------------------------- */
static int is_mailbox_reg(uint8_t reg)
{
    return reg >= 0x80u && reg <= 0x83u;
}

/* Records that never reference SER0..SER3 use GPR mailboxes for host audio:
 * r80/r81 are written with the input samples and r82/r83 receive the outputs.
 * Programs 10 (Dual Delay), 23 (Flanger) and 25 (PitchShift-DDL) follow this
 * convention.  Require at least one such field reference before assigning it.
 */
static int uses_gpr_mailbox(const dp4_program_t *p)
{
    int i;
    for (i = 0; i < p->ninstr; i++) {
        es5510_decoded_t f;
        if (p->code[i][4] == 0x90u && p->code[i][5] == 0x40u)
            continue;                       /* pure NOP */
        es5510_decode_insn(p->code[i], &f);
        if (f.op == 0x0Fu)
            continue;
        if (is_mailbox_reg(f.a) || is_mailbox_reg(f.b) ||
            is_mailbox_reg(f.c) || is_mailbox_reg(f.d))
            return 1;
    }
    return 0;
}

/* Records that write the unit output mailbox r82/r83. */
static int writes_mailbox_output(const dp4_program_t *p)
{
    int i;
    for (i = 0; i < p->ninstr; i++) {
        es5510_decoded_t f;

        es5510_decode_insn(p->code[i], &f);
        if (f.op == 0x0Fu)
            continue;
        if ((f.alu_dst & ES5510_PATH_REG) &&
            (f.a == 0x82u || f.a == 0x83u))
            return 1;
        if ((f.mac_dst & ES5510_PATH_REG) &&
            (f.c == 0x82u || f.c == 0x83u))
            return 1;
    }
    return 0;
}

static void find_ports(dp4_program_t *p)
{
    int i;
    int serial_from_acc = 0;

    p->n_in = 0;
    p->n_out = 0;
    p->in_l = p->in_r = p->out_l = p->out_r = 0;

    for (i = 0; i < p->ninstr; i++) {
        es5510_decoded_t f;

        es5510_decode_insn(p->code[i], &f);
        if (f.op == 0x0F)                    /* END writes nothing */
            continue;

        /* Register destination paths: ALU -> A, MAC -> C. */
        if ((f.alu_dst & ES5510_PATH_REG) && is_serial(f.a)) {
            port_add(p->out_ports, &p->n_out, 8, f.a);
            if (f.b == ES5510_MAC || f.b == ES5510_MACL)
                serial_from_acc = 1;
        }
        if ((f.mac_dst & ES5510_PATH_REG) && is_serial(f.c))
            port_add(p->out_ports, &p->n_out, 8, f.c);

        /* Register source paths: ALU <- B always, A only for the two-operand
         * opcodes (op <= 0x7) where A is source+destination; MAC <- C/D. */
        if (f.alu_src & ES5510_PATH_REG) {
            if (f.op <= 0x7 && is_serial(f.a))
                port_add(p->in_ports, &p->n_in, 8, f.a);
            if (is_serial(f.b))
                port_add(p->in_ports, &p->n_in, 8, f.b);
        }
        if ((f.mac_src & ES5510_PATH_REG) &&
            (is_serial(f.c) || is_serial(f.d))) {
            if (is_serial(f.c))
                port_add(p->in_ports, &p->n_in, 8, f.c);
            if (is_serial(f.d))
                port_add(p->in_ports, &p->n_in, 8, f.d);
        }
    }

    port_sort(p->in_ports, p->n_in);
    port_sort(p->out_ports, p->n_out);

    for (i = 0; i < p->n_in; i++) {
        if (is_serial_left(p->in_ports[i])) {
            p->in_l = p->in_ports[i];
            break;
        }
    }
    for (i = 0; i < p->n_in; i++) {
        if (!is_serial_left(p->in_ports[i])) {
            p->in_r = p->in_ports[i];
            break;
        }
    }
    for (i = 0; i < p->n_out; i++) {
        if (is_serial_left(p->out_ports[i])) {
            p->out_l = p->out_ports[i];
            break;
        }
    }
    for (i = 0; i < p->n_out; i++) {
        if (!is_serial_left(p->out_ports[i])) {
            p->out_r = p->out_ports[i];
            break;
        }
    }

    /* Fallback: first / second sorted port. */
    if (!p->in_l && p->n_in > 0)
        p->in_l = p->in_ports[0];
    if (!p->in_r && p->n_in > 1)
        p->in_r = p->in_ports[1];
    if (!p->out_l && p->n_out > 0)
        p->out_l = p->out_ports[0];
    if (!p->out_r && p->n_out > 1)
        p->out_r = p->out_ports[1];

    /* No SER references at all: use the r80..r83 host mailbox. */
    if (p->n_in == 0 && p->n_out == 0 && uses_gpr_mailbox(p)) {
        port_add(p->in_ports, &p->n_in, 8, 0x80u);
        port_add(p->in_ports, &p->n_in, 8, 0x81u);
        port_add(p->out_ports, &p->n_out, 8, 0x82u);
        port_add(p->out_ports, &p->n_out, 8, 0x83u);
        p->in_l = 0x80u;
        p->in_r = 0x81u;
        p->out_l = 0x82u;
        p->out_r = 0x83u;
    }

    /* Some records write the serial link from the accumulator (MACH/MACL)
     * instead of copying the r82/r83 GPR mailbox: the pitch records 26, 37
     * and 48 emit (voice + dry)/sqrt(2) to SER2L/SER3R as the inter-unit
     * chain signal, while the unit's own output is the panned voice mix in
     * r82/r83.  When that construct is present and the record writes the
     * mailbox, the host output is r82/r83. */
    if (serial_from_acc && writes_mailbox_output(p)) {
        p->n_out = 0;
        port_add(p->out_ports, &p->n_out, 8, 0x82u);
        port_add(p->out_ports, &p->n_out, 8, 0x83u);
        p->out_l = 0x82u;
        p->out_r = 0x83u;
    }
}

/* ------------------------------------------------------------------------- */
/* descriptor -> record                                                      */
/* ------------------------------------------------------------------------- */
int dp4_program_load(const dp4_rom_t *rom, int slot, dp4_program_t *p,
                     char *err, size_t errlen)
{
    const uint8_t *osd;
    size_t name_off, page;
    uint32_t desc;
    int i, last;

    if (!rom || !rom->os || !rom->ucode) {
        set_err(err, errlen, "dp4_program_load: ROM not loaded");
        return -1;
    }
    if (!p) {
        set_err(err, errlen, "dp4_program_load: null program");
        return -1;
    }
    if (slot < 0 || slot >= DP4_OS_PROGRAM_COUNT) {
        set_err(err, errlen, "program slot %d out of range 0..%d",
                slot, DP4_OS_PROGRAM_COUNT - 1);
        return -1;
    }
    if (rom->os_len < DP4_OS_NAME_TABLE + 14u * DP4_OS_PROGRAM_COUNT) {
        set_err(err, errlen, "OS image too short for the program/name tables");
        return -1;
    }

    memset(p, 0, sizeof *p);
    p->slot = slot;
    osd = rom->os;

    desc = be16(osd + DP4_OS_DESCRIPTOR_TABLE + 2 * (size_t)slot);
    p->descriptor = (uint16_t)desc;

    /* 14 bytes, NUL/space padded; the extractor rstrips then strips. */
    name_off = DP4_OS_NAME_TABLE + 14u * (size_t)slot;
    {
        int first = 14;
        last = 0;
        for (i = 0; i < 14 && osd[name_off + (size_t)i]; i++) {
            if (osd[name_off + (size_t)i] != ' ') {
                if (first == 14)
                    first = i;
                last = i + 1;
            }
        }
        if (first >= last)
            first = last = 0;
        for (i = first; i < last && i - first < (int)sizeof p->name - 1; i++)
            p->name[i - first] = (char)osd[name_off + (size_t)i];
        p->name[i - first] = '\0';
    }

    page = (size_t)(desc - DP4_OS_BASE);
    if (desc < DP4_OS_BASE || page + 0x0C > rom->os_len) {
        set_err(err, errlen,
                "slot %d descriptor 0x%04X is outside the OS image",
                slot, (unsigned)desc);
        return -1;
    }
    p->param_table = (uint16_t)be16(osd + page + 4);
    p->ucode_ptr = (uint16_t)be16(osd + page + 7);
    p->bank = osd[page + 9];

    if (p->ucode_ptr < 0x2000 || p->ucode_ptr >= 0x4000 || p->bank > 0x0F) {
        set_err(err, errlen,
                "slot %d descriptor 0x%04X has no valid record pointer "
                "(ucode 0x%04X bank %u)",
                slot, (unsigned)desc, (unsigned)p->ucode_ptr,
                (unsigned)p->bank);
        return -1;
    }
    p->record_offset = (uint32_t)p->bank * 0x2000u +
                       (uint32_t)(p->ucode_ptr - 0x2000);

    if (parse_record(p, rom->ucode, rom->ucode_len, p->record_offset,
                     err, errlen) != 0)
        return -1;

    /* OS external-RAM lookup-table preload.  descriptor+0x0A points into the
     * bank-8 window at a record: u16 length_bytes, u16 dest, then the words.
     * The loader at 0xC938/0xC9DA streams them to ESP DRAM from dest upward
     * (and verifies by reading them back).  Programs with 0x0000 there read
     * no preloaded table. */
    {
        unsigned tptr = (unsigned)be16(osd + page + 0x0A);
        if (tptr != 0) {
            uint32_t toff = (uint32_t)DP4_TABLE_BANK * 0x2000u +
                            (uint32_t)(tptr - DP4_WINDOW_BASE);
            unsigned len;
            int w;

            if (tptr < DP4_WINDOW_BASE || tptr >= DP4_WINDOW_END) {
                set_err(err, errlen,
                        "slot %d descriptor 0x%04X table pointer 0x%04X is "
                        "outside the ucode window", slot, (unsigned)desc, tptr);
                return -1;
            }
            if ((size_t)toff + 4 > rom->ucode_len) {
                set_err(err, errlen,
                        "slot %d table descriptor 0x%04X is past the ucode "
                        "image", slot, tptr);
                return -1;
            }
            len = (unsigned)be16(rom->ucode + toff);
            if (len == 0 || (len & 1u) != 0 ||
                len > 2u * DP4_MAX_DRAM_INIT_WORDS ||
                (size_t)toff + 4 + len > rom->ucode_len) {
                set_err(err, errlen,
                        "slot %d table descriptor 0x%04X has invalid length "
                        "%u", slot, tptr, len);
                return -1;
            }
            p->dram_dest = (uint16_t)be16(rom->ucode + toff + 2);
            p->dram_words = (int)(len / 2u);
            if ((uint32_t)p->dram_dest + (uint32_t)p->dram_words > 0x10000u) {
                set_err(err, errlen,
                        "slot %d table 0x%04X at 0x%04X+%d wraps the ESP "
                        "address space", slot, tptr,
                        (unsigned)p->dram_dest, p->dram_words);
                return -1;
            }
            for (w = 0; w < p->dram_words; w++)
                p->dram_init[w] =
                    (uint16_t)be16(rom->ucode + toff + 4 + 2u * (size_t)w);
            p->has_dram_init = 1;
        }
    }

    find_ports(p);
    return 0;
}

/* ------------------------------------------------------------------------- */
/* factory (algorithm-table) block                                           */
/* ------------------------------------------------------------------------- */
int dp4_program_factory_block(const dp4_rom_t *rom, int slot,
                              uint8_t block[DP4_BLOCK_LEN],
                              char *err, size_t errlen)
{
    int i;

    if (!rom || !rom->ucode || !block) {
        set_err(err, errlen, "dp4_program_factory_block: ROM not loaded");
        return -1;
    }
    if (slot < 0 || slot >= DP4_OS_PROGRAM_COUNT) {
        set_err(err, errlen, "program slot %d out of range 0..%d",
                slot, DP4_OS_PROGRAM_COUNT - 1);
        return -1;
    }
    if (rom->ucode_len < (size_t)DP4_ALGO_COUNT * DP4_ALGO_LEN) {
        set_err(err, errlen, "ucode image too short for the algorithm table");
        return -1;
    }
    for (i = 0; i < DP4_ALGO_COUNT; i++) {
        const uint8_t *a = rom->ucode + (size_t)i * DP4_ALGO_LEN;
        if (a[17] != (uint8_t)slot)
            continue;
        block[0] = (uint8_t)slot;
        memcpy(block + 1, a + 18, DP4_BLOCK_LEN - 1);
        return 0;
    }
    set_err(err, errlen, "no algorithm-table entry selects program %d", slot);
    return -1;
}

/* ------------------------------------------------------------------------- */
/* presets (mirror of dp4/tools/extract/params.py scan_presets, 1U results)  */
/* ------------------------------------------------------------------------- */

/* Validate one length-prefixed preset record (1U/2U/4U) at d[i]. */
static int preset_record(const uint8_t *d, size_t n, size_t i,
                         size_t *end, int *units)
{
    uint8_t size;
    int k;

    if (i >= n) return 0;
    size = d[i];
    switch (size) {
    case 51:  *units = 1; break;
    case 87:  *units = 2; break;
    case 158: *units = 4; break;
    default:  return 0;
    }
    if (i + 17 > n) return 0;
    for (k = 0; k < 16; k++) {
        uint8_t c = d[i + 1 + (size_t)k];
        if (c < 32 || c >= 127) return 0;
    }
    *end = i + size;
    if (*end > n || *end <= i + 17) return 0;
    if (17 + 34 * (size_t)*units > size) return 0;
    return 1;
}

void dp4_preset_list_free(dp4_preset_t *p)
{
    free(p);
}

int dp4_preset_scan(const dp4_rom_t *rom, int slot, dp4_preset_t **out,
                    int *count, char *err, size_t errlen)
{
    const uint8_t *d;
    size_t n, base;
    dp4_preset_t *list = NULL;
    int used = 0, cap = 0;

    if (!out || !count) {
        set_err(err, errlen, "dp4_preset_scan: null output");
        return -1;
    }
    *out = NULL;
    *count = 0;
    if (!rom || !rom->ucode) {
        set_err(err, errlen, "dp4_preset_scan: ROM not loaded");
        return -1;
    }
    if (slot < 0 || slot >= DP4_OS_PROGRAM_COUNT)
        return 0;

    d = rom->ucode;
    n = rom->ucode_len;
    for (base = 0; base < n; base += 0x2000) {
        size_t i = base;

        while (i < n) {
            size_t end;
            int units, k;

            if (!preset_record(d, n, i, &end, &units))
                break;
            if (units != 1 || d[i + 17] != (uint8_t)slot) {
                i = end;                        /* other size or algorithm */
                continue;
            }

            if (used == cap) {
                int ncap = cap ? cap * 2 : 16;
                dp4_preset_t *nl = (dp4_preset_t *)realloc(
                    list, (size_t)ncap * sizeof *nl);
                if (!nl) {
                    free(list);
                    set_err(err, errlen, "out of memory while reading presets");
                    return -1;
                }
                list = nl;
                cap = ncap;
            }
            memset(&list[used], 0, sizeof list[used]);
            for (k = 0; k < 16 && d[i + 1 + (size_t)k]; k++)
                list[used].name[k] = (char)d[i + 1 + (size_t)k];
            list[used].name[16] = '\0';
            /* scan_presets() rstrips the decoded name. */
            for (k = (int)strlen(list[used].name) - 1; k >= 0; k--) {
                if (list[used].name[k] == ' ')
                    list[used].name[k] = '\0';
                else
                    break;
            }
            list[used].rom_offset = (uint32_t)i;
            memcpy(list[used].block, d + i + 17, DP4_BLOCK_LEN);
            used++;
            i = end;
        }
    }

    *out = list;
    *count = used;
    return 0;
}

int dp4_preset_find(const dp4_rom_t *rom, int slot, const char *name,
                    dp4_preset_t *out, char *err, size_t errlen)
{
    dp4_preset_t *list = NULL;
    int count = 0, i, found = 0;
    int by_offset = 0;
    uint32_t offset = 0;

    if (!name || !out) {
        set_err(err, errlen, "dp4_preset_find: null argument");
        return -1;
    }
    if (name[0] == '0' && (name[1] == 'x' || name[1] == 'X')) {
        char *endp = NULL;
        unsigned long v = strtoul(name, &endp, 16);
        if (endp && *endp == '\0') {
            by_offset = 1;
            offset = (uint32_t)v;
        }
    } else if (name[0] >= '0' && name[0] <= '9') {
        char *endp = NULL;
        unsigned long v = strtoul(name, &endp, 10);
        if (endp && *endp == '\0') {
            by_offset = 1;
            offset = (uint32_t)v;
        }
    }

    if (dp4_preset_scan(rom, slot, &list, &count, err, errlen) != 0)
        return -1;

    for (i = 0; i < count; i++) {
        int match;
        if (by_offset)
            match = (list[i].rom_offset == offset);
        else
            match = (strcasecmp(list[i].name, name) == 0);
        if (match) {
            *out = list[i];
            found = 1;
            break;
        }
    }
    dp4_preset_list_free(list);
    if (!found) {
        if (by_offset)
            set_err(err, errlen, "no preset for program %d at ROM offset 0x%05X",
                    slot, (unsigned)offset);
        else
            set_err(err, errlen, "no preset named \"%s\" for program %d",
                    name, slot);
        return -1;
    }
    return 0;
}
