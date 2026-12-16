/* De-esser native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *de_nv_registry_init(void);
void de_nv_registry_reset(void *ctx);
void de_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void de_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void de_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void de_nv_registry_free(void *ctx);
int de_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_de_esser_native_program_meta = {
    41,  /* program */
    "De-esser",  /* name */
    "de_esser",  /* slug */
    "de",  /* prefix */
    "De-esser",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    DE_NV_STATE_SIZE,  /* state_size */
    de_nv_record_writes,  /* record_writes */
    DE_NV_N_RECORD_WRITES,  /* n_record_writes */
    de_nv_factory_block,  /* factory_block */
    DE_NV_HAS_FACTORY,  /* has_factory */
    dp4_de_esser_native_adapter_params,
    21,  /* n_adapter_params */
    de_nv_registry_init,
    de_nv_registry_reset,
    de_nv_registry_apply,
    de_nv_registry_apply_live,
    de_nv_registry_process,
    de_nv_registry_free,
    de_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    6,  /* record_bank */
    53456,  /* record_offset */
    86,  /* record_instructions */
};
