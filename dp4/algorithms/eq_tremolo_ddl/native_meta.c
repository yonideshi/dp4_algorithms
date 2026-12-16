/* EQ-Tremolo-DDL native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *etd_nv_registry_init(void);
void etd_nv_registry_reset(void *ctx);
void etd_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void etd_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void etd_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void etd_nv_registry_free(void *ctx);
int etd_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_eq_tremolo_ddl_native_program_meta = {
    38,  /* program */
    "EQ-Tremolo-DDL",  /* name */
    "eq_tremolo_ddl",  /* slug */
    "etd",  /* prefix */
    "EQ-Tremolo-DDL",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    ETD_NV_STATE_SIZE,  /* state_size */
    etd_nv_record_writes,  /* record_writes */
    ETD_NV_N_RECORD_WRITES,  /* n_record_writes */
    etd_nv_factory_block,  /* factory_block */
    ETD_NV_HAS_FACTORY,  /* has_factory */
    dp4_eq_tremolo_ddl_native_adapter_params,
    17,  /* n_adapter_params */
    etd_nv_registry_init,
    etd_nv_registry_reset,
    etd_nv_registry_apply,
    etd_nv_registry_apply_live,
    etd_nv_registry_process,
    etd_nv_registry_free,
    etd_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    5,  /* record_bank */
    47027,  /* record_offset */
    86,  /* record_instructions */
};
