/* wav.c - minimal 16-bit stereo WAV writer and 16-bit PCM WAV reader.
 *
 * The writer emits the canonical 44-byte 16-bit stereo PCM WAV header.
 */
#include "wav.h"

#include <errno.h>
#include <stdlib.h>
#include <string.h>

static void put16(FILE *f, uint16_t v)
{
    fputc(v & 0xFF, f);
    fputc(v >> 8, f);
}

static void put32(FILE *f, uint32_t v)
{
    fputc(v & 0xFF, f);
    fputc((v >> 8) & 0xFF, f);
    fputc((v >> 16) & 0xFF, f);
    fputc((v >> 24) & 0xFF, f);
}

static uint16_t le16(const uint8_t *p)
{
    return (uint16_t)(p[0] | ((uint16_t)p[1] << 8));
}

static uint32_t le32(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8)
         | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static void seterr(char *err, size_t errlen, const char *msg)
{
    if (err && errlen) {
        strncpy(err, msg, errlen - 1);
        err[errlen - 1] = 0;
    }
}

static void seterr_path(char *err, size_t errlen, const char *path,
                        const char *msg)
{
    if (err && errlen)
        snprintf(err, errlen, "%s: %s", path, msg);
}

int dp4_wav_open(dp4_wav_t *w, const char *path, int frames, unsigned rate,
                 char *err, size_t errlen)
{
    memset(w, 0, sizeof(*w));
    w->frames = frames;
    w->f = fopen(path, "wb");
    if (!w->f) {
        if (err && errlen) {
            snprintf(err, errlen, "%s: %s", path, strerror(errno));
        }
        return -1;
    }

    fwrite("RIFF", 1, 4, w->f); put32(w->f, 36 + frames * 4);
    fwrite("WAVE", 1, 4, w->f);
    fwrite("fmt ", 1, 4, w->f); put32(w->f, 16); put16(w->f, 1);
    put16(w->f, 2); put32(w->f, rate); put32(w->f, rate * 4);
    put16(w->f, 4); put16(w->f, 16);
    fwrite("data", 1, 4, w->f); put32(w->f, frames * 4);

    if (ferror(w->f)) {
        seterr(err, errlen, "cannot write WAV header");
        fclose(w->f);
        w->f = NULL;
        return -1;
    }
    return 0;
}

int dp4_wav_put(dp4_wav_t *w, int16_t left, int16_t right,
                char *err, size_t errlen)
{
    if (!w->f) {
        seterr(err, errlen, "WAV file is not open");
        return -1;
    }
    put16(w->f, (uint16_t)left);
    put16(w->f, (uint16_t)right);
    w->written++;
    if (ferror(w->f)) {
        seterr(err, errlen, "cannot write WAV data");
        return -1;
    }
    return 0;
}

int dp4_wav_close(dp4_wav_t *w, char *err, size_t errlen)
{
    if (!w->f) return 0;
    if (fclose(w->f) != 0) {
        seterr(err, errlen, "cannot close WAV file");
        w->f = NULL;
        return -1;
    }
    w->f = NULL;
    return 0;
}

/* ------------------------------------------------------------------ */
/* reader                                                             */
/* ------------------------------------------------------------------ */

static int skip_bytes(FILE *f, long n)
{
    if (n <= 0) return 0;
    return fseek(f, n, SEEK_CUR);
}

int dp4_wav_reader_open(dp4_wav_reader_t *r, const char *path,
                        char *err, size_t errlen)
{
    uint8_t hdr[12];
    uint8_t ch[8];
    uint8_t fmt[64];
    uint32_t riff;
    long fmt_size = 0;
    int have_fmt = 0, have_data = 0;

    memset(r, 0, sizeof(*r));
    r->f = fopen(path, "rb");
    if (!r->f) {
        if (err && errlen)
            snprintf(err, errlen, "%s: %s", path, strerror(errno));
        return -1;
    }

    if (fread(hdr, 1, sizeof hdr, r->f) != sizeof hdr
        || memcmp(hdr, "RIFF", 4) != 0 || memcmp(hdr + 8, "WAVE", 4) != 0) {
        seterr_path(err, errlen, path, "not a RIFF/WAVE file");
        goto fail;
    }
    riff = le32(hdr + 4);
    (void)riff;

    while (fread(ch, 1, sizeof ch, r->f) == sizeof ch) {
        uint32_t size = le32(ch + 4);
        long here = ftell(r->f);

        if (here < 0) break;

        if (memcmp(ch, "fmt ", 4) == 0) {
            if (size < 16 || size > sizeof fmt) {
                seterr_path(err, errlen, path, "bad fmt chunk size");
                goto fail;
            }
            if (fread(fmt, 1, size, r->f) != size) {
                seterr_path(err, errlen, path, "truncated fmt chunk");
                goto fail;
            }
            fmt_size = (long)size;
            have_fmt = 1;
            if (skip_bytes(r->f, (long)(size & 1u)) != 0) {
                seterr_path(err, errlen, path, "truncated WAV chunk");
                goto fail;
            }
        } else if (memcmp(ch, "data", 4) == 0) {
            r->data_start = here;
            r->data_bytes = (long)size;
            have_data = 1;
            if (skip_bytes(r->f, (long)size + (long)(size & 1u)) != 0) {
                seterr_path(err, errlen, path, "truncated data chunk");
                goto fail;
            }
        } else {
            if (skip_bytes(r->f, (long)size + (long)(size & 1u)) != 0) {
                seterr_path(err, errlen, path, "truncated WAV chunk");
                goto fail;
            }
        }
        if (have_fmt && have_data)
            break;
    }

    if (!have_fmt) {
        seterr_path(err, errlen, path, "no fmt chunk");
        goto fail;
    }
    if (!have_data) {
        seterr_path(err, errlen, path, "no data chunk");
        goto fail;
    }
    if (r->data_bytes <= 0 || (uint32_t)r->data_bytes == 0xFFFFFFFFu) {
        seterr_path(err, errlen, path,
                    "unknown or empty data chunk (streaming WAV unsupported)");
        goto fail;
    }

    {
        uint16_t format = le16(fmt);
        uint16_t channels = le16(fmt + 2);
        uint32_t rate = le32(fmt + 4);
        uint16_t block = le16(fmt + 12);
        uint16_t bits = le16(fmt + 14);

        if (format == 0xFFFEu) {
            uint16_t valid_bits;
            if (fmt_size < 40) {
                seterr_path(err, errlen, path,
                            "truncated WAVE_FORMAT_EXTENSIBLE header");
                goto fail;
            }
            valid_bits = le16(fmt + 18);
            if (le16(fmt + 24) != 1u) {
                seterr_path(err, errlen, path,
                            "WAVE_FORMAT_EXTENSIBLE subformat is not PCM");
                goto fail;
            }
            if (valid_bits != 0 && valid_bits != 16) {
                seterr_path(err, errlen, path,
                            "only 16-bit PCM is supported");
                goto fail;
            }
        } else if (format != 1u) {
            seterr_path(err, errlen, path,
                        "only PCM WAV files are supported");
            goto fail;
        }

        if (channels < 1 || channels > 2) {
            seterr_path(err, errlen, path,
                        "only mono or stereo WAV files are supported");
            goto fail;
        }
        if (bits != 16) {
            seterr_path(err, errlen, path,
                        "only 16-bit PCM WAV files are supported");
            goto fail;
        }
        if (rate == 0) {
            seterr_path(err, errlen, path, "invalid sample rate");
            goto fail;
        }
        if (rate < 1000u || rate > 768000u) {
            seterr_path(err, errlen, path,
                        "unsupported sample rate (1000..768000 Hz)");
            goto fail;
        }
        if (block != channels * 2u) {
            seterr_path(err, errlen, path, "unexpected block alignment");
            goto fail;
        }

        r->rate = rate;
        r->channels = channels;
        r->bits = bits;
        r->block_align = block;
        r->frames = r->data_bytes / (long)block;
    }

    if (fseek(r->f, r->data_start, SEEK_SET) != 0) {
        seterr_path(err, errlen, path, "cannot seek to data chunk");
        goto fail;
    }
    r->pos = 0;
    return 0;

fail:
    fclose(r->f);
    r->f = NULL;
    return -1;
}

int dp4_wav_reader_read(dp4_wav_reader_t *r, float *left, float *right,
                        int max_frames, char *err, size_t errlen)
{
    uint8_t b[4];
    int n = 0;

    if (!r->f) return 0;
    while (n < max_frames) {
        int16_t l, rr;

        if (r->pos + r->block_align > r->data_bytes)
            break;
        if (fread(b, 1, (size_t)r->block_align, r->f)
            != (size_t)r->block_align) {
            if (ferror(r->f)) {
                seterr(err, errlen, "cannot read WAV data");
                return -1;
            }
            break;
        }
        r->pos += r->block_align;
        l = (int16_t)le16(b);
        rr = (r->channels > 1) ? (int16_t)le16(b + 2) : l;
        if (left) left[n] = (float)l / 32768.0f;
        if (right) right[n] = (float)rr / 32768.0f;
        n++;
    }
    return n;
}

int dp4_wav_reader_close(dp4_wav_reader_t *r, char *err, size_t errlen)
{
    if (!r->f) return 0;
    if (fclose(r->f) != 0) {
        seterr(err, errlen, "cannot close WAV file");
        r->f = NULL;
        return -1;
    }
    r->f = NULL;
    return 0;
}
