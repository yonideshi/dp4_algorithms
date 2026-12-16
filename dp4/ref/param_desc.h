/* param_desc.h - ROM-derived parameter descriptors for the interpreter.
 *
 * Interpreter-only: the ROM-free native library and the generated engines use
 * `dp4_native_param_desc_t` from `dp4/lib/src/native_paramvm.h` instead.
 * Nothing under dp4/lib/ or a generated native engine may include this header
 * (enforced by `make -C dp4 check-separation`).
 */
#ifndef DP4_PARAM_DESC_H
#define DP4_PARAM_DESC_H

#include <stdint.h>

/* One display step of a stepped/enum parameter.  `value` is the display value
 * in the parameter's unit (Hz, seconds, ...), +INFINITY for an Inf step, and
 * NaN for an enum whose steps are labels.  `label` is the full display text:
 * the ROM step string plus the literal template suffix when present (for
 * example "1.1:1").  `raw` is the byte/word value written at block_offset. */
typedef struct {
    double      value;
    const char *label;
    int         raw;
} dp4_param_step_t;

/* One live parameter descriptor.  block_offset/block_bytes address the
 * 34-byte algorithm parameter block; min/max_raw are the block value range;
 * min/max_panel are the user-visible panel range (for DP4_PARAM_TABLE this is
 * the step-index range 0..step_count-1, not display values); range_text is a
 * human readable range; panel_to_raw/raw_to_value are optional conversion
 * tables.  The display fields (ui/unit/min_value/max_value/value_step/steps)
 * describe the host-facing control; min_value/max_value and steps[] are
 * authoritative for stepped parameters. */
typedef struct {
    const char *name;              /* DP/4 manual name                    */
    int block_offset;              /* offset in the 34-byte block         */
    int block_bytes;               /* 1 or 2                              */
    int kind;                      /* DP4_PARAM_*                         */
    int min_raw, max_raw;          /* raw block-byte range                */
    int min_panel, max_panel;      /* panel range (for DP4_PARAM_PANEL)   */
    const char *range_text;        /* e.g. "0.40..140.0 s"                */
    const uint16_t *panel_to_raw;  /* DP4_PARAM_PANEL: panel - min_panel  */
    const float *raw_to_value;     /* DP4_PARAM_TABLE: max_raw + 1 values */
    /* display metadata */
    int ui;                        /* 0 continuous, 1 stepped, 2 enum      */
    const char *unit;              /* "Hz", "kHz", "dB", "s", "ms", NULL  */
    double min_value, max_value;   /* display range; max is last finite   */
    double value_step;             /* continuous quantum (1 for 0..99)    */
    const dp4_param_step_t *steps; /* NULL for continuous                 */
    int step_count;
    int inf_step;                  /* index of the Inf step, -1 if none   */
    const char *zero_label;        /* "Off" for 0=Off parameters          */
    int default_index;             /* stepped/enum index; -1 continuous   */
} dp4_param_desc_t;

#endif /* DP4_PARAM_DESC_H */
