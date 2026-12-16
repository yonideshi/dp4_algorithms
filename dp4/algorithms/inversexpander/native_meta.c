/* InversExpander native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *i_nv_registry_init(void);
void i_nv_registry_reset(void *ctx);
void i_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void i_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void i_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void i_nv_registry_free(void *ctx);
int i_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_inversexpander_native_program_meta = {
    20,  /* program */
    "InversExpander",  /* name */
    "inversexpander",  /* slug */
    "i",  /* prefix */
    "InversExpander",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    I_NV_STATE_SIZE,  /* state_size */
    i_nv_record_writes,  /* record_writes */
    I_NV_N_RECORD_WRITES,  /* n_record_writes */
    i_nv_factory_block,  /* factory_block */
    I_NV_HAS_FACTORY,  /* has_factory */
    dp4_inversexpander_native_adapter_params,
    13,  /* n_adapter_params */
    i_nv_registry_init,
    i_nv_registry_reset,
    i_nv_registry_apply,
    i_nv_registry_apply_live,
    i_nv_registry_process,
    i_nv_registry_free,
    i_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    8,  /* record_bank */
    70909,  /* record_offset */
    86,  /* record_instructions */
};
