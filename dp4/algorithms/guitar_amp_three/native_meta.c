/* Guitar Amp 3 native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *gat50_nv_registry_init(void);
void gat50_nv_registry_reset(void *ctx);
void gat50_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void gat50_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void gat50_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void gat50_nv_registry_free(void *ctx);
int gat50_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_guitar_amp_three_native_program_meta = {
    50,  /* program */
    "Guitar Amp 3",  /* name */
    "guitar_amp_three",  /* slug */
    "gat50",  /* prefix */
    "Guitar Amp 3",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    GAT50_NV_STATE_SIZE,  /* state_size */
    gat50_nv_record_writes,  /* record_writes */
    GAT50_NV_N_RECORD_WRITES,  /* n_record_writes */
    gat50_nv_factory_block,  /* factory_block */
    GAT50_NV_HAS_FACTORY,  /* has_factory */
    dp4_guitar_amp_three_native_adapter_params,
    21,  /* n_adapter_params */
    gat50_nv_registry_init,
    gat50_nv_registry_reset,
    gat50_nv_registry_apply,
    gat50_nv_registry_apply_live,
    gat50_nv_registry_process,
    gat50_nv_registry_free,
    gat50_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    8,  /* record_bank */
    71601,  /* record_offset */
    86,  /* record_instructions */
};
