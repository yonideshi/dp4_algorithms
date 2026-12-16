/* engine.h - generic DP/4 algorithm engine over the ES5510 core.
 *
 * The engine owns one ES5510, the record image loaded from the firmware, and
 * the serial-port mapping discovered from that record.  It knows nothing
 * about any particular algorithm.  A front end supplies a preset's GPR writes
 * with dp4_engine_apply_writes().
 */
#ifndef DP4_ENGINE_H
#define DP4_ENGINE_H

#include "dp4_types.h"
#include "es5510.h"
#include "program.h"

/* Physical DP/4 internal clock, measured on real hardware (see
 * dp4/research/HARDWARE_CLOCK.md).  The OS's ms->samples arithmetic uses
 * 35.5 samples/ms; that is a firmware constant, not the clock. */
#define DP4_SAMPLE_RATE 35700.0

typedef struct {
    es5510_t dsp;
    const dp4_program_t *prog;
    uint8_t in_l, in_r;     /* serial-register indices, 0 if absent */
    uint8_t out_l, out_r;
} dp4_engine_t;

/* Load the record's instruction image and load-time GPR block.  The OS
 * supplies SIGREG = 0x400000 (mulshift = 1, Q23 coefficients) unless the
 * record itself writes it. */
void dp4_engine_init(dp4_engine_t *e, const dp4_program_t *p);

/* Apply a preset expansion (or any other ordered write list). */
void dp4_engine_apply_writes(dp4_engine_t *e, const dp4_reg_write_t *w, int n);

/* Process one sample.  Inputs/outputs are in [-1, +1] and use the same
 * 16-bit conversion as the existing Hall renderers, so a bit-identical WAV
 * can be produced from either engine. */
void dp4_engine_process(dp4_engine_t *e, float in_l, float in_r,
                        float *out_l, float *out_r);

/* Same, without the float conversion (16-bit signed samples). */
void dp4_engine_process_s16(dp4_engine_t *e, int16_t in_l, int16_t in_r,
                            int16_t *out_l, int16_t *out_r);

#endif /* DP4_ENGINE_H */
