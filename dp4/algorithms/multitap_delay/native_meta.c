/* MultiTap Delay native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *md_nv_registry_init(void);
void md_nv_registry_reset(void *ctx);
void md_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void md_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void md_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void md_nv_registry_free(void *ctx);
int md_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_multitap_delay_native_program_meta = {
    9,  /* program */
    "MultiTap Delay",  /* name */
    "multitap_delay",  /* slug */
    "md",  /* prefix */
    "MultiTap Delay",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    MD_NV_STATE_SIZE,  /* state_size */
    md_nv_record_writes,  /* record_writes */
    MD_NV_N_RECORD_WRITES,  /* n_record_writes */
    md_nv_factory_block,  /* factory_block */
    MD_NV_HAS_FACTORY,  /* has_factory */
    dp4_multitap_delay_native_adapter_params,
    19,  /* n_adapter_params */
    md_nv_registry_init,
    md_nv_registry_reset,
    md_nv_registry_apply,
    md_nv_registry_apply_live,
    md_nv_registry_process,
    md_nv_registry_free,
    md_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    4,  /* record_bank */
    33387,  /* record_offset */
    86,  /* record_instructions */
};
