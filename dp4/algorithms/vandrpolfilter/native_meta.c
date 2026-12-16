/* VandrPolFilter native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *v_nv_registry_init(void);
void v_nv_registry_reset(void *ctx);
void v_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void v_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void v_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void v_nv_registry_free(void *ctx);
int v_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_vandrpolfilter_native_program_meta = {
    28,  /* program */
    "VandrPolFilter",  /* name */
    "vandrpolfilter",  /* slug */
    "v",  /* prefix */
    "VandrPolFilter",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    V_NV_STATE_SIZE,  /* state_size */
    v_nv_record_writes,  /* record_writes */
    V_NV_N_RECORD_WRITES,  /* n_record_writes */
    v_nv_factory_block,  /* factory_block */
    V_NV_HAS_FACTORY,  /* has_factory */
    dp4_vandrpolfilter_native_adapter_params,
    5,  /* n_adapter_params */
    v_nv_registry_init,
    v_nv_registry_reset,
    v_nv_registry_apply,
    v_nv_registry_apply_live,
    v_nv_registry_process,
    v_nv_registry_free,
    v_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    5,  /* record_bank */
    41831,  /* record_offset */
    86,  /* record_instructions */
};
