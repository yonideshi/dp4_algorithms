/* dp4_render.c - generic DP/4 ES5510 interpreter front end.
 *
 * The renderer itself lives in frontend.c; this wrapper is the generic,
 * algorithm-agnostic entry point.  It exposes the generated program catalog so
 * --program accepts numeric IDs and catalog names/slugs, with every program's
 * ROM-derived parameter table.
 */
#include <stdio.h>
#include <string.h>

#include "frontend.h"
#include "program_catalog.h"

static const dp4_frontend_catalog_t interpreter_catalog;

static int info_from_program(const dp4_program_info_t *info,
                             dp4_frontend_program_info_t *out)
{
    if (!info || !out) return 0;
    out->program = info->program;
    out->name = info->name;
    out->slug = info->slug;
    out->display_name = info->display_name;
    out->available = 1;
    out->status_text = "interpreter";
    return 1;
}

static int interpreter_count(void)
{
    return dp4_program_catalog_count();
}

static int interpreter_at(int index, dp4_frontend_program_info_t *out)
{
    return info_from_program(dp4_program_catalog_at(index), out);
}

static int interpreter_find(int program, dp4_frontend_program_info_t *out)
{
    return info_from_program(dp4_program_catalog_find(program), out);
}

static int interpreter_for_program(int program, dp4_frontend_opts_t *out)
{
    const dp4_program_info_t *info = dp4_program_catalog_find(program);
    if (!info || !out) return 0;

    memset(out, 0, sizeof *out);
    out->default_program = info->program;
    out->params = info->params;
    out->nparams = info->nparams;
    out->allow_input = 1;
    out->catalog = &interpreter_catalog;
    return 1;
}

static const dp4_frontend_catalog_t interpreter_catalog = {
    interpreter_count, interpreter_at, interpreter_find,
    interpreter_for_program
};

int main(int argc, char **argv)
{
    const dp4_program_info_t *hall = dp4_program_catalog_find(1);
    dp4_frontend_opts_t opts;

    if (!hall) {
        fprintf(stderr, "dp4_render: generated program catalog has no "
                "program 1 (regenerate program_catalog.h)\n");
        return 2;
    }

    memset(&opts, 0, sizeof opts);
    opts.default_program = 1;
    opts.params = hall->params;
    opts.nparams = hall->nparams;
    opts.allow_input = 1;
    opts.catalog = &interpreter_catalog;

    return dp4_frontend_run(argc, argv, &opts);
}
