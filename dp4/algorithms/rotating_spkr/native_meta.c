/* Rotating Spkr native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *rs_nv_registry_init(void);
void rs_nv_registry_reset(void *ctx);
void rs_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void rs_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void rs_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void rs_nv_registry_free(void *ctx);
int rs_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_rotating_spkr_native_program_meta = {
    16,  /* program */
    "Rotating Spkr",  /* name */
    "rotating_spkr",  /* slug */
    "rs",  /* prefix */
    "Rotating Spkr",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    RS_NV_STATE_SIZE,  /* state_size */
    rs_nv_record_writes,  /* record_writes */
    RS_NV_N_RECORD_WRITES,  /* n_record_writes */
    rs_nv_factory_block,  /* factory_block */
    RS_NV_HAS_FACTORY,  /* has_factory */
    dp4_rotating_spkr_native_adapter_params,
    10,  /* n_adapter_params */
    rs_nv_registry_init,
    rs_nv_registry_reset,
    rs_nv_registry_apply,
    rs_nv_registry_apply_live,
    rs_nv_registry_process,
    rs_nv_registry_free,
    rs_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    8,  /* record_bank */
    70172,  /* record_offset */
    86,  /* record_instructions */
};
