/* Small Room Rev native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *srr_nv_registry_init(void);
void srr_nv_registry_reset(void *ctx);
void srr_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void srr_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void srr_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void srr_nv_registry_free(void *ctx);
int srr_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_small_room_rev_native_program_meta = {
    3,  /* program */
    "Small Room Rev",  /* name */
    "small_room_rev",  /* slug */
    "srr",  /* prefix */
    "Small Room Rev",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    SRR_NV_STATE_SIZE,  /* state_size */
    srr_nv_record_writes,  /* record_writes */
    SRR_NV_N_RECORD_WRITES,  /* n_record_writes */
    srr_nv_factory_block,  /* factory_block */
    SRR_NV_HAS_FACTORY,  /* has_factory */
    dp4_small_room_rev_native_adapter_params,
    22,  /* n_adapter_params */
    srr_nv_registry_init,
    srr_nv_registry_reset,
    srr_nv_registry_apply,
    srr_nv_registry_apply_live,
    srr_nv_registry_process,
    srr_nv_registry_free,
    srr_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    4,  /* record_bank */
    36536,  /* record_offset */
    86,  /* record_instructions */
};
