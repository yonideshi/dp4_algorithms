/* resample.c - streaming windowed-sinc sample-rate converter.
 *
 * A Blackman-windowed sinc kernel is evaluated at the fractional output
 * position.  The kernel cutoff follows min(in, out), so downsampling removes
 * the content that would alias.  The kernel is normalised over the taps that
 * actually exist, which keeps a constant signal constant at the start and
 * end of a stream.
 */
#include "resample.h"

#include <math.h>
#include <stdlib.h>
#include <string.h>

#define RS_HALF 24          /* 48 taps */
#define RS_CAP  256         /* power of two, > 2*half + largest step */

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

int dp4_rs_init(dp4_rs_t *rs, double in_rate, double out_rate)
{
    memset(rs, 0, sizeof(*rs));
    if (!(in_rate > 0.0) || !(out_rate > 0.0))
        return -1;

    rs->in_rate = in_rate;
    rs->out_rate = out_rate;
    rs->step = in_rate / out_rate;
    rs->pos = 0.0;
    rs->pushed = 0;
    rs->half = RS_HALF;
    rs->cap = RS_CAP;
    rs->cutoff = (out_rate < in_rate ? out_rate / in_rate : 1.0) * 0.98;

    rs->hist_l = calloc((size_t)rs->cap, sizeof(float));
    rs->hist_r = calloc((size_t)rs->cap, sizeof(float));
    if (!rs->hist_l || !rs->hist_r) {
        free(rs->hist_l);
        free(rs->hist_r);
        rs->hist_l = rs->hist_r = NULL;
        return -1;
    }
    return 0;
}

void dp4_rs_free(dp4_rs_t *rs)
{
    free(rs->hist_l);
    free(rs->hist_r);
    rs->hist_l = rs->hist_r = NULL;
}

void dp4_rs_push(dp4_rs_t *rs, float left, float right)
{
    int slot = (int)(rs->pushed & (rs->cap - 1));
    rs->hist_l[slot] = left;
    rs->hist_r[slot] = right;
    rs->pushed++;
}

void dp4_rs_flush(dp4_rs_t *rs)
{
    rs->flushing = 1;
}

int dp4_rs_pull(dp4_rs_t *rs, float *left, float *right)
{
    long long center;
    double frac, sum_w = 0.0, sum_l = 0.0, sum_r = 0.0;
    int k;

    if (!rs->hist_l)
        return 0;

    if (rs->flushing) {
        if (rs->pos >= (double)rs->pushed)
            return 0;
    } else if (rs->pos + (double)rs->half >= (double)rs->pushed) {
        return 0;
    }

    center = (long long)floor(rs->pos);
    frac = rs->pos - (double)center;

    for (k = -rs->half + 1; k <= rs->half; k++) {
        long long idx = center + (long long)k;
        double x, arg, sinc, d, w, coef;
        int slot;

        if (idx < 0)
            continue;
        if (idx >= rs->pushed)
            continue;

        /* x = (input index) - (fractional output position) */
        x = (double)k - frac;
        arg = rs->cutoff * x;
        if (fabs(arg) < 1e-9)
            sinc = 1.0;
        else
            sinc = sin(M_PI * arg) / (M_PI * arg);

        d = x / (double)rs->half;
        if (d <= -1.0 || d >= 1.0)
            continue;
        w = 0.42 + 0.5 * cos(M_PI * d) + 0.08 * cos(2.0 * M_PI * d);
        if (w <= 0.0)
            continue;

        coef = sinc * w;
        if (coef == 0.0)
            continue;

        slot = (int)(idx & (rs->cap - 1));
        sum_l += coef * (double)rs->hist_l[slot];
        sum_r += coef * (double)rs->hist_r[slot];
        sum_w += coef;
    }

    if (fabs(sum_w) > 1e-12) {
        sum_l /= sum_w;
        sum_r /= sum_w;
    }

    if (left) *left = (float)sum_l;
    if (right) *right = (float)sum_r;
    rs->pos += rs->step;
    return 1;
}
