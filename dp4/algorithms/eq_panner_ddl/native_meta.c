/* EQ-Panner-DDL native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *epd_nv_registry_init(void);
void epd_nv_registry_reset(void *ctx);
void epd_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void epd_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void epd_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void epd_nv_registry_free(void *ctx);
int epd_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_eq_panner_ddl_native_program_meta = {
    40,  /* program */
    "EQ-Panner-DDL",  /* name */
    "eq_panner_ddl",  /* slug */
    "epd",  /* prefix */
    "EQ-Panner-DDL",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    EPD_NV_STATE_SIZE,  /* state_size */
    epd_nv_record_writes,  /* record_writes */
    EPD_NV_N_RECORD_WRITES,  /* n_record_writes */
    epd_nv_factory_block,  /* factory_block */
    EPD_NV_HAS_FACTORY,  /* has_factory */
    dp4_eq_panner_ddl_native_adapter_params,
    17,  /* n_adapter_params */
    epd_nv_registry_init,
    epd_nv_registry_reset,
    epd_nv_registry_apply,
    epd_nv_registry_apply_live,
    epd_nv_registry_process,
    epd_nv_registry_free,
    epd_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    3,  /* record_bank */
    31400,  /* record_offset */
    86,  /* record_instructions */
};
