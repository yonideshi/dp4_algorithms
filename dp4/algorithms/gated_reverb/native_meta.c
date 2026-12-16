/* Gated Reverb native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *gr_nv_registry_init(void);
void gr_nv_registry_reset(void *ctx);
void gr_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void gr_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void gr_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void gr_nv_registry_free(void *ctx);
int gr_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_gated_reverb_native_program_meta = {
    7,  /* program */
    "Gated Reverb",  /* name */
    "gated_reverb",  /* slug */
    "gr",  /* prefix */
    "Gated Reverb",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    GR_NV_STATE_SIZE,  /* state_size */
    gr_nv_record_writes,  /* record_writes */
    GR_NV_N_RECORD_WRITES,  /* n_record_writes */
    gr_nv_factory_block,  /* factory_block */
    GR_NV_HAS_FACTORY,  /* has_factory */
    dp4_gated_reverb_native_adapter_params,
    19,  /* n_adapter_params */
    gr_nv_registry_init,
    gr_nv_registry_reset,
    gr_nv_registry_apply,
    gr_nv_registry_apply_live,
    gr_nv_registry_process,
    gr_nv_registry_free,
    gr_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    5,  /* record_bank */
    44044,  /* record_offset */
    86,  /* record_instructions */
};
