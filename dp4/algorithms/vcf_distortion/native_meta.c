/* VCF-Distortion native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *vd_nv_registry_init(void);
void vd_nv_registry_reset(void *ctx);
void vd_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void vd_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void vd_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void vd_nv_registry_free(void *ctx);
int vd_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_vcf_distortion_native_program_meta = {
    14,  /* program */
    "VCF-Distortion",  /* name */
    "vcf_distortion",  /* slug */
    "vd",  /* prefix */
    "VCF-Distortion",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    VD_NV_STATE_SIZE,  /* state_size */
    vd_nv_record_writes,  /* record_writes */
    VD_NV_N_RECORD_WRITES,  /* n_record_writes */
    vd_nv_factory_block,  /* factory_block */
    VD_NV_HAS_FACTORY,  /* has_factory */
    dp4_vcf_distortion_native_adapter_params,
    14,  /* n_adapter_params */
    vd_nv_registry_init,
    vd_nv_registry_reset,
    vd_nv_registry_apply,
    vd_nv_registry_apply_live,
    vd_nv_registry_process,
    vd_nv_registry_free,
    vd_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    3,  /* record_bank */
    29835,  /* record_offset */
    86,  /* record_instructions */
};
