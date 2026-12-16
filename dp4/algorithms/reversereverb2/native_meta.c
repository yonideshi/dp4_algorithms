/* ReverseReverb2 native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *r_nv_registry_init(void);
void r_nv_registry_reset(void *ctx);
void r_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void r_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void r_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void r_nv_registry_free(void *ctx);
int r_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_reversereverb2_native_program_meta = {
    54,  /* program */
    "ReverseReverb2",  /* name */
    "reversereverb2",  /* slug */
    "r",  /* prefix */
    "ReverseReverb2",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    R_NV_STATE_SIZE,  /* state_size */
    r_nv_record_writes,  /* record_writes */
    R_NV_N_RECORD_WRITES,  /* n_record_writes */
    r_nv_factory_block,  /* factory_block */
    R_NV_HAS_FACTORY,  /* has_factory */
    dp4_reversereverb2_native_adapter_params,
    11,  /* n_adapter_params */
    r_nv_registry_init,
    r_nv_registry_reset,
    r_nv_registry_apply,
    r_nv_registry_apply_live,
    r_nv_registry_process,
    r_nv_registry_free,
    r_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    10,  /* record_bank */
    87837,  /* record_offset */
    86,  /* record_instructions */
};
