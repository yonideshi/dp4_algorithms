/* dp4_native_presets.h - optional, data-only DP/4 factory preset bank.
 *
 * The preset bank is generated from V1.15 1U preset data and is kept
 * out of libdp4native.a/.so.  Hosts that want the factory presets link
 * libdp4native_presets.a and use this read-only table together with
 * dp4_native_apply_block():
 *
 *     const dp4_native_preset *p = dp4_native_preset_find(program, name);
 *     dp4_native_reset(ctx, DP4_STATE_RECORD);
 *     dp4_native_apply_block(ctx, p->block);
 *
 * Every block is exactly 34 bytes, belongs to the program in ``program`` and
 * is immutable: the table is static read-only data and must never be freed or
 * modified.
 */
#ifndef DP4_NATIVE_PRESETS_H
#define DP4_NATIVE_PRESETS_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    int program;                /* DP/4 program/algorithm slot */
    const char *name;           /* ROM preset name, ASCII */
    const uint8_t *block;       /* read-only 34-byte parameter block */
    int rom_offset;             /* source record offset in the ucode bank */
} dp4_native_preset;

/* Number of presets in the generated bank. */
int dp4_native_preset_count(void);

/* Random access by index; NULL when out of range. */
const dp4_native_preset *dp4_native_preset_at(int index);

/* Program + case-insensitive ASCII name lookup; NULL when not found. */
const dp4_native_preset *dp4_native_preset_find(int program,
                                                const char *name);

#ifdef __cplusplus
}
#endif
#endif /* DP4_NATIVE_PRESETS_H */
