/* EQ-Chorus-DDL native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *ecd_nv_registry_init(void);
void ecd_nv_registry_reset(void *ctx);
void ecd_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void ecd_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void ecd_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void ecd_nv_registry_free(void *ctx);
int ecd_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_eq_chorus_ddl_native_program_meta = {
    22,  /* program */
    "EQ-Chorus-DDL",  /* name */
    "eq_chorus_ddl",  /* slug */
    "ecd",  /* prefix */
    "EQ-Chorus-DDL",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    ECD_NV_STATE_SIZE,  /* state_size */
    ecd_nv_record_writes,  /* record_writes */
    ECD_NV_N_RECORD_WRITES,  /* n_record_writes */
    ecd_nv_factory_block,  /* factory_block */
    ECD_NV_HAS_FACTORY,  /* has_factory */
    dp4_eq_chorus_ddl_native_adapter_params,
    17,  /* n_adapter_params */
    ecd_nv_registry_init,
    ecd_nv_registry_reset,
    ecd_nv_registry_apply,
    ecd_nv_registry_apply_live,
    ecd_nv_registry_process,
    ecd_nv_registry_free,
    ecd_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    5,  /* record_bank */
    43369,  /* record_offset */
    86,  /* record_instructions */
};
