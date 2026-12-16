/* Small Plate native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *sp_nv_registry_init(void);
void sp_nv_registry_reset(void *ctx);
void sp_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void sp_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void sp_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void sp_nv_registry_free(void *ctx);
int sp_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_small_plate_native_program_meta = {
    6,  /* program */
    "Small Plate",  /* name */
    "small_plate",  /* slug */
    "sp",  /* prefix */
    "Small Plate",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    SP_NV_STATE_SIZE,  /* state_size */
    sp_nv_record_writes,  /* record_writes */
    SP_NV_N_RECORD_WRITES,  /* n_record_writes */
    sp_nv_factory_block,  /* factory_block */
    SP_NV_HAS_FACTORY,  /* has_factory */
    dp4_small_plate_native_adapter_params,
    14,  /* n_adapter_params */
    sp_nv_registry_init,
    sp_nv_registry_reset,
    sp_nv_registry_apply,
    sp_nv_registry_apply_live,
    sp_nv_registry_process,
    sp_nv_registry_free,
    sp_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    4,  /* record_bank */
    35665,  /* record_offset */
    86,  /* record_instructions */
};
