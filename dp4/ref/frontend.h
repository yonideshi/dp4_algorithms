/* frontend.h - shared CLI/render front end for dp4_render and the per-algorithm
 * binaries.
 *
 * dp4_render and <algo>_render are the same renderer over the generic ES5510 engine;
 * a per-algorithm binary only supplies a default program slot, a display
 * name, and an optional manual-name parameter table.  native/standalone renderer
 * supplies engine hooks instead, so the same CLI drives the generated native
 * engine.
 */
#ifndef DP4_FRONTEND_H
#define DP4_FRONTEND_H

#include "dp4_types.h"
#include "param_desc.h"
#include "program.h"

/* A catalog turns --program into a full option set.  When catalog is NULL the
 * front end keeps its original per-algorithm behaviour. */
typedef struct dp4_frontend_opts dp4_frontend_opts_t;

typedef struct {
    int program;
    const char *name;
    const char *slug;
    const char *display_name;
    int available;
    const char *status_text;
} dp4_frontend_program_info_t;

typedef struct dp4_frontend_catalog {
    int (*count)(void);
    int (*at)(int index, dp4_frontend_program_info_t *out);
    int (*find)(int program, dp4_frontend_program_info_t *out);
    int (*for_program)(int program, dp4_frontend_opts_t *out);
} dp4_frontend_catalog_t;

struct dp4_frontend_opts {
    int default_program;           /* 1 for dp4_render                        */
    const char *display_name;      /* NULL for dp4_render                     */
    const char *default_wav;       /* NULL -> basename(argv[0]) + ".wav"      */
    const dp4_param_desc_t *params;/* NULL: no --set / --list-params      */
    int nparams;
    int allow_input;               /* engines supporting host WAV I/O     */

    /* Optional engine hooks.  When engine_init is NULL the shared
     * dp4_engine_* implementation is used. */
    void *(*engine_init)(void);
    void (*engine_apply)(void *ctx, const dp4_reg_write_t *w, int n);
    void (*engine_process)(void *ctx, float in_l, float in_r,
                           float *out_l, float *out_r);
    void (*engine_free)(void *ctx);

    const dp4_frontend_catalog_t *catalog; /* NULL for per-algorithm wrappers */
};

/* Run the shared renderer.  Returns a process exit code. */
int dp4_frontend_run(int argc, char **argv, const dp4_frontend_opts_t *opts);

#endif /* DP4_FRONTEND_H */
