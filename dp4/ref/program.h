#ifndef DP4_PROGRAM_H
#define DP4_PROGRAM_H
#include "dp4_types.h"
#include "es5510.h"
#include "rom.h"

#define DP4_MAX_PROGRAMS 62
#define DP4_MAX_INSTR 160
#define DP4_MAX_WRITES 256
/* Largest OS external-RAM table currently in V1.15 (programs 17/20/36/41/42/
 * 45/50): 770 words / 1540 bytes. */
#define DP4_MAX_DRAM_INIT_WORDS 770

typedef struct {
    int slot;
    char name[24];
    uint16_t descriptor, param_table, ucode_ptr;
    uint8_t bank;
    uint32_t record_offset;
    int declared_len, parsed_len, ninstr, end_index;
    uint8_t code[DP4_MAX_INSTR][6];
    int nwrites;
    dp4_reg_write_t writes[DP4_MAX_WRITES];   /* 01/03/04 block, ROM order */
    int has_memsiz, has_dlength, has_abase, has_bbase, has_dbase, has_sigreg, has_cmr;
    uint32_t memsiz, dlength, abase, bbase, dbase, sigreg, cmr;
    uint8_t in_l, in_r, out_l, out_r;          /* 0 if absent */
    uint8_t in_ports[8];  int n_in;
    uint8_t out_ports[8]; int n_out;

    /* OS external-RAM lookup-table preload.  The V1.15 loader at CPU 0xC938
     * follows descriptor+0x0A to a bank-8 record:
     *     u16 length_bytes; u16 dest_word_address; <length_bytes of BE words>
     * and streams the words to ESP DRAM starting at dest.  Zero/absent for
     * programs that do not read a preloaded table. */
    int has_dram_init;
    uint16_t dram_dest;
    int dram_words;
    uint16_t dram_init[DP4_MAX_DRAM_INIT_WORDS];
} dp4_program_t;

typedef struct {
    char name[20];
    uint32_t rom_offset;
    uint8_t block[DP4_BLOCK_LEN];
} dp4_preset_t;

int dp4_rom_load(dp4_rom_t *rom, const char *dir, char *err, size_t errlen);
void dp4_rom_free(dp4_rom_t *rom);
int dp4_program_load(const dp4_rom_t *rom, int slot, dp4_program_t *p,
                     char *err, size_t errlen);
int dp4_program_factory_block(const dp4_rom_t *rom, int slot,
                              uint8_t block[DP4_BLOCK_LEN],
                              char *err, size_t errlen);
int dp4_preset_scan(const dp4_rom_t *rom, int slot, dp4_preset_t **out,
                    int *count, char *err, size_t errlen);
int dp4_preset_find(const dp4_rom_t *rom, int slot, const char *name,
                    dp4_preset_t *out, char *err, size_t errlen);
void dp4_preset_list_free(dp4_preset_t *p);
#endif
