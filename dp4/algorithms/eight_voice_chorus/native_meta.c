/* 8 Voice Chorus native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *evc_nv_registry_init(void);
void evc_nv_registry_reset(void *ctx);
void evc_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void evc_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void evc_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void evc_nv_registry_free(void *ctx);
int evc_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_eight_voice_chorus_native_program_meta = {
    21,  /* program */
    "8 Voice Chorus",  /* name */
    "eight_voice_chorus",  /* slug */
    "evc",  /* prefix */
    "8 Voice Chorus",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    EVC_NV_STATE_SIZE,  /* state_size */
    evc_nv_record_writes,  /* record_writes */
    EVC_NV_N_RECORD_WRITES,  /* n_record_writes */
    evc_nv_factory_block,  /* factory_block */
    EVC_NV_HAS_FACTORY,  /* has_factory */
    dp4_eight_voice_chorus_native_adapter_params,
    9,  /* n_adapter_params */
    evc_nv_registry_init,
    evc_nv_registry_reset,
    evc_nv_registry_apply,
    evc_nv_registry_apply_live,
    evc_nv_registry_process,
    evc_nv_registry_free,
    evc_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    3,  /* record_bank */
    27387,  /* record_offset */
    86,  /* record_instructions */
};
