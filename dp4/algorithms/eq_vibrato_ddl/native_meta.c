/* EQ-Vibrato-DDL native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *evd_nv_registry_init(void);
void evd_nv_registry_reset(void *ctx);
void evd_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void evd_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void evd_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void evd_nv_registry_free(void *ctx);
int evd_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_eq_vibrato_ddl_native_program_meta = {
    39,  /* program */
    "EQ-Vibrato-DDL",  /* name */
    "eq_vibrato_ddl",  /* slug */
    "evd",  /* prefix */
    "EQ-Vibrato-DDL",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    EVD_NV_STATE_SIZE,  /* state_size */
    evd_nv_record_writes,  /* record_writes */
    EVD_NV_N_RECORD_WRITES,  /* n_record_writes */
    evd_nv_factory_block,  /* factory_block */
    EVD_NV_HAS_FACTORY,  /* has_factory */
    dp4_eq_vibrato_ddl_native_adapter_params,
    17,  /* n_adapter_params */
    evd_nv_registry_init,
    evd_nv_registry_reset,
    evd_nv_registry_apply,
    evd_nv_registry_apply_live,
    evd_nv_registry_process,
    evd_nv_registry_free,
    evd_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    5,  /* record_bank */
    47712,  /* record_offset */
    86,  /* record_instructions */
};
