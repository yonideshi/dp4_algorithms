/* resample.h - streaming windowed-sinc sample-rate converter.
 *
 * Push input frames, pull output frames.  The converter keeps its own filter
 * history, so it can be driven one frame at a time; the caller supplies zeros
 * past the end of the input when it needs extra output.
 *
 * The physical DP/4 clock measures ~35.7 kHz; 35.5 kHz is the firmware
 * conversion constant used by the emulation model.  This module adapts host
 * WAV files to and from the hardware rate.
 */
#ifndef DP4_RESAMPLE_H
#define DP4_RESAMPLE_H

typedef struct {
    double in_rate;
    double out_rate;
    double step;        /* input frames advanced per output frame */
    double pos;         /* input-frame position of the next output frame */
    double cutoff;      /* kernel cutoff relative to the input Nyquist */
    long long pushed;   /* input frames seen so far */
    int    half;        /* half kernel width, in input frames */
    int    cap;         /* history ring length, a power of two */
    float *hist_l;
    float *hist_r;
    int    flushing;    /* no more real input; pad with zeros */
} dp4_rs_t;

/* Configure a converter from `in_rate` to `out_rate` Hz.  Returns 0 on
 * success. */
int dp4_rs_init(dp4_rs_t *rs, double in_rate, double out_rate);

void dp4_rs_free(dp4_rs_t *rs);

/* Feed one input frame.
 *
 * The internal history ring holds the most recent frames only.  A caller must
 * pull the frames that become available before pushing more than about 100
 * frames, otherwise the history needed by the next output is overwritten.
 * The frontend pushes one frame at a time and drains `dp4_rs_pull` after each
 * push, which satisfies this easily. */
void dp4_rs_push(dp4_rs_t *rs, float left, float right);

/* Signal the end of the input.  Output frames can still be pulled; samples
 * past the last pushed frame are treated as zero. */
void dp4_rs_flush(dp4_rs_t *rs);

/* Produce the next output frame.  Returns 1 when a frame was produced, 0
 * when more input is needed (or the flushed stream is exhausted). */
int dp4_rs_pull(dp4_rs_t *rs, float *left, float *right);

#endif /* DP4_RESAMPLE_H */
