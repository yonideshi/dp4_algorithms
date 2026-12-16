/* native_paramvm.h - shared clean-room evaluator for DP/4 parameter scripts.
 *
 * The generated native adapters emit only parameter descriptors, firmware
 * scripts and validation data.  This header defines the single runtime used by
 * every adapter: script cursor handling, typed table access, typed action-list
 * execution and panel/raw value conversion.
 *
 * No ROM bank is present here or in the generated adapters.  The numerical
 * lookup tables and action lists are emitted as typed, address-free data by
 * the native compiler; they are not firmware byte windows.
 */
#ifndef DP4_NATIVE_PARAMVM_H
#define DP4_NATIVE_PARAMVM_H

#include "dp4_types.h"
#include "dp4/dp4_native.h"

/* Typed semantic views consumed by the V1.15 parameter scripts. */
typedef enum {
    DP4_NV_GAIN_TAPER_U16 = 0,
    DP4_NV_SCALE_CURVE_U16,
    DP4_NV_PAIR_CURVE_U16,
    DP4_NV_SIGNED_LEVEL_LOOKUP_U16,
    DP4_NV_INDEXED_WORD_LOOKUP_A_U16,
    DP4_NV_INDEXED_GAIN_LOOKUP_B_U16,
    DP4_NV_INTERP_SMALL_A_U24,
    DP4_NV_INTERP_SMALL_B_U24,
    DP4_NV_DIRECT_LOOKUP_C_U24,
    DP4_NV_DIRECT_LOOKUP_D_U24,
    DP4_NV_DIRECT_LOOKUP_BANK_1_U24,
    DP4_NV_DIRECT_LOOKUP_BANK_2_U24,
    DP4_NV_DIRECT_LOOKUP_BANK_3_U24,
    DP4_NV_INTERP_D_U24,
    DP4_NV_WORD_DUP_LOOKUP_E_U16,
    DP4_NV_WORD_LOOKUP_F_U16,
    DP4_NV_WORD_DUP_LOOKUP_G_U16,
    DP4_NV_INTERP_QUIRKED_A_U24,
    DP4_NV_INTERP_QUIRKED_B_U24,
    DP4_NV_MIX_SHAPE_A_U8,
    DP4_NV_MIX_SHAPE_B_U8,
    DP4_NV_MIX_LEVEL_BASE_U8,
    DP4_NV_MIX_OUTPUT_LEVEL_U16,
    DP4_NV_TEMPO_BASE_U16,
    DP4_NV_TEMPO_MULTIPLIER_U8,
    DP4_NV_INTERP_E_U24,
    DP4_NV_DIRECT_LOOKUP_OFFSET60_U24,
    DP4_NV_SCRIPT_BASE_1_U24,
    DP4_NV_SCRIPT_BASE_2_U24,
    DP4_NV_SCRIPT_BASE_3_U24,
    DP4_NV_ACTION_RECORDS,
    DP4_NV_ACTION_BRANCH_DISPATCH,
    DP4_NV_ACTION_DATA_A,
    DP4_NV_ACTION_DATA_B,
    DP4_NV_COUNT
} dp4_native_table_id_t;

typedef enum {
    DP4_NV_KIND_U8 = 0,
    DP4_NV_KIND_U16,
    DP4_NV_KIND_U24,
    DP4_NV_KIND_ACTION
} dp4_native_table_kind_t;

typedef struct {
    const void *data;
    uint16_t elements;
    uint8_t kind;
} dp4_native_table_t;

extern const dp4_native_table_t dp4_native_tables[DP4_NV_COUNT];

/* Typed action lists.  The firmware action bytecode (codes 1..4) is parsed
 * into records; list entry pointers no longer address the firmware image. */
typedef struct {
    uint8_t code;
    uint8_t count;
    uint8_t gpr;
    const uint32_t *values;   /* u24 values: 3 per entry (1..3), 1 for code 4 */
    const uint8_t *indices;   /* code 4: per-entry GPR indices, else NULL */
} dp4_nv_action_record_t;

typedef struct {
    const dp4_nv_action_record_t *records;
    uint8_t count;
} dp4_nv_action_list_t;

typedef struct {
    uint8_t threshold;
    uint8_t count;
    const uint8_t *targets;   /* indices into dp4_nv_action_records[] */
} dp4_nv_action_branch_t;

extern const dp4_nv_action_list_t dp4_nv_action_records[];
extern const uint8_t dp4_nv_action_records_count;
extern const dp4_nv_action_branch_t dp4_nv_action_branch_dispatch;
extern const dp4_nv_action_list_t dp4_nv_action_data_a[];
extern const uint8_t dp4_nv_action_data_a_count;
extern const dp4_nv_action_list_t dp4_nv_action_data_b[];
extern const uint8_t dp4_nv_action_data_b_count;

/* Resolve a script-supplied action-list pointer to its typed list. */
int dp4_nv_action_lookup(uint16_t addr, const dp4_nv_action_list_t **list);

/* One live parameter.  `script` is the V1.15 VM byte stream (opcodes plus
 * operands); `off` is the literal 34-byte parameter-block index used by the
 * firmware handlers. */
typedef struct {
    const char *name;
    int index;           /* public visible index; -1 for hidden descriptors */
    uint8_t max_writes;
    uint8_t off;
    uint8_t nbytes;
    uint8_t kind;        /* 0 panel, 1 word16, 2 value table */
    int min_raw;
    int max_raw;
    const uint16_t *panel_to_raw;
    const float *raw_to_value;
    int min_panel;
    int max_panel;
    int visible;         /* 1 = public API entry, 0 = record-order no-op */
    const char *range_text;
    const uint8_t *script;
    uint8_t script_len;
    /* Display metadata mirrored into the public dp4_native_param_info. */
    int ui;                        /* DP4_NATIVE_UI_* */
    const char *unit;
    double min_value, max_value;
    double value_step;
    const dp4_native_param_step *steps;
    int step_count;
    int inf_step;
    const char *zero_label;
    int default_index;
} dp4_native_param_desc_t;

/* Generated adapters pass their engine-specific apply_live function through
 * this erased callback; the runtime itself has no engine type dependency. */
typedef void (*dp4_native_vm_apply_fn)(void *engine,
                                       const dp4_reg_write_t *writes,
                                       int count);

int dp4_native_vm_eval(const dp4_native_param_desc_t *d,
                       const uint8_t block[DP4_BLOCK_LEN],
                       dp4_reg_write_t *out, int max);

/* Walk a descriptor table in its generated (record) order and evaluate every
 * entry against one block.  Invisible mix/volume no-ops stay in position so
 * the resulting write list matches the interpreter's dp4_param_expand().
 * Returns the number of writes, or -1 on an invalid table or overflow. */
int dp4_native_vm_expand(const dp4_native_param_desc_t *table, int count,
                         const uint8_t block[DP4_BLOCK_LEN],
                         dp4_reg_write_t *out, int max);

int dp4_native_vm_writes(const dp4_native_param_desc_t *d, double value,
                         const uint8_t block[DP4_BLOCK_LEN],
                         dp4_reg_write_t *out, int max);

uint32_t dp4_native_vm_convert(const dp4_native_param_desc_t *d,
                               double value,
                               const uint8_t block[DP4_BLOCK_LEN]);

/* Nearest step index for a display value (lower wins); -1 for continuous.
 * Infinite/1e30 values select the Inf step. */
int dp4_native_vm_value_index(const dp4_native_param_desc_t *d, double value);

void dp4_native_vm_set(void *engine, dp4_native_vm_apply_fn apply_live,
                       const dp4_native_param_desc_t *d, double value,
                       int raw_mode, uint8_t block[DP4_BLOCK_LEN]);

/* Presentation mnemonic for a parameter-script opcode; the ESP selector bits
 * 7..6 are ignored.  Returns a static string, or "???" for an invalid opcode.
 * The names are a documentation aid, shared with §5 of
 * dp4/research/OS_PARAMETER_VM.md and the vm.py trace output. */
const char *dp4_native_vm_mnemonic(unsigned int op);

#endif /* DP4_NATIVE_PARAMVM_H */
