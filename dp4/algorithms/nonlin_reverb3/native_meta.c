/* NonLin Reverb3 native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *nr59_nv_registry_init(void);
void nr59_nv_registry_reset(void *ctx);
void nr59_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void nr59_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void nr59_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void nr59_nv_registry_free(void *ctx);
int nr59_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_nonlin_reverb3_native_program_meta = {
    59,  /* program */
    "NonLin Reverb3",  /* name */
    "nonlin_reverb3",  /* slug */
    "nr59",  /* prefix */
    "NonLin Reverb3",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    NR59_NV_STATE_SIZE,  /* state_size */
    nr59_nv_record_writes,  /* record_writes */
    NR59_NV_N_RECORD_WRITES,  /* n_record_writes */
    nr59_nv_factory_block,  /* factory_block */
    NR59_NV_HAS_FACTORY,  /* has_factory */
    dp4_nonlin_reverb3_native_adapter_params,
    23,  /* n_adapter_params */
    nr59_nv_registry_init,
    nr59_nv_registry_reset,
    nr59_nv_registry_apply,
    nr59_nv_registry_apply_live,
    nr59_nv_registry_process,
    nr59_nv_registry_free,
    nr59_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    14,  /* record_bank */
    118128,  /* record_offset */
    86,  /* record_instructions */
};
