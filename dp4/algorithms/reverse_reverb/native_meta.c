/* Reverse Reverb native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *rr_nv_registry_init(void);
void rr_nv_registry_reset(void *ctx);
void rr_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void rr_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void rr_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void rr_nv_registry_free(void *ctx);
int rr_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_reverse_reverb_native_program_meta = {
    8,  /* program */
    "Reverse Reverb",  /* name */
    "reverse_reverb",  /* slug */
    "rr",  /* prefix */
    "Reverse Reverb",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    RR_NV_STATE_SIZE,  /* state_size */
    rr_nv_record_writes,  /* record_writes */
    RR_NV_N_RECORD_WRITES,  /* n_record_writes */
    rr_nv_factory_block,  /* factory_block */
    RR_NV_HAS_FACTORY,  /* has_factory */
    dp4_reverse_reverb_native_adapter_params,
    12,  /* n_adapter_params */
    rr_nv_registry_init,
    rr_nv_registry_reset,
    rr_nv_registry_apply,
    rr_nv_registry_apply_live,
    rr_nv_registry_process,
    rr_nv_registry_free,
    rr_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    3,  /* record_bank */
    28241,  /* record_offset */
    86,  /* record_instructions */
};
