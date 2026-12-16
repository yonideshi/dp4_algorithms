/* Guitar Amp 1 native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *gao_nv_registry_init(void);
void gao_nv_registry_reset(void *ctx);
void gao_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void gao_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void gao_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void gao_nv_registry_free(void *ctx);
int gao_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_guitar_amp_one_native_program_meta = {
    13,  /* program */
    "Guitar Amp 1",  /* name */
    "guitar_amp_one",  /* slug */
    "gao",  /* prefix */
    "Guitar Amp 1",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    GAO_NV_STATE_SIZE,  /* state_size */
    gao_nv_record_writes,  /* record_writes */
    GAO_NV_N_RECORD_WRITES,  /* n_record_writes */
    gao_nv_factory_block,  /* factory_block */
    GAO_NV_HAS_FACTORY,  /* has_factory */
    dp4_guitar_amp_one_native_adapter_params,
    21,  /* n_adapter_params */
    gao_nv_registry_init,
    gao_nv_registry_reset,
    gao_nv_registry_apply,
    gao_nv_registry_apply_live,
    gao_nv_registry_process,
    gao_nv_registry_free,
    gao_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    14,  /* record_bank */
    116625,  /* record_offset */
    86,  /* record_instructions */
};
