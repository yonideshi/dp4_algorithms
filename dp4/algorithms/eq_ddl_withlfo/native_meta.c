/* EQ-DDL-withLFO native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *edw_nv_registry_init(void);
void edw_nv_registry_reset(void *ctx);
void edw_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void edw_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void edw_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void edw_nv_registry_free(void *ctx);
int edw_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_eq_ddl_withlfo_native_program_meta = {
    53,  /* program */
    "EQ-DDL-withLFO",  /* name */
    "eq_ddl_withlfo",  /* slug */
    "edw",  /* prefix */
    "EQ-DDL-withLFO",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    EDW_NV_STATE_SIZE,  /* state_size */
    edw_nv_record_writes,  /* record_writes */
    EDW_NV_N_RECORD_WRITES,  /* n_record_writes */
    edw_nv_factory_block,  /* factory_block */
    EDW_NV_HAS_FACTORY,  /* has_factory */
    dp4_eq_ddl_withlfo_native_adapter_params,
    17,  /* n_adapter_params */
    edw_nv_registry_init,
    edw_nv_registry_reset,
    edw_nv_registry_apply,
    edw_nv_registry_apply_live,
    edw_nv_registry_process,
    edw_nv_registry_free,
    edw_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    10,  /* record_bank */
    87166,  /* record_offset */
    86,  /* record_instructions */
};
