/* lib_api_test.c - public-library gate for dp4/lib.
 *
 * Enumerates the catalogue, exercises lifecycle/parameter/block calls, and
 * compares library renders byte-for-byte with dp4_render invoked as a
 * subprocess.  No golden files are stored.
 */
#ifndef _POSIX_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#endif

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "dp4/dp4_native.h"
#include "dp4/dp4_native_presets.h"
#include "dp4_types.h"
#include "wav.h"

#define MAX_PROGRAMS 62
#define SAMPLES 512
#define MAX_PATH 1024

static const char *ref_bin;
static char rom_arg[512];
static char tmpdir[MAX_PATH];
static int failures;
static int available_count;

static void fail(const char *fmt, ...)
{
    va_list ap;
    fprintf(stderr, "lib-api: ");
    va_start(ap, fmt);
    vfprintf(stderr, fmt, ap);
    va_end(ap);
    fputc('\n', stderr);
    failures++;
}

/* Programs 42, 56, 57 and 58 have no algorithm-table factory entry. */
static int is_record_only(int program)
{
    return program == 42 || program == 56 || program == 57 || program == 58;
}

static int run_ref(int program, const char *state, const char *extra,
                   const char *out)
{
    char cmd[4096];

    snprintf(cmd, sizeof cmd,
             "\"%s\" %d \"%s\" --program %d --state %s --source imp%s%s",
             ref_bin, SAMPLES, out, program, state, rom_arg, extra ? extra : "");
    if (system(cmd) != 0) {
        fail("reference command failed: %s", cmd);
        return -1;
    }
    return 0;
}

static int same_file(const char *a, const char *b)
{
    FILE *fa = fopen(a, "rb"), *fb = fopen(b, "rb");
    unsigned char ba[8192], bb[8192];
    size_t na, nb;
    int ok = 1;

    if (!fa || !fb) {
        if (fa) fclose(fa);
        if (fb) fclose(fb);
        return 0;
    }
    do {
        na = fread(ba, 1, sizeof ba, fa);
        nb = fread(bb, 1, sizeof bb, fb);
        if (na != nb || memcmp(ba, bb, na) != 0) {
            ok = 0;
            break;
        }
    } while (na == sizeof ba);
    fclose(fa);
    fclose(fb);
    return ok;
}

static void fill_source(const char *source, int samples, float *l, float *r)
{
    uint32_t rng = 123456789u;
    int i;

    for (i = 0; i < samples; i++) {
        if (!strcmp(source, "imp")) {
            l[i] = (i == 0) ? 0.5f : 0.0f;
            r[i] = (i == 0) ? 0.5f : 0.0f;
        } else if (!strcmp(source, "dc")) {
            l[i] = 0.1f;
            r[i] = 0.1f;
        } else {
            rng = rng * 1103515245u + 12345u;
            l[i] = (float)((int32_t)(rng >> 8) % 20000) / 32768.0f;
            rng = rng * 1103515245u + 12345u;
            r[i] = (float)((int32_t)(rng >> 8) % 20000) / 32768.0f;
        }
    }
}

static int16_t s16(float v)
{
    if (v > 1.0f) v = 1.0f;
    else if (v < -1.0f) v = -1.0f;
    return (int16_t)(v * 32767.0f);
}

static int render_lib(dp4_native_ctx *ctx, const char *source, const char *out)
{
    float in_l[SAMPLES], in_r[SAMPLES], out_l[SAMPLES], out_r[SAMPLES];
    dp4_wav_t wav;
    char err[256];
    int i;

    fill_source(source, SAMPLES, in_l, in_r);
    memset(out_l, 0, sizeof out_l);
    memset(out_r, 0, sizeof out_r);
    dp4_native_process(ctx, in_l, in_r, out_l, out_r, SAMPLES);

    if (dp4_wav_open(&wav, out, SAMPLES, DP4_NATIVE_SAMPLE_RATE,
                     err, sizeof err)) {
        fail("cannot open %s: %s", out, err);
        return -1;
    }
    for (i = 0; i < SAMPLES; i++)
        if (dp4_wav_put(&wav, s16(out_l[i]), s16(out_r[i]),
                        err, sizeof err)) {
            fail("cannot write %s: %s", out, err);
            dp4_wav_close(&wav, NULL, 0);
            return -1;
        }
    if (dp4_wav_close(&wav, err, sizeof err)) {
        fail("cannot close %s: %s", out, err);
        return -1;
    }
    return 0;
}

static int reference_preset_count(int program)
{
    char cmd[1024], line[512];
    FILE *p;
    int count = -1, parsed = -1;

    snprintf(cmd, sizeof cmd, "\"%s\" --program %d --list-presets%s",
             ref_bin, program, rom_arg);
    p = popen(cmd, "r");
    if (!p) {
        fail("cannot run %s", cmd);
        return -1;
    }
    if (fgets(line, sizeof line, p) &&
        sscanf(line, "program %d: %d", &parsed, &count) == 2 &&
        parsed == program) {
        pclose(p);
        return count;
    }
    pclose(p);
    fail("program %d: cannot parse --list-presets header", program);
    return -1;
}

static int library_preset_count(int program)
{
    int i, n = 0;

    for (i = 0; i < dp4_native_preset_count(); i++) {
        const dp4_native_preset *preset = dp4_native_preset_at(i);
        if (preset && preset->program == program) n++;
    }
    return n;
}

static void swap_case_copy(const char *src, char *dst, size_t cap)
{
    size_t i;

    for (i = 0; src[i] && i + 1 < cap; i++) {
        char c = src[i];
        if (c >= 'a' && c <= 'z') c = (char)(c - 'a' + 'A');
        else if (c >= 'A' && c <= 'Z') c = (char)(c - 'A' + 'a');
        dst[i] = c;
    }
    dst[i] = '\0';
}

static int check_preset_counts(void)
{
    int i, total = 0;

    for (i = 0; i < dp4_native_program_count(); i++) {
        const dp4_native_program_info *info = dp4_native_program_at(i);
        int expected, actual;

        if (!info || !info->available) continue;
        expected = reference_preset_count(info->program);
        if (expected < 0) continue;
        actual = library_preset_count(info->program);
        if (actual != expected)
            fail("program %d: library has %d presets, reference %d",
                 info->program, actual, expected);
        total += actual;
    }
    return total;
}

static int check_param_table(dp4_native_ctx *ctx, int program)
{
    char cmd[1024], line[512], expected[512];
    const dp4_native_param_info *info;
    FILE *p;
    int n = 0;

    snprintf(cmd, sizeof cmd, "\"%s\" --program %d --list-params%s",
             ref_bin, program, rom_arg);
    p = popen(cmd, "r");
    if (!p) {
        fail("cannot run %s", cmd);
        return -1;
    }
    while (fgets(line, sizeof line, p)) {
        size_t len = strlen(line);

        if (len && line[len - 1] == '\n') line[--len] = '\0';
        if (!line[0]) continue;
        info = dp4_native_param_at(ctx, n);
        if (!info) {
            fail("program %d: reference lists parameter %d, library has only %d",
                 program, n, dp4_native_param_count(ctx));
            break;
        }
        snprintf(expected, sizeof expected, "%-20s %s",
                 info->name, info->range_text);
        if (strcmp(line, expected) != 0)
            fail("program %d parameter %d: table line\n  reference: '%s'\n"
                 "  library:   '%s'", program, n, line, expected);
        n++;
    }
    pclose(p);
    if (n != dp4_native_param_count(ctx))
        fail("program %d: reference lists %d parameters, library %d",
             program, n, dp4_native_param_count(ctx));
    return 0;
}

static int check_params(dp4_native_ctx *ctx, int program)
{
    int i, raw, orig, min_raw, max_raw, rc;
    double value;

    for (i = 0; i < dp4_native_param_count(ctx); i++) {
        const dp4_native_param_info *info = dp4_native_param_at(ctx, i);
        if (!info || !info->name || !*info->name ||
            info->block_offset < 0 || info->block_offset >= 34 ||
            (info->block_bytes != 1 && info->block_bytes != 2) ||
            info->min_raw > info->max_raw) {
            fail("program %d: malformed parameter info at %d", program, i);
            continue;
        }
        if (info->ui < DP4_NATIVE_UI_CONTINUOUS ||
            info->ui > DP4_NATIVE_UI_ENUM) {
            fail("program %d parameter %d: bad ui %d",
                 program, i, info->ui);
        }
        if (info->min_value > info->max_value) {
            fail("program %d parameter %d: min_value %.9g > max_value %.9g",
                 program, i, info->min_value, info->max_value);
        }
        if (info->ui == DP4_NATIVE_UI_CONTINUOUS) {
            if (info->step_count != 0 || info->steps != NULL)
                fail("program %d parameter %d: continuous has steps",
                     program, i);
            if (info->value_step <= 0.0)
                fail("program %d parameter %d: value_step %.9g",
                     program, i, info->value_step);
        } else {
            if (info->step_count <= 0 || !info->steps)
                fail("program %d parameter %d: missing step table",
                     program, i);
            else if (info->ui == DP4_NATIVE_UI_STEPS) {
                if (info->inf_step < -1 ||
                    info->inf_step >= info->step_count)
                    fail("program %d parameter %d: bad inf_step %d",
                         program, i, info->inf_step);
                if (info->default_index < 0 ||
                    info->default_index >= info->step_count)
                    fail("program %d parameter %d: default_index %d",
                         program, i, info->default_index);
            } else if (info->default_index < 0 ||
                       info->default_index >= info->step_count) {
                fail("program %d parameter %d: enum default_index %d",
                     program, i, info->default_index);
            }
        }
        if (dp4_native_param_find(ctx, info->name) != info)
            fail("program %d: find('%s') does not return parameter %d",
                 program, info->name, i);
        min_raw = info->min_raw;
        max_raw = info->max_raw;
        if (dp4_native_get_raw(ctx, i, &orig)) {
            fail("program %d parameter %d: get_raw failed", program, i);
            continue;
        }
        rc = dp4_native_set_raw(ctx, i, min_raw);
        if (rc) fail("program %d parameter %d: set_raw failed (%s)",
                     program, i, dp4_native_strerror(rc));
        dp4_native_get_raw(ctx, i, &raw);
        if (raw != min_raw)
            fail("program %d parameter %d: raw min %d persisted as %d",
                 program, i, min_raw, raw);
        rc = dp4_native_set_raw(ctx, i, max_raw);
        if (rc) fail("program %d parameter %d: set_raw max failed (%s)",
                     program, i, dp4_native_strerror(rc));
        dp4_native_get_raw(ctx, i, &raw);
        if (raw != max_raw)
            fail("program %d parameter %d: raw max %d persisted as %d",
                 program, i, max_raw, raw);

        /* get_panel must be readable for every kind. */
        if (dp4_native_get_panel(ctx, i, &value)) {
            fail("program %d parameter %d: get_panel failed", program, i);
        } else if (info->kind == 1 && value != (double)raw) {
            fail("program %d parameter %d: word16 panel %.9g != raw %d",
                 program, i, value, raw);
        } else if (info->kind == 1) {
            int lo_ui = (int)info->min_value;
            int hi_ui = (int)info->max_value;

            /* Type 0x12 has a firmware 100 Hz minimum; panel setters clamp
             * to the UI range while set_raw keeps the block range. */
            if (dp4_native_set_panel(ctx, i, (double)lo_ui - 1.0) != 0)
                fail("program %d parameter %d: ui-min set_panel failed",
                     program, i);
            dp4_native_get_raw(ctx, i, &raw);
            if (raw != lo_ui)
                fail("program %d parameter %d: %s set_panel below min -> "
                     "raw %d, want %d", program, i, info->name, raw, lo_ui);
            if (dp4_native_set_panel(ctx, i, (double)hi_ui + 1.0) != 0)
                fail("program %d parameter %d: ui-max set_panel failed",
                     program, i);
            dp4_native_get_raw(ctx, i, &raw);
            if (raw != hi_ui)
                fail("program %d parameter %d: %s set_panel above max -> "
                     "raw %d, want %d", program, i, info->name, raw, hi_ui);
        } else if (info->kind == 2) {
            /* A table value read from raw max must set back to raw max. */
            if (dp4_native_set_panel(ctx, i, value) != 0)
                fail("program %d parameter %d: set_panel failed", program, i);
            dp4_native_get_raw(ctx, i, &raw);
            if (raw != max_raw)
                fail("program %d parameter %d: table round-trip raw %d != %d",
                     program, i, raw, max_raw);
        } else if (info->kind == 0 && info->value_step > 0.0 &&
                   info->value_step != 1.0) {
            if (value < info->min_value - info->value_step ||
                value > info->max_value + info->value_step)
                fail("program %d parameter %d: scaled panel %.9g outside "
                     "[%.9g,%.9g]", program, i, value, info->min_value,
                     info->max_value);
        } else if (info->kind == 0 &&
                   (value < (double)info->min_panel ||
                    value > (double)info->max_panel)) {
            fail("program %d parameter %d: panel %.9g outside [%d,%d]",
                 program, i, value, info->min_panel, info->max_panel);
        }
        /* Restore the state for later block tests. */
        dp4_native_set_raw(ctx, i, orig);
    }

    if (program == 12) {
        const dp4_native_param_info *p = dp4_native_param_find(ctx, "Mid1 Fc");
        int index = -1;

        for (i = 0; i < dp4_native_param_count(ctx); i++)
            if (dp4_native_param_at(ctx, i) == p) index = i;
        if (!p || index < 0) {
            fail("program 12: Mid1 Fc not found");
        } else if (p->min_value != 100.0) {
            fail("program 12: Mid1 Fc min_value %.9g, want 100",
                 p->min_value);
        } else {
            dp4_native_set_panel(ctx, index, 50.0);
            dp4_native_get_raw(ctx, index, &raw);
            if (raw != 100)
                fail("program 12: Mid1 Fc set_panel(50) -> raw %d, want 100",
                     raw);
            dp4_native_set_panel(ctx, index, 1000.0);
            dp4_native_get_raw(ctx, index, &raw);
            if (raw != 1000)
                fail("program 12: Mid1 Fc set_panel(1000) -> raw %d", raw);
            dp4_native_set_raw(ctx, index, 50);
            dp4_native_get_raw(ctx, index, &raw);
            if (raw != 50)
                fail("program 12: Mid1 Fc set_raw(50) -> raw %d", raw);
        }
    }
    return 0;
}

static int write_raw(uint8_t block[34], const dp4_native_param_info *info,
                     int raw)
{
    if (!info || info->block_offset < 0 ||
        info->block_offset + info->block_bytes > 34)
        return -1;
    if (info->block_bytes == 1) {
        block[info->block_offset] = (uint8_t)raw;
    } else {
        block[info->block_offset] = (uint8_t)((unsigned)raw >> 8);
        block[info->block_offset + 1] = (uint8_t)raw;
    }
    return 0;
}

static int check_program(int program)
{
    const dp4_native_program_info *pinfo = dp4_native_program_find(program);
    dp4_native_ctx *ctx;
    uint8_t block[34], test[34];
    char a[MAX_PATH], b[MAX_PATH], set[256];
    int rc, factory, i, raw;

    if (!pinfo || !pinfo->available) {
        fail("program %d: catalogue says unavailable", program);
        return -1;
    }
    ctx = dp4_native_create(program);
    if (!ctx) {
        fail("program %d: create failed", program);
        return -1;
    }
    if (dp4_native_param_count(ctx) < 0) {
        fail("program %d: negative parameter count", program);
    }
    check_param_table(ctx, program);

    /* Record state must render exactly like the interpreter. */
    rc = dp4_native_reset(ctx, DP4_STATE_RECORD);
    if (rc) fail("program %d: reset(RECORD) failed: %s",
                 program, dp4_native_strerror(rc));
    if (dp4_native_get_block(ctx, block) == 0) {
        for (i = 0; i < 34; i++)
            if (block[i] != 0)
                fail("program %d: reset(RECORD) left block[%d]=%02X",
                     program, i, block[i]);
    }
    snprintf(a, sizeof a, "%s/p%d-record-lib.wav", tmpdir, program);
    snprintf(b, sizeof b, "%s/p%d-record-ref.wav", tmpdir, program);
    if (render_lib(ctx, "imp", a) == 0 &&
        run_ref(program, "record", NULL, b) == 0 &&
        !same_file(a, b))
        fail("program %d: record render differs from dp4_render", program);

    /* create() is factory state when a factory block exists. */
    factory = !is_record_only(program);
    rc = dp4_native_reset(ctx, DP4_STATE_FACTORY);
    if (rc) fail("program %d: reset(FACTORY) failed: %s",
                 program, dp4_native_strerror(rc));
    if (factory && dp4_native_get_block(ctx, block) == 0 &&
        block[0] != (uint8_t)program)
        fail("program %d: factory block does not start with the program id",
             program);

    if (factory) {
        snprintf(a, sizeof a, "%s/p%d-factory-lib.wav", tmpdir, program);
        snprintf(b, sizeof b, "%s/p%d-factory-ref.wav", tmpdir, program);
        if (render_lib(ctx, "imp", a) == 0 &&
            run_ref(program, "preset", " --preset factory", b) == 0 &&
            !same_file(a, b))
            fail("program %d: factory render differs from dp4_render", program);
    }

    /* Parameter API exercises (state is factory or record after reset). */
    if (check_params(ctx, program) < 0) { /* diagnostics already emitted */ }

    if (factory) {
        /* apply_block must reproduce the interpreter's full expansion after
         * a block edit.  Build the edited block directly from get_block(). */
        const dp4_native_param_info *info = dp4_native_param_at(ctx, 0);
        if (info) {
            dp4_native_reset(ctx, DP4_STATE_FACTORY);
            dp4_native_get_block(ctx, test);
            raw = (info->min_raw + info->max_raw) / 2;
            if (write_raw(test, info, raw) == 0 &&
                dp4_native_apply_block(ctx, test) == 0) {
                snprintf(a, sizeof a, "%s/p%d-block-lib.wav", tmpdir, program);
                snprintf(b, sizeof b, "%s/p%d-block-ref.wav", tmpdir, program);
                snprintf(set, sizeof set, " --raw-values --set \"%s=%d\"",
                         info->name, raw);
                if (render_lib(ctx, "imp", a) == 0 &&
                    run_ref(program, "preset", set, b) == 0 &&
                    !same_file(a, b))
                    fail("program %d: apply_block render differs from "
                         "dp4_render --set", program);
            } else {
                fail("program %d: apply_block failed", program);
            }
        }
    } else {
        /* Record-only programs accept an arbitrary block. */
        memset(test, 0, sizeof test);
        if (dp4_native_apply_block(ctx, test) != 0)
            fail("program %d: apply_block(zeros) on record-only program",
                 program);
        memset(test, 0xFF, sizeof test);
        if (dp4_native_apply_block(ctx, test) != 0)
            fail("program %d: apply_block(0xFF) on record-only program",
                 program);
        if (dp4_native_reset(ctx, DP4_STATE_RECORD) != 0)
            fail("program %d: record reset after block failed", program);
    }

    dp4_native_destroy(ctx);
    return 0;
}

static int check_program_switch(void)
{
    dp4_native_ctx *fresh, *switched, *x, *y;
    const dp4_native_param_info *view_before;
    char a[MAX_PATH], b[MAX_PATH], c[MAX_PATH], d[MAX_PATH];
    int ok = 1;

    fresh = dp4_native_create(21);
    switched = dp4_native_create(1);
    if (!fresh || !switched) {
        fail("program switch: create failed");
        if (fresh) dp4_native_destroy(fresh);
        if (switched) dp4_native_destroy(switched);
        return 0;
    }
    view_before = dp4_native_param_at(switched, 0);
    snprintf(a, sizeof a, "%s/p21-switch-fresh.wav", tmpdir);
    snprintf(b, sizeof b, "%s/p21-switch-reused.wav", tmpdir);

    if (render_lib(fresh, "imp", a) != 0) {
        fail("program switch: fresh render failed");
        ok = 0;
    } else if (dp4_native_set_program(switched, 21) != 0) {
        fail("program switch: set_program(21) failed");
        ok = 0;
    } else if (dp4_native_param_at(switched, 0) != view_before) {
        fail("program switch: parameter view storage moved");
        ok = 0;
    } else if (dp4_native_param_count(switched) !=
               dp4_native_param_count(fresh)) {
        fail("program switch: parameter count differs from fresh create");
        ok = 0;
    } else if (render_lib(switched, "imp", b) != 0) {
        fail("program switch: switched render failed");
        ok = 0;
    } else if (!same_file(a, b)) {
        fail("program switch: switched handle differs from fresh create");
        ok = 0;
    }

    /* A failed switch must not reset or replace the current engine: two
     * identical handles that have processed the same input stay identical. */
    x = dp4_native_create(1);
    y = dp4_native_create(1);
    if (!x || !y) {
        fail("program switch: create failed");
        ok = 0;
    } else {
        snprintf(c, sizeof c, "%s/p1-failed-switch-x.wav", tmpdir);
        snprintf(d, sizeof d, "%s/p1-failed-switch-y.wav", tmpdir);
        if (render_lib(x, "imp", c) != 0 ||
            render_lib(y, "imp", d) != 0) {
            fail("program switch: pre-switch render failed");
            ok = 0;
        } else if (dp4_native_set_program(x, 0) >= 0) {
            fail("program switch: set_program accepted unavailable program 0");
            ok = 0;
        } else if (render_lib(x, "imp", a) != 0 ||
                   render_lib(y, "imp", b) != 0 ||
                   !same_file(a, b)) {
            fail("program switch: handle changed after a failed switch");
            ok = 0;
        }
    }

    dp4_native_destroy(fresh);
    dp4_native_destroy(switched);
    if (x) dp4_native_destroy(x);
    if (y) dp4_native_destroy(y);
    return ok;
}

/* The library stores the visible parameter view in fixed arrays; a parameter
 * owns at least one byte of the 34-byte Algorithm Parameter Block, so
 * DP4_BLOCK_LEN is the capacity bound.  Fail the gate if the generated
 * registry ever grows past it instead of failing create() at runtime. */
static int check_param_capacity(void)
{
    int i, max_visible = 0, max_program = -1;

    for (i = 0; i < dp4_native_program_count(); i++) {
        const dp4_native_program_info *info = dp4_native_program_at(i);
        dp4_native_ctx *ctx;
        int n;

        if (!info || !info->available) continue;
        ctx = dp4_native_create(info->program);
        if (!ctx) {
            fail("param capacity: create(%d) failed", info->program);
            return 0;
        }
        n = dp4_native_param_count(ctx);
        if (n > max_visible) {
            max_visible = n;
            max_program = info->program;
        }
        dp4_native_destroy(ctx);
    }
    if (max_visible > DP4_BLOCK_LEN) {
        fail("param capacity: program %d exposes %d parameters, cap is %d",
             max_program, max_visible, DP4_BLOCK_LEN);
        return 0;
    }
    return 1;
}

static int check_presets(void)
{
    int i, n = dp4_native_preset_count();
    int total = 0;

    if (dp4_native_preset_at(-1) != NULL)
        fail("preset_at(-1) is not NULL");
    if (dp4_native_preset_at(n) != NULL)
        fail("preset_at(%d) is not NULL", n);

    for (i = 0; i < n; i++) {
        const dp4_native_preset *preset = dp4_native_preset_at(i);
        const dp4_native_program_info *info;
        dp4_native_ctx *ctx;
        char folded[128], a[MAX_PATH], b[MAX_PATH], extra[256];

        if (!preset) {
            fail("preset_at(%d) is NULL", i);
            continue;
        }
        total++;
        info = dp4_native_program_find(preset->program);
        if (!info || !info->available)
            fail("preset %d: program %d is not available",
                 i, preset->program);
        if (!preset->block || preset->block[0] != (uint8_t)preset->program)
            fail("preset %d: block does not start with program %d",
                 i, preset->program);
        if (!preset->name || !*preset->name)
            fail("preset %d: empty name", i);
        if (preset->rom_offset < 0)
            fail("preset %d: negative ROM offset", i);
        if (dp4_native_preset_at(i) != preset)
            fail("preset %d: at(%d) is not the same entry", i, i);
        if (dp4_native_preset_find(preset->program, preset->name) != preset)
            fail("preset %d: find(%d, '%s') does not return the entry",
                 i, preset->program, preset->name);
        swap_case_copy(preset->name, folded, sizeof folded);
        if (dp4_native_preset_find(preset->program, folded) != preset)
            fail("preset %d: case-insensitive find(%d, '%s') failed",
                 i, preset->program, folded);

        ctx = dp4_native_create(preset->program);
        if (!ctx) {
            fail("preset %d: create(%d) failed", i, preset->program);
            continue;
        }
        snprintf(a, sizeof a, "%s/preset-%d-lib.wav", tmpdir, i);
        snprintf(b, sizeof b, "%s/preset-%d-ref.wav", tmpdir, i);
        snprintf(extra, sizeof extra, " --preset \"%s\"", preset->name);
        if (dp4_native_reset(ctx, DP4_STATE_RECORD) != 0)
            fail("preset %d: reset(RECORD) failed", i);
        else if (dp4_native_apply_block(ctx, preset->block) != 0)
            fail("preset %d: apply_block failed", i);
        else if (render_lib(ctx, "imp", a) == 0 &&
                 run_ref(preset->program, "preset", extra, b) == 0 &&
                 !same_file(a, b))
            fail("preset %d ('%s'): render differs from dp4_render",
                 i, preset->name);
        dp4_native_destroy(ctx);
    }

    if (n > 0) {
        const dp4_native_preset *first = dp4_native_preset_at(0);
        int empty_program = -1, i2;

        if (dp4_native_preset_find(first->program, "__no_such_preset__"))
            fail("find accepted an unknown preset name");
        for (i2 = 0; i2 < dp4_native_program_count(); i2++) {
            const dp4_native_program_info *info = dp4_native_program_at(i2);
            if (info && info->available &&
                library_preset_count(info->program) == 0) {
                empty_program = info->program;
                break;
            }
        }
        if (empty_program >= 0 &&
            dp4_native_preset_find(empty_program, first->name))
            fail("find resolved '%s' for program %d, which has no presets",
                 first->name, empty_program);
    }

    return total;
}

int main(void)
{
    char path[MAX_PATH];
    int i, n, available = 0, ignored;
    int reference_total, preset_total;

    ref_bin = getenv("DP4_REF_BIN");
    if (!ref_bin || !*ref_bin) ref_bin = "./dp4_render";
    if (getenv("DP4_ROM_DIR") && *getenv("DP4_ROM_DIR"))
        snprintf(rom_arg, sizeof rom_arg, " --rom-dir \"%s\"",
                 getenv("DP4_ROM_DIR"));

    snprintf(tmpdir, sizeof tmpdir, "/tmp/opencode/dp4-lib-api-XXXXXX");
    if (!mkdtemp(tmpdir)) {
        fprintf(stderr, "lib-api: cannot create temporary directory\n");
        return 1;
    }

    n = dp4_native_program_count();
    if (n != MAX_PROGRAMS) {
        fprintf(stderr, "lib-api: program count %d, expected %d\n",
                n, MAX_PROGRAMS);
        return 1;
    }
    for (i = 0; i < n; i++) {
        const dp4_native_program_info *info = dp4_native_program_at(i);
        const dp4_native_program_info *by_id, *by_name, *by_slug;
        int amb_name = 0, amb_slug = 0;

        if (!info) {
            fail("program_at(%d) is NULL", i);
            continue;
        }
        by_id = dp4_native_program_find(info->program);
        by_name = dp4_native_program_resolve(info->name, &amb_name);
        by_slug = dp4_native_program_resolve(info->slug, &amb_slug);
        if (by_id != info)
            fail("find(%d) != program_at(%d)", info->program, i);
        if ((!amb_name && by_name != info) || (!by_slug && by_slug != info))
            fail("resolve('%s'/'%s') != program_at(%d)",
                 info->name, info->slug, i);
        if (info->available) available++;
    }
    available_count = available;
    if (available != 44) {
        fprintf(stderr, "lib-api: %d available programs, expected 44\n",
                available);
        return 1;
    }

    for (i = 0; i < n; i++) {
        const dp4_native_program_info *info = dp4_native_program_at(i);
        if (info && info->available) check_program(info->program);
    }

    check_program_switch();
    check_param_capacity();

    reference_total = check_preset_counts();
    preset_total = check_presets();
    if (preset_total != dp4_native_preset_count())
        fail("preset table count %d, walked %d",
             dp4_native_preset_count(), preset_total);
    if (reference_total != dp4_native_preset_count())
        fail("reference scan found %d presets, library has %d",
             reference_total, dp4_native_preset_count());

    if (failures) {
        fprintf(stderr, "lib-api: %d failure(s)\n", failures);
        return 1;
    }
    printf("lib-api: %d programs, %d available, %d presets, "
           "renders byte-exact\n", n, available_count, preset_total);
    snprintf(path, sizeof path, "rm -rf \"%s\"", tmpdir);
    ignored = system(path);
    (void)ignored;
    return 0;
}
