/* EQ-Flanger-DDL native metadata - GENERATED from manifest.json. */
#include "native_meta.h"
#include "native_adapter.h"

/* Registry adapter prototypes: definitions live in native_registry.c. */
void *efd_nv_registry_init(void);
void efd_nv_registry_reset(void *ctx);
void efd_nv_registry_apply(void *ctx, const dp4_reg_write_t *w, int n);
void efd_nv_registry_apply_live(void *ctx, const dp4_reg_write_t *w, int n);
void efd_nv_registry_process(void *ctx, float in_l, float in_r,
           float *out_l, float *out_r);
void efd_nv_registry_free(void *ctx);
int efd_nv_registry_gprs(const void *ctx, uint32_t *words, uint8_t *held);

const dp4_native_program_t dp4_eq_flanger_ddl_native_program_meta = {
    47,  /* program */
    "EQ-Flanger-DDL",  /* name */
    "eq_flanger_ddl",  /* slug */
    "efd",  /* prefix */
    "EQ-Flanger-DDL",  /* display_name */
    NULL,  /* default_wav */
    DP4_NATIVE_AVAILABLE,
    "available",
    1,  /* allow_input */
    EFD_NV_STATE_SIZE,  /* state_size */
    efd_nv_record_writes,  /* record_writes */
    EFD_NV_N_RECORD_WRITES,  /* n_record_writes */
    efd_nv_factory_block,  /* factory_block */
    EFD_NV_HAS_FACTORY,  /* has_factory */
    dp4_eq_flanger_ddl_native_adapter_params,
    20,  /* n_adapter_params */
    efd_nv_registry_init,
    efd_nv_registry_reset,
    efd_nv_registry_apply,
    efd_nv_registry_apply_live,
    efd_nv_registry_process,
    efd_nv_registry_free,
    efd_nv_registry_gprs,
    "dp4-native-0.2",  /* compiler_version */
    4,  /* record_bank */
    38984,  /* record_offset */
    86,  /* record_instructions */
};
