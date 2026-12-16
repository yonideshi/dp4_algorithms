/* engine_bench.c - direct engine timing and interpreter-vs-native compare.
 *
 * Prepares engines the same way as dp4_frontend_run() for synthetic sources
 * (record load, factory preset expansion, init + apply) but does not write WAV
 * or use the shared front-end CLI loop.
 */
/* Makefile builds with -std=c11; expose clock_gettime/CLOCK_MONOTONIC. */
#ifndef _WIN32
#ifndef _POSIX_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#endif
#endif

#include <errno.h>
#include <getopt.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "dp4_types.h"
#include "engine.h"
#include "native_registry.h"
#include "paramvm.h"
#include "program.h"

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <time.h>
#endif

#define MAX_WRITES 512

typedef struct {
    dp4_rom_t rom;
    dp4_program_t prog_rec;
    dp4_reg_write_t pre_writes[MAX_WRITES];
    int n_pre;
    float *in_l;
    float *in_r;
    int samples;
} bench_ctx_t;

typedef enum {
    BENCH_ENGINE_NATIVE = 1,
    BENCH_ENGINE_INTERP = 2,
    BENCH_ENGINE_BOTH = 3
} bench_engine_sel_t;

typedef enum {
    BENCH_MODE_TIME = 0,
    BENCH_MODE_COMPARE = 1
} bench_mode_t;

/* Copied from frontend.c: synthetic input (not exported from frontend.c). */
static void bench_fill_input(const char *source, int samples,
                             float *in_l, float *in_r)
{
    uint32_t rng = 123456789u;
    int nf;

    for (nf = 0; nf < samples; nf++) {
        if (!strcmp(source, "imp")) {
            in_l[nf] = (nf == 0) ? 0.5f : 0.0f;
            in_r[nf] = (nf == 0) ? 0.5f : 0.0f;
        } else if (!strcmp(source, "dc")) {
            in_l[nf] = 0.1f;
            in_r[nf] = 0.1f;
        } else {
            rng = rng * 1103515245u + 12345u;
            in_l[nf] = (float)((int32_t)(rng >> 8) % 20000) / 32768.0f;
            rng = rng * 1103515245u + 12345u;
            in_r[nf] = (float)((int32_t)(rng >> 8) % 20000) / 32768.0f;
        }
    }
}

static int path_is_file(const char *path)
{
    FILE *f = fopen(path, "rb");
    if (!f) return 0;
    fclose(f);
    return 1;
}

/* Default ROM directory: repo root containing DP4_V115_{os,ucode}.bin */
static int default_rom_dir(char *buf, size_t len)
{
    static const char *const rel[] = { ".", "..", "../..", "../../.." };
    size_t i;
    char probe[1024];

    for (i = 0; i < sizeof rel / sizeof rel[0]; i++) {
        snprintf(probe, sizeof probe, "%s/DP4_V115_os.bin", rel[i]);
        if (path_is_file(probe)) {
            snprintf(buf, len, "%s", rel[i]);
            return 0;
        }
    }
    return -1;
}

static uint32_t float_bits(float v)
{
    uint32_t u;
    memcpy(&u, &v, sizeof u);
    return u;
}

static uint64_t bench_fold_sample(uint64_t sum, float out_l, float out_r)
{
    sum ^= (uint64_t)float_bits(out_l) << 32 | (uint64_t)float_bits(out_r);
    sum = sum * 6364136223846793005ULL + 1442695040888963407ULL;
    return sum;
}

#ifdef _WIN32
static double bench_now_sec(void)
{
    static LARGE_INTEGER freq;
    LARGE_INTEGER ctr;

    if (!freq.QuadPart)
        QueryPerformanceFrequency(&freq);
    QueryPerformanceCounter(&ctr);
    return (double)ctr.QuadPart / (double)freq.QuadPart;
}
#else
static double bench_now_sec(void)
{
    struct timespec ts;

    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + (double)ts.tv_nsec * 1e-9;
}
#endif

static void usage(FILE *out, const char *prog)
{
    fprintf(out,
        "Usage: %s --program N --mode time|compare [options]\n"
        "\n"
        "  --program N        program slot 0..61 (required)\n"
        "  --state MODE       preset (default) or record\n"
        "  --source SRC       imp (default), dc, random\n"
        "  --samples N        samples per run (default 1000000)\n"
        "  --repeat R         timing repeats, best wins (default 5)\n"
        "  --rom-dir DIR      directory with DP4_V115_{os,ucode}.bin\n"
        "  --mode MODE        time or compare\n"
        "  --engine ENG       native, interp, or both (default both; time only)\n"
        "  --help             this text\n",
        prog);
}

static int bench_prepare(const char *rom_dir, int program, const char *state,
                         const char *source, int samples, bench_ctx_t *ctx,
                         char *err, size_t errlen)
{
    uint8_t block[DP4_BLOCK_LEN];

    memset(ctx, 0, sizeof(*ctx));
    ctx->samples = samples;

    if (dp4_rom_load(&ctx->rom, rom_dir, err, errlen))
        return -1;
    if (dp4_program_load(&ctx->rom, program, &ctx->prog_rec, err, errlen))
        return -1;

    if (!strcmp(state, "preset")) {
        if (dp4_program_factory_block(&ctx->rom, program, block, err, errlen))
            return -1;
        if (block[0] != (uint8_t)program) {
            snprintf(err, errlen,
                     "factory block is for program %u, not %d", block[0], program);
            return -1;
        }
        if (dp4_param_expand(&ctx->rom, program, block, ctx->pre_writes,
                             MAX_WRITES, &ctx->n_pre, err, errlen))
            return -1;
    }

    ctx->in_l = (float *)malloc((size_t)samples * sizeof(float));
    ctx->in_r = (float *)malloc((size_t)samples * sizeof(float));
    if (!ctx->in_l || !ctx->in_r) {
        snprintf(err, errlen, "out of memory for input buffers");
        return -1;
    }
    bench_fill_input(source, samples, ctx->in_l, ctx->in_r);
    return 0;
}

static void bench_ctx_free(bench_ctx_t *ctx)
{
    free(ctx->in_l);
    free(ctx->in_r);
    dp4_rom_free(&ctx->rom);
    memset(ctx, 0, sizeof(*ctx));
}

static int bench_run_interp(const bench_ctx_t *ctx, const char *state,
                            uint64_t *checksum_out)
{
    dp4_engine_t eng;
    int i;
    uint64_t sum = 0;
    float out_l, out_r;

    dp4_engine_init(&eng, &ctx->prog_rec);
    if (!strcmp(state, "preset"))
        dp4_engine_apply_writes(&eng, ctx->pre_writes, ctx->n_pre);

    for (i = 0; i < ctx->samples; i++) {
        dp4_engine_process(&eng, ctx->in_l[i], ctx->in_r[i], &out_l, &out_r);
        sum = bench_fold_sample(sum, out_l, out_r);
    }
    if (checksum_out)
        *checksum_out = sum;
    return 0;
}

static int bench_run_native(const dp4_native_program_t *np,
                            const bench_ctx_t *ctx, const char *state,
                            uint64_t *checksum_out)
{
    void *ectx;
    int i;
    uint64_t sum = 0;
    float out_l, out_r;

    if (!np || np->status != DP4_NATIVE_AVAILABLE || !np->engine_init)
        return -1;

    ectx = np->engine_init();
    if (!ectx)
        return -1;
    if (!strcmp(state, "preset") && np->engine_apply)
        np->engine_apply(ectx, ctx->pre_writes, ctx->n_pre);

    for (i = 0; i < ctx->samples; i++) {
        np->engine_process(ectx, ctx->in_l[i], ctx->in_r[i], &out_l, &out_r);
        sum = bench_fold_sample(sum, out_l, out_r);
    }
    if (checksum_out)
        *checksum_out = sum;
    if (np->engine_free)
        np->engine_free(ectx);
    return 0;
}

/* Compare every register the native engine holds with the interpreter's GPR
 * array.  phase 0 = parameters after init+apply, before the first sample;
 * phase 1 = carried state at a sample boundary.  Returns 1 on a mismatch. */
static int bench_check_gprs(const dp4_native_program_t *np, const void *nctx,
                            const dp4_engine_t *eng, int sample, int phase,
                            int *nheld_out)
{
    uint32_t words[0xC0];
    uint8_t held[0xC0];
    int r, nheld = 0;

    if (!np->engine_gprs)
        return 0;
    np->engine_gprs(nctx, words, held);
    for (r = 0; r < 0xC0; r++) {
        uint32_t want;

        if (!held[r])
            continue;
        nheld++;
        want = eng->dsp.gpr[r] & 0xFFFFFFu;
        if (words[r] != want) {
            printf("GPR MISMATCH %s sample=%d gpr=%02X interp=%06x native=%06x\n",
                   phase ? "state" : "parameter", sample, r, want, words[r]);
            return 1;
        }
    }
    if (nheld_out)
        *nheld_out = nheld;
    return 0;
}

static int bench_compare(const dp4_native_program_t *np, const bench_ctx_t *ctx,
                         const char *state, int program, const char *source)
{
    dp4_engine_t eng;
    void *nctx = NULL;
    int i, nheld = 0;

    if (!np || np->status != DP4_NATIVE_AVAILABLE || !np->engine_init) {
        fprintf(stderr, "engine_bench: no native engine for program %d\n",
                program);
        return 1;
    }

    dp4_engine_init(&eng, &ctx->prog_rec);
    if (!strcmp(state, "preset"))
        dp4_engine_apply_writes(&eng, ctx->pre_writes, ctx->n_pre);

    nctx = np->engine_init();
    if (!nctx) {
        fprintf(stderr, "engine_bench: native init failed\n");
        return 1;
    }
    if (!strcmp(state, "preset") && np->engine_apply)
        np->engine_apply(nctx, ctx->pre_writes, ctx->n_pre);

    if (bench_check_gprs(np, nctx, &eng, -1, 0, &nheld)) {
        if (np->engine_free)
            np->engine_free(nctx);
        return 1;
    }

    for (i = 0; i < ctx->samples; i++) {
        float il = ctx->in_l[i], ir = ctx->in_r[i];
        float ol_i, or_i, ol_n, or_n;

        dp4_engine_process(&eng, il, ir, &ol_i, &or_i);
        np->engine_process(nctx, il, ir, &ol_n, &or_n);

        if (memcmp(&ol_i, &ol_n, sizeof ol_i)) {
            printf("MISMATCH sample=%d channel=L interp=%.9g bits=%08x "
                   "native=%.9g bits=%08x\n",
                   i, (double)ol_i, float_bits(ol_i),
                   (double)ol_n, float_bits(ol_n));
            if (np->engine_free)
                np->engine_free(nctx);
            return 1;
        }
        if (memcmp(&or_i, &or_n, sizeof or_i)) {
            printf("MISMATCH sample=%d channel=R interp=%.9g bits=%08x "
                   "native=%.9g bits=%08x\n",
                   i, (double)or_i, float_bits(or_i),
                   (double)or_n, float_bits(or_n));
            if (np->engine_free)
                np->engine_free(nctx);
            return 1;
        }
        if (bench_check_gprs(np, nctx, &eng, i, 1, NULL)) {
            if (np->engine_free)
                np->engine_free(nctx);
            return 1;
        }
    }

    if (np->engine_free)
        np->engine_free(nctx);
    printf("MATCH program=%d state=%s source=%s samples=%d "
           "(outputs + %d held GPRs bit-exact)\n",
           program, state, source, ctx->samples, nheld);
    return 0;
}

static int bench_time_interp(const bench_ctx_t *ctx, const char *state,
                             int repeat, int program, const char *source)
{
    int r;
    double best = -1.0;
    uint64_t checksum = 0;

    for (r = 0; r < repeat; r++) {
        double t0, dt;
        uint64_t sum = 0;

        t0 = bench_now_sec();
        if (bench_run_interp(ctx, state, &sum))
            return -1;
        dt = bench_now_sec() - t0;
        if (best < 0.0 || dt < best) {
            best = dt;
            checksum = sum;
        }
    }

    printf("engine=interp program=%d state=%s source=%s samples=%d "
           "best_ns_per_sample=%.1f checksum=%016llx\n",
           program, state, source, ctx->samples,
           best * 1e9 / (double)ctx->samples,
           (unsigned long long)checksum);
    return 0;
}

static int bench_time_native(const dp4_native_program_t *np,
                             const bench_ctx_t *ctx, const char *state,
                             int repeat, int program, const char *source)
{
    int r;
    double best = -1.0;
    uint64_t checksum = 0;

    for (r = 0; r < repeat; r++) {
        double t0, dt;
        uint64_t sum = 0;

        t0 = bench_now_sec();
        if (bench_run_native(np, ctx, state, &sum))
            return -1;
        dt = bench_now_sec() - t0;
        if (best < 0.0 || dt < best) {
            best = dt;
            checksum = sum;
        }
    }

    printf("engine=native program=%d state=%s source=%s samples=%d "
           "best_ns_per_sample=%.1f checksum=%016llx\n",
           program, state, source, ctx->samples,
           best * 1e9 / (double)ctx->samples,
           (unsigned long long)checksum);
    return 0;
}

static bench_engine_sel_t parse_engine(const char *s)
{
    if (!strcmp(s, "native")) return BENCH_ENGINE_NATIVE;
    if (!strcmp(s, "interp")) return BENCH_ENGINE_INTERP;
    if (!strcmp(s, "both")) return BENCH_ENGINE_BOTH;
    return (bench_engine_sel_t)0;
}

static bench_mode_t parse_mode(const char *s)
{
    if (!strcmp(s, "time")) return BENCH_MODE_TIME;
    if (!strcmp(s, "compare")) return BENCH_MODE_COMPARE;
    return (bench_mode_t)-1;
}

int main(int argc, char **argv)
{
    static const struct option longopts[] = {
        { "program",  required_argument, 0, 'p' },
        { "state",    required_argument, 0, 'S' },
        { "source",   required_argument, 0, 's' },
        { "samples",  required_argument, 0, 'n' },
        { "repeat",   required_argument, 0, 'R' },
        { "rom-dir",  required_argument, 0, 'r' },
        { "mode",     required_argument, 0, 'm' },
        { "engine",   required_argument, 0, 'e' },
        { "help",     no_argument,       0, 'h' },
        { 0, 0, 0, 0 }
    };
    const char *prog = "engine_bench";
    const char *state = "preset";
    const char *source = "imp";
    const char *rom_dir_arg = NULL;
    const char *engine_str = "both";
    const char *mode_str = NULL;
    char rom_dir_buf[1024];
    char err[256];
    bench_ctx_t ctx;
    const dp4_native_program_t *np;
    int program = -1;
    int samples = 1000000;
    int repeat = 5;
    int opt;
    bench_mode_t mode = (bench_mode_t)-1;
    bench_engine_sel_t engine_sel = BENCH_ENGINE_BOTH;
    int rc = 0;

    memset(&ctx, 0, sizeof ctx);

    optind = 1;
    while ((opt = getopt_long(argc, argv, "p:S:s:n:R:r:m:e:h",
                              longopts, NULL)) != -1) {
        switch (opt) {
        case 'p': program = atoi(optarg); break;
        case 'S': state = optarg; break;
        case 's': source = optarg; break;
        case 'n': samples = atoi(optarg); break;
        case 'R': repeat = atoi(optarg); break;
        case 'r': rom_dir_arg = optarg; break;
        case 'm': mode_str = optarg; break;
        case 'e': engine_str = optarg; break;
        case 'h':
            usage(stdout, prog);
            return 0;
        default:
            usage(stderr, prog);
            return 2;
        }
    }

    if (program < 0 || !mode_str) {
        usage(stderr, prog);
        return 2;
    }
    mode = parse_mode(mode_str);
    if ((int)mode < 0) {
        fprintf(stderr, "%s: unknown mode '%s'\n", prog, mode_str);
        return 2;
    }
    engine_sel = parse_engine(engine_str);
    if (!engine_sel) {
        fprintf(stderr, "%s: unknown engine '%s'\n", prog, engine_str);
        return 2;
    }
    if (strcmp(state, "preset") && strcmp(state, "record")) {
        fprintf(stderr, "%s: unknown state '%s'\n", prog, state);
        return 2;
    }
    if (strcmp(source, "imp") && strcmp(source, "dc") && strcmp(source, "random")) {
        fprintf(stderr, "%s: unknown source '%s'\n", prog, source);
        return 2;
    }
    if (program < 0 || program >= DP4_MAX_PROGRAMS) {
        fprintf(stderr, "%s: program slot must be 0..%d\n",
                prog, DP4_MAX_PROGRAMS - 1);
        return 2;
    }
    if (samples <= 0 || repeat <= 0) {
        fprintf(stderr, "%s: samples and repeat must be positive\n", prog);
        return 2;
    }

    {
        const char *rom_dir = rom_dir_arg;
        if (!rom_dir) {
            if (default_rom_dir(rom_dir_buf, sizeof rom_dir_buf)) {
                fprintf(stderr, "%s: cannot find ROM images; use --rom-dir\n",
                        prog);
                return 1;
            }
            rom_dir = rom_dir_buf;
        }
        if (bench_prepare(rom_dir, program, state, source, samples, &ctx,
                          err, sizeof err)) {
            fprintf(stderr, "%s: %s\n", prog, err);
            return 1;
        }
    }

    np = dp4_native_registry_find_program(program);

    if (mode == BENCH_MODE_COMPARE)
        rc = bench_compare(np, &ctx, state, program, source);
    else {
        if (engine_sel == BENCH_ENGINE_INTERP ||
            engine_sel == BENCH_ENGINE_BOTH) {
            if (bench_time_interp(&ctx, state, repeat, program, source))
                rc = 1;
        }
        if (engine_sel == BENCH_ENGINE_NATIVE ||
            engine_sel == BENCH_ENGINE_BOTH) {
            if (bench_time_native(np, &ctx, state, repeat, program, source))
                rc = 1;
        }
    }

    bench_ctx_free(&ctx);
    return rc;
}