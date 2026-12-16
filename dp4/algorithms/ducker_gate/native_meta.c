/* Ducker / Gate native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *dg_nv_registry_init(void);
void dg_nv_registry_reset(void *ctx);
void dg_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void dg_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void dg_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void dg_nv_registry_free(void *ctx);
int dg_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_ducker_gate_native_program_meta = {
    42,  /* program */
    "Ducker / Gate",  /* name */
    "ducker_gate",  /* slug */
    "dg",  /* prefix */
    "Ducker / Gate",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    DG_NV_STATE_SIZE,  /* state_size */
    dg_nv_record_writes,  /* record_writes */
    DG_NV_N_RECORD_WRITES,  /* n_record_writes */
    dg_nv_factory_block,  /* factory_block */
    DG_NV_HAS_FACTORY,  /* has_factory */
    dp4_ducker_gate_native_adapter_params,
    21,  /* n_adapter_params */
    dg_nv_registry_init,
    dg_nv_registry_reset,
    dg_nv_registry_apply,
    dg_nv_registry_apply_live,
    dg_nv_registry_process,
    dg_nv_registry_free,
    dg_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    6,  /* record_bank */
    54208,  /* record_offset */
    86,  /* record_instructions */
};
