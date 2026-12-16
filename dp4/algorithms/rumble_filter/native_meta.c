/* Rumble Filter native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *rf_nv_registry_init(void);
void rf_nv_registry_reset(void *ctx);
void rf_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void rf_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void rf_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void rf_nv_registry_free(void *ctx);
int rf_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_rumble_filter_native_program_meta = {
    55,  /* program */
    "Rumble Filter",  /* name */
    "rumble_filter",  /* slug */
    "rf",  /* prefix */
    "Rumble Filter",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    RF_NV_STATE_SIZE,  /* state_size */
    rf_nv_record_writes,  /* record_writes */
    RF_NV_N_RECORD_WRITES,  /* n_record_writes */
    rf_nv_factory_block,  /* factory_block */
    RF_NV_HAS_FACTORY,  /* has_factory */
    dp4_rumble_filter_native_adapter_params,
    5,  /* n_adapter_params */
    rf_nv_registry_init,
    rf_nv_registry_reset,
    rf_nv_registry_apply,
    rf_nv_registry_apply_live,
    rf_nv_registry_process,
    rf_nv_registry_free,
    rf_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    10,  /* record_bank */
    89488,  /* record_offset */
    86,  /* record_instructions */
};
