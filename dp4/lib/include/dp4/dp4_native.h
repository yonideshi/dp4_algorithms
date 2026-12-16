/* dp4_native.h - public, ROM-free DP/4 native DSP library API.
 *
 * One opaque handle owns one program's generated engine and its current
 * 34-byte Algorithm Parameter Block.  All entry points are C and carry
 * extern "C" guards.  The library does not read the firmware, does not expose
 * engine state, and runs at a fixed internal rate of 35700 Hz.
 *
 * Handles are independent.  A single handle is not thread-safe.
 *
 * Parameter indices address the visible algorithm parameters in the same
 * manual/panel order as the DP/4 UI; invisible descriptor records (mix and
 * volume no-ops) are applied by dp4_native_apply_block() but are never
 * returned by the parameter queries.  For alternative addressing, read
 * dp4_native_param_info.block_offset.
 *
 * Functions with an int result return 0 on success or a negative error code;
 * dp4_native_strerror() never returns NULL.
 */
#ifndef DP4_NATIVE_H
#define DP4_NATIVE_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define DP4_NATIVE_SAMPLE_RATE   35700
#define DP4_NATIVE_VERSION_MAJOR 2
#define DP4_NATIVE_VERSION_MINOR 2

typedef struct dp4_native_ctx dp4_native_ctx;

typedef enum {
    DP4_STATE_RECORD  = 1,   /* record writes only, no preset */
    DP4_STATE_FACTORY = 2    /* record writes + factory block */
} dp4_native_state_t;

typedef enum {
    DP4_NATIVE_UI_CONTINUOUS = 0,
    DP4_NATIVE_UI_STEPS      = 1,
    DP4_NATIVE_UI_ENUM       = 2
} dp4_native_ui_t;

/* One display step of a stepped/enum parameter.  `value` is the display value
 * in the parameter's unit, +INFINITY for the Inf step and NaN for an enum
 * (whose labels are presentation only).  `label` is the full display text: the
 * ROM step string plus the literal template suffix when present (for example
 * "1.1:1" or "Inf:1"); `raw` is the byte/word value written at the block
 * offset. */
typedef struct {
    double      value;
    const char *label;
    int         raw;
} dp4_native_param_step;

typedef struct {
    int program;
    const char *name;
    const char *slug;
    int available;              /* 1 for the 44 generated programs */
} dp4_native_program_info;

typedef struct {
    const char *name;
    int kind;                   /* 0 panel, 1 word16, 2 value table */
    int block_offset;           /* offset in the 34-byte block */
    int block_bytes;            /* 1 or 2 */
    int min_raw, max_raw;
    int min_panel, max_panel;   /* panel range; for kind 2 the step index range */
    const char *range_text;     /* e.g. "0.70..250.0 s" */
    /* display metadata */
    int ui;                     /* DP4_NATIVE_UI_* */
    const char *unit;           /* "Hz", "kHz", "dB", "s", "ms", NULL */
    double min_value, max_value;/* display range; max is the last finite value */
    double value_step;          /* continuous quantum (1 for dB/percent) */
    int step_count;             /* 0 for continuous */
    const dp4_native_param_step *steps; /* NULL for continuous */
    int inf_step;               /* index of the Inf step, -1 if none */
    const char *zero_label;     /* "Off" for 0=Off parameters, else NULL */
    int default_index;          /* stepped/enum index of the initial block */
} dp4_native_param_info;

/* catalogue: 62 entries, 44 available */
int  dp4_native_program_count(void);
const dp4_native_program_info *dp4_native_program_at(int index);
const dp4_native_program_info *dp4_native_program_find(int program);
const dp4_native_program_info *dp4_native_program_resolve(const char *text,
                                                          int *ambiguous);

/* create() starts in factory state when available, else record state */
dp4_native_ctx *dp4_native_create(int program);  /* NULL if unavailable */
void dp4_native_destroy(dp4_native_ctx *ctx);

/* Switch this handle to another available program and start it in factory
 * state (record state when the program has no factory block), exactly like
 * destroy() + create().  The existing engine allocation is reused in place
 * whenever possible; no allocation is needed for any available program after
 * create()/a successful switch.  On failure the handle is unchanged. */
int  dp4_native_set_program(dp4_native_ctx *ctx, int program);

/* full reset of registers, delay RAM and carried state.  Reinitializes the
 * existing engine allocation in place instead of freeing and allocating. */
int  dp4_native_reset(dp4_native_ctx *ctx, dp4_native_state_t state);

/* error text for negative return codes; never NULL */
const char *dp4_native_strerror(int code);

/* user-visible parameters only (modulation, mix, volume are hidden) */
int  dp4_native_param_count(const dp4_native_ctx *ctx);
const dp4_native_param_info *dp4_native_param_at(const dp4_native_ctx *ctx,
                                                 int index);
const dp4_native_param_info *dp4_native_param_find(const dp4_native_ctx *ctx,
                                                   const char *name);

int dp4_native_get_panel(const dp4_native_ctx *ctx, int index, double *value);
int dp4_native_get_raw(const dp4_native_ctx *ctx, int index, int *raw);

/* Display-step helpers (0/-1 for continuous or invalid indices).  The step
 * list is static and owned by the library; do not free it. */
int dp4_native_param_step_count(const dp4_native_ctx *ctx, int index);
const dp4_native_param_step *dp4_native_param_step_at(const dp4_native_ctx *ctx,
                                                      int index, int step);
int dp4_native_param_value_index(const dp4_native_ctx *ctx, int index,
                                 double value);
int dp4_native_set_panel(dp4_native_ctx *ctx, int index, double value);
int dp4_native_set_raw(dp4_native_ctx *ctx, int index, int raw);

/* full preset semantics: every emitted descriptor, in record order,
 * including the invisible mix/volume no-ops. Does not reset state. */
int dp4_native_apply_block(dp4_native_ctx *ctx, const uint8_t block[34]);
int dp4_native_get_block(const dp4_native_ctx *ctx, uint8_t block[34]);

/* planar float, [-1, +1], 35700 Hz */
void dp4_native_process(dp4_native_ctx *ctx,
                        const float *in_l, const float *in_r,
                        float *out_l, float *out_r, size_t frames);

#ifdef DP4_NATIVE_DEBUG
/* Debug-only introspection used by the CLI's --dump-gprs.  These read the
 * embedded generated data; they never touch the ROM. */
typedef struct {
    int gpr;
    uint32_t value;
} dp4_native_gpr_write;

int dp4_native_get_gprs(const dp4_native_ctx *ctx,
                        uint32_t *words, uint8_t *held);

/* Record (slot, bank and load-time write list) metadata from the registry. */
int dp4_native_record_info(int program, int *bank, unsigned *offset,
                           int *instructions);
int dp4_native_record_writes(int program, dp4_native_gpr_write *out, int max);

/* Expand one 34-byte block through the program's emitted descriptor table,
 * in record order, exactly like apply_block() but without touching a handle. */
int dp4_native_block_writes(const dp4_native_ctx *ctx, const uint8_t block[34],
                            dp4_native_gpr_write *out, int max);
#endif

#ifdef __cplusplus
}
#endif
#endif /* DP4_NATIVE_H */
