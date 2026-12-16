/* Parametric EQ native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *pe_nv_registry_init(void);
void pe_nv_registry_reset(void *ctx);
void pe_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void pe_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void pe_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void pe_nv_registry_free(void *ctx);
int pe_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_parametric_eq_native_program_meta = {
    12,  /* program */
    "Parametric EQ",  /* name */
    "parametric_eq",  /* slug */
    "pe",  /* prefix */
    "Parametric EQ",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    PE_NV_STATE_SIZE,  /* state_size */
    pe_nv_record_writes,  /* record_writes */
    PE_NV_N_RECORD_WRITES,  /* n_record_writes */
    pe_nv_factory_block,  /* factory_block */
    PE_NV_HAS_FACTORY,  /* has_factory */
    dp4_parametric_eq_native_adapter_params,
    13,  /* n_adapter_params */
    pe_nv_registry_init,
    pe_nv_registry_reset,
    pe_nv_registry_apply,
    pe_nv_registry_apply_live,
    pe_nv_registry_process,
    pe_nv_registry_free,
    pe_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    3,  /* record_bank */
    26738,  /* record_offset */
    86,  /* record_instructions */
};
