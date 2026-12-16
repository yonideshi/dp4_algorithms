/* EQ-Compressor native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *ec_nv_registry_init(void);
void ec_nv_registry_reset(void *ctx);
void ec_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void ec_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void ec_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void ec_nv_registry_free(void *ctx);
int ec_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_eq_compressor_native_program_meta = {
    17,  /* program */
    "EQ-Compressor",  /* name */
    "eq_compressor",  /* slug */
    "ec",  /* prefix */
    "EQ-Compressor",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    EC_NV_STATE_SIZE,  /* state_size */
    ec_nv_record_writes,  /* record_writes */
    EC_NV_N_RECORD_WRITES,  /* n_record_writes */
    ec_nv_factory_block,  /* factory_block */
    EC_NV_HAS_FACTORY,  /* has_factory */
    dp4_eq_compressor_native_adapter_params,
    15,  /* n_adapter_params */
    ec_nv_registry_init,
    ec_nv_registry_reset,
    ec_nv_registry_apply,
    ec_nv_registry_apply_live,
    ec_nv_registry_process,
    ec_nv_registry_free,
    ec_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    4,  /* record_bank */
    37415,  /* record_offset */
    86,  /* record_instructions */
};
