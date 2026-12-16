/* rom.h - the two V1.15 firmware images, loaded once and shared read-only.
 *
 * Interpreter-only: nothing under dp4/lib/ or a generated native engine may
 * include this header (enforced by `make -C dp4 check-separation`).
 */
#ifndef DP4_ROM_H
#define DP4_ROM_H

#include <stddef.h>
#include <stdint.h>

typedef struct {
    uint8_t *ucode;
    size_t   ucode_len;
    uint8_t *os;
    size_t   os_len;
} dp4_rom_t;

#endif /* DP4_ROM_H */
