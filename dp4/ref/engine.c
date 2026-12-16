/* engine.c - generic DP/4 algorithm engine over the ES5510 core. */
#include "engine.h"

#include <string.h>

void dp4_engine_init(dp4_engine_t *e, const dp4_program_t *p)
{
    int i;

    memset(e, 0, sizeof(*e));
    e->prog = p;
    es5510_init(&e->dsp);
    es5510_load_code(&e->dsp, &p->code[0][0], p->ninstr);

    /* The V1.15 OS preloads an external-RAM lookup table per program (see
     * program.c / 0xC938).  Programs whose record reads that RAM with
     * table-A/table-B accesses would otherwise see zeros.  This is a raw
     * DRAM image; it is independent of the preset GPR block applied below. */
    for (i = 0; i < p->dram_words; i++)
        e->dsp.dram[(p->dram_dest + i) & (ES5510_DRAM_WORDS - 1)] =
            p->dram_init[i];

    for (i = 0; i < p->nwrites; i++)
        es5510_write_reg(&e->dsp, p->writes[i].idx, p->writes[i].val);

    /* SIGREG is not part of the record for most programs: the OS sets it at
     * load time.  Q23 coefficients need mulshift = 1 (spec 4.3.3). */
    if (!p->has_sigreg)
        es5510_write_reg(&e->dsp, ES5510_SIGREG, 0x400000u);

    e->in_l = p->in_l;
    e->in_r = p->in_r;
    e->out_l = p->out_l;
    e->out_r = p->out_r;
}

void dp4_engine_apply_writes(dp4_engine_t *e, const dp4_reg_write_t *w, int n)
{
    int i;
    for (i = 0; i < n; i++)
        es5510_write_reg(&e->dsp, w[i].idx, w[i].val);
}

/* A "port" is any register index the loader assigned to host audio.  Most
 * records use SER0..SER3; records without SER instructions use the GPR
 * mailbox convention r80/r81 (input) and r82/r83 (output).  The core's
 * register accessors handle both representations: serial registers are
 * left-justified 16-bit words, GPRs are Q23. */
static void write_port(es5510_t *dsp, uint8_t reg, int16_t value)
{
    es5510_write_reg(dsp, reg, ((uint32_t)value << 8) & 0xFFFFFFu);
}

static int16_t read_port(es5510_t *dsp, uint8_t reg)
{
    return (int16_t)(es5510_read_reg(dsp, reg) >> 8);
}

void dp4_engine_process_s16(dp4_engine_t *e, int16_t in_l, int16_t in_r,
                            int16_t *out_l, int16_t *out_r)
{
    if (e->in_l) write_port(&e->dsp, e->in_l, in_l);
    if (e->in_r) write_port(&e->dsp, e->in_r, in_r);
    else if (e->in_l) write_port(&e->dsp, e->in_l, in_l);

    es5510_run_sample(&e->dsp, 512);

    if (out_l)
        *out_l = e->out_l ? read_port(&e->dsp, e->out_l)
                          : (int16_t)e->dsp.ser[0];
    if (out_r)
        *out_r = e->out_r ? read_port(&e->dsp, e->out_r)
                          : (e->out_l ? read_port(&e->dsp, e->out_l) : 0);
}

void dp4_engine_process(dp4_engine_t *e, float in_l, float in_r,
                        float *out_l, float *out_r)
{
    int16_t il, ir, ol, orr;
    float l = in_l, r = in_r;

    if (l >  1.0f) l =  1.0f;
    if (l < -1.0f) l = -1.0f;
    if (r >  1.0f) r =  1.0f;
    if (r < -1.0f) r = -1.0f;

    il = (int16_t)(l * 32767.0f);
    ir = (int16_t)(r * 32767.0f);
    dp4_engine_process_s16(e, il, ir, &ol, &orr);
    if (out_l) *out_l = (float)ol / 32768.0f;
    if (out_r) *out_r = (float)orr / 32768.0f;
}
