/* Built by dp4/tools/verify/adapter_api_gate.py.  Exercises the generated
 * live-parameter setters and prints the resulting block and held GPRs. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "native_adapter.h"

#ifndef STATE_TYPE
#error define STATE_TYPE, STATE_INIT, STATE_GPRS and the setter macros
#endif

static void print_block(const uint8_t b[DP4_BLOCK_LEN])
{
    int i;
    printf("B");
    for (i = 0; i < DP4_BLOCK_LEN; i++) printf(" %02X", b[i]);
    printf("\n");
}

int main(void)
{
    STATE_TYPE e;
    uint32_t words[0xC0];
    uint8_t held[0xC0];
    char line[256], text[128];
    int op, idx;

    memset(&e, 0, sizeof e);
    STATE_INIT(&e);

    while (fgets(line, sizeof line, stdin)) {
        if (sscanf(line, "%d %d %127s", &op, &idx, text) != 3) continue;
        switch (op) {
        case 0: SET_INDEX(&e, idx, strtod(text, NULL)); break;
        case 1: SET_RAW_INDEX(&e, idx, (int)strtol(text, NULL, 10)); break;
        case 2: {
            const dp4_native_param_desc_t *d = BY_INDEX(idx);
            if (d) SET_NAMED(&e, d->name, strtod(text, NULL));
            break;
        }
        case 3: {
            const dp4_native_param_desc_t *d = BY_INDEX(idx);
            if (d) SET_RAW_NAMED(&e, d->name, (int)strtol(text, NULL, 10));
            break;
        }
        default: return 2;
        }
        print_block(e.nv_param_block);
        STATE_GPRS(&e, words, held);
        printf("G");
        for (idx = 0; idx < 0xC0; idx++)
            if (held[idx]) printf(" %02X:%06X", idx, words[idx] & 0xFFFFFFu);
        printf("\n");
    }
    return 0;
}
