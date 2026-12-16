/* Phaser - DDL native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *pd_nv_registry_init(void);
void pd_nv_registry_reset(void *ctx);
void pd_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void pd_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void pd_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void pd_nv_registry_free(void *ctx);
int pd_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_phaser_ddl_native_program_meta = {
    24,  /* program */
    "Phaser - DDL",  /* name */
    "phaser_ddl",  /* slug */
    "pd",  /* prefix */
    "Phaser - DDL",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    PD_NV_STATE_SIZE,  /* state_size */
    pd_nv_record_writes,  /* record_writes */
    PD_NV_N_RECORD_WRITES,  /* n_record_writes */
    pd_nv_factory_block,  /* factory_block */
    PD_NV_HAS_FACTORY,  /* has_factory */
    dp4_phaser_ddl_native_adapter_params,
    12,  /* n_adapter_params */
    pd_nv_registry_init,
    pd_nv_registry_reset,
    pd_nv_registry_apply,
    pd_nv_registry_apply_live,
    pd_nv_registry_process,
    pd_nv_registry_free,
    pd_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    5,  /* record_bank */
    44970,  /* record_offset */
    86,  /* record_instructions */
};
