/* NonLin Reverb1 native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *nr_nv_registry_init(void);
void nr_nv_registry_reset(void *ctx);
void nr_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void nr_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void nr_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void nr_nv_registry_free(void *ctx);
int nr_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_nonlin_reverb1_native_program_meta = {
    4,  /* program */
    "NonLin Reverb1",  /* name */
    "nonlin_reverb1",  /* slug */
    "nr",  /* prefix */
    "NonLin Reverb1",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    NR_NV_STATE_SIZE,  /* state_size */
    nr_nv_record_writes,  /* record_writes */
    NR_NV_N_RECORD_WRITES,  /* n_record_writes */
    nr_nv_factory_block,  /* factory_block */
    NR_NV_HAS_FACTORY,  /* has_factory */
    dp4_nonlin_reverb1_native_adapter_params,
    23,  /* n_adapter_params */
    nr_nv_registry_init,
    nr_nv_registry_reset,
    nr_nv_registry_apply,
    nr_nv_registry_apply_live,
    nr_nv_registry_process,
    nr_nv_registry_free,
    nr_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    5,  /* record_bank */
    42441,  /* record_offset */
    86,  /* record_instructions */
};
