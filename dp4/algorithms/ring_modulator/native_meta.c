/* Ring Modulator native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *rm_nv_registry_init(void);
void rm_nv_registry_reset(void *ctx);
void rm_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void rm_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void rm_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void rm_nv_registry_free(void *ctx);
int rm_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_ring_modulator_native_program_meta = {
    56,  /* program */
    "Ring Modulator",  /* name */
    "ring_modulator",  /* slug */
    "rm",  /* prefix */
    "Ring Modulator",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    RM_NV_STATE_SIZE,  /* state_size */
    rm_nv_record_writes,  /* record_writes */
    RM_NV_N_RECORD_WRITES,  /* n_record_writes */
    rm_nv_factory_block,  /* factory_block */
    RM_NV_HAS_FACTORY,  /* has_factory */
    dp4_ring_modulator_native_adapter_params,
    5,  /* n_adapter_params */
    rm_nv_registry_init,
    rm_nv_registry_reset,
    rm_nv_registry_apply,
    rm_nv_registry_apply_live,
    rm_nv_registry_process,
    rm_nv_registry_free,
    rm_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    14,  /* record_bank */
    114688,  /* record_offset */
    86,  /* record_instructions */
};
