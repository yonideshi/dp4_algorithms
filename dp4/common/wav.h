/* wav.h - minimal 16-bit stereo WAV writer and PCM WAV reader shared by the
 * renderers. */
#ifndef DP4_WAV_H
#define DP4_WAV_H

#include <stdint.h>
#include <stdio.h>

typedef struct {
    FILE *f;
    int   frames;
    int   written;
} dp4_wav_t;

/* Open `path` and write a 44-byte header for `frames` interleaved stereo
 * frames at `rate`.  Returns 0 on success. */
int dp4_wav_open(dp4_wav_t *w, const char *path, int frames, unsigned rate,
                 char *err, size_t errlen);

int dp4_wav_put(dp4_wav_t *w, int16_t left, int16_t right,
                char *err, size_t errlen);

int dp4_wav_close(dp4_wav_t *w, char *err, size_t errlen);

/* Streaming reader for 16-bit PCM mono/stereo RIFF/WAVE files
 * (WAVE_FORMAT_PCM and WAVE_FORMAT_EXTENSIBLE with a PCM subformat).
 * The data chunk length must be known; streaming/RF64 files are rejected. */
typedef struct {
    FILE    *f;
    unsigned rate;
    int      channels;
    int      bits;
    int      block_align;
    long     data_start;   /* file offset of the first data byte */
    long     data_bytes;   /* length of the data chunk */
    long     pos;          /* bytes consumed from the data chunk */
    long     frames;       /* data_bytes / block_align */
} dp4_wav_reader_t;

/* Open and validate `path`.  On failure returns -1 and fills `err`. */
int dp4_wav_reader_open(dp4_wav_reader_t *r, const char *path,
                        char *err, size_t errlen);

/* Read up to `max_frames` frames as interleaved float stereo in [-1, +1).
 * Mono files are duplicated to both channels.  Returns the number of frames
 * read (0 at EOF) or -1 on a read error. */
int dp4_wav_reader_read(dp4_wav_reader_t *r, float *left, float *right,
                        int max_frames, char *err, size_t errlen);

int dp4_wav_reader_close(dp4_wav_reader_t *r, char *err, size_t errlen);

#endif /* DP4_WAV_H */
