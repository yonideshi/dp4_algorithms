/* Built by dp4/tools/verify/adapter_exhaustive.py.  Prints every GPR write
 * produced by one parameter script against a supplied 34-byte block. */
#include <stdio.h>
#include <stdlib.h>

#include "dp4_types.h"
#include "native_adapter.h"

#ifndef PARAM_WRITES_BLOCK
#error define PARAM_WRITES_BLOCK=dp4_<slug>_native_param_writes_block
#endif

int PARAM_WRITES_BLOCK(int, const uint8_t[DP4_BLOCK_LEN],
                       dp4_reg_write_t *, int);

static void hexblock(const char *s, uint8_t b[DP4_BLOCK_LEN])
{
    int i;
    for (i = 0; i < DP4_BLOCK_LEN; i++) {
        unsigned v;
        if (sscanf(s + 2 * i, "%2x", &v) != 1) exit(2);
        b[i] = (uint8_t)v;
    }
}

int main(int argc, char **argv)
{
    uint8_t factory[DP4_BLOCK_LEN], block[DP4_BLOCK_LEN];
    dp4_reg_write_t w[64];
    FILE *f;
    int idx, off, nb, lo, hi, raw, n, k;

    if (argc != 3) return 2;
    hexblock(argv[1], factory);
    f = fopen(argv[2], "r");
    if (!f) return 2;
    while (fscanf(f, "%d %d %d %d %d", &idx, &off, &nb, &lo, &hi) == 5) {
        for (raw = lo; raw <= hi; raw++) {
            for (n = 0; n < DP4_BLOCK_LEN; n++) block[n] = factory[n];
            if (nb == 1) {
                block[off] = (uint8_t)raw;
            } else {
                block[off] = (uint8_t)(raw >> 8);
                block[off + 1] = (uint8_t)raw;
            }
            n = PARAM_WRITES_BLOCK(idx, block, w, 64);
            if (n < 0 || n > 64) return 3;
            for (k = 0; k < n; k++)
                printf("%d %d %02X %06X\n", idx, raw,
                       w[k].idx, w[k].val & 0xFFFFFFu);
        }
    }
    fclose(f);
    return 0;
}
