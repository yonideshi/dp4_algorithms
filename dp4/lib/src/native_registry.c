/* DP/4 native program registry - GENERATED, do not edit. */
#include "native_registry.h"

#include <ctype.h>
#include <errno.h>
#include <limits.h>
#include <stdlib.h>
#include <string.h>
#include "../../algorithms/hall_reverb/native.h"
#include "../../algorithms/hall_reverb/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_hall_reverb_native_adapter_params[];
#include "../../algorithms/large_room/native.h"
#include "../../algorithms/large_room/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_large_room_native_adapter_params[];
#include "../../algorithms/small_room_rev/native.h"
#include "../../algorithms/small_room_rev/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_small_room_rev_native_adapter_params[];
#include "../../algorithms/nonlin_reverb1/native.h"
#include "../../algorithms/nonlin_reverb1/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_nonlin_reverb1_native_adapter_params[];
#include "../../algorithms/large_plate/native.h"
#include "../../algorithms/large_plate/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_large_plate_native_adapter_params[];
#include "../../algorithms/small_plate/native.h"
#include "../../algorithms/small_plate/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_small_plate_native_adapter_params[];
#include "../../algorithms/gated_reverb/native.h"
#include "../../algorithms/gated_reverb/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_gated_reverb_native_adapter_params[];
#include "../../algorithms/reverse_reverb/native.h"
#include "../../algorithms/reverse_reverb/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_reverse_reverb_native_adapter_params[];
#include "../../algorithms/multitap_delay/native.h"
#include "../../algorithms/multitap_delay/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_multitap_delay_native_adapter_params[];
#include "../../algorithms/dual_delay/native.h"
#include "../../algorithms/dual_delay/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_dual_delay_native_adapter_params[];
#include "../../algorithms/tempo_delay/native.h"
#include "../../algorithms/tempo_delay/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_tempo_delay_native_adapter_params[];
#include "../../algorithms/parametric_eq/native.h"
#include "../../algorithms/parametric_eq/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_parametric_eq_native_adapter_params[];
#include "../../algorithms/guitar_amp_one/native.h"
#include "../../algorithms/guitar_amp_one/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_guitar_amp_one_native_adapter_params[];
#include "../../algorithms/vcf_distortion/native.h"
#include "../../algorithms/vcf_distortion/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_vcf_distortion_native_adapter_params[];
#include "../../algorithms/speakercabinet/native.h"
#include "../../algorithms/speakercabinet/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_speakercabinet_native_adapter_params[];
#include "../../algorithms/rotating_spkr/native.h"
#include "../../algorithms/rotating_spkr/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_rotating_spkr_native_adapter_params[];
#include "../../algorithms/eq_compressor/native.h"
#include "../../algorithms/eq_compressor/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_eq_compressor_native_adapter_params[];
#include "../../algorithms/expander/native.h"
#include "../../algorithms/expander/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_expander_native_adapter_params[];
#include "../../algorithms/inversexpander/native.h"
#include "../../algorithms/inversexpander/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_inversexpander_native_adapter_params[];
#include "../../algorithms/eight_voice_chorus/native.h"
#include "../../algorithms/eight_voice_chorus/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_eight_voice_chorus_native_adapter_params[];
#include "../../algorithms/eq_chorus_ddl/native.h"
#include "../../algorithms/eq_chorus_ddl/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_eq_chorus_ddl_native_adapter_params[];
#include "../../algorithms/flanger/native.h"
#include "../../algorithms/flanger/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_flanger_native_adapter_params[];
#include "../../algorithms/phaser_ddl/native.h"
#include "../../algorithms/phaser_ddl/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_phaser_ddl_native_adapter_params[];
#include "../../algorithms/pitchshift_ddl/native.h"
#include "../../algorithms/pitchshift_ddl/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_pitchshift_ddl_native_adapter_params[];
#include "../../algorithms/pitchshifter/native.h"
#include "../../algorithms/pitchshifter/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_pitchshifter_native_adapter_params[];
#include "../../algorithms/guitar_amp_two/native.h"
#include "../../algorithms/guitar_amp_two/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_guitar_amp_two_native_adapter_params[];
#include "../../algorithms/vandrpolfilter/native.h"
#include "../../algorithms/vandrpolfilter/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_vandrpolfilter_native_adapter_params[];
#include "../../algorithms/eq_tremolo_ddl/native.h"
#include "../../algorithms/eq_tremolo_ddl/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_eq_tremolo_ddl_native_adapter_params[];
#include "../../algorithms/eq_vibrato_ddl/native.h"
#include "../../algorithms/eq_vibrato_ddl/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_eq_vibrato_ddl_native_adapter_params[];
#include "../../algorithms/eq_panner_ddl/native.h"
#include "../../algorithms/eq_panner_ddl/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_eq_panner_ddl_native_adapter_params[];
#include "../../algorithms/de_esser/native.h"
#include "../../algorithms/de_esser/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_de_esser_native_adapter_params[];
#include "../../algorithms/ducker_gate/native.h"
#include "../../algorithms/ducker_gate/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_ducker_gate_native_adapter_params[];
#include "../../algorithms/tunablespeaker/native.h"
#include "../../algorithms/tunablespeaker/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_tunablespeaker_native_adapter_params[];
#include "../../algorithms/nonlin_reverb2/native.h"
#include "../../algorithms/nonlin_reverb2/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_nonlin_reverb2_native_adapter_params[];
#include "../../algorithms/eq_flanger_ddl/native.h"
#include "../../algorithms/eq_flanger_ddl/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_eq_flanger_ddl_native_adapter_params[];
#include "../../algorithms/fastpitchshift/native.h"
#include "../../algorithms/fastpitchshift/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_fastpitchshift_native_adapter_params[];
#include "../../algorithms/guitar_amp_three/native.h"
#include "../../algorithms/guitar_amp_three/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_guitar_amp_three_native_adapter_params[];
#include "../../algorithms/eq_ddl_withlfo/native.h"
#include "../../algorithms/eq_ddl_withlfo/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_eq_ddl_withlfo_native_adapter_params[];
#include "../../algorithms/reversereverb2/native.h"
#include "../../algorithms/reversereverb2/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_reversereverb2_native_adapter_params[];
#include "../../algorithms/rumble_filter/native.h"
#include "../../algorithms/rumble_filter/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_rumble_filter_native_adapter_params[];
#include "../../algorithms/ring_modulator/native.h"
#include "../../algorithms/ring_modulator/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_ring_modulator_native_adapter_params[];
#include "../../algorithms/octave_divider/native.h"
#include "../../algorithms/octave_divider/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_octave_divider_native_adapter_params[];
#include "../../algorithms/keyed_expander/native.h"
#include "../../algorithms/keyed_expander/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_keyed_expander_native_adapter_params[];
#include "../../algorithms/nonlin_reverb3/native.h"
#include "../../algorithms/nonlin_reverb3/native_meta.h"
extern const dp4_native_param_desc_t
    dp4_nonlin_reverb3_native_adapter_params[];

/* program 1: Hall Reverb */
void *hr_nv_registry_init(void)
{
    hr_nv_state_t *e = (hr_nv_state_t *)calloc(1, sizeof(*e));
    if (e) hr_nv_init(e);
    return e;
}

void hr_nv_registry_reset(void *ctx)
{
    hr_nv_init((hr_nv_state_t *)ctx);
}

void hr_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    hr_nv_apply_writes((hr_nv_state_t *)ctx, w, n);
}

void hr_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    hr_nv_apply_live((hr_nv_state_t *)ctx, w, n);
}

void hr_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    hr_nv_process((hr_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void hr_nv_registry_free(void *ctx)
{
    free(ctx);
}

int hr_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    hr_nv_gprs((const hr_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 2: Large Room Rev */
void *lrr_nv_registry_init(void)
{
    lrr_nv_state_t *e = (lrr_nv_state_t *)calloc(1, sizeof(*e));
    if (e) lrr_nv_init(e);
    return e;
}

void lrr_nv_registry_reset(void *ctx)
{
    lrr_nv_init((lrr_nv_state_t *)ctx);
}

void lrr_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    lrr_nv_apply_writes((lrr_nv_state_t *)ctx, w, n);
}

void lrr_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    lrr_nv_apply_live((lrr_nv_state_t *)ctx, w, n);
}

void lrr_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    lrr_nv_process((lrr_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void lrr_nv_registry_free(void *ctx)
{
    free(ctx);
}

int lrr_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    lrr_nv_gprs((const lrr_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 3: Small Room Rev */
void *srr_nv_registry_init(void)
{
    srr_nv_state_t *e = (srr_nv_state_t *)calloc(1, sizeof(*e));
    if (e) srr_nv_init(e);
    return e;
}

void srr_nv_registry_reset(void *ctx)
{
    srr_nv_init((srr_nv_state_t *)ctx);
}

void srr_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    srr_nv_apply_writes((srr_nv_state_t *)ctx, w, n);
}

void srr_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    srr_nv_apply_live((srr_nv_state_t *)ctx, w, n);
}

void srr_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    srr_nv_process((srr_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void srr_nv_registry_free(void *ctx)
{
    free(ctx);
}

int srr_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    srr_nv_gprs((const srr_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 4: NonLin Reverb1 */
void *nr_nv_registry_init(void)
{
    nr_nv_state_t *e = (nr_nv_state_t *)calloc(1, sizeof(*e));
    if (e) nr_nv_init(e);
    return e;
}

void nr_nv_registry_reset(void *ctx)
{
    nr_nv_init((nr_nv_state_t *)ctx);
}

void nr_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    nr_nv_apply_writes((nr_nv_state_t *)ctx, w, n);
}

void nr_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    nr_nv_apply_live((nr_nv_state_t *)ctx, w, n);
}

void nr_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    nr_nv_process((nr_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void nr_nv_registry_free(void *ctx)
{
    free(ctx);
}

int nr_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    nr_nv_gprs((const nr_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 5: Large Plate */
void *lp_nv_registry_init(void)
{
    lp_nv_state_t *e = (lp_nv_state_t *)calloc(1, sizeof(*e));
    if (e) lp_nv_init(e);
    return e;
}

void lp_nv_registry_reset(void *ctx)
{
    lp_nv_init((lp_nv_state_t *)ctx);
}

void lp_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    lp_nv_apply_writes((lp_nv_state_t *)ctx, w, n);
}

void lp_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    lp_nv_apply_live((lp_nv_state_t *)ctx, w, n);
}

void lp_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    lp_nv_process((lp_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void lp_nv_registry_free(void *ctx)
{
    free(ctx);
}

int lp_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    lp_nv_gprs((const lp_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 6: Small Plate */
void *sp_nv_registry_init(void)
{
    sp_nv_state_t *e = (sp_nv_state_t *)calloc(1, sizeof(*e));
    if (e) sp_nv_init(e);
    return e;
}

void sp_nv_registry_reset(void *ctx)
{
    sp_nv_init((sp_nv_state_t *)ctx);
}

void sp_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    sp_nv_apply_writes((sp_nv_state_t *)ctx, w, n);
}

void sp_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    sp_nv_apply_live((sp_nv_state_t *)ctx, w, n);
}

void sp_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    sp_nv_process((sp_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void sp_nv_registry_free(void *ctx)
{
    free(ctx);
}

int sp_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    sp_nv_gprs((const sp_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 7: Gated Reverb */
void *gr_nv_registry_init(void)
{
    gr_nv_state_t *e = (gr_nv_state_t *)calloc(1, sizeof(*e));
    if (e) gr_nv_init(e);
    return e;
}

void gr_nv_registry_reset(void *ctx)
{
    gr_nv_init((gr_nv_state_t *)ctx);
}

void gr_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    gr_nv_apply_writes((gr_nv_state_t *)ctx, w, n);
}

void gr_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    gr_nv_apply_live((gr_nv_state_t *)ctx, w, n);
}

void gr_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    gr_nv_process((gr_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void gr_nv_registry_free(void *ctx)
{
    free(ctx);
}

int gr_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    gr_nv_gprs((const gr_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 8: Reverse Reverb */
void *rr_nv_registry_init(void)
{
    rr_nv_state_t *e = (rr_nv_state_t *)calloc(1, sizeof(*e));
    if (e) rr_nv_init(e);
    return e;
}

void rr_nv_registry_reset(void *ctx)
{
    rr_nv_init((rr_nv_state_t *)ctx);
}

void rr_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    rr_nv_apply_writes((rr_nv_state_t *)ctx, w, n);
}

void rr_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    rr_nv_apply_live((rr_nv_state_t *)ctx, w, n);
}

void rr_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    rr_nv_process((rr_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void rr_nv_registry_free(void *ctx)
{
    free(ctx);
}

int rr_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    rr_nv_gprs((const rr_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 9: MultiTap Delay */
void *md_nv_registry_init(void)
{
    md_nv_state_t *e = (md_nv_state_t *)calloc(1, sizeof(*e));
    if (e) md_nv_init(e);
    return e;
}

void md_nv_registry_reset(void *ctx)
{
    md_nv_init((md_nv_state_t *)ctx);
}

void md_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    md_nv_apply_writes((md_nv_state_t *)ctx, w, n);
}

void md_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    md_nv_apply_live((md_nv_state_t *)ctx, w, n);
}

void md_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    md_nv_process((md_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void md_nv_registry_free(void *ctx)
{
    free(ctx);
}

int md_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    md_nv_gprs((const md_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 10: Dual Delay */
void *dd_nv_registry_init(void)
{
    dd_nv_state_t *e = (dd_nv_state_t *)calloc(1, sizeof(*e));
    if (e) dd_nv_init(e);
    return e;
}

void dd_nv_registry_reset(void *ctx)
{
    dd_nv_init((dd_nv_state_t *)ctx);
}

void dd_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    dd_nv_apply_writes((dd_nv_state_t *)ctx, w, n);
}

void dd_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    dd_nv_apply_live((dd_nv_state_t *)ctx, w, n);
}

void dd_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    dd_nv_process((dd_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void dd_nv_registry_free(void *ctx)
{
    free(ctx);
}

int dd_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    dd_nv_gprs((const dd_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 11: Tempo Delay */
void *td_nv_registry_init(void)
{
    td_nv_state_t *e = (td_nv_state_t *)calloc(1, sizeof(*e));
    if (e) td_nv_init(e);
    return e;
}

void td_nv_registry_reset(void *ctx)
{
    td_nv_init((td_nv_state_t *)ctx);
}

void td_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    td_nv_apply_writes((td_nv_state_t *)ctx, w, n);
}

void td_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    td_nv_apply_live((td_nv_state_t *)ctx, w, n);
}

void td_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    td_nv_process((td_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void td_nv_registry_free(void *ctx)
{
    free(ctx);
}

int td_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    td_nv_gprs((const td_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 12: Parametric EQ */
void *pe_nv_registry_init(void)
{
    pe_nv_state_t *e = (pe_nv_state_t *)calloc(1, sizeof(*e));
    if (e) pe_nv_init(e);
    return e;
}

void pe_nv_registry_reset(void *ctx)
{
    pe_nv_init((pe_nv_state_t *)ctx);
}

void pe_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    pe_nv_apply_writes((pe_nv_state_t *)ctx, w, n);
}

void pe_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    pe_nv_apply_live((pe_nv_state_t *)ctx, w, n);
}

void pe_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    pe_nv_process((pe_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void pe_nv_registry_free(void *ctx)
{
    free(ctx);
}

int pe_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    pe_nv_gprs((const pe_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 13: Guitar Amp 1 */
void *gao_nv_registry_init(void)
{
    gao_nv_state_t *e = (gao_nv_state_t *)calloc(1, sizeof(*e));
    if (e) gao_nv_init(e);
    return e;
}

void gao_nv_registry_reset(void *ctx)
{
    gao_nv_init((gao_nv_state_t *)ctx);
}

void gao_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    gao_nv_apply_writes((gao_nv_state_t *)ctx, w, n);
}

void gao_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    gao_nv_apply_live((gao_nv_state_t *)ctx, w, n);
}

void gao_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    gao_nv_process((gao_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void gao_nv_registry_free(void *ctx)
{
    free(ctx);
}

int gao_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    gao_nv_gprs((const gao_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 14: VCF-Distortion */
void *vd_nv_registry_init(void)
{
    vd_nv_state_t *e = (vd_nv_state_t *)calloc(1, sizeof(*e));
    if (e) vd_nv_init(e);
    return e;
}

void vd_nv_registry_reset(void *ctx)
{
    vd_nv_init((vd_nv_state_t *)ctx);
}

void vd_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    vd_nv_apply_writes((vd_nv_state_t *)ctx, w, n);
}

void vd_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    vd_nv_apply_live((vd_nv_state_t *)ctx, w, n);
}

void vd_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    vd_nv_process((vd_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void vd_nv_registry_free(void *ctx)
{
    free(ctx);
}

int vd_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    vd_nv_gprs((const vd_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 15: SpeakerCabinet */
void *s_nv_registry_init(void)
{
    s_nv_state_t *e = (s_nv_state_t *)calloc(1, sizeof(*e));
    if (e) s_nv_init(e);
    return e;
}

void s_nv_registry_reset(void *ctx)
{
    s_nv_init((s_nv_state_t *)ctx);
}

void s_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    s_nv_apply_writes((s_nv_state_t *)ctx, w, n);
}

void s_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    s_nv_apply_live((s_nv_state_t *)ctx, w, n);
}

void s_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    s_nv_process((s_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void s_nv_registry_free(void *ctx)
{
    free(ctx);
}

int s_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    s_nv_gprs((const s_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 16: Rotating Spkr */
void *rs_nv_registry_init(void)
{
    rs_nv_state_t *e = (rs_nv_state_t *)calloc(1, sizeof(*e));
    if (e) rs_nv_init(e);
    return e;
}

void rs_nv_registry_reset(void *ctx)
{
    rs_nv_init((rs_nv_state_t *)ctx);
}

void rs_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    rs_nv_apply_writes((rs_nv_state_t *)ctx, w, n);
}

void rs_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    rs_nv_apply_live((rs_nv_state_t *)ctx, w, n);
}

void rs_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    rs_nv_process((rs_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void rs_nv_registry_free(void *ctx)
{
    free(ctx);
}

int rs_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    rs_nv_gprs((const rs_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 17: EQ-Compressor */
void *ec_nv_registry_init(void)
{
    ec_nv_state_t *e = (ec_nv_state_t *)calloc(1, sizeof(*e));
    if (e) ec_nv_init(e);
    return e;
}

void ec_nv_registry_reset(void *ctx)
{
    ec_nv_init((ec_nv_state_t *)ctx);
}

void ec_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    ec_nv_apply_writes((ec_nv_state_t *)ctx, w, n);
}

void ec_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    ec_nv_apply_live((ec_nv_state_t *)ctx, w, n);
}

void ec_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    ec_nv_process((ec_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void ec_nv_registry_free(void *ctx)
{
    free(ctx);
}

int ec_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    ec_nv_gprs((const ec_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 19: Expander */
void *e_nv_registry_init(void)
{
    e_nv_state_t *e = (e_nv_state_t *)calloc(1, sizeof(*e));
    if (e) e_nv_init(e);
    return e;
}

void e_nv_registry_reset(void *ctx)
{
    e_nv_init((e_nv_state_t *)ctx);
}

void e_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    e_nv_apply_writes((e_nv_state_t *)ctx, w, n);
}

void e_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    e_nv_apply_live((e_nv_state_t *)ctx, w, n);
}

void e_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    e_nv_process((e_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void e_nv_registry_free(void *ctx)
{
    free(ctx);
}

int e_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    e_nv_gprs((const e_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 20: InversExpander */
void *i_nv_registry_init(void)
{
    i_nv_state_t *e = (i_nv_state_t *)calloc(1, sizeof(*e));
    if (e) i_nv_init(e);
    return e;
}

void i_nv_registry_reset(void *ctx)
{
    i_nv_init((i_nv_state_t *)ctx);
}

void i_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    i_nv_apply_writes((i_nv_state_t *)ctx, w, n);
}

void i_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    i_nv_apply_live((i_nv_state_t *)ctx, w, n);
}

void i_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    i_nv_process((i_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void i_nv_registry_free(void *ctx)
{
    free(ctx);
}

int i_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    i_nv_gprs((const i_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 21: 8 Voice Chorus */
void *evc_nv_registry_init(void)
{
    evc_nv_state_t *e = (evc_nv_state_t *)calloc(1, sizeof(*e));
    if (e) evc_nv_init(e);
    return e;
}

void evc_nv_registry_reset(void *ctx)
{
    evc_nv_init((evc_nv_state_t *)ctx);
}

void evc_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    evc_nv_apply_writes((evc_nv_state_t *)ctx, w, n);
}

void evc_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    evc_nv_apply_live((evc_nv_state_t *)ctx, w, n);
}

void evc_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    evc_nv_process((evc_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void evc_nv_registry_free(void *ctx)
{
    free(ctx);
}

int evc_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    evc_nv_gprs((const evc_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 22: EQ-Chorus-DDL */
void *ecd_nv_registry_init(void)
{
    ecd_nv_state_t *e = (ecd_nv_state_t *)calloc(1, sizeof(*e));
    if (e) ecd_nv_init(e);
    return e;
}

void ecd_nv_registry_reset(void *ctx)
{
    ecd_nv_init((ecd_nv_state_t *)ctx);
}

void ecd_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    ecd_nv_apply_writes((ecd_nv_state_t *)ctx, w, n);
}

void ecd_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    ecd_nv_apply_live((ecd_nv_state_t *)ctx, w, n);
}

void ecd_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    ecd_nv_process((ecd_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void ecd_nv_registry_free(void *ctx)
{
    free(ctx);
}

int ecd_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    ecd_nv_gprs((const ecd_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 23: Flanger */
void *f_nv_registry_init(void)
{
    f_nv_state_t *e = (f_nv_state_t *)calloc(1, sizeof(*e));
    if (e) f_nv_init(e);
    return e;
}

void f_nv_registry_reset(void *ctx)
{
    f_nv_init((f_nv_state_t *)ctx);
}

void f_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    f_nv_apply_writes((f_nv_state_t *)ctx, w, n);
}

void f_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    f_nv_apply_live((f_nv_state_t *)ctx, w, n);
}

void f_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    f_nv_process((f_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void f_nv_registry_free(void *ctx)
{
    free(ctx);
}

int f_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    f_nv_gprs((const f_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 24: Phaser - DDL */
void *pd_nv_registry_init(void)
{
    pd_nv_state_t *e = (pd_nv_state_t *)calloc(1, sizeof(*e));
    if (e) pd_nv_init(e);
    return e;
}

void pd_nv_registry_reset(void *ctx)
{
    pd_nv_init((pd_nv_state_t *)ctx);
}

void pd_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    pd_nv_apply_writes((pd_nv_state_t *)ctx, w, n);
}

void pd_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    pd_nv_apply_live((pd_nv_state_t *)ctx, w, n);
}

void pd_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    pd_nv_process((pd_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void pd_nv_registry_free(void *ctx)
{
    free(ctx);
}

int pd_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    pd_nv_gprs((const pd_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 25: PitchShift-DDL */
void *pd25_nv_registry_init(void)
{
    pd25_nv_state_t *e = (pd25_nv_state_t *)calloc(1, sizeof(*e));
    if (e) pd25_nv_init(e);
    return e;
}

void pd25_nv_registry_reset(void *ctx)
{
    pd25_nv_init((pd25_nv_state_t *)ctx);
}

void pd25_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    pd25_nv_apply_writes((pd25_nv_state_t *)ctx, w, n);
}

void pd25_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    pd25_nv_apply_live((pd25_nv_state_t *)ctx, w, n);
}

void pd25_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    pd25_nv_process((pd25_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void pd25_nv_registry_free(void *ctx)
{
    free(ctx);
}

int pd25_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    pd25_nv_gprs((const pd25_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 26: PitchShifter */
void *p_nv_registry_init(void)
{
    p_nv_state_t *e = (p_nv_state_t *)calloc(1, sizeof(*e));
    if (e) p_nv_init(e);
    return e;
}

void p_nv_registry_reset(void *ctx)
{
    p_nv_init((p_nv_state_t *)ctx);
}

void p_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    p_nv_apply_writes((p_nv_state_t *)ctx, w, n);
}

void p_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    p_nv_apply_live((p_nv_state_t *)ctx, w, n);
}

void p_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    p_nv_process((p_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void p_nv_registry_free(void *ctx)
{
    free(ctx);
}

int p_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    p_nv_gprs((const p_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 27: Guitar Amp 2 */
void *gat_nv_registry_init(void)
{
    gat_nv_state_t *e = (gat_nv_state_t *)calloc(1, sizeof(*e));
    if (e) gat_nv_init(e);
    return e;
}

void gat_nv_registry_reset(void *ctx)
{
    gat_nv_init((gat_nv_state_t *)ctx);
}

void gat_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    gat_nv_apply_writes((gat_nv_state_t *)ctx, w, n);
}

void gat_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    gat_nv_apply_live((gat_nv_state_t *)ctx, w, n);
}

void gat_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    gat_nv_process((gat_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void gat_nv_registry_free(void *ctx)
{
    free(ctx);
}

int gat_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    gat_nv_gprs((const gat_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 28: VandrPolFilter */
void *v_nv_registry_init(void)
{
    v_nv_state_t *e = (v_nv_state_t *)calloc(1, sizeof(*e));
    if (e) v_nv_init(e);
    return e;
}

void v_nv_registry_reset(void *ctx)
{
    v_nv_init((v_nv_state_t *)ctx);
}

void v_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    v_nv_apply_writes((v_nv_state_t *)ctx, w, n);
}

void v_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    v_nv_apply_live((v_nv_state_t *)ctx, w, n);
}

void v_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    v_nv_process((v_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void v_nv_registry_free(void *ctx)
{
    free(ctx);
}

int v_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    v_nv_gprs((const v_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 38: EQ-Tremolo-DDL */
void *etd_nv_registry_init(void)
{
    etd_nv_state_t *e = (etd_nv_state_t *)calloc(1, sizeof(*e));
    if (e) etd_nv_init(e);
    return e;
}

void etd_nv_registry_reset(void *ctx)
{
    etd_nv_init((etd_nv_state_t *)ctx);
}

void etd_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    etd_nv_apply_writes((etd_nv_state_t *)ctx, w, n);
}

void etd_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    etd_nv_apply_live((etd_nv_state_t *)ctx, w, n);
}

void etd_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    etd_nv_process((etd_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void etd_nv_registry_free(void *ctx)
{
    free(ctx);
}

int etd_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    etd_nv_gprs((const etd_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 39: EQ-Vibrato-DDL */
void *evd_nv_registry_init(void)
{
    evd_nv_state_t *e = (evd_nv_state_t *)calloc(1, sizeof(*e));
    if (e) evd_nv_init(e);
    return e;
}

void evd_nv_registry_reset(void *ctx)
{
    evd_nv_init((evd_nv_state_t *)ctx);
}

void evd_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    evd_nv_apply_writes((evd_nv_state_t *)ctx, w, n);
}

void evd_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    evd_nv_apply_live((evd_nv_state_t *)ctx, w, n);
}

void evd_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    evd_nv_process((evd_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void evd_nv_registry_free(void *ctx)
{
    free(ctx);
}

int evd_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    evd_nv_gprs((const evd_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 40: EQ-Panner-DDL */
void *epd_nv_registry_init(void)
{
    epd_nv_state_t *e = (epd_nv_state_t *)calloc(1, sizeof(*e));
    if (e) epd_nv_init(e);
    return e;
}

void epd_nv_registry_reset(void *ctx)
{
    epd_nv_init((epd_nv_state_t *)ctx);
}

void epd_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    epd_nv_apply_writes((epd_nv_state_t *)ctx, w, n);
}

void epd_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    epd_nv_apply_live((epd_nv_state_t *)ctx, w, n);
}

void epd_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    epd_nv_process((epd_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void epd_nv_registry_free(void *ctx)
{
    free(ctx);
}

int epd_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    epd_nv_gprs((const epd_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 41: De-esser */
void *de_nv_registry_init(void)
{
    de_nv_state_t *e = (de_nv_state_t *)calloc(1, sizeof(*e));
    if (e) de_nv_init(e);
    return e;
}

void de_nv_registry_reset(void *ctx)
{
    de_nv_init((de_nv_state_t *)ctx);
}

void de_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    de_nv_apply_writes((de_nv_state_t *)ctx, w, n);
}

void de_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    de_nv_apply_live((de_nv_state_t *)ctx, w, n);
}

void de_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    de_nv_process((de_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void de_nv_registry_free(void *ctx)
{
    free(ctx);
}

int de_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    de_nv_gprs((const de_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 42: Ducker / Gate */
void *dg_nv_registry_init(void)
{
    dg_nv_state_t *e = (dg_nv_state_t *)calloc(1, sizeof(*e));
    if (e) dg_nv_init(e);
    return e;
}

void dg_nv_registry_reset(void *ctx)
{
    dg_nv_init((dg_nv_state_t *)ctx);
}

void dg_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    dg_nv_apply_writes((dg_nv_state_t *)ctx, w, n);
}

void dg_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    dg_nv_apply_live((dg_nv_state_t *)ctx, w, n);
}

void dg_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    dg_nv_process((dg_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void dg_nv_registry_free(void *ctx)
{
    free(ctx);
}

int dg_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    dg_nv_gprs((const dg_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 45: TunableSpeaker */
void *t_nv_registry_init(void)
{
    t_nv_state_t *e = (t_nv_state_t *)calloc(1, sizeof(*e));
    if (e) t_nv_init(e);
    return e;
}

void t_nv_registry_reset(void *ctx)
{
    t_nv_init((t_nv_state_t *)ctx);
}

void t_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    t_nv_apply_writes((t_nv_state_t *)ctx, w, n);
}

void t_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    t_nv_apply_live((t_nv_state_t *)ctx, w, n);
}

void t_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    t_nv_process((t_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void t_nv_registry_free(void *ctx)
{
    free(ctx);
}

int t_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    t_nv_gprs((const t_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 46: NonLin Reverb2 */
void *nr46_nv_registry_init(void)
{
    nr46_nv_state_t *e = (nr46_nv_state_t *)calloc(1, sizeof(*e));
    if (e) nr46_nv_init(e);
    return e;
}

void nr46_nv_registry_reset(void *ctx)
{
    nr46_nv_init((nr46_nv_state_t *)ctx);
}

void nr46_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    nr46_nv_apply_writes((nr46_nv_state_t *)ctx, w, n);
}

void nr46_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    nr46_nv_apply_live((nr46_nv_state_t *)ctx, w, n);
}

void nr46_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    nr46_nv_process((nr46_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void nr46_nv_registry_free(void *ctx)
{
    free(ctx);
}

int nr46_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    nr46_nv_gprs((const nr46_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 47: EQ-Flanger-DDL */
void *efd_nv_registry_init(void)
{
    efd_nv_state_t *e = (efd_nv_state_t *)calloc(1, sizeof(*e));
    if (e) efd_nv_init(e);
    return e;
}

void efd_nv_registry_reset(void *ctx)
{
    efd_nv_init((efd_nv_state_t *)ctx);
}

void efd_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    efd_nv_apply_writes((efd_nv_state_t *)ctx, w, n);
}

void efd_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    efd_nv_apply_live((efd_nv_state_t *)ctx, w, n);
}

void efd_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    efd_nv_process((efd_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void efd_nv_registry_free(void *ctx)
{
    free(ctx);
}

int efd_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    efd_nv_gprs((const efd_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 48: FastPitchShift */
void *f48_nv_registry_init(void)
{
    f48_nv_state_t *e = (f48_nv_state_t *)calloc(1, sizeof(*e));
    if (e) f48_nv_init(e);
    return e;
}

void f48_nv_registry_reset(void *ctx)
{
    f48_nv_init((f48_nv_state_t *)ctx);
}

void f48_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    f48_nv_apply_writes((f48_nv_state_t *)ctx, w, n);
}

void f48_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    f48_nv_apply_live((f48_nv_state_t *)ctx, w, n);
}

void f48_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    f48_nv_process((f48_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void f48_nv_registry_free(void *ctx)
{
    free(ctx);
}

int f48_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    f48_nv_gprs((const f48_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 50: Guitar Amp 3 */
void *gat50_nv_registry_init(void)
{
    gat50_nv_state_t *e = (gat50_nv_state_t *)calloc(1, sizeof(*e));
    if (e) gat50_nv_init(e);
    return e;
}

void gat50_nv_registry_reset(void *ctx)
{
    gat50_nv_init((gat50_nv_state_t *)ctx);
}

void gat50_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    gat50_nv_apply_writes((gat50_nv_state_t *)ctx, w, n);
}

void gat50_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    gat50_nv_apply_live((gat50_nv_state_t *)ctx, w, n);
}

void gat50_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    gat50_nv_process((gat50_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void gat50_nv_registry_free(void *ctx)
{
    free(ctx);
}

int gat50_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    gat50_nv_gprs((const gat50_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 53: EQ-DDL-withLFO */
void *edw_nv_registry_init(void)
{
    edw_nv_state_t *e = (edw_nv_state_t *)calloc(1, sizeof(*e));
    if (e) edw_nv_init(e);
    return e;
}

void edw_nv_registry_reset(void *ctx)
{
    edw_nv_init((edw_nv_state_t *)ctx);
}

void edw_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    edw_nv_apply_writes((edw_nv_state_t *)ctx, w, n);
}

void edw_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    edw_nv_apply_live((edw_nv_state_t *)ctx, w, n);
}

void edw_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    edw_nv_process((edw_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void edw_nv_registry_free(void *ctx)
{
    free(ctx);
}

int edw_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    edw_nv_gprs((const edw_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 54: ReverseReverb2 */
void *r_nv_registry_init(void)
{
    r_nv_state_t *e = (r_nv_state_t *)calloc(1, sizeof(*e));
    if (e) r_nv_init(e);
    return e;
}

void r_nv_registry_reset(void *ctx)
{
    r_nv_init((r_nv_state_t *)ctx);
}

void r_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    r_nv_apply_writes((r_nv_state_t *)ctx, w, n);
}

void r_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    r_nv_apply_live((r_nv_state_t *)ctx, w, n);
}

void r_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    r_nv_process((r_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void r_nv_registry_free(void *ctx)
{
    free(ctx);
}

int r_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    r_nv_gprs((const r_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 55: Rumble Filter */
void *rf_nv_registry_init(void)
{
    rf_nv_state_t *e = (rf_nv_state_t *)calloc(1, sizeof(*e));
    if (e) rf_nv_init(e);
    return e;
}

void rf_nv_registry_reset(void *ctx)
{
    rf_nv_init((rf_nv_state_t *)ctx);
}

void rf_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    rf_nv_apply_writes((rf_nv_state_t *)ctx, w, n);
}

void rf_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    rf_nv_apply_live((rf_nv_state_t *)ctx, w, n);
}

void rf_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    rf_nv_process((rf_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void rf_nv_registry_free(void *ctx)
{
    free(ctx);
}

int rf_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    rf_nv_gprs((const rf_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 56: Ring Modulator */
void *rm_nv_registry_init(void)
{
    rm_nv_state_t *e = (rm_nv_state_t *)calloc(1, sizeof(*e));
    if (e) rm_nv_init(e);
    return e;
}

void rm_nv_registry_reset(void *ctx)
{
    rm_nv_init((rm_nv_state_t *)ctx);
}

void rm_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    rm_nv_apply_writes((rm_nv_state_t *)ctx, w, n);
}

void rm_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    rm_nv_apply_live((rm_nv_state_t *)ctx, w, n);
}

void rm_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    rm_nv_process((rm_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void rm_nv_registry_free(void *ctx)
{
    free(ctx);
}

int rm_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    rm_nv_gprs((const rm_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 57: Octave Divider */
void *od_nv_registry_init(void)
{
    od_nv_state_t *e = (od_nv_state_t *)calloc(1, sizeof(*e));
    if (e) od_nv_init(e);
    return e;
}

void od_nv_registry_reset(void *ctx)
{
    od_nv_init((od_nv_state_t *)ctx);
}

void od_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    od_nv_apply_writes((od_nv_state_t *)ctx, w, n);
}

void od_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    od_nv_apply_live((od_nv_state_t *)ctx, w, n);
}

void od_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    od_nv_process((od_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void od_nv_registry_free(void *ctx)
{
    free(ctx);
}

int od_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    od_nv_gprs((const od_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 58: Keyed Expander */
void *ke_nv_registry_init(void)
{
    ke_nv_state_t *e = (ke_nv_state_t *)calloc(1, sizeof(*e));
    if (e) ke_nv_init(e);
    return e;
}

void ke_nv_registry_reset(void *ctx)
{
    ke_nv_init((ke_nv_state_t *)ctx);
}

void ke_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    ke_nv_apply_writes((ke_nv_state_t *)ctx, w, n);
}

void ke_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    ke_nv_apply_live((ke_nv_state_t *)ctx, w, n);
}

void ke_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    ke_nv_process((ke_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void ke_nv_registry_free(void *ctx)
{
    free(ctx);
}

int ke_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    ke_nv_gprs((const ke_nv_state_t *)ctx, words, held);
    return 1;
}

/* program 59: NonLin Reverb3 */
void *nr59_nv_registry_init(void)
{
    nr59_nv_state_t *e = (nr59_nv_state_t *)calloc(1, sizeof(*e));
    if (e) nr59_nv_init(e);
    return e;
}

void nr59_nv_registry_reset(void *ctx)
{
    nr59_nv_init((nr59_nv_state_t *)ctx);
}

void nr59_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n)
{
    nr59_nv_apply_writes((nr59_nv_state_t *)ctx, w, n);
}

void nr59_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n)
{
    nr59_nv_apply_live((nr59_nv_state_t *)ctx, w, n);
}

void nr59_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r)
{
    nr59_nv_process((nr59_nv_state_t *)ctx, in_l, in_r, out_l, out_r);
}

void nr59_nv_registry_free(void *ctx)
{
    free(ctx);
}

int nr59_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held)
{
    nr59_nv_gprs((const nr59_nv_state_t *)ctx, words, held);
    return 1;
}

/* Every OS program, in numeric order.  Unavailable entries have NULL
 * engine hooks; they remain listable and resolvable. */

static const dp4_native_program_t dp4_native_unavailable_00 = {
    0,
    "No Effect",
    "no_effect",
    "ne",
    "No Effect",
    NULL,
    DP4_NATIVE_UNAVAILABLE,
    "unavailable",
    0,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    "",
    0,
    0,
    0,
};

static const dp4_native_program_t dp4_native_unavailable_18 = {
    18,
    "Inv.Compressor",
    "inv_compressor",
    "ic",
    "Inv.Compressor",
    NULL,
    DP4_NATIVE_UNAVAILABLE,
    "unavailable",
    0,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    "",
    0,
    0,
    0,
};

static const dp4_native_program_t dp4_native_unavailable_29 = {
    29,
    "Sine/Noise Gen",
    "sine_noise_gen",
    "sng",
    "Sine/Noise Gen",
    NULL,
    DP4_NATIVE_UNAVAILABLE,
    "unavailable",
    0,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    "",
    0,
    0,
    0,
};

static const dp4_native_program_t dp4_native_unavailable_30 = {
    30,
    "ESP SplashTest",
    "esp_splashtest",
    "es",
    "ESP SplashTest",
    NULL,
    DP4_NATIVE_UNAVAILABLE,
    "unavailable",
    0,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    "",
    0,
    0,
    0,
};

static const dp4_native_program_t dp4_native_unavailable_31 = {
    31,
    "ESP DRAM Test",
    "esp_dram_test",
    "edt",
    "ESP DRAM Test",
    NULL,
    DP4_NATIVE_UNAVAILABLE,
    "unavailable",
    0,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    "",
    0,
    0,
    0,
};

static const dp4_native_program_t dp4_native_unavailable_32 = {
    32,
    "Vocoder Low",
    "vocoder_low",
    "vl",
    "Vocoder Low",
    NULL,
    DP4_NATIVE_UNAVAILABLE,
    "unavailable",
    0,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    "",
    0,
    0,
    0,
};

static const dp4_native_program_t dp4_native_unavailable_33 = {
    33,
    "Vocoder Mid1",
    "vocoder_mid1",
    "vm",
    "Vocoder Mid1",
    NULL,
    DP4_NATIVE_UNAVAILABLE,
    "unavailable",
    0,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    "",
    0,
    0,
    0,
};

static const dp4_native_program_t dp4_native_unavailable_34 = {
    34,
    "Vocoder Mid2",
    "vocoder_mid2",
    "vm",
    "Vocoder Mid2",
    NULL,
    DP4_NATIVE_UNAVAILABLE,
    "unavailable",
    0,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    "",
    0,
    0,
    0,
};

static const dp4_native_program_t dp4_native_unavailable_35 = {
    35,
    "Vocoder High",
    "vocoder_high",
    "vh",
    "Vocoder High",
    NULL,
    DP4_NATIVE_UNAVAILABLE,
    "unavailable",
    0,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    "",
    0,
    0,
    0,
};

static const dp4_native_program_t dp4_native_unavailable_36 = {
    36,
    "Pitch Shift 2U",
    "pitch_shift_2u",
    "ps2",
    "Pitch Shift 2U",
    NULL,
    DP4_NATIVE_UNAVAILABLE,
    "unavailable",
    0,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    "",
    0,
    0,
    0,
};

static const dp4_native_program_t dp4_native_unavailable_37 = {
    37,
    "Pitch Shift 2U",
    "pitch_shift_2u",
    "ps2",
    "Pitch Shift 2U",
    NULL,
    DP4_NATIVE_UNAVAILABLE,
    "unavailable",
    0,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    "",
    0,
    0,
    0,
};

static const dp4_native_program_t dp4_native_unavailable_43 = {
    43,
    "3.3 sec DDL 2U",
    "three_three_sec_ddl_2u",
    "ttsd2",
    "3.3 sec DDL 2U",
    NULL,
    DP4_NATIVE_UNAVAILABLE,
    "unavailable",
    0,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    "",
    0,
    0,
    0,
};

static const dp4_native_program_t dp4_native_unavailable_44 = {
    44,
    "3.3 sec DDL 2U",
    "three_three_sec_ddl_2u",
    "ttsd2",
    "3.3 sec DDL 2U",
    NULL,
    DP4_NATIVE_UNAVAILABLE,
    "unavailable",
    0,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    "",
    0,
    0,
    0,
};

static const dp4_native_program_t dp4_native_unavailable_49 = {
    49,
    "DRAM write tst",
    "dram_write_tst",
    "dwt",
    "DRAM write tst",
    NULL,
    DP4_NATIVE_UNAVAILABLE,
    "unavailable",
    0,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    "",
    0,
    0,
    0,
};

static const dp4_native_program_t dp4_native_unavailable_51 = {
    51,
    "DCR test     8",
    "dcr_test_eight",
    "dte",
    "DCR test     8",
    NULL,
    DP4_NATIVE_UNAVAILABLE,
    "unavailable",
    0,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    "",
    0,
    0,
    0,
};

static const dp4_native_program_t dp4_native_unavailable_52 = {
    52,
    "REV test    G8",
    "rev_test_g8",
    "rtg",
    "REV test    G8",
    NULL,
    DP4_NATIVE_UNAVAILABLE,
    "unavailable",
    0,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    "",
    0,
    0,
    0,
};

static const dp4_native_program_t dp4_native_unavailable_60 = {
    60,
    "Sweep I/O Test",
    "sweep_i_o_test",
    "siot",
    "Sweep I/O Test",
    NULL,
    DP4_NATIVE_UNAVAILABLE,
    "unavailable",
    0,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    "",
    0,
    0,
    0,
};

static const dp4_native_program_t dp4_native_unavailable_61 = {
    61,
    "MAC Test",
    "mac_test",
    "mt",
    "MAC Test",
    NULL,
    DP4_NATIVE_UNAVAILABLE,
    "unavailable",
    0,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    0,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    NULL,
    "",
    0,
    0,
    0,
};

const dp4_native_program_info
    dp4_native_registry_program_infos[62] = {
    { 0, "No Effect", "no_effect", 0 },
    { 1, "Hall Reverb", "hall_reverb", 1 },
    { 2, "Large Room Rev", "large_room", 1 },
    { 3, "Small Room Rev", "small_room_rev", 1 },
    { 4, "NonLin Reverb1", "nonlin_reverb1", 1 },
    { 5, "Large Plate", "large_plate", 1 },
    { 6, "Small Plate", "small_plate", 1 },
    { 7, "Gated Reverb", "gated_reverb", 1 },
    { 8, "Reverse Reverb", "reverse_reverb", 1 },
    { 9, "MultiTap Delay", "multitap_delay", 1 },
    { 10, "Dual Delay", "dual_delay", 1 },
    { 11, "Tempo Delay", "tempo_delay", 1 },
    { 12, "Parametric EQ", "parametric_eq", 1 },
    { 13, "Guitar Amp 1", "guitar_amp_one", 1 },
    { 14, "VCF-Distortion", "vcf_distortion", 1 },
    { 15, "SpeakerCabinet", "speakercabinet", 1 },
    { 16, "Rotating Spkr", "rotating_spkr", 1 },
    { 17, "EQ-Compressor", "eq_compressor", 1 },
    { 18, "Inv.Compressor", "inv_compressor", 0 },
    { 19, "Expander", "expander", 1 },
    { 20, "InversExpander", "inversexpander", 1 },
    { 21, "8 Voice Chorus", "eight_voice_chorus", 1 },
    { 22, "EQ-Chorus-DDL", "eq_chorus_ddl", 1 },
    { 23, "Flanger", "flanger", 1 },
    { 24, "Phaser - DDL", "phaser_ddl", 1 },
    { 25, "PitchShift-DDL", "pitchshift_ddl", 1 },
    { 26, "PitchShifter", "pitchshifter", 1 },
    { 27, "Guitar Amp 2", "guitar_amp_two", 1 },
    { 28, "VandrPolFilter", "vandrpolfilter", 1 },
    { 29, "Sine/Noise Gen", "sine_noise_gen", 0 },
    { 30, "ESP SplashTest", "esp_splashtest", 0 },
    { 31, "ESP DRAM Test", "esp_dram_test", 0 },
    { 32, "Vocoder Low", "vocoder_low", 0 },
    { 33, "Vocoder Mid1", "vocoder_mid1", 0 },
    { 34, "Vocoder Mid2", "vocoder_mid2", 0 },
    { 35, "Vocoder High", "vocoder_high", 0 },
    { 36, "Pitch Shift 2U", "pitch_shift_2u", 0 },
    { 37, "Pitch Shift 2U", "pitch_shift_2u", 0 },
    { 38, "EQ-Tremolo-DDL", "eq_tremolo_ddl", 1 },
    { 39, "EQ-Vibrato-DDL", "eq_vibrato_ddl", 1 },
    { 40, "EQ-Panner-DDL", "eq_panner_ddl", 1 },
    { 41, "De-esser", "de_esser", 1 },
    { 42, "Ducker / Gate", "ducker_gate", 1 },
    { 43, "3.3 sec DDL 2U", "three_three_sec_ddl_2u", 0 },
    { 44, "3.3 sec DDL 2U", "three_three_sec_ddl_2u", 0 },
    { 45, "TunableSpeaker", "tunablespeaker", 1 },
    { 46, "NonLin Reverb2", "nonlin_reverb2", 1 },
    { 47, "EQ-Flanger-DDL", "eq_flanger_ddl", 1 },
    { 48, "FastPitchShift", "fastpitchshift", 1 },
    { 49, "DRAM write tst", "dram_write_tst", 0 },
    { 50, "Guitar Amp 3", "guitar_amp_three", 1 },
    { 51, "DCR test     8", "dcr_test_eight", 0 },
    { 52, "REV test    G8", "rev_test_g8", 0 },
    { 53, "EQ-DDL-withLFO", "eq_ddl_withlfo", 1 },
    { 54, "ReverseReverb2", "reversereverb2", 1 },
    { 55, "Rumble Filter", "rumble_filter", 1 },
    { 56, "Ring Modulator", "ring_modulator", 1 },
    { 57, "Octave Divider", "octave_divider", 1 },
    { 58, "Keyed Expander", "keyed_expander", 1 },
    { 59, "NonLin Reverb3", "nonlin_reverb3", 1 },
    { 60, "Sweep I/O Test", "sweep_i_o_test", 0 },
    { 61, "MAC Test", "mac_test", 0 },
};

static const dp4_native_program_t *const dp4_native_entries[62] = {
    &dp4_native_unavailable_00,
    &dp4_hall_reverb_native_program_meta,
    &dp4_large_room_native_program_meta,
    &dp4_small_room_rev_native_program_meta,
    &dp4_nonlin_reverb1_native_program_meta,
    &dp4_large_plate_native_program_meta,
    &dp4_small_plate_native_program_meta,
    &dp4_gated_reverb_native_program_meta,
    &dp4_reverse_reverb_native_program_meta,
    &dp4_multitap_delay_native_program_meta,
    &dp4_dual_delay_native_program_meta,
    &dp4_tempo_delay_native_program_meta,
    &dp4_parametric_eq_native_program_meta,
    &dp4_guitar_amp_one_native_program_meta,
    &dp4_vcf_distortion_native_program_meta,
    &dp4_speakercabinet_native_program_meta,
    &dp4_rotating_spkr_native_program_meta,
    &dp4_eq_compressor_native_program_meta,
    &dp4_native_unavailable_18,
    &dp4_expander_native_program_meta,
    &dp4_inversexpander_native_program_meta,
    &dp4_eight_voice_chorus_native_program_meta,
    &dp4_eq_chorus_ddl_native_program_meta,
    &dp4_flanger_native_program_meta,
    &dp4_phaser_ddl_native_program_meta,
    &dp4_pitchshift_ddl_native_program_meta,
    &dp4_pitchshifter_native_program_meta,
    &dp4_guitar_amp_two_native_program_meta,
    &dp4_vandrpolfilter_native_program_meta,
    &dp4_native_unavailable_29,
    &dp4_native_unavailable_30,
    &dp4_native_unavailable_31,
    &dp4_native_unavailable_32,
    &dp4_native_unavailable_33,
    &dp4_native_unavailable_34,
    &dp4_native_unavailable_35,
    &dp4_native_unavailable_36,
    &dp4_native_unavailable_37,
    &dp4_eq_tremolo_ddl_native_program_meta,
    &dp4_eq_vibrato_ddl_native_program_meta,
    &dp4_eq_panner_ddl_native_program_meta,
    &dp4_de_esser_native_program_meta,
    &dp4_ducker_gate_native_program_meta,
    &dp4_native_unavailable_43,
    &dp4_native_unavailable_44,
    &dp4_tunablespeaker_native_program_meta,
    &dp4_nonlin_reverb2_native_program_meta,
    &dp4_eq_flanger_ddl_native_program_meta,
    &dp4_fastpitchshift_native_program_meta,
    &dp4_native_unavailable_49,
    &dp4_guitar_amp_three_native_program_meta,
    &dp4_native_unavailable_51,
    &dp4_native_unavailable_52,
    &dp4_eq_ddl_withlfo_native_program_meta,
    &dp4_reversereverb2_native_program_meta,
    &dp4_rumble_filter_native_program_meta,
    &dp4_ring_modulator_native_program_meta,
    &dp4_octave_divider_native_program_meta,
    &dp4_keyed_expander_native_program_meta,
    &dp4_nonlin_reverb3_native_program_meta,
    &dp4_native_unavailable_60,
    &dp4_native_unavailable_61,
};

int dp4_native_registry_count(void)
{
    return (int)(sizeof dp4_native_entries / sizeof dp4_native_entries[0]);
}

const dp4_native_program_t *dp4_native_registry_at(int i)
{
    if (i < 0 || i >= dp4_native_registry_count()) return NULL;
    return dp4_native_entries[i];
}

const dp4_native_program_t *dp4_native_registry_find_program(int program)
{
    int i;
    for (i = 0; i < dp4_native_registry_count(); i++) {
        if (dp4_native_entries[i]->program == program)
            return dp4_native_entries[i];
    }
    return NULL;
}

static void dp4_native_normalize(const char *text, char *out, size_t cap)
{
    static const char *const words[10] = {
        "zero", "one", "two", "three", "four",
        "five", "six", "seven", "eight", "nine"
    };
    size_t j = 0;
    const char *p = text;
    if (!text || cap == 0) { if (cap) out[0] = '\0'; return; }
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
            if (strcmp(token, words[d]) == 0) { digit = (int)d; break; }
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

const dp4_native_program_t *dp4_native_registry_resolve(const char *text,
                                                        int *ambiguous)
{
    char query[256], name[256], slug[256];
    char *end = NULL;
    long id;
    const dp4_native_program_t *found = NULL;
    int matches = 0, i;
    if (ambiguous) *ambiguous = 0;
    if (!text || !*text) return NULL;
    errno = 0;
    id = strtol(text, &end, 10);
    if (errno == 0 && end != text && *end == '\0' && id >= 0 &&
            id <= INT_MAX) {
        found = dp4_native_registry_find_program((int)id);
        if (found) return found;
    }
    dp4_native_normalize(text, query, sizeof query);
    if (!query[0]) return NULL;
    for (i = 0; i < dp4_native_registry_count(); i++) {
        const dp4_native_program_t *e = dp4_native_entries[i];
        int hit;
        dp4_native_normalize(e->name, name, sizeof name);
        dp4_native_normalize(e->slug, slug, sizeof slug);
        hit = (strcmp(query, name) == 0 || strcmp(query, slug) == 0);
        if (hit) {
            if (!found) found = e;
            matches++;  /* one match per entry, not per alias */
        }
    }
    if (matches > 1 && ambiguous) *ambiguous = 1;
    return found;
}

void dp4_native_registry_list(FILE *out)
{
    int i;
    fprintf(out, "%-4s %-28s %-24s %s\n",
            "ID", "Name", "Slug", "Status");
    for (i = 0; i < dp4_native_registry_count(); i++) {
        const dp4_native_program_t *e = dp4_native_entries[i];
        fprintf(out, "%-4d %-28.28s %-24.24s %s\n",
                e->program, e->name, e->slug, e->status_text);
    }
}
