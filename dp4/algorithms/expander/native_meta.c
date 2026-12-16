/* Expander native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *e_nv_registry_init(void);
void e_nv_registry_reset(void *ctx);
void e_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void e_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void e_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void e_nv_registry_free(void *ctx);
int e_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_expander_native_program_meta = {
    19,  /* program */
    "Expander",  /* name */
    "expander",  /* slug */
    "e",  /* prefix */
    "Expander",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    E_NV_STATE_SIZE,  /* state_size */
    e_nv_record_writes,  /* record_writes */
    E_NV_N_RECORD_WRITES,  /* n_record_writes */
    e_nv_factory_block,  /* factory_block */
    E_NV_HAS_FACTORY,  /* has_factory */
    dp4_expander_native_adapter_params,
    14,  /* n_adapter_params */
    e_nv_registry_init,
    e_nv_registry_reset,
    e_nv_registry_apply,
    e_nv_registry_apply_live,
    e_nv_registry_process,
    e_nv_registry_free,
    e_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    10,  /* record_bank */
    88741,  /* record_offset */
    86,  /* record_instructions */
};
