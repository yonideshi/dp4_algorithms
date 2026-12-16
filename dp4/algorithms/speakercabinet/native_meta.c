/* SpeakerCabinet native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *s_nv_registry_init(void);
void s_nv_registry_reset(void *ctx);
void s_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void s_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void s_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void s_nv_registry_free(void *ctx);
int s_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_speakercabinet_native_program_meta = {
    15,  /* program */
    "SpeakerCabinet",  /* name */
    "speakercabinet",  /* slug */
    "s",  /* prefix */
    "SpeakerCabinet",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    S_NV_STATE_SIZE,  /* state_size */
    s_nv_record_writes,  /* record_writes */
    S_NV_N_RECORD_WRITES,  /* n_record_writes */
    s_nv_factory_block,  /* factory_block */
    S_NV_HAS_FACTORY,  /* has_factory */
    dp4_speakercabinet_native_adapter_params,
    3,  /* n_adapter_params */
    s_nv_registry_init,
    s_nv_registry_reset,
    s_nv_registry_apply,
    s_nv_registry_apply_live,
    s_nv_registry_process,
    s_nv_registry_free,
    s_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    5,  /* record_bank */
    45600,  /* record_offset */
    86,  /* record_instructions */
};
