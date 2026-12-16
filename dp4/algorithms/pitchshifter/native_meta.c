/* PitchShifter native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *p_nv_registry_init(void);
void p_nv_registry_reset(void *ctx);
void p_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void p_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void p_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void p_nv_registry_free(void *ctx);
int p_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_pitchshifter_native_program_meta = {
    26,  /* program */
    "PitchShifter",  /* name */
    "pitchshifter",  /* slug */
    "p",  /* prefix */
    "PitchShifter",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    P_NV_STATE_SIZE,  /* state_size */
    p_nv_record_writes,  /* record_writes */
    P_NV_N_RECORD_WRITES,  /* n_record_writes */
    p_nv_factory_block,  /* factory_block */
    P_NV_HAS_FACTORY,  /* has_factory */
    dp4_pitchshifter_native_adapter_params,
    13,  /* n_adapter_params */
    p_nv_registry_init,
    p_nv_registry_reset,
    p_nv_registry_apply,
    p_nv_registry_apply_live,
    p_nv_registry_process,
    p_nv_registry_free,
    p_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    3,  /* record_bank */
    29145,  /* record_offset */
    86,  /* record_instructions */
};
