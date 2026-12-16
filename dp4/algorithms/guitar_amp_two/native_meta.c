/* Guitar Amp 2 native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *gat_nv_registry_init(void);
void gat_nv_registry_reset(void *ctx);
void gat_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void gat_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void gat_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void gat_nv_registry_free(void *ctx);
int gat_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_guitar_amp_two_native_program_meta = {
    27,  /* program */
    "Guitar Amp 2",  /* name */
    "guitar_amp_two",  /* slug */
    "gat",  /* prefix */
    "Guitar Amp 2",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    GAT_NV_STATE_SIZE,  /* state_size */
    gat_nv_record_writes,  /* record_writes */
    GAT_NV_N_RECORD_WRITES,  /* n_record_writes */
    gat_nv_factory_block,  /* factory_block */
    GAT_NV_HAS_FACTORY,  /* has_factory */
    dp4_guitar_amp_two_native_adapter_params,
    21,  /* n_adapter_params */
    gat_nv_registry_init,
    gat_nv_registry_reset,
    gat_nv_registry_apply,
    gat_nv_registry_apply_live,
    gat_nv_registry_process,
    gat_nv_registry_free,
    gat_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    14,  /* record_bank */
    116625,  /* record_offset */
    86,  /* record_instructions */
};
