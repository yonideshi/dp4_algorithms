/* Hall Reverb native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *hr_nv_registry_init(void);
void hr_nv_registry_reset(void *ctx);
void hr_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void hr_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void hr_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void hr_nv_registry_free(void *ctx);
int hr_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_hall_reverb_native_program_meta = {
    1,  /* program */
    "Hall Reverb",  /* name */
    "hall_reverb",  /* slug */
    "hr",  /* prefix */
    "Hall Reverb",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    HR_NV_STATE_SIZE,  /* state_size */
    hr_nv_record_writes,  /* record_writes */
    HR_NV_N_RECORD_WRITES,  /* n_record_writes */
    hr_nv_factory_block,  /* factory_block */
    HR_NV_HAS_FACTORY,  /* has_factory */
    dp4_hall_reverb_native_adapter_params,
    22,  /* n_adapter_params */
    hr_nv_registry_init,
    hr_nv_registry_reset,
    hr_nv_registry_apply,
    hr_nv_registry_apply_live,
    hr_nv_registry_process,
    hr_nv_registry_free,
    hr_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    4,  /* record_bank */
    34795,  /* record_offset */
    86,  /* record_instructions */
};
