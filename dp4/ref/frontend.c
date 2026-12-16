/* frontend.c - shared CLI/render front end for dp4_render and the per-algorithm
 * binaries.
 *
 * The renderer is algorithm-agnostic: the program record supplies the
 * instruction image, GPR block and serial ports; a preset supplies the
 * run-time GPR writes.  A per-algorithm binary only changes the default
 * program slot, the display name, the default WAV name, an optional
 * manual-name parameter table, and an optional engine hook.
 */
#include <ctype.h>
#include <errno.h>
#include <getopt.h>
#include <limits.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "dp4_types.h"
#include "es5510.h"
#include "param_desc.h"
#include "program.h"
#include "paramvm.h"
#include "engine.h"
#include "wav.h"
#include "resample.h"
#include "frontend.h"

#define MAX_WRITES 512
#define MAX_SETS 64

static void usage(FILE *out, const char *prog, const dp4_frontend_opts_t *opts,
                  const char *default_wav)
{
    fprintf(out,
        "Usage: %s [samples] [out.wav] [options]\n"
        "\n"
        "Renderer for a DP/4 V1.15 program record.\n"
        "\n"
        "  --program ID|NAME  program slot 0..61, or a catalog name/slug "
        "(default %d)\n"
        "  --state MODE       preset (default) or record\n"
        "  --preset NAME      preset name, ROM offset (0x...), or factory\n"
        "  --source SRC       imp (default), dc, random\n"
        "  --seconds S        render S seconds at 35.7 kHz\n"
        "  --samples N        render N samples (default 144000)\n"
        "  --rom-dir DIR      directory containing DP4 ROM images\n"
        "                     (DP4_V115_ucode.bin and DP4_V115_os.bin)\n"
        "  --list             list the 62 program slots\n"
        "  --list-presets     list 1U presets for the selected program\n"
        "  --dump-gprs        print record and preset GPR writes, then exit\n",
        prog, opts ? opts->default_program : 1);
    if (opts && opts->allow_input) {
        fprintf(out,
            "  --in FILE          process a 16-bit PCM WAV file\n"
            "  --out FILE         output WAV path (required with --in)\n"
            "  --tail SECONDS     extra tail after the input (default 0)\n"
            "  --rate HZ          output rate for synthetic renders\n");
    }
    if (opts && opts->params) {
        fprintf(out,
            "  --set NAME=VALUE   set a manual parameter (repeatable)\n"
            "  --list-params      list the manual parameters, then exit\n"
            "  --list-steps NAME  list one parameter's steps, then exit\n"
            "  --raw-values       interpret --set values as raw block bytes\n");
    }
    fprintf(out,
        "  --help             this text\n"
        "\n"
        "The default output is %s.  `record` keeps the record's\n"
        "load-time GPR block; `preset` applies the selected block through the\n"
        "OS parameter VM.  Mix and Volume are external to the DSP program and\n"
        "are not modelled.\n",
        default_wav ? default_wav : "dp4_render.wav");
}

/* All user-facing names come from argv[0]; opts->display_name is descriptive
 * metadata, never a CLI identity. */
static const char *prog_basename(const char *path)
{
    const char *base = path ? path : "";
    const char *p;
    for (p = base; *p; p++)
        if (*p == '/' || *p == '\\') base = p + 1;
    return base;
}

/* Exact catalog lookup spelling: fold case, drop separators and spell digit
 * words as digits ("eight voice chorus" -> "8voicechorus"). */
static void normalize_exact(const char *text, char *out, size_t cap)
{
    static const char *const words[10] = {
        "zero", "one", "two", "three", "four",
        "five", "six", "seven", "eight", "nine"
    };
    const char *p = text;
    size_t j = 0;
    if (!text || !cap) { if (cap) out[0] = '\0'; return; }
    while (*p && j + 1 < cap) {
        char token[32];
        size_t k = 0, len, d;
        int digit = -1;
        while (*p && !isalnum((unsigned char)*p)) p++;
        if (!*p) break;
        while (*p && isalnum((unsigned char)*p) && k + 1 < sizeof token)
            token[k++] = (char)tolower((unsigned char)*p++);
        while (*p && isalnum((unsigned char)*p)) p++;
        len = k; token[len] = '\0';
        for (d = 0; d < 10; d++) {
            if (!strcmp(token, words[d])) { digit = (int)d; break; }
        }
        if (digit >= 0) {
            out[j++] = (char)('0' + digit);
        } else {
            for (k = 0; k < len && j + 1 < cap; k++)
                out[j++] = token[k];
        }
    }
    out[j] = '\0';
}

/* Case/separator-insensitive spelling used by the text fallback. */
static int next_norm_char(const char **p)
{
    while (**p && !isalnum((unsigned char)**p)) (*p)++;
    if (!**p) return 0;
    return tolower((unsigned char)*(*p)++);
}

static int norm_equal(const char *a, const char *b)
{
    if (!a || !b) return 0;
    for (;;) {
        int ca = next_norm_char(&a);
        int cb = next_norm_char(&b);
        if (ca != cb) return 0;
        if (!ca) return 1;
    }
}

static void catalog_list(FILE *out, const dp4_frontend_catalog_t *cat)
{
    int i, n = cat->count();
    fprintf(out, "%-4s %-28s %-24s %s\n",
            "ID", "Name", "Slug", "Status");
    for (i = 0; i < n; i++) {
        dp4_frontend_program_info_t info;
        if (!cat->at(i, &info)) continue;
        fprintf(out, "%-4d %-28.28s %-24.24s %s\n",
                info.program,
                info.name ? info.name : "?",
                info.slug ? info.slug : "?",
                info.status_text ? info.status_text : "");
    }
}

/* Resolve a textual program spelling through a catalog.  Each entry counts
 * once, even when name and slug both match.  Returns 1 on a unique match,
 * 0 when nothing matched, and sets *ambiguous for multiple matches. */
static int resolve_catalog_text(const dp4_frontend_catalog_t *cat,
                                const char *text,
                                dp4_frontend_program_info_t *info,
                                int *ambiguous)
{
    char query[256], name[256], slug[256];
    dp4_frontend_program_info_t cur, found;
    int i, count = cat->count(), matches = 0;
    if (ambiguous) *ambiguous = 0;
    if (!text || !*text) return 0;

    normalize_exact(text, query, sizeof query);
    if (query[0]) {
        for (i = 0; i < count; i++) {
            if (!cat->at(i, &cur)) continue;
            normalize_exact(cur.name ? cur.name : "", name, sizeof name);
            normalize_exact(cur.slug ? cur.slug : "", slug, sizeof slug);
            if (strcmp(query, name) == 0 || strcmp(query, slug) == 0) {
                if (!matches) found = cur;
                matches++;
            }
        }
        if (matches) {
            if (matches > 1) { if (ambiguous) *ambiguous = 1; return 0; }
            *info = found;
            return 1;
        }
    }

    matches = 0;
    for (i = 0; i < count; i++) {
        if (!cat->at(i, &cur)) continue;
        if (norm_equal(text, cur.name) || norm_equal(text, cur.slug) ||
            norm_equal(text, cur.display_name)) {
            if (!matches) found = cur;
            matches++;
        }
    }
    if (matches > 1) { if (ambiguous) *ambiguous = 1; return 0; }
    if (matches == 1) { *info = found; return 1; }
    return 0;
}

static const char *serial_name(uint8_t r)
{
    switch (r) {
    case ES5510_SER0R: return "SER0R";
    case ES5510_SER0L: return "SER0L";
    case ES5510_SER1R: return "SER1R";
    case ES5510_SER1L: return "SER1L";
    case ES5510_SER2R: return "SER2R";
    case ES5510_SER2L: return "SER2L";
    case ES5510_SER3R: return "SER3R";
    case ES5510_SER3L: return "SER3L";
    default: return "-";
    }
}

static const char *reg_name(uint8_t r, char *buf, size_t len)
{
    if (r < 0xC0) {
        snprintf(buf, len, "r%02X", r);
        return buf;
    }
    if (r >= ES5510_SER0R && r <= ES5510_SER3L)
        return serial_name(r);
    switch (r) {
    case ES5510_MACL: return "MACL";
    case ES5510_MAC: return "MAC";
    case ES5510_MEMSIZ: return "MEMSIZ";
    case ES5510_DLENGTH: return "DLENGTH";
    case ES5510_ABASE: return "ABASE";
    case ES5510_BBASE: return "BBASE";
    case ES5510_DBASE: return "DBASE";
    case ES5510_SIGREG: return "SIGREG";
    case ES5510_CCR: return "CCR";
    case ES5510_CMR: return "CMR";
    default:
        snprintf(buf, len, "0x%02X", r);
        return buf;
    }
}

static void print_ports(char *dst, size_t len, const uint8_t *p, int n)
{
    int i;
    size_t used = 0;
    dst[0] = 0;
    for (i = 0; i < n; i++) {
        int w = snprintf(dst + used, len - used, "%s%s",
                         i ? "," : "", serial_name(p[i]));
        if (w < 0 || (size_t)w >= len - used) break;
        used += (size_t)w;
    }
    if (!used) snprintf(dst, len, "-");
}

static int list_programs(const dp4_rom_t *rom, char *err, size_t errlen)
{
    int slot;
    char in[64], out[64];

    printf("slot  name                 record    insns  END  in        out\n");
    for (slot = 0; slot < DP4_MAX_PROGRAMS; slot++) {
        dp4_program_t p;
        if (dp4_program_load(rom, slot, &p, err, errlen)) {
            printf("%4d  %-20s  (no record: %s)\n", slot, "?", err);
            continue;
        }
        print_ports(in, sizeof in, p.in_ports, p.n_in);
        print_ports(out, sizeof out, p.out_ports, p.n_out);
        printf("%4d  %-20s  0x%06X  %5d  %3d  %-9s %s\n",
               slot, p.name, p.record_offset, p.ninstr, p.end_index, in, out);
    }
    return 0;
}

static int list_presets(const dp4_rom_t *rom, int slot, char *err, size_t errlen)
{
    dp4_preset_t *list = NULL;
    int n = 0, i;

    if (dp4_preset_scan(rom, slot, &list, &n, err, errlen))
        return -1;
    printf("program %d: %d clean 1U preset%s\n", slot, n, n == 1 ? "" : "s");
    for (i = 0; i < n; i++) {
        const uint8_t *b = list[i].block;
        printf("  0x%05X  %-20s %02X %02X %02X %02X %02X %02X %02X %02X ...\n",
               list[i].rom_offset, list[i].name,
               b[0], b[1], b[2], b[3], b[4], b[5], b[6], b[7]);
    }
    dp4_preset_list_free(list);
    return 0;
}

static void dump_writes(const char *tag, const dp4_reg_write_t *w, int n)
{
    int i;
    char buf[16];
    for (i = 0; i < n; i++)
        printf("%s %-8s = %06X\n", tag,
               reg_name(w[i].idx, buf, sizeof buf), w[i].val);
}

static long clamp_long(long v, long lo, long hi)
{
    if (v < lo) return lo;
    if (v > hi) return hi;
    return v;
}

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

/* Resolve a display label (or "Inf"/"Infinity") to a raw block value. */
static int step_raw_for_label(const dp4_param_desc_t *p, const char *text,
                              long *raw)
{
    int i;

    if (!p || !text || !p->steps || p->step_count <= 0) return -1;
    for (i = 0; i < p->step_count; i++) {
        if (text_equal(p->steps[i].label, text)) {
            *raw = (long)p->min_raw + i;
            return 0;
        }
    }
    if (p->inf_step >= 0 &&
        (text_equal(text, "inf") || text_equal(text, "infinity"))) {
        *raw = (long)p->min_raw + p->inf_step;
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

static void print_param_steps(const dp4_param_desc_t *p)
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

/* Apply one NAME=VALUE override to the 34-byte Algorithm Parameter Block.
 * Returns 0 on success, 2 on a user error (already reported). */
static int apply_set(uint8_t block[DP4_BLOCK_LEN], const char *spec,
                     int raw_mode, const dp4_frontend_opts_t *opts,
                     const char *prog)
{
    const dp4_param_desc_t *p = NULL;
    const char *eq, *val_text, *vt;
    char name[128];
    char *ns, *ne;
    size_t nlen;
    int i, k, raw, want_raw;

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

    for (k = 0; k < opts->nparams; k++) {
        if (!strcmp(opts->params[k].name, ns)) {
            p = &opts->params[k];
            break;
        }
    }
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

    want_raw = raw_mode;
    vt = val_text;
    if (!want_raw && !strncmp(vt, "raw:", 4)) {
        want_raw = 1;
        vt += 4;
    }

    if (want_raw) {
        long v;
        if (parse_long(vt, &v)) {
            fprintf(stderr, "%s: bad raw value '%s' for parameter '%s'\n",
                    prog, vt, p->name);
            return 2;
        }
        raw = (int)clamp_long(v, p->min_raw, p->max_raw);
    } else {
        double d;
        long label_raw;

        if (parse_double(vt, &d) == 0) {
            if (p->kind == DP4_PARAM_PANEL) {
                long panel;
                if (!p->panel_to_raw) {
                    fprintf(stderr, "%s: parameter '%s' has no panel table\n",
                            prog, p->name);
                    return 2;
                }
                if (p->value_step > 0.0 && p->value_step != 1.0) {
                    double r = (d - p->min_value) / p->value_step;
                    raw = (int)clamp_long(lround(r), 0,
                                          p->max_raw - p->min_raw) +
                          p->min_raw;
                } else {
                    panel = clamp_long(lround(d), p->min_panel,
                                       p->max_panel);
                    raw = p->panel_to_raw[panel - p->min_panel];
                }
            } else if (p->kind == DP4_PARAM_WORD16) {
                long lo = lround(p->min_value);
                long hi = lround(p->max_value);
                if (hi < lo) {
                    lo = p->min_raw;
                    hi = p->max_raw;
                }
                raw = (int)clamp_long(lround(d), lo, hi);
            } else if (p->kind == DP4_PARAM_TABLE) {
                double bestd;
                int best;
                if (!p->raw_to_value) {
                    fprintf(stderr, "%s: parameter '%s' has no value "
                            "table\n", prog, p->name);
                    return 2;
                }
                if (p->inf_step >= 0 &&
                    (isinf(d) || d >= 1e30)) {
                    raw = p->min_raw + p->inf_step;
                } else {
                    best = p->min_raw;
                    bestd = fabs((double)p->raw_to_value[best] - d);
                    for (i = p->min_raw + 1; i <= p->max_raw; i++) {
                        double dd = fabs((double)p->raw_to_value[i] - d);
                        if (dd < bestd) {
                            bestd = dd;
                            best = i;
                        }
                    }
                    raw = best;
                }
            } else {
                fprintf(stderr, "%s: parameter '%s' has an unknown kind\n",
                        prog, p->name);
                return 2;
            }
        } else if (step_raw_for_label(p, vt, &label_raw) == 0) {
            raw = (int)label_raw;
        } else if (p->zero_label && text_equal(vt, p->zero_label)) {
            raw = 0;
        } else {
            fprintf(stderr, "%s: bad value '%s' for parameter '%s'\n",
                    prog, vt, p->name);
            return 2;
        }
        raw = (int)clamp_long(raw, p->min_raw, p->max_raw);
    }

    if (p->kind == DP4_PARAM_WORD16) {
        if (p->block_bytes != 2) {
            fprintf(stderr, "%s: parameter '%s' is not a 16-bit field\n",
                    prog, p->name);
            return 2;
        }
        block[p->block_offset] = (uint8_t)((raw >> 8) & 0xFF);
        block[p->block_offset + 1] = (uint8_t)(raw & 0xFF);
    } else {
        if (p->block_bytes != 1) {
            fprintf(stderr, "%s: parameter '%s' is not a byte field\n",
                    prog, p->name);
            return 2;
        }
        block[p->block_offset] = (uint8_t)(raw & 0xFF);
    }
    return 0;
}

/* ------------------------------------------------------------------ */
/* WAV input                                                          */
/* ------------------------------------------------------------------ */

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

/* Write one 16-bit stereo frame and update the render statistics.  Returns 0
 * on success. */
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

int dp4_frontend_run(int argc, char **argv, const dp4_frontend_opts_t *opts_in)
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
        { "rom-dir",      required_argument, 0, 'r' },
        { "list",         no_argument,       0, 'l' },
        { "list-presets", no_argument,       0, 'L' },
        { "dump-gprs",    no_argument,       0, 'g' },
        { "set",          required_argument, 0, OPT_SET },
        { "list-params",  no_argument,       0, OPT_LIST_PARAMS },
        { "list-steps",   required_argument, 0, OPT_LIST_STEPS },
        { "raw-values",   no_argument,       0, OPT_RAW_VALUES },
        { "in",           required_argument, 0, OPT_IN },
        { "out",          required_argument, 0, OPT_OUT },
        { "tail",         required_argument, 0, OPT_TAIL },
        { "rate",         required_argument, 0, OPT_RATE },
        { "help",         no_argument,       0, 'h' },
        { 0, 0, 0, 0 }
    };
    const char *prog = prog_basename(argc > 0 && argv ? argv[0] : NULL);
    const dp4_frontend_opts_t *opts = opts_in;
    dp4_frontend_opts_t resolved;
    char default_path[1024];
    const char *default_wav = default_path;
    const char *rom_dir = NULL;
    const char *out_path = NULL;
    const char *state = "preset", *preset = "factory", *source = "imp";
    const char *sets[MAX_SETS];
    const char *program_text = NULL;
    const char *in_path = NULL;
    int n_sets = 0;
    int program = opts ? opts->default_program : 1;
    int samples = 144000, samples_set = 0;
    int size_set = 0, source_set = 0, out_set = 0;
    double tail = 0.0, rate_opt = 0.0;
    int tail_set = 0, rate_set = 0;
    int do_list = 0, do_list_presets = 0, do_dump = 0, do_help = 0;
    int do_list_params = 0, raw_values = 0;
    int do_list_steps = 0;
    const char *list_steps_name = NULL;
    int preset_set = 0, opt;
    dp4_rom_t rom;
    dp4_program_t prog_rec;
    dp4_engine_t eng;
    void *ectx = NULL;
    dp4_reg_write_t rec_writes[MAX_WRITES], pre_writes[MAX_WRITES];
    int n_rec = 0, n_pre = 0;
    uint8_t block[DP4_BLOCK_LEN];
    char err[256];
    dp4_wav_t wav;
    dp4_wav_reader_t rd;
    dp4_input_t input;
    dp4_rs_t in_rs, out_rs;
    int have_input = 0, use_in_rs = 0, use_out_rs = 0;
    long long native_frames = 0, out_frames = 0, written = 0;
    unsigned out_rate = (unsigned)DP4_SAMPLE_RATE;
    long long clipped = 0;
    long long first = -1;
    int i, rc = 0;
    double peak = 0.0, energy = 0.0;
    uint32_t rng = 123456789u;

    memset(&rom, 0, sizeof rom);
    memset(&wav, 0, sizeof wav);
    memset(&rd, 0, sizeof rd);
    memset(&input, 0, sizeof input);
    memset(&in_rs, 0, sizeof in_rs);
    memset(&out_rs, 0, sizeof out_rs);
    memset(&resolved, 0, sizeof resolved);

    if (!*prog) prog = "dp4_render";
    if (opts && opts->default_wav) default_wav = opts->default_wav;
    else snprintf(default_path, sizeof default_path, "%s.wav", prog);
    out_path = default_wav;

    optind = 1;
    while ((opt = getopt_long(argc, argv, "p:S:P:s:t:n:r:lLgh",
                              longopts, NULL)) != -1) {
        switch (opt) {
        case 'p':
            program_text = optarg;  /* last --program wins */
            program = atoi(optarg); /* used when there is no catalog */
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
            samples = (int)(atof(optarg) * DP4_SAMPLE_RATE + 0.5);
            samples_set = 1;
            size_set = 1;
            break;
        case 'n':
            samples = atoi(optarg);
            samples_set = 1;
            size_set = 1;
            break;
        case 'r':
            rom_dir = optarg;
            break;
        case 'l':
            do_list = 1;
            break;
        case 'L':
            do_list_presets = 1;
            break;
        case 'g':
            do_dump = 1;
            break;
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
            usage(stderr, prog, opts,
                  (opts && opts->default_wav) ? opts->default_wav : default_wav);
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

    /* The registry catalog can answer --list without loading the ROM. */
    if (opts && opts->catalog && do_list) {
        catalog_list(stdout, opts->catalog);
        return 0;
    }

    /* Catalog-backed CLIs resolve --program (ID, name or slug) here; the
     * resolved option set then drives help, parameter options and rendering. */
    if (opts && opts->catalog && program_text && *program_text) {
        dp4_frontend_program_info_t info;
        char *end = NULL;
        long id;
        int numeric = 0, ok = 0, ambiguous = 0;

        errno = 0;
        id = strtol(program_text, &end, 10);
        if (!errno && end != program_text && *end == '\0' &&
            id >= 0 && id <= INT_MAX) {
            numeric = 1;
            if (opts->catalog->find)
                ok = opts->catalog->find((int)id, &info);
        }
        if (!numeric)
            ok = resolve_catalog_text(opts->catalog, program_text, &info,
                                      &ambiguous);
        if (ambiguous) {
            fprintf(stderr,
                    "%s: --program '%s' is ambiguous; use a numeric ID or an "
                    "exact name/slug (see --list)\n", prog, program_text);
            catalog_list(stderr, opts->catalog);
            return 2;
        }
        if (!ok) {
            fprintf(stderr, "%s: unknown native program '%s' (see --list)\n",
                    prog, program_text);
            return 2;
        }
        if (!info.available) {
            fprintf(stderr,
                    "%s: program %d (%s) has no native engine [%s]; see --list\n",
                    prog, info.program,
                    info.display_name ? info.display_name : "?",
                    info.status_text ? info.status_text : "unavailable");
            return 2;
        }
        if (!opts->catalog->for_program) {
            fprintf(stderr, "%s: catalog cannot resolve --program '%s'\n",
                    prog, program_text);
            return 2;
        }
        resolved = *opts;
        if (!opts->catalog->for_program(info.program, &resolved)) {
            fprintf(stderr, "%s: cannot load program %d ('%s') from the "
                    "catalog\n", prog, info.program, program_text);
            return 2;
        }
        resolved.catalog = opts->catalog;
        program = info.program;
        opts = &resolved;
        if (!out_set)
            out_path = opts->default_wav ? opts->default_wav : default_wav;
    }

    if (do_help) {
        usage(stdout, prog, opts,
              (opts && opts->default_wav) ? opts->default_wav : default_wav);
        return 0;
    }

    /* Deferred until after resolution: a catalog program may supply a
     * parameter table that the wrapper's default entry did not. */
    if (n_sets && (!opts || !opts->params)) {
        fprintf(stderr, "%s: --set requires an algorithm parameter table\n",
                prog);
        return 2;
    }
    if (do_list_params && (!opts || !opts->params)) {
        fprintf(stderr, "%s: --list-params requires an algorithm "
                "parameter table\n", prog);
        return 2;
    }
    if (raw_values && (!opts || !opts->params)) {
        fprintf(stderr, "%s: --raw-values requires an algorithm "
                "parameter table\n", prog);
        return 2;
    }
    if (do_list_steps && (!opts || !opts->params)) {
        fprintf(stderr, "%s: --list-steps requires an algorithm "
                "parameter table\n", prog);
        return 2;
    }
    if (do_list_steps) {
        int k;
        for (k = 0; k < opts->nparams; k++) {
            if (!strcmp(opts->params[k].name, list_steps_name)) {
                print_param_steps(&opts->params[k]);
                return 0;
            }
        }
        fprintf(stderr, "%s: unknown parameter '%s' (see --list-params)\n",
                prog, list_steps_name);
        return 2;
    }
    if (do_list_params) {
        int k;
        for (k = 0; k < opts->nparams; k++)
            printf("%-20s %s\n", opts->params[k].name,
                   opts->params[k].range_text);
        return 0;
    }

    if (in_path) {
        if (!opts || !opts->allow_input) {
            fprintf(stderr, "%s: --in is not supported by this binary\n", prog);
            return 2;
        }
        if (source_set) {
            fprintf(stderr, "%s: --in cannot be combined with --source\n",
                    prog);
            return 2;
        }
        if (size_set) {
            fprintf(stderr, "%s: --in cannot be combined with "
                    "--samples/--seconds; use --tail for extra length\n",
                    prog);
            return 2;
        }
        if (rate_set) {
            fprintf(stderr, "%s: --in cannot be combined with --rate; the "
                    "output rate follows the input WAV\n", prog);
            return 2;
        }
        if (tail < 0.0) {
            fprintf(stderr, "%s: --tail must not be negative\n", prog);
            return 2;
        }
        if (!out_set && !do_dump && !do_list && !do_list_presets) {
            fprintf(stderr, "%s: an output WAV path is required with --in\n",
                    prog);
            return 2;
        }
    } else if (tail_set) {
        fprintf(stderr, "%s: --tail requires --in\n", prog);
        return 2;
    }

    if (rate_set) {
        if (!opts || !opts->allow_input) {
            fprintf(stderr, "%s: --rate is not supported by this binary\n", prog);
            return 2;
        }
        if (rate_opt < 1000.0 || rate_opt > 768000.0) {
            fprintf(stderr, "%s: --rate must be 1000..768000 Hz\n", prog);
            return 2;
        }
    }

    if (program < 0 || program >= DP4_MAX_PROGRAMS) {
        fprintf(stderr, "%s: program slot must be 0..%d\n",
                prog, DP4_MAX_PROGRAMS - 1);
        return 2;
    }
    if (strcmp(state, "preset") && strcmp(state, "record")) {
        fprintf(stderr, "%s: unknown state '%s' (use preset or record)\n",
                prog, state);
        return 2;
    }
    if (strcmp(source, "imp") && strcmp(source, "dc") && strcmp(source, "random")) {
        fprintf(stderr, "%s: unknown source '%s' (imp, dc, random)\n",
                prog, source);
        return 2;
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

    if (dp4_rom_load(&rom, rom_dir, err, sizeof err)) {
        fprintf(stderr, "%s: %s\n", prog, err);
        return 1;
    }

    if (do_list) {
        rc = list_programs(&rom, err, sizeof err);
        goto done;
    }
    if (do_list_presets) {
        rc = list_presets(&rom, program, err, sizeof err);
        goto done;
    }

    if (dp4_program_load(&rom, program, &prog_rec, err, sizeof err)) {
        fprintf(stderr, "%s: %s\n", prog, err);
        rc = 1;
        goto done;
    }

    memcpy(rec_writes, prog_rec.writes,
           (size_t)prog_rec.nwrites * sizeof(rec_writes[0]));
    n_rec = prog_rec.nwrites;

    if (!strcmp(state, "preset")) {
        if (!strcmp(preset, "factory")) {
            if (dp4_program_factory_block(&rom, program, block, err, sizeof err)) {
                fprintf(stderr, "%s: %s\n", prog, err);
                rc = 1;
                goto done;
            }
        } else {
            dp4_preset_t found;
            if (dp4_preset_find(&rom, program, preset, &found, err, sizeof err)) {
                fprintf(stderr, "%s: %s\n", prog, err);
                rc = 1;
                goto done;
            }
            memcpy(block, found.block, sizeof block);
        }
        if (block[0] != program) {
            fprintf(stderr, "%s: preset block is for program %u, not %d\n",
                    prog, block[0], program);
            rc = 1;
            goto done;
        }
        for (i = 0; i < n_sets; i++) {
            int r = apply_set(block, sets[i], raw_values, opts, prog);
            if (r) {
                rc = r;
                goto done;
            }
        }
        if (dp4_param_expand(&rom, program, block, pre_writes, MAX_WRITES,
                             &n_pre, err, sizeof err)) {
            fprintf(stderr, "%s: %s\n", prog, err);
            rc = 1;
            goto done;
        }
    }

    if (do_dump) {
        printf("program %d  %s  record 0x%06X  bank %d  %d instructions\n",
               prog_rec.slot, prog_rec.name, prog_rec.record_offset,
               prog_rec.bank, prog_rec.ninstr);
        printf("state %s  source %s\n", state, source);
        printf("record writes:\n");
        dump_writes("R", rec_writes, n_rec);
        if (!strcmp(state, "preset")) {
            printf("preset block:");
            for (i = 0; i < DP4_BLOCK_LEN; i++) printf(" %02X", block[i]);
            printf("\npreset writes:\n");
            dump_writes("P", pre_writes, n_pre);
        }
        rc = 0;
        goto done;
    }

    if (in_path) {
        if (!strcmp(in_path, out_path)) {
            fprintf(stderr, "%s: input and output paths are the same\n",
                    prog);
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
                         * DP4_SAMPLE_RATE / (double)out_rate);
        use_in_rs = (rd.rate != (unsigned)DP4_SAMPLE_RATE);
        if (use_in_rs && dp4_rs_init(&in_rs, (double)rd.rate,
                                     DP4_SAMPLE_RATE)) {
            fprintf(stderr, "%s: cannot initialise the input resampler\n",
                    prog);
            rc = 1;
            goto done;
        }
    } else {
        if (samples <= 0) samples = 144000;
        out_rate = rate_set ? (unsigned)llround(rate_opt)
                            : (unsigned)DP4_SAMPLE_RATE;
        native_frames = samples;
        out_frames = (long long)llround((double)native_frames
                         * (double)out_rate / DP4_SAMPLE_RATE);
    }

    if (out_frames < 0 || out_frames > 500000000LL) {
        fprintf(stderr, "%s: output would be %lld frames; the WAV writer "
                "supports at most 500000000\n", prog, out_frames);
        rc = 1;
        goto done;
    }

    use_out_rs = (out_rate != (unsigned)DP4_SAMPLE_RATE);
    if (use_out_rs && dp4_rs_init(&out_rs, DP4_SAMPLE_RATE, (double)out_rate)) {
        fprintf(stderr, "%s: cannot initialise the output resampler\n", prog);
        rc = 1;
        goto done;
    }

    if (opts && opts->engine_init) {
        ectx = opts->engine_init();
        if (!ectx) {
            fprintf(stderr, "%s: engine initialisation failed\n", prog);
            rc = 1;
            goto done;
        }
        if (!strcmp(state, "preset") && opts->engine_apply)
            opts->engine_apply(ectx, pre_writes, n_pre);
    } else {
        dp4_engine_init(&eng, &prog_rec);
        if (!strcmp(state, "preset"))
            dp4_engine_apply_writes(&eng, pre_writes, n_pre);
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

            if (ectx)
                opts->engine_process(ectx, in_l, in_r, &out_l, &out_r);
            else
                dp4_engine_process(&eng, in_l, in_r, &out_l, &out_r);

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
    if (ectx && opts && opts->engine_free) opts->engine_free(ectx);
    dp4_rom_free(&rom);
    return rc;
}
