/* Keyed Expander native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *ke_nv_registry_init(void);
void ke_nv_registry_reset(void *ctx);
void ke_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void ke_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void ke_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void ke_nv_registry_free(void *ctx);
int ke_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_keyed_expander_native_program_meta = {
    58,  /* program */
    "Keyed Expander",  /* name */
    "keyed_expander",  /* slug */
    "ke",  /* prefix */
    "Keyed Expander",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    KE_NV_STATE_SIZE,  /* state_size */
    ke_nv_record_writes,  /* record_writes */
    KE_NV_N_RECORD_WRITES,  /* n_record_writes */
    ke_nv_factory_block,  /* factory_block */
    KE_NV_HAS_FACTORY,  /* has_factory */
    dp4_keyed_expander_native_adapter_params,
    15,  /* n_adapter_params */
    ke_nv_registry_init,
    ke_nv_registry_reset,
    ke_nv_registry_apply,
    ke_nv_registry_apply_live,
    ke_nv_registry_process,
    ke_nv_registry_free,
    ke_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    14,  /* record_bank */
    117360,  /* record_offset */
    86,  /* record_instructions */
};
