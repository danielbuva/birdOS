// SPDX-License-Identifier: GPL-2.0-or-later
// gcc -O2 -Iold -Inew/src-gambatte/libgambatte/libretro check-sinc.c -lm
// The original dense reader is still available as an independent reference.
#define HAVE_STDINT_H 1
#include "blipper.c"
#ifdef NDEBUG
#error This test requires assertions
#endif
#include <assert.h>
#include <stdio.h>

void gambatte_log(enum retro_log_level level, const char *format, ...)
{
    (void)level;
    (void)format;
    abort();
}

static uint32_t random_word(void)
{
    static uint32_t seed = 17;
    seed = 1664525u * seed + 1013904223u;
    return seed;
}

int main(int argc, char **argv)
{
    const int fault = argc == 2 && !strcmp(argv[1], "fault");
    if (argc != 1 && !fault)
        return 2;
    enum { MAX = 4128, ROOM = 128 };
    blipper_t *dense[2], *sparse[2];
    int16_t coefficients[2][64 * BLIPPER_TAPS];
    for (unsigned ch = 0; ch < 2; ++ch) {
        // Small coefficients let even the most abrupt transitions use
        // the original signed arithmetic without overflowing the sums.
        for (unsigned i = 0; i < 64 * BLIPPER_TAPS; ++i)
            coefficients[ch][i] = (int)(random_word() >> 29) - 4;
        dense[ch] = blipper_new(BLIPPER_TAPS, 0, 0, 64, ROOM, coefficients[ch]);
        sparse[ch] = blipper_new(BLIPPER_TAPS, 0, 0, 64, ROOM, coefficients[ch]);
        assert(dense[ch] && sparse[ch]);
    }
    for (unsigned test = 0; test < 16384; ++test) {
        unsigned n = test <= MAX ? test : random_word() % (MAX + 1);
        uint32_t *delta = malloc((n ? n : 1) * sizeof(*delta));
        int16_t pcm[2 * (MAX + 1)];
        assert(delta);
        for (unsigned ch = 0; ch < 2; ++ch) {
            int state[BLIPPER_STATE_WORDS] = {0};
            state[0] = -(int)((test >> (6 * ch)) & 63);
            state[2] = (int16_t)random_word();
            for (unsigned i = 3; i < BLIPPER_STATE_WORDS; ++i)
                state[i] = (int16_t)random_word();
            blipper_load(dense[ch], state);
            blipper_load(sparse[ch], state);
        }
        uint32_t sum = 0;
        unsigned split = random_word() % (n + 1);
        for (unsigned i = 0; i < n; ++i) {
            uint32_t next;
            switch (test >> 8 & 7) {
            case 0: next = 0; break;
            case 1: next = i & 1 ? 0x7fffffff : 0x80000000; break;
            case 2: next = i % 65 ? sum : random_word(); break;
            case 3: next = i + 1 == n ? random_word() : sum; break;
            case 4: next = random_word() & 0xffff0000; break;
            case 5: next = random_word() & 0x0000ffff; break;
            default: next = random_word(); break;
            }
            delta[i] = i == split ? next : next - sum;
            sum = next;
            uint32_t sample = next ^ 0x8000;
            memcpy(pcm + i * 2, &sample, sizeof sample);
        }
        // Leave the first block queued, including any complete outputs.
        blipper_push_stereo(sparse[0], sparse[1], delta, split);
        blipper_push_stereo(sparse[0], sparse[1], delta + split, n - split);
        free(delta);
        if (fault && test == 256)
            sparse[1]->output_buffer[1] ^= 1;
        for (unsigned ch = 0; ch < 2; ++ch) {
            blipper_t *a = dense[ch], *b = sparse[ch];
            blipper_push_samples(a, pcm + ch, n, 2);
            assert(a->last_sample == b->last_sample && a->phase == b->phase);
            assert(a->output_avail == b->output_avail && a->integrator == b->integrator);
            if (memcmp(a->output_buffer, b->output_buffer,
                       a->output_buffer_samples * sizeof(*a->output_buffer))) {
                fprintf(stderr, "filter mismatch at test %u channel %u\n", test, ch);
                return 3;
            }
        }
    }
    for (unsigned ch = 0; ch < 2; ++ch) {
        blipper_free(dense[ch]);
        blipper_free(sparse[ch]);
    }
    puts("ok - 16384 split blocks, all 4096 starting phase pairs");
}
