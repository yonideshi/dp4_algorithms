/* NonLin Reverb2 native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *nr46_nv_registry_init(void);
void nr46_nv_registry_reset(void *ctx);
void nr46_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void nr46_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void nr46_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void nr46_nv_registry_free(void *ctx);
int nr46_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_nonlin_reverb2_native_program_meta = {
    46,  /* program */
    "NonLin Reverb2",  /* name */
    "nonlin_reverb2",  /* slug */
    "nr46",  /* prefix */
    "NonLin Reverb2",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    NR46_NV_STATE_SIZE,  /* state_size */
    nr46_nv_record_writes,  /* record_writes */
    NR46_NV_N_RECORD_WRITES,  /* n_record_writes */
    nr46_nv_factory_block,  /* factory_block */
    NR46_NV_HAS_FACTORY,  /* has_factory */
    dp4_nonlin_reverb2_native_adapter_params,
    23,  /* n_adapter_params */
    nr46_nv_registry_init,
    nr46_nv_registry_reset,
    nr46_nv_registry_apply,
    nr46_nv_registry_apply_live,
    nr46_nv_registry_process,
    nr46_nv_registry_free,
    nr46_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    3,  /* record_bank */
    30472,  /* record_offset */
    86,  /* record_instructions */
};
