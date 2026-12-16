/* PitchShift-DDL native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *pd25_nv_registry_init(void);
void pd25_nv_registry_reset(void *ctx);
void pd25_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void pd25_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void pd25_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void pd25_nv_registry_free(void *ctx);
int pd25_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_pitchshift_ddl_native_program_meta = {
    25,  /* program */
    "PitchShift-DDL",  /* name */
    "pitchshift_ddl",  /* slug */
    "pd25",  /* prefix */
    "PitchShift-DDL",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    PD25_NV_STATE_SIZE,  /* state_size */
    pd25_nv_record_writes,  /* record_writes */
    PD25_NV_N_RECORD_WRITES,  /* n_record_writes */
    pd25_nv_factory_block,  /* factory_block */
    PD25_NV_HAS_FACTORY,  /* has_factory */
    dp4_pitchshift_ddl_native_adapter_params,
    15,  /* n_adapter_params */
    pd25_nv_registry_init,
    pd25_nv_registry_reset,
    pd25_nv_registry_apply,
    pd25_nv_registry_apply_live,
    pd25_nv_registry_process,
    pd25_nv_registry_free,
    pd25_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    5,  /* record_bank */
    46302,  /* record_offset */
    80,  /* record_instructions */
};
