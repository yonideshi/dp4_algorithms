/* dp4_native.c - public handle API over the generated native registry.
 *
 * The library owns one engine instance per handle and keeps the current
 * 34-byte algorithm parameter block in the handle.  All register writes come
 * from generated parameter-script tables; no ROM, interpreter code or
 * interpreter type is referenced here.
 */
#include "dp4/dp4_native.h"

#include <stdlib.h>
#include <string.h>

#include "native_paramvm.h"
#include "native_registry.h"

#define DP4_NATIVE_MAX_WRITES 512
/* A visible parameter owns at least one byte of the 34-byte block, so the
 * block length is a format-derived upper bound for the parameter view. */
#define DP4_NATIVE_MAX_VISIBLE DP4_BLOCK_LEN

enum {
    DP4_NATIVE_OK = 0,
    DP4_NATIVE_ERR_ARG = -1,
    DP4_NATIVE_ERR_PROGRAM = -2,
    DP4_NATIVE_ERR_UNAVAILABLE = -3,
    DP4_NATIVE_ERR_NOMEM = -4,
    DP4_NATIVE_ERR_STATE = -5,
    DP4_NATIVE_ERR_PARAM = -6,
    DP4_NATIVE_ERR_BLOCK = -7,
    DP4_NATIVE_ERR_EXPAND = -8,
    DP4_NATIVE_ERR_UNSUPPORTED = -9
};

struct dp4_native_ctx {
    const dp4_native_program_t *program;
    void *engine;
    size_t engine_capacity;
    uint8_t block[DP4_BLOCK_LEN];
    int nparams;
    const dp4_native_param_desc_t *visible[DP4_NATIVE_MAX_VISIBLE];
    dp4_native_param_info info[DP4_NATIVE_MAX_VISIBLE];
};

/* ------------------------------------------------------------------------- */
/* catalogue                                                                 */
/* ------------------------------------------------------------------------- */

int dp4_native_program_count(void)
{
    return dp4_native_registry_count();
}

const dp4_native_program_info *dp4_native_program_at(int index)
{
    if (index < 0 || index >= dp4_native_registry_count()) return NULL;
    return &dp4_native_registry_program_infos[index];
}

const dp4_native_program_info *dp4_native_program_find(int program)
{
    int i;

    for (i = 0; i < dp4_native_registry_count(); i++)
        if (dp4_native_registry_program_infos[i].program == program)
            return &dp4_native_registry_program_infos[i];
    return NULL;
}

const dp4_native_program_info *dp4_native_program_resolve(const char *text,
                                                          int *ambiguous)
{
    const dp4_native_program_t *entry;
    int local = 0;

    if (ambiguous) *ambiguous = 0;
    entry = dp4_native_registry_resolve(text, &local);
    if (ambiguous) *ambiguous = local;
    if (!entry) return NULL;
    return dp4_native_program_find(entry->program);
}

/* ------------------------------------------------------------------------- */
/* errors                                                                    */
/* ------------------------------------------------------------------------- */

const char *dp4_native_strerror(int code)
{
    switch (code) {
    case DP4_NATIVE_OK:            return "ok";
    case DP4_NATIVE_ERR_ARG:       return "invalid argument";
    case DP4_NATIVE_ERR_PROGRAM:   return "unknown program";
    case DP4_NATIVE_ERR_UNAVAILABLE: return "program has no native engine";
    case DP4_NATIVE_ERR_NOMEM:     return "out of memory";
    case DP4_NATIVE_ERR_STATE:     return "invalid state code";
    case DP4_NATIVE_ERR_PARAM:     return "invalid parameter";
    case DP4_NATIVE_ERR_BLOCK:     return "invalid parameter block";
    case DP4_NATIVE_ERR_EXPAND:    return "parameter block expansion overflow";
    case DP4_NATIVE_ERR_UNSUPPORTED: return "operation not supported";
    default:                       return "unknown error";
    }
}

/* ------------------------------------------------------------------------- */
/* parameter view                                                            */
/* ------------------------------------------------------------------------- */

/* Read-only check that the visible adapters form a dense 0..n-1 view that
 * fits the fixed storage.  A failure here leaves the handle untouched. */
static int check_param_view(const dp4_native_program_t *p, int *nparams_out)
{
    uint8_t seen[DP4_NATIVE_MAX_VISIBLE] = {0};
    int i, n = 0;

    if (!p->adapter_params || p->n_adapter_params <= 0) {
        *nparams_out = 0;
        return DP4_NATIVE_OK;
    }
    for (i = 0; i < p->n_adapter_params; i++) {
        const dp4_native_param_desc_t *d = &p->adapter_params[i];

        if (!d->visible) continue;
        if (d->index < 0 || d->index >= DP4_NATIVE_MAX_VISIBLE)
            return DP4_NATIVE_ERR_PARAM;
        if (seen[d->index])
            return DP4_NATIVE_ERR_PARAM;
        seen[d->index] = 1;
        n++;
    }
    for (i = 0; i < n; i++)
        if (!seen[i]) return DP4_NATIVE_ERR_PARAM;
    *nparams_out = n;
    return DP4_NATIVE_OK;
}

/* Fill the fixed view.  Only call after check_param_view() succeeded; this
 * function cannot fail and allocates nothing. */
static void fill_param_view(dp4_native_ctx *ctx)
{
    const dp4_native_program_t *p = ctx->program;
    int i;

    for (i = 0; i < p->n_adapter_params; i++) {
        const dp4_native_param_desc_t *d = &p->adapter_params[i];
        dp4_native_param_info *entry;

        if (!d->visible) continue;
        ctx->visible[d->index] = d;
        entry = &ctx->info[d->index];
        entry->name = d->name ? d->name : "";
        entry->kind = (int)d->kind;
        entry->block_offset = (int)d->off;
        entry->block_bytes = (int)d->nbytes;
        entry->min_raw = d->min_raw;
        entry->max_raw = d->max_raw;
        entry->min_panel = d->min_panel;
        entry->max_panel = d->max_panel;
        entry->range_text = d->range_text ? d->range_text : "";
        entry->ui = d->ui;
        entry->unit = d->unit;
        entry->min_value = d->min_value;
        entry->max_value = d->max_value;
        entry->value_step = d->value_step;
        entry->step_count = d->step_count;
        entry->steps = d->steps;
        entry->inf_step = d->inf_step;
        entry->zero_label = d->zero_label;
        entry->default_index = d->default_index;
    }
}

static int build_param_view(dp4_native_ctx *ctx)
{
    int n, rc = check_param_view(ctx->program, &n);

    if (rc != DP4_NATIVE_OK) return rc;
    fill_param_view(ctx);
    ctx->nparams = n;
    return DP4_NATIVE_OK;
}

/* ------------------------------------------------------------------------- */
/* lifecycle                                                                 */
/* ------------------------------------------------------------------------- */

static int apply_expanded(dp4_native_ctx *ctx)
{
    dp4_reg_write_t writes[DP4_NATIVE_MAX_WRITES];
    int n;

    if (!ctx->program->adapter_params || ctx->program->n_adapter_params <= 0)
        return DP4_NATIVE_OK;
    n = dp4_native_vm_expand(ctx->program->adapter_params,
                             ctx->program->n_adapter_params,
                             ctx->block, writes, DP4_NATIVE_MAX_WRITES);
    if (n < 0) return DP4_NATIVE_ERR_EXPAND;
    if (n > 0)
        ctx->program->engine_apply_live(ctx->engine, writes, n);
    return DP4_NATIVE_OK;
}

void dp4_native_destroy(dp4_native_ctx *ctx)
{
    if (!ctx) return;
    if (ctx->engine && ctx->program && ctx->program->engine_free)
        ctx->program->engine_free(ctx->engine);
    free(ctx);
}

/* Largest engine state in the generated registry.  Handles allocate this once
 * so switching programs can reinitialize the same buffer in place. */
static size_t max_engine_state_size(void)
{
    size_t max = 0;
    int i, n = dp4_native_registry_count();

    for (i = 0; i < n; i++) {
        const dp4_native_program_t *entry = dp4_native_registry_at(i);

        if (entry && entry->status == DP4_NATIVE_AVAILABLE &&
            entry->state_size > max)
            max = entry->state_size;
    }
    return max;
}

static int ensure_engine_capacity(dp4_native_ctx *ctx, size_t need)
{
    size_t capacity;
    void *engine;

    if (ctx->engine && ctx->engine_capacity >= need) return DP4_NATIVE_OK;
    capacity = max_engine_state_size();
    if (capacity < need) capacity = need;
    if (capacity == 0) return DP4_NATIVE_ERR_NOMEM;
    engine = calloc(1, capacity);
    if (!engine) return DP4_NATIVE_ERR_NOMEM;
    if (ctx->engine && ctx->program && ctx->program->engine_free)
        ctx->program->engine_free(ctx->engine);
    ctx->engine = engine;
    ctx->engine_capacity = capacity;
    return DP4_NATIVE_OK;
}

int dp4_native_reset(dp4_native_ctx *ctx, dp4_native_state_t state)
{
    if (!ctx || !ctx->program) return DP4_NATIVE_ERR_ARG;
    if (state != DP4_STATE_RECORD && state != DP4_STATE_FACTORY)
        return DP4_NATIVE_ERR_STATE;
    if (!ctx->program->engine_init) return DP4_NATIVE_ERR_UNAVAILABLE;

    if (ensure_engine_capacity(ctx, ctx->program->state_size)
        != DP4_NATIVE_OK)
        return DP4_NATIVE_ERR_NOMEM;
    if (ctx->program->engine_reset) {
        ctx->program->engine_reset(ctx->engine);
    } else {
        if (ctx->program->engine_free)
            ctx->program->engine_free(ctx->engine);
        ctx->engine = ctx->program->engine_init();
        ctx->engine_capacity = ctx->program->state_size;
        if (!ctx->engine) {
            ctx->engine_capacity = 0;
            return DP4_NATIVE_ERR_NOMEM;
        }
    }

    memset(ctx->block, 0, sizeof ctx->block);
    if (state == DP4_STATE_FACTORY && ctx->program->has_factory &&
        ctx->program->factory_block) {
        memcpy(ctx->block, ctx->program->factory_block, sizeof ctx->block);
        return apply_expanded(ctx);
    }
    return DP4_NATIVE_OK;
}

int dp4_native_set_program(dp4_native_ctx *ctx, int program)
{
    const dp4_native_program_t *entry;
    int nparams, rc;

    if (!ctx) return DP4_NATIVE_ERR_ARG;
    entry = dp4_native_registry_find_program(program);
    if (!entry) return DP4_NATIVE_ERR_PROGRAM;
    if (entry->status != DP4_NATIVE_AVAILABLE || !entry->engine_init ||
        !entry->engine_process)
        return DP4_NATIVE_ERR_UNAVAILABLE;

    /* Validate the new view and secure the engine buffer before touching the
     * live handle, so every failure path leaves it unchanged. */
    rc = check_param_view(entry, &nparams);
    if (rc != DP4_NATIVE_OK) return rc;
    rc = ensure_engine_capacity(ctx, entry->state_size);
    if (rc != DP4_NATIVE_OK) return rc;

    ctx->program = entry;
    fill_param_view(ctx);
    ctx->nparams = nparams;
    return dp4_native_reset(ctx, entry->has_factory
                                   ? DP4_STATE_FACTORY : DP4_STATE_RECORD);
}

dp4_native_ctx *dp4_native_create(int program)
{
    const dp4_native_program_t *entry;
    dp4_native_ctx *ctx;
    int rc;

    entry = dp4_native_registry_find_program(program);
    if (!entry) return NULL;
    if (entry->status != DP4_NATIVE_AVAILABLE || !entry->engine_init ||
        !entry->engine_process)
        return NULL;

    ctx = (dp4_native_ctx *)calloc(1, sizeof *ctx);
    if (!ctx) return NULL;
    ctx->program = entry;
    rc = ensure_engine_capacity(ctx, entry->state_size);
    if (rc == DP4_NATIVE_OK)
        rc = build_param_view(ctx);
    if (rc == DP4_NATIVE_OK)
        rc = dp4_native_reset(ctx, entry->has_factory
                                   ? DP4_STATE_FACTORY : DP4_STATE_RECORD);
    if (rc != DP4_NATIVE_OK) {
        dp4_native_destroy(ctx);
        return NULL;
    }
    return ctx;
}

/* ------------------------------------------------------------------------- */
/* parameters                                                                */
/* ------------------------------------------------------------------------- */

int dp4_native_param_count(const dp4_native_ctx *ctx)
{
    return ctx ? ctx->nparams : 0;
}

const dp4_native_param_info *dp4_native_param_at(const dp4_native_ctx *ctx,
                                                 int index)
{
    if (!ctx || index < 0 || index >= ctx->nparams) return NULL;
    return &ctx->info[index];
}

const dp4_native_param_info *dp4_native_param_find(const dp4_native_ctx *ctx,
                                                   const char *name)
{
    int i;

    if (!ctx || !name) return NULL;
    for (i = 0; i < ctx->nparams; i++)
        if (ctx->info[i].name && strcmp(ctx->info[i].name, name) == 0)
            return &ctx->info[i];
    return NULL;
}

static const dp4_native_param_desc_t *param_desc(const dp4_native_ctx *ctx,
                                                 int index)
{
    if (!ctx || index < 0 || index >= ctx->nparams) return NULL;
    return ctx->visible[index];
}

static int raw_of(const dp4_native_param_desc_t *d, const uint8_t *block)
{
    int raw;

    if (!d || !block || d->off >= DP4_BLOCK_LEN) return 0;
    if (d->nbytes == 2) {
        if (d->off + 1u >= DP4_BLOCK_LEN) return 0;
        raw = ((int)block[d->off] << 8) | block[d->off + 1u];
    } else {
        raw = block[d->off];
    }
    return raw;
}

int dp4_native_get_raw(const dp4_native_ctx *ctx, int index, int *raw)
{
    const dp4_native_param_desc_t *d = param_desc(ctx, index);

    if (!d || !raw) return DP4_NATIVE_ERR_ARG;
    *raw = raw_of(d, ctx->block);
    return DP4_NATIVE_OK;
}

int dp4_native_param_step_count(const dp4_native_ctx *ctx, int index)
{
    const dp4_native_param_desc_t *d = param_desc(ctx, index);

    return (d && d->steps) ? d->step_count : 0;
}

const dp4_native_param_step *dp4_native_param_step_at(const dp4_native_ctx *ctx,
                                                      int index, int step)
{
    const dp4_native_param_desc_t *d = param_desc(ctx, index);

    if (!d || !d->steps || step < 0 || step >= d->step_count) return NULL;
    return &d->steps[step];
}

int dp4_native_param_value_index(const dp4_native_ctx *ctx, int index,
                                 double value)
{
    const dp4_native_param_desc_t *d = param_desc(ctx, index);

    if (!d) return -1;
    return dp4_native_vm_value_index(d, value);
}

int dp4_native_get_panel(const dp4_native_ctx *ctx, int index, double *value)
{
    const dp4_native_param_desc_t *d = param_desc(ctx, index);
    int raw, p;

    if (!d || !value) return DP4_NATIVE_ERR_ARG;
    raw = raw_of(d, ctx->block);
    if (d->kind == DP4_PARAM_PANEL) {
        if (d->value_step > 0.0 && d->value_step != 1.0 &&
            d->value_step == d->value_step) {
            *value = d->min_value +
                     (double)(raw - d->min_raw) * d->value_step;
            return DP4_NATIVE_OK;
        }
        {
            int best = d->min_panel, bestdiff = -1;

            if (!d->panel_to_raw) return DP4_NATIVE_ERR_PARAM;
            for (p = d->min_panel; p <= d->max_panel; p++) {
                int mapped = (int)d->panel_to_raw[p - d->min_panel];
                int diff = mapped > raw ? mapped - raw : raw - mapped;

                if (bestdiff < 0 || diff < bestdiff) {
                    bestdiff = diff;
                    best = p;
                    if (diff == 0) break;
                }
            }
            *value = (double)best;
            return DP4_NATIVE_OK;
        }
    }
    if (d->kind == DP4_PARAM_WORD16) {
        *value = (double)raw;
        return DP4_NATIVE_OK;
    }
    if (d->kind == DP4_PARAM_TABLE) {
        if (!d->raw_to_value) return DP4_NATIVE_ERR_PARAM;
        if (raw < d->min_raw) raw = d->min_raw;
        if (raw > d->max_raw) raw = d->max_raw;
        *value = (double)d->raw_to_value[raw];
        return DP4_NATIVE_OK;
    }
    return DP4_NATIVE_ERR_PARAM;
}

static int set_value(dp4_native_ctx *ctx, int index, double value,
                     int raw_mode)
{
    const dp4_native_param_desc_t *d = param_desc(ctx, index);

    if (!d || !ctx->engine) return DP4_NATIVE_ERR_ARG;
    if (!raw_mode) {
        if (d->kind == DP4_PARAM_PANEL && !d->panel_to_raw)
            return DP4_NATIVE_ERR_PARAM;
        if (d->kind == DP4_PARAM_TABLE && !d->raw_to_value)
            return DP4_NATIVE_ERR_PARAM;
    }
    dp4_native_vm_set(ctx->engine, ctx->program->engine_apply_live,
                      d, value, raw_mode, ctx->block);
    return DP4_NATIVE_OK;
}

int dp4_native_set_panel(dp4_native_ctx *ctx, int index, double value)
{
    return set_value(ctx, index, value, 0);
}

int dp4_native_set_raw(dp4_native_ctx *ctx, int index, int raw)
{
    return set_value(ctx, index, (double)raw, 1);
}

/* ------------------------------------------------------------------------- */
/* blocks                                                                    */
/* ------------------------------------------------------------------------- */

int dp4_native_apply_block(dp4_native_ctx *ctx, const uint8_t block[34])
{
    if (!ctx || !block) return DP4_NATIVE_ERR_ARG;
    if (block != ctx->block)
        memcpy(ctx->block, block, sizeof ctx->block);
    return apply_expanded(ctx);
}

int dp4_native_get_block(const dp4_native_ctx *ctx, uint8_t block[34])
{
    if (!ctx || !block) return DP4_NATIVE_ERR_ARG;
    if (block != ctx->block)
        memcpy(block, ctx->block, sizeof ctx->block);
    return DP4_NATIVE_OK;
}

/* ------------------------------------------------------------------------- */
/* audio                                                                     */
/* ------------------------------------------------------------------------- */

void dp4_native_process(dp4_native_ctx *ctx,
                        const float *in_l, const float *in_r,
                        float *out_l, float *out_r, size_t frames)
{
    size_t i;

    if (!ctx || !ctx->engine || !ctx->program->engine_process) {
        for (i = 0; i < frames; i++) {
            if (out_l) out_l[i] = 0.0f;
            if (out_r) out_r[i] = 0.0f;
        }
        return;
    }
    for (i = 0; i < frames; i++) {
        float l = in_l ? in_l[i] : 0.0f;
        float r = in_r ? in_r[i] : 0.0f;
        float ol = 0.0f, orr = 0.0f;

        ctx->program->engine_process(ctx->engine, l, r, &ol, &orr);
        if (out_l) out_l[i] = ol;
        if (out_r) out_r[i] = orr;
    }
}

#ifdef DP4_NATIVE_DEBUG
int dp4_native_get_gprs(const dp4_native_ctx *ctx,
                        uint32_t *words, uint8_t *held)
{
    if (!ctx || !words || !held) return DP4_NATIVE_ERR_ARG;
    if (!ctx->program->engine_gprs) return DP4_NATIVE_ERR_UNSUPPORTED;
    return ctx->program->engine_gprs(ctx->engine, words, held)
               ? DP4_NATIVE_OK : DP4_NATIVE_ERR_UNSUPPORTED;
}

int dp4_native_record_info(int program, int *bank, unsigned *offset,
                           int *instructions)
{
    const dp4_native_program_t *entry = dp4_native_registry_find_program(program);

    if (!entry) return DP4_NATIVE_ERR_PROGRAM;
    if (bank) *bank = entry->record_bank;
    if (offset) *offset = entry->record_offset;
    if (instructions) *instructions = entry->record_instructions;
    return DP4_NATIVE_OK;
}

int dp4_native_record_writes(int program, dp4_native_gpr_write *out, int max)
{
    const dp4_native_program_t *entry = dp4_native_registry_find_program(program);
    int i, n;

    if (!entry) return DP4_NATIVE_ERR_PROGRAM;
    if (!out || max < 0) return DP4_NATIVE_ERR_ARG;
    n = entry->n_record_writes;
    if (n > max) return DP4_NATIVE_ERR_EXPAND;
    for (i = 0; i < n; i++) {
        out[i].gpr = (int)entry->record_writes[i].idx;
        out[i].value = entry->record_writes[i].val;
    }
    return n;
}

int dp4_native_block_writes(const dp4_native_ctx *ctx, const uint8_t block[34],
                            dp4_native_gpr_write *out, int max)
{
    dp4_reg_write_t writes[DP4_NATIVE_MAX_WRITES];
    int i, n;

    if (!ctx || !block || !out || max < 0) return DP4_NATIVE_ERR_ARG;
    if (!ctx->program->adapter_params || ctx->program->n_adapter_params <= 0)
        return 0;
    n = dp4_native_vm_expand(ctx->program->adapter_params,
                             ctx->program->n_adapter_params,
                             block, writes, DP4_NATIVE_MAX_WRITES);
    if (n < 0) return DP4_NATIVE_ERR_EXPAND;
    if (n > max) return DP4_NATIVE_ERR_EXPAND;
    for (i = 0; i < n; i++) {
        out[i].gpr = (int)writes[i].idx;
        out[i].value = writes[i].val;
    }
    return n;
}
#endif
