/* native_cli.c - ROM-free CLI front end over the public native library API.
 *
 * This mirrors the interpreter's dp4_render surface (dp4/ref/frontend.c):
 * catalogue listing, textual program lookup, preset selection, --set block
 * edits, --dump-gprs, synthetic sources and WAV input/resampling.  It uses
 * only dp4_native.h, dp4_native_presets.h, wav.c and resample.c; it never
 * loads the firmware or references interpreter code or types.
 */
#include <ctype.h>
#include <errno.h>
#include <getopt.h>
#include <limits.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>

#include "dp4_types.h"
#include "dp4/dp4_native.h"
#include "dp4/dp4_native_presets.h"
#include "wav.h"
#include "resample.h"
#include "native_cli.h"

#define MAX_SETS 64

/* ES5510 special-register ids used only for --dump-gprs register names.
 * These mirror the numeric values in es5510.h; the CLI must not include the
 * interpreter header. */
#define NV_SER0R   0xEA
#define NV_SER0L   0xEB
#define NV_SER1R   0xEC
#define NV_SER1L   0xED
#define NV_SER2R   0xEE
#define NV_SER2L   0xEF
#define NV_SER3R   0xF0
#define NV_SER3L   0xF1
#define NV_MACL    0xF2
#define NV_MAC     0xF3
#define NV_MEMSIZ  0xF4
#define NV_DLENGTH 0xF5
#define NV_ABASE   0xF6
#define NV_BBASE   0xF7
#define NV_DBASE   0xF8
#define NV_SIGREG  0xF9
#define NV_CCR     0xFA
#define NV_CMR     0xFB

static const char *prog_basename(const char *path)
{
    const char *base = path ? path : "";
    const char *p;
    for (p = base; *p; p++)
        if (*p == '/' || *p == '\\') base = p + 1;
    return base;
}

static int first_available_program(void)
{
    int i, n = dp4_native_program_count();
    for (i = 0; i < n; i++) {
        const dp4_native_program_info *info = dp4_native_program_at(i);
        if (info && info->available) return info->program;
    }
    return 1;
}

static void usage(FILE *out, const char *prog, int default_program,
                  const char *default_wav)
{
    fprintf(out,
        "Usage: %s [samples] [out.wav] [options]\n"
        "\n"
        "ROM-free renderer for a DP/4 V1.15 native program engine.\n"
        "\n"
        "  --program ID|NAME  program slot 0..61, or a catalog name/slug "
        "(default %d)\n"
        "  --state MODE       preset (default) or record\n"
        "  --preset NAME      preset name, ROM offset (0x...), or factory\n"
        "  --source SRC       imp (default), dc, random\n"
        "  --seconds S        render S seconds at 35.7 kHz\n"
        "  --samples N        render N samples (default 144000)\n"
        "  --list             list the 62 program slots\n"
        "  --list-presets     list 1U presets for the selected program\n"
#ifdef DP4_NATIVE_DEBUG
        "  --dump-gprs        print record and preset GPR writes, then exit\n"
#endif
        "  --in FILE          process a 16-bit PCM WAV file\n"
        "  --out FILE         output WAV path (required with --in)\n"
        "  --tail SECONDS     extra tail after the input (default 0)\n"
        "  --rate HZ          output rate for synthetic renders\n"
        "  --set NAME=VALUE   set a manual parameter (repeatable)\n"
        "  --list-params      list the manual parameters, then exit\n"
        "  --list-steps NAME  list one parameter's steps, then exit\n"
        "  --raw-values       interpret --set values as raw block bytes\n"
        "  --help             this text\n"
        "\n"
        "The default output is %s.  `record` keeps the record's\n"
        "load-time GPR block; `preset` applies the selected block through the\n"
        "embedded parameter scripts.  Mix and Volume are external to the DSP\n"
        "program and are not modelled.\n",
        prog, default_program, default_wav ? default_wav : "dp4_native_render.wav");
}

static void catalog_list(FILE *out)
{
    int i, n = dp4_native_program_count();
    fprintf(out, "%-4s %-28s %-24s %s\n",
            "ID", "Name", "Slug", "Status");
    for (i = 0; i < n; i++) {
        const dp4_native_program_info *info = dp4_native_program_at(i);
        if (!info) continue;
        fprintf(out, "%-4d %-28.28s %-24.24s %s\n",
                info->program,
                info->name ? info->name : "?",
                info->slug ? info->slug : "?",
                info->available ? "available" : "unavailable");
    }
}

static const char *serial_name(uint8_t r)
{
    switch (r) {
    case NV_SER0R: return "SER0R";
    case NV_SER0L: return "SER0L";
    case NV_SER1R: return "SER1R";
    case NV_SER1L: return "SER1L";
    case NV_SER2R: return "SER2R";
    case NV_SER2L: return "SER2L";
    case NV_SER3R: return "SER3R";
    case NV_SER3L: return "SER3L";
    default: return "-";
    }
}

static const char *reg_name(uint8_t r, char *buf, size_t len)
{
    if (r < 0xC0) {
        snprintf(buf, len, "r%02X", r);
        return buf;
    }
    if (r >= NV_SER0R && r <= NV_SER3L)
        return serial_name(r);
    switch (r) {
    case NV_MACL: return "MACL";
    case NV_MAC: return "MAC";
    case NV_MEMSIZ: return "MEMSIZ";
    case NV_DLENGTH: return "DLENGTH";
    case NV_ABASE: return "ABASE";
    case NV_BBASE: return "BBASE";
    case NV_DBASE: return "DBASE";
    case NV_SIGREG: return "SIGREG";
    case NV_CCR: return "CCR";
    case NV_CMR: return "CMR";
    default:
        snprintf(buf, len, "0x%02X", r);
        return buf;
    }
}

#ifdef DP4_NATIVE_DEBUG
static void dump_writes(const char *tag, const dp4_native_gpr_write *w, int n)
{
    int i;
    char buf[16];
    for (i = 0; i < n; i++)
        printf("%s %-8s = %06X\n", tag,
               reg_name((uint8_t)w[i].gpr, buf, sizeof buf), w[i].value);
}
#endif

static int parse_double(const char *s, double *out)
{
    char *end = NULL;
    double v = strtod(s, &end);
    if (end == s || *end != '\0') return -1;
    *out = v;
    return 0;
}

static int parse_long(const char *s, long *out)
{
    char *end = NULL;
    long v = strtol(s, &end, 0);
    if (end == s || *end != '\0') return -1;
    *out = v;
    return 0;
}

/* ------------------------------ presets ---------------------------------- */

static const dp4_native_preset *find_preset(int program, const char *spec,
                                            int *by_offset,
                                            uint32_t *parsed_offset)
{
    const dp4_native_preset *found = NULL;
    uint32_t offset = 0;
    int is_offset = 0;
    int i, n = dp4_native_preset_count();

    if (by_offset) *by_offset = 0;
    if (parsed_offset) *parsed_offset = 0;
    if (spec[0] == '0' && (spec[1] == 'x' || spec[1] == 'X')) {
        char *endp = NULL;
        unsigned long v = strtoul(spec, &endp, 16);
        if (endp && *endp == '\0') {
            is_offset = 1;
            offset = (uint32_t)v;
        }
    } else if (spec[0] >= '0' && spec[0] <= '9') {
        char *endp = NULL;
        unsigned long v = strtoul(spec, &endp, 10);
        if (endp && *endp == '\0') {
            is_offset = 1;
            offset = (uint32_t)v;
        }
    }
    if (by_offset) *by_offset = is_offset;
    if (parsed_offset) *parsed_offset = offset;

    for (i = 0; i < n; i++) {
        const dp4_native_preset *p = dp4_native_preset_at(i);
        int match;
        if (!p || p->program != program) continue;
        match = is_offset ? ((uint32_t)p->rom_offset == offset)
                          : (strcasecmp(p->name, spec) == 0);
        if (match) { found = p; break; }
    }
    return found;
}

static void list_presets(int program)
{
    int i, cast = 0, n = dp4_native_preset_count();

    for (i = 0; i < n; i++) {
        const dp4_native_preset *p = dp4_native_preset_at(i);
        if (p && p->program == program) cast++;
    }
    printf("program %d: %d clean 1U preset%s\n", program, cast,
           cast == 1 ? "" : "s");
    for (i = 0; i < n; i++) {
        const dp4_native_preset *p = dp4_native_preset_at(i);
        const uint8_t *b;
        if (!p || p->program != program) continue;
        b = p->block;
        printf("  0x%05X  %-20s %02X %02X %02X %02X %02X %02X %02X %02X ...\n",
               (unsigned)p->rom_offset, p->name,
               b[0], b[1], b[2], b[3], b[4], b[5], b[6], b[7]);
    }
}

/* ------------------------------ --set ------------------------------------ */

static int param_index(const dp4_native_ctx *ctx,
                       const dp4_native_param_info *p)
{
    int i, n = dp4_native_param_count(ctx);
    for (i = 0; i < n; i++)
        if (dp4_native_param_at(ctx, i) == p) return i;
    return -1;
}

static int text_equal(const char *a, const char *b)
{
    if (!a || !b) return 0;
    while (*a && *b) {
        if (tolower((unsigned char)*a) != tolower((unsigned char)*b))
            return 0;
        a++;
        b++;
    }
    return *a == '\0' && *b == '\0';
}

/* Resolve a display label (or "Inf"/"Infinity") to a step index. */
static int step_for_label(const dp4_native_ctx *ctx, int index,
                          const dp4_native_param_info *p, const char *text,
                          int *step)
{
    int i, n;

    if (!p || !text) return -1;
    n = dp4_native_param_step_count(ctx, index);
    for (i = 0; i < n; i++) {
        const dp4_native_param_step *s = dp4_native_param_step_at(ctx, index, i);
        if (s && text_equal(s->label, text)) {
            *step = i;
            return 0;
        }
    }
    if (p->inf_step >= 0 &&
        (text_equal(text, "inf") || text_equal(text, "infinity"))) {
        *step = p->inf_step;
        return 0;
    }
    return -1;
}

static const char *number_text(char *buf, size_t cap, double v)
{
    if (isnan(v)) return "nan";
    if (isinf(v)) return v > 0.0 ? "inf" : "-inf";
    snprintf(buf, cap, "%.9g", v);
    return buf;
}

static void print_param_steps(const dp4_native_param_info *p)
{
    char lo[64], hi[64], st[64];
    int i;

    if (!p) return;
    if (p->step_count <= 0 || !p->steps) {
        printf("%s: continuous ui=%d unit=%s min_value=%s max_value=%s "
               "value_step=%s default_index=%d\n",
               p->name, p->ui, p->unit ? p->unit : "-",
               number_text(lo, sizeof lo, p->min_value),
               number_text(hi, sizeof hi, p->max_value),
               number_text(st, sizeof st, p->value_step),
               p->default_index);
        return;
    }
    printf("%s: %d steps ui=%d unit=%s min_value=%s max_value=%s "
           "default_index=%d\n",
           p->name, p->step_count, p->ui, p->unit ? p->unit : "-",
           number_text(lo, sizeof lo, p->min_value),
           number_text(hi, sizeof hi, p->max_value), p->default_index);
    for (i = 0; i < p->step_count; i++) {
        char val[64];
        printf("  %4d  value=%-12s label=%-20s raw=%d\n",
               i, number_text(val, sizeof val, p->steps[i].value),
               p->steps[i].label ? p->steps[i].label : "",
               p->steps[i].raw);
    }
}

/* Apply one NAME=VALUE override through the handle.  Returns 0 on success,
 * 2 on a user error (already reported). */
static int apply_set(dp4_native_ctx *ctx, const char *spec, int raw_mode,
                     const char *prog)
{
    const dp4_native_param_info *p;
    const char *eq, *val_text, *vt;
    char name[128];
    char *ns, *ne;
    size_t nlen;
    int want_raw, index;

    eq = strchr(spec, '=');
    if (!eq || eq == spec) {
        fprintf(stderr, "%s: --set needs NAME=VALUE, got '%s'\n", prog, spec);
        return 2;
    }
    nlen = (size_t)(eq - spec);
    if (nlen >= sizeof name) {
        fprintf(stderr, "%s: parameter name too long in --set\n", prog);
        return 2;
    }
    memcpy(name, spec, nlen);
    name[nlen] = 0;

    ns = name;
    while (*ns == ' ' || *ns == '\t') ns++;
    ne = ns + strlen(ns);
    while (ne > ns && (ne[-1] == ' ' || ne[-1] == '\t')) *--ne = 0;

    val_text = eq + 1;
    while (*val_text == ' ' || *val_text == '\t') val_text++;

    p = dp4_native_param_find(ctx, ns);
    if (!p) {
        fprintf(stderr, "%s: unknown parameter '%s' (see --list-params)\n",
                prog, ns);
        return 2;
    }
    if (p->block_offset < 0 || p->block_bytes < 1 ||
        p->block_offset + p->block_bytes > DP4_BLOCK_LEN) {
        fprintf(stderr, "%s: parameter '%s' has an invalid block range\n",
                prog, p->name);
        return 2;
    }
    index = param_index(ctx, p);
    if (index < 0) {
        fprintf(stderr, "%s: parameter '%s' has no visible index\n",
                prog, p->name);
        return 2;
    }

    want_raw = raw_mode;
    vt = val_text;
    if (!want_raw && !strncmp(vt, "raw:", 4)) {
        want_raw = 1;
        vt += 4;
    }

    if (want_raw) {
        long v;
        int rc;
        if (parse_long(vt, &v)) {
            fprintf(stderr, "%s: bad raw value '%s' for parameter '%s'\n",
                    prog, vt, p->name);
            return 2;
        }
        if (p->kind == DP4_PARAM_WORD16) {
            if (p->block_bytes != 2) {
                fprintf(stderr, "%s: parameter '%s' is not a 16-bit field\n",
                        prog, p->name);
                return 2;
            }
        } else if (p->block_bytes != 1) {
            fprintf(stderr, "%s: parameter '%s' is not a byte field\n",
                    prog, p->name);
            return 2;
        }
        if (v < p->min_raw) v = p->min_raw;
        if (v > p->max_raw) v = p->max_raw;
        rc = dp4_native_set_raw(ctx, index, (int)v);
        if (rc) {
            fprintf(stderr, "%s: %s\n", prog, dp4_native_strerror(rc));
            return 2;
        }
    } else {
        double d;
        int rc;
        if (parse_double(vt, &d)) {
            int step = -1;
            const dp4_native_param_step *s;
            if (step_for_label(ctx, index, p, vt, &step) == 0) {
                s = dp4_native_param_step_at(ctx, index, step);
                if (p->ui == DP4_NATIVE_UI_STEPS && s)
                    d = s->value;
                else
                    d = (double)step;   /* enum: step index is the panel value */
            } else if (p->zero_label && text_equal(vt, p->zero_label)) {
                d = 0.0;
            } else {
                fprintf(stderr, "%s: bad value '%s' for parameter '%s'\n",
                        prog, vt, p->name);
                return 2;
            }
        }
        if (p->kind == DP4_PARAM_WORD16) {
            if (p->block_bytes != 2) {
                fprintf(stderr, "%s: parameter '%s' is not a 16-bit field\n",
                        prog, p->name);
                return 2;
            }
        } else if (p->block_bytes != 1) {
            fprintf(stderr, "%s: parameter '%s' is not a byte field\n",
                    prog, p->name);
            return 2;
        }
        rc = dp4_native_set_panel(ctx, index, d);
        if (rc) {
            fprintf(stderr, "%s: %s\n", prog, dp4_native_strerror(rc));
            return 2;
        }
    }
    return 0;
}

/* ------------------------------ WAV input -------------------------------- */

typedef struct {
    dp4_wav_reader_t *rd;
    float *left;
    float *right;
    int    cap;
    int    n;
    int    pos;
    int    eof;
} dp4_input_t;

/* Return 1 for a frame, 0 at EOF, -1 on a read error. */
static int dp4_input_frame(dp4_input_t *in, float *left, float *right,
                           char *err, size_t errlen)
{
    if (in->pos >= in->n) {
        int got;
        if (in->eof)
            return 0;
        got = dp4_wav_reader_read(in->rd, in->left, in->right, in->cap,
                                  err, errlen);
        if (got < 0)
            return -1;
        if (got == 0) {
            in->eof = 1;
            return 0;
        }
        in->n = got;
        in->pos = 0;
    }
    *left = in->left[in->pos];
    *right = in->right[in->pos];
    in->pos++;
    return 1;
}

/* Quantise a wet sample to the 16-bit grid.  Values outside [-1, +1] are
 * clipped and counted. */
static int16_t dp4_s16(float v, long long *clipped)
{
    if (v > 1.0f) { v = 1.0f; (*clipped)++; }
    else if (v < -1.0f) { v = -1.0f; (*clipped)++; }
    return (int16_t)(v * 32767.0f);
}

/* Write one 16-bit stereo frame and update the render statistics. */
static int dp4_emit_s16(dp4_wav_t *wav, long long index,
                        int16_t sl, int16_t sr,
                        long long *first, double *peak, double *energy,
                        char *err, size_t errlen)
{
    double l = (double)sl / 32767.0;
    double r = (double)sr / 32767.0;

    if (dp4_wav_put(wav, sl, sr, err, errlen))
        return -1;

    if (*first < 0 && (sl || sr)) *first = index;
    if (fabs(l) > *peak) *peak = fabs(l);
    if (fabs(r) > *peak) *peak = fabs(r);
    *energy += l * l + r * r;
    return 0;
}

/* ------------------------------ main ------------------------------------- */

int dp4_native_cli_main(int argc, char **argv)
{
    enum { OPT_SET = 1000, OPT_LIST_PARAMS, OPT_LIST_STEPS, OPT_RAW_VALUES,
           OPT_IN, OPT_OUT, OPT_TAIL, OPT_RATE };
    static const struct option longopts[] = {
        { "program",      required_argument, 0, 'p' },
        { "state",        required_argument, 0, 'S' },
        { "preset",       required_argument, 0, 'P' },
        { "source",       required_argument, 0, 's' },
        { "seconds",      required_argument, 0, 't' },
        { "samples",      required_argument, 0, 'n' },
        { "list",         no_argument,       0, 'l' },
        { "list-presets", no_argument,       0, 'L' },
        { "set",          required_argument, 0, OPT_SET },
        { "list-params",  no_argument,       0, OPT_LIST_PARAMS },
        { "list-steps",   required_argument, 0, OPT_LIST_STEPS },
        { "raw-values",   no_argument,       0, OPT_RAW_VALUES },
        { "in",           required_argument, 0, OPT_IN },
        { "out",          required_argument, 0, OPT_OUT },
        { "tail",         required_argument, 0, OPT_TAIL },
        { "rate",         required_argument, 0, OPT_RATE },
        { "help",         no_argument,       0, 'h' },
#ifdef DP4_NATIVE_DEBUG
        { "dump-gprs",    no_argument,       0, 'g' },
#endif
        { 0, 0, 0, 0 }
    };
    const char *prog = prog_basename(argc > 0 && argv ? argv[0] : NULL);
    char default_path[1024];
    const char *default_wav = default_path;
    const char *out_path = NULL;
    const char *state = "preset", *preset = "factory", *source = "imp";
    const char *sets[MAX_SETS];
    const char *program_text = NULL;
    const char *in_path = NULL;
    dp4_native_ctx *ctx = NULL;
    int n_sets = 0;
    int default_program = first_available_program();
    int program = default_program;
    int samples = 144000, samples_set = 0;
    int size_set = 0, source_set = 0, out_set = 0;
    double tail = 0.0, rate_opt = 0.0;
    int tail_set = 0, rate_set = 0;
    int do_list = 0, do_list_presets = 0, do_dump = 0, do_help = 0;
    int do_list_params = 0, raw_values = 0;
    int do_list_steps = 0;
    const char *list_steps_name = NULL;
    int preset_set = 0, opt;
    uint8_t block[DP4_BLOCK_LEN];
    char err[256];
    dp4_wav_t wav;
    dp4_wav_reader_t rd;
    dp4_input_t input;
    dp4_rs_t in_rs, out_rs;
    int have_input = 0, use_in_rs = 0, use_out_rs = 0;
    long long native_frames = 0, out_frames = 0, written = 0;
    unsigned out_rate = (unsigned)DP4_NATIVE_SAMPLE_RATE;
    long long clipped = 0;
    long long first = -1;
    int i, rc = 0;
    double peak = 0.0, energy = 0.0;
    uint32_t rng = 123456789u;

    memset(&wav, 0, sizeof wav);
    memset(&rd, 0, sizeof rd);
    memset(&input, 0, sizeof input);
    memset(&in_rs, 0, sizeof in_rs);
    memset(&out_rs, 0, sizeof out_rs);
    memset(block, 0, sizeof block);

    if (!*prog) prog = "dp4_native_render";
    snprintf(default_path, sizeof default_path, "%s.wav", prog);
    out_path = default_wav;

    optind = 1;
    while ((opt = getopt_long(argc, argv,
#ifdef DP4_NATIVE_DEBUG
                              "p:S:P:s:t:n:lLgh",
#else
                              "p:S:P:s:t:n:lLh",
#endif
                              longopts, NULL)) != -1) {
        switch (opt) {
        case 'p':
            program_text = optarg;
            program = atoi(optarg);
            break;
        case 'S':
            state = optarg;
            break;
        case 'P':
            preset = optarg;
            preset_set = 1;
            break;
        case 's':
            source = optarg;
            source_set = 1;
            break;
        case 't':
            samples = (int)(atof(optarg) * DP4_NATIVE_SAMPLE_RATE + 0.5);
            samples_set = 1;
            size_set = 1;
            break;
        case 'n':
            samples = atoi(optarg);
            samples_set = 1;
            size_set = 1;
            break;
        case 'l':
            do_list = 1;
            break;
        case 'L':
            do_list_presets = 1;
            break;
#ifdef DP4_NATIVE_DEBUG
        case 'g':
            do_dump = 1;
            break;
#endif
        case OPT_SET:
            if (n_sets >= MAX_SETS) {
                fprintf(stderr, "%s: too many --set options (max %d)\n",
                        prog, MAX_SETS);
                return 2;
            }
            sets[n_sets++] = optarg;
            break;
        case OPT_LIST_PARAMS:
            do_list_params = 1;
            break;
        case OPT_LIST_STEPS:
            do_list_steps = 1;
            list_steps_name = optarg;
            break;
        case OPT_RAW_VALUES:
            raw_values = 1;
            break;
        case OPT_IN:
            in_path = optarg;
            break;
        case OPT_OUT:
            out_path = optarg;
            out_set = 1;
            break;
        case OPT_TAIL:
            if (parse_double(optarg, &tail)) {
                fprintf(stderr, "%s: bad --tail value '%s'\n", prog, optarg);
                return 2;
            }
            tail_set = 1;
            break;
        case OPT_RATE:
            if (parse_double(optarg, &rate_opt)) {
                fprintf(stderr, "%s: bad --rate value '%s'\n", prog, optarg);
                return 2;
            }
            rate_set = 1;
            break;
        case 'h':
            do_help = 1;
            break;
        default:
            usage(stderr, prog, default_program, default_wav);
            return 2;
        }
    }

    /* Positional arguments: [samples] [out.wav], in either order. */
    for (i = optind; i < argc; i++) {
        char *end = NULL;
        long v = strtol(argv[i], &end, 0);
        if (end && *end == 0 && !samples_set) {
            samples = (int)v;
            samples_set = 1;
            size_set = 1;
        } else {
            out_path = argv[i];
            out_set = 1;
        }
    }

    if (do_list) {
        catalog_list(stdout);
        return 0;
    }

    /* Resolve --program (numeric id, name or slug) before anything else that
     * depends on the selected program. */
    if (program_text && *program_text) {
        const dp4_native_program_info *info;
        char *end = NULL;
        long id;
        int ambiguous = 0;

        errno = 0;
        id = strtol(program_text, &end, 10);
        if (!errno && end != program_text && *end == '\0' &&
            id >= 0 && id <= INT_MAX) {
            info = dp4_native_program_find((int)id);
        } else {
            info = dp4_native_program_resolve(program_text, &ambiguous);
        }
        if (ambiguous) {
            fprintf(stderr,
                    "%s: --program '%s' is ambiguous; use a numeric ID or an "
                    "exact name/slug (see --list)\n", prog, program_text);
            catalog_list(stderr);
            return 2;
        }
        if (!info) {
            fprintf(stderr, "%s: unknown native program '%s' (see --list)\n",
                    prog, program_text);
            return 2;
        }
        if (!info->available) {
            fprintf(stderr,
                    "%s: program %d (%s) has no native engine [unavailable]; "
                    "see --list\n", prog, info->program,
                    info->name ? info->name : "?");
            return 2;
        }
        program = info->program;
    }

    if (do_help) {
        usage(stdout, prog, program, default_wav);
        return 0;
    }

    if (!strcmp(state, "record") && preset_set) {
        fprintf(stderr, "%s: --state record keeps the record block and "
                "cannot be combined with --preset\n", prog);
        return 2;
    }
    if (!strcmp(state, "record") && n_sets) {
        fprintf(stderr, "%s: --state record keeps the record block and "
                "cannot be combined with --set\n", prog);
        return 2;
    }
    if (do_list_presets && do_dump) {
        fprintf(stderr, "%s: --list-presets and --dump-gprs are exclusive\n",
                prog);
        return 2;
    }

    if (program < 0 || program >= dp4_native_program_count()) {
        fprintf(stderr, "%s: program slot must be 0..%d\n",
                prog, dp4_native_program_count() - 1);
        return 2;
    }
    if (strcmp(state, "preset") && strcmp(state, "record")) {
        fprintf(stderr, "%s: unknown state '%s' (use preset or record)\n",
                prog, state);
        return 2;
    }
    if (strcmp(source, "imp") && strcmp(source, "dc") &&
        strcmp(source, "random")) {
        fprintf(stderr, "%s: unknown source '%s' (imp, dc, random)\n",
                prog, source);
        return 2;
    }

    ctx = dp4_native_create(program);
    if (!ctx) {
        fprintf(stderr, "%s: cannot create program %d\n", prog, program);
        return 1;
    }

    if (do_list_steps) {
        const dp4_native_param_info *p = dp4_native_param_find(ctx,
                                                               list_steps_name);
        if (!p) {
            fprintf(stderr, "%s: unknown parameter '%s' (see "
                    "--list-params)\n", prog, list_steps_name);
            dp4_native_destroy(ctx);
            return 2;
        }
        print_param_steps(p);
        dp4_native_destroy(ctx);
        return 0;
    }

    if (do_list_params) {
        int k, n = dp4_native_param_count(ctx);
        for (k = 0; k < n; k++) {
            const dp4_native_param_info *p = dp4_native_param_at(ctx, k);
            if (p)
                printf("%-20s %s\n", p->name ? p->name : "",
                       p->range_text ? p->range_text : "");
        }
        dp4_native_destroy(ctx);
        return 0;
    }

    if (do_list_presets) {
        list_presets(program);
        dp4_native_destroy(ctx);
        return 0;
    }

    if (in_path) {
        if (source_set) {
            fprintf(stderr, "%s: --in cannot be combined with --source\n",
                    prog);
            rc = 2;
            goto done;
        }
        if (size_set) {
            fprintf(stderr, "%s: --in cannot be combined with "
                    "--samples/--seconds; use --tail for extra length\n",
                    prog);
            rc = 2;
            goto done;
        }
        if (rate_set) {
            fprintf(stderr, "%s: --in cannot be combined with --rate; the "
                    "output rate follows the input WAV\n", prog);
            rc = 2;
            goto done;
        }
        if (tail < 0.0) {
            fprintf(stderr, "%s: --tail must not be negative\n", prog);
            rc = 2;
            goto done;
        }
        if (!out_set && !do_dump && !do_list && !do_list_presets) {
            fprintf(stderr, "%s: an output WAV path is required with --in\n",
                    prog);
            rc = 2;
            goto done;
        }
    } else if (tail_set) {
        fprintf(stderr, "%s: --tail requires --in\n", prog);
        rc = 2;
        goto done;
    }

    if (rate_set) {
        if (rate_opt < 1000.0 || rate_opt > 768000.0) {
            fprintf(stderr, "%s: --rate must be 1000..768000 Hz\n", prog);
            rc = 2;
            goto done;
        }
    }

    /* Select the base block, then rebuild the engine in record state and
     * expand the block in record order.  The interpreter's preset path is
     * record writes followed by dp4_param_expand(); a factory base can leave
     * stale branch-dependent GPRs, so the same record+apply path is used for
     * every preset including factory. */
    if (!strcmp(state, "preset")) {
        if (!strcmp(preset, "factory")) {
            if (dp4_native_get_block(ctx, block)) {
                fprintf(stderr, "%s: cannot read the factory block\n", prog);
                rc = 1;
                goto done;
            }
        } else {
            int by_offset = 0;
            uint32_t offset = 0;
            const dp4_native_preset *found = find_preset(program, preset,
                                                         &by_offset, &offset);
            if (!found) {
                if (by_offset) {
                    fprintf(stderr, "%s: no preset for program %d at ROM "
                            "offset 0x%05X\n", prog, program, (unsigned)offset);
                } else {
                    fprintf(stderr, "%s: no preset named \"%s\" for program "
                            "%d\n", prog, preset, program);
                }
                rc = 1;
                goto done;
            }
            memcpy(block, found->block, sizeof block);
        }
        if (block[0] != program) {
            fprintf(stderr, "%s: preset block is for program %u, not %d\n",
                    prog, block[0], program);
            rc = 1;
            goto done;
        }
        if (dp4_native_reset(ctx, DP4_STATE_RECORD)) {
            fprintf(stderr, "%s: reset failed\n", prog);
            rc = 1;
            goto done;
        }
        if (dp4_native_apply_block(ctx, block)) {
            fprintf(stderr, "%s: cannot apply the parameter block\n", prog);
            rc = 1;
            goto done;
        }
        for (i = 0; i < n_sets; i++) {
            int r = apply_set(ctx, sets[i], raw_values, prog);
            if (r) {
                rc = r;
                goto done;
            }
        }
        if (n_sets) {
            /* Expand the whole edited block in record order. */
            if (dp4_native_get_block(ctx, block)) {
                fprintf(stderr, "%s: cannot read the parameter block\n", prog);
                rc = 1;
                goto done;
            }
            if (dp4_native_apply_block(ctx, block)) {
                fprintf(stderr, "%s: cannot apply the parameter block\n", prog);
                rc = 1;
                goto done;
            }
        }
    } else {
        if (dp4_native_reset(ctx, DP4_STATE_RECORD)) {
            fprintf(stderr, "%s: reset failed\n", prog);
            rc = 1;
            goto done;
        }
    }

    if (do_dump) {
#ifdef DP4_NATIVE_DEBUG
        dp4_native_gpr_write writes[512];
        int bank = 0, instructions = 0, n;
        unsigned offset = 0;

        dp4_native_record_info(program, &bank, &offset, &instructions);
        printf("program %d  %s  record 0x%06X  bank %d  %d instructions\n",
               program,
               dp4_native_program_find(program)->name,
               (unsigned)offset, bank, instructions);
        printf("state %s  source %s\n", state, source);
        printf("record writes:\n");
        n = dp4_native_record_writes(program, writes, 512);
        if (n < 0) {
            fprintf(stderr, "%s: cannot read the record writes\n", prog);
            rc = 1;
            goto done;
        }
        dump_writes("R", writes, n);
        if (!strcmp(state, "preset")) {
            printf("preset block:");
            for (i = 0; i < DP4_BLOCK_LEN; i++) printf(" %02X", block[i]);
            printf("\npreset writes:\n");
            n = dp4_native_block_writes(ctx, block, writes, 512);
            if (n < 0) {
                fprintf(stderr, "%s: cannot expand the preset block\n", prog);
                rc = 1;
                goto done;
            }
            dump_writes("P", writes, n);
        }
        rc = 0;
        goto done;
#else
        (void)do_dump;
#endif
    }

    if (in_path) {
        if (!strcmp(in_path, out_path)) {
            fprintf(stderr, "%s: input and output paths are the same\n", prog);
            rc = 2;
            goto done;
        }
        if (dp4_wav_reader_open(&rd, in_path, err, sizeof err)) {
            fprintf(stderr, "%s: %s\n", prog, err);
            rc = 1;
            goto done;
        }
        have_input = 1;
        input.rd = &rd;
        input.cap = 4096;
        input.left = malloc((size_t)input.cap * sizeof(float));
        input.right = malloc((size_t)input.cap * sizeof(float));
        if (!input.left || !input.right) {
            fprintf(stderr, "%s: out of memory for the input buffer\n", prog);
            rc = 1;
            goto done;
        }
        out_rate = rd.rate;
        out_frames = (long long)rd.frames
                   + (long long)llround(tail * (double)rd.rate);
        native_frames = (long long)llround((double)out_frames
                         * DP4_NATIVE_SAMPLE_RATE / (double)out_rate);
        use_in_rs = (rd.rate != (unsigned)DP4_NATIVE_SAMPLE_RATE);
        if (use_in_rs && dp4_rs_init(&in_rs, (double)rd.rate,
                                     DP4_NATIVE_SAMPLE_RATE)) {
            fprintf(stderr, "%s: cannot initialise the input resampler\n",
                    prog);
            rc = 1;
            goto done;
        }
    } else {
        if (samples <= 0) samples = 144000;
        out_rate = rate_set ? (unsigned)llround(rate_opt)
                            : (unsigned)DP4_NATIVE_SAMPLE_RATE;
        native_frames = samples;
        out_frames = (long long)llround((double)native_frames
                         * (double)out_rate / DP4_NATIVE_SAMPLE_RATE);
    }

    if (out_frames < 0 || out_frames > 500000000LL) {
        fprintf(stderr, "%s: output would be %lld frames; the WAV writer "
                "supports at most 500000000\n", prog, out_frames);
        rc = 1;
        goto done;
    }

    use_out_rs = (out_rate != (unsigned)DP4_NATIVE_SAMPLE_RATE);
    if (use_out_rs && dp4_rs_init(&out_rs, DP4_NATIVE_SAMPLE_RATE,
                                  (double)out_rate)) {
        fprintf(stderr, "%s: cannot initialise the output resampler\n", prog);
        rc = 1;
        goto done;
    }

    if (dp4_wav_open(&wav, out_path, (int)out_frames, out_rate,
                     err, sizeof err)) {
        fprintf(stderr, "%s: %s\n", prog, err);
        rc = 1;
        goto done;
    }

    {
        long long nf;

        for (nf = 0; nf < native_frames; nf++) {
            float in_l = 0.0f, in_r = 0.0f;
            float out_l = 0.0f, out_r = 0.0f;

            if (have_input) {
                if (use_in_rs) {
                    while (!dp4_rs_pull(&in_rs, &in_l, &in_r)) {
                        float sl = 0.0f, sr = 0.0f;
                        int got = dp4_input_frame(&input, &sl, &sr,
                                                  err, sizeof err);
                        if (got < 0) {
                            fprintf(stderr, "%s: %s\n", prog, err);
                            dp4_wav_close(&wav, NULL, 0);
                            rc = 1;
                            goto done;
                        }
                        if (got == 0) { sl = 0.0f; sr = 0.0f; }
                        dp4_rs_push(&in_rs, sl, sr);
                    }
                } else {
                    int got = dp4_input_frame(&input, &in_l, &in_r,
                                              err, sizeof err);
                    if (got < 0) {
                        fprintf(stderr, "%s: %s\n", prog, err);
                        dp4_wav_close(&wav, NULL, 0);
                        rc = 1;
                        goto done;
                    }
                    if (got == 0) { in_l = 0.0f; in_r = 0.0f; }
                }
            } else if (!strcmp(source, "imp")) {
                in_l = (nf == 0) ? 0.5f : 0.0f;
                in_r = (nf == 0) ? 0.5f : 0.0f;
            } else if (!strcmp(source, "dc")) {
                in_l = 0.1f; in_r = 0.1f;
            } else {
                rng = rng * 1103515245u + 12345u;
                in_l = (float)((int32_t)(rng >> 8) % 20000) / 32768.0f;
                rng = rng * 1103515245u + 12345u;
                in_r = (float)((int32_t)(rng >> 8) % 20000) / 32768.0f;
            }

            dp4_native_process(ctx, &in_l, &in_r, &out_l, &out_r, 1);

            if (use_out_rs) {
                float ol = 0.0f, orr = 0.0f;
                int16_t ql = dp4_s16(out_l, &clipped);
                int16_t qr = dp4_s16(out_r, &clipped);

                /* Quantise before resampling so the fixed-point engine's
                 * sub-LSB limit cycle cannot be summed into audible noise. */
                dp4_rs_push(&out_rs, (float)ql / 32767.0f,
                            (float)qr / 32767.0f);
                while (dp4_rs_pull(&out_rs, &ol, &orr)) {
                    if (written < out_frames) {
                        int16_t sl = dp4_s16(ol, &clipped);
                        int16_t sr = dp4_s16(orr, &clipped);
                        if (dp4_emit_s16(&wav, written, sl, sr, &first,
                                         &peak, &energy, err, sizeof err)) {
                            fprintf(stderr, "%s: %s\n", prog, err);
                            dp4_wav_close(&wav, NULL, 0);
                            rc = 1;
                            goto done;
                        }
                        written++;
                    }
                }
            } else if (written < out_frames) {
                int16_t sl = dp4_s16(out_l, &clipped);
                int16_t sr = dp4_s16(out_r, &clipped);
                if (dp4_emit_s16(&wav, written, sl, sr, &first,
                                 &peak, &energy, err, sizeof err)) {
                    fprintf(stderr, "%s: %s\n", prog, err);
                    dp4_wav_close(&wav, NULL, 0);
                    rc = 1;
                    goto done;
                }
                written++;
            }
        }

        if (use_out_rs) {
            float ol = 0.0f, orr = 0.0f;
            dp4_rs_flush(&out_rs);
            while (dp4_rs_pull(&out_rs, &ol, &orr)) {
                if (written < out_frames) {
                    int16_t sl = dp4_s16(ol, &clipped);
                    int16_t sr = dp4_s16(orr, &clipped);
                    if (dp4_emit_s16(&wav, written, sl, sr, &first,
                                     &peak, &energy, err, sizeof err)) {
                        fprintf(stderr, "%s: %s\n", prog, err);
                        dp4_wav_close(&wav, NULL, 0);
                        rc = 1;
                        goto done;
                    }
                    written++;
                }
            }
        }

        /* Trim/pad to the exact length promised by the header. */
        while (written < out_frames) {
            if (dp4_emit_s16(&wav, written, 0, 0, &first,
                             &peak, &energy, err, sizeof err)) {
                fprintf(stderr, "%s: %s\n", prog, err);
                dp4_wav_close(&wav, NULL, 0);
                rc = 1;
                goto done;
            }
            written++;
        }
    }
    if (dp4_wav_close(&wav, err, sizeof err)) {
        fprintf(stderr, "%s: %s\n", prog, err);
        rc = 1;
        goto done;
    }

    if (have_input) {
        printf("wrote %s: %lld frames at %u Hz (from %s: %ld frames at "
               "%u Hz), first nonzero at %lld, peak %.6f, rms %.6f, "
               "clipped %lld\n",
               out_path, out_frames, out_rate, in_path, rd.frames, rd.rate,
               first, peak,
               out_frames > 0
                   ? sqrt(energy / (2.0 * (double)out_frames)) : 0.0,
               clipped);
    } else {
        printf("wrote %s: %lld frames at %u Hz, first nonzero at %lld, "
               "peak %.6f, rms %.6f\n",
               out_path, out_frames, out_rate, first, peak,
               out_frames > 0
                   ? sqrt(energy / (2.0 * (double)out_frames)) : 0.0);
    }
    rc = 0;

done:
    if (input.left) free(input.left);
    if (input.right) free(input.right);
    dp4_rs_free(&in_rs);
    dp4_rs_free(&out_rs);
    dp4_wav_reader_close(&rd, NULL, 0);
    dp4_native_destroy(ctx);
    return rc;
}
