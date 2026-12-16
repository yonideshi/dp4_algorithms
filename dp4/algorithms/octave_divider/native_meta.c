/* Octave Divider native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *od_nv_registry_init(void);
void od_nv_registry_reset(void *ctx);
void od_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void od_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void od_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void od_nv_registry_free(void *ctx);
int od_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_octave_divider_native_program_meta = {
    57,  /* program */
    "Octave Divider",  /* name */
    "octave_divider",  /* slug */
    "od",  /* prefix */
    "Octave Divider",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    OD_NV_STATE_SIZE,  /* state_size */
    od_nv_record_writes,  /* record_writes */
    OD_NV_N_RECORD_WRITES,  /* n_record_writes */
    od_nv_factory_block,  /* factory_block */
    OD_NV_HAS_FACTORY,  /* has_factory */
    dp4_octave_divider_native_adapter_params,
    14,  /* n_adapter_params */
    od_nv_registry_init,
    od_nv_registry_reset,
    od_nv_registry_apply,
    od_nv_registry_apply_live,
    od_nv_registry_process,
    od_nv_registry_free,
    od_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    14,  /* record_bank */
    115257,  /* record_offset */
    86,  /* record_instructions */
};
