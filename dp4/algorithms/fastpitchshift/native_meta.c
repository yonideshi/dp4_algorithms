/* FastPitchShift native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *f48_nv_registry_init(void);
void f48_nv_registry_reset(void *ctx);
void f48_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void f48_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void f48_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void f48_nv_registry_free(void *ctx);
int f48_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_fastpitchshift_native_program_meta = {
    48,  /* program */
    "FastPitchShift",  /* name */
    "fastpitchshift",  /* slug */
    "f48",  /* prefix */
    "FastPitchShift",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    F48_NV_STATE_SIZE,  /* state_size */
    f48_nv_record_writes,  /* record_writes */
    F48_NV_N_RECORD_WRITES,  /* n_record_writes */
    f48_nv_factory_block,  /* factory_block */
    F48_NV_HAS_FACTORY,  /* has_factory */
    dp4_fastpitchshift_native_adapter_params,
    10,  /* n_adapter_params */
    f48_nv_registry_init,
    f48_nv_registry_reset,
    f48_nv_registry_apply,
    f48_nv_registry_apply_live,
    f48_nv_registry_process,
    f48_nv_registry_free,
    f48_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    10,  /* record_bank */
    86473,  /* record_offset */
    86,  /* record_instructions */
};
