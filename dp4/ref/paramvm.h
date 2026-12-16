#ifndef DP4_PARAMVM_H
#define DP4_PARAMVM_H
#include "dp4_types.h"
#include "rom.h"

/* Expand one 34-byte Algorithm Parameter Block through the V1.15 parameter
 * bytecode for program slot `program_slot` (0..61).  Writes are appended to
 * `out` in the exact order the OS issues them.  Returns 0 on success and sets
 * *n_out; returns -1 on error with a message in err. */
int dp4_param_expand(const dp4_rom_t *rom, int program_slot,
                     const uint8_t block[DP4_BLOCK_LEN],
                     dp4_reg_write_t *out, int max, int *n_out,
                     char *err, size_t errlen);
#endif
