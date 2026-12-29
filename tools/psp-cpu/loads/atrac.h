// SPDX-License-Identifier: GPL-2.0-or-later
// Synthetic ATRAC3 stereo noise. No recordings or external encoder.
#include <pspatrac3.h>
#include <psputility.h>
#include <string.h>

enum { BLOCKS = PICTURES + 4, BLOCK_BYTES = 384, HEADER = 76 };
static unsigned char stream[HEADER + BLOCKS * BLOCK_BYTES] __attribute__((aligned(64)));
static unsigned short decoded[1024 * 2] __attribute__((aligned(64)));
static int stream_id;

static void put_bits(unsigned char *unit, unsigned *bit, unsigned value, unsigned n) {
    while (n--) {
        unit[*bit >> 3] |= ((value >> n) & 1) << (7 - (*bit & 7));
        ++*bit;
    }
}

static void stream_init(void) {
    // Little-endian RIFF/WAVE, 44.1 kHz, two independent 192-byte units.
    const uint32_t header[] = {
        0x46464952, sizeof stream - 8, 0x45564157, 0x20746d66, 32,
        0x00020270, 44100, 44100 * BLOCK_BYTES / 1024, BLOCK_BYTES,
        0x0001000e, 0x1000, 0, 1,
        // Skip one source block and leave room for the 69-sample codec delay.
        0x74636166, 8, (BLOCKS - 2) * 1024, 1024,
        0x61746164, BLOCK_BYTES * BLOCKS,
    };
    _Static_assert(sizeof header == HEADER, "bad RIFF header");
    memcpy(stream, header, HEADER);
    unsigned state = 23;
    for (int i = 0; i < BLOCKS * 2; ++i) {
        unsigned char *unit = stream + HEADER + i * (BLOCK_BYTES / 2);
        unsigned bit = 0;
        put_bits(unit, &bit, 0x28, 6);
        put_bits(unit, &bit, 3, 2);   // all four synthesis bands
        put_bits(unit, &bit, 0, 12);  // no gain adjustments
        put_bits(unit, &bit, 0, 5);   // no tonal components
        put_bits(unit, &bit, 31, 5);
        put_bits(unit, &bit, 1, 1);   // constant length coding
        // Use subbands 0..7, 17..19, 25, 26 and 30, totalling 384 bins.
        const uint32_t mask = 0xff | (7u << 17) | (3u << 25) | (1u << 30);
        for (unsigned b = 0; b < 32; ++b)
            put_bits(unit, &bit, mask & (1u << b) ? 2 : 0, 3);
        for (unsigned b = 0; b < 32; ++b)
            if (mask & (1u << b))
                put_bits(unit, &bit, 34 + ((i + b) & 3), 6);
        for (unsigned j = 0; j < 384; ++j) {
            state = state * 1664525u + 1013904223u;
            put_bits(unit, &bit, (state >> 16) % 7 - 3, 3);
        }
    }
    if (sceUtilityLoadModule(PSP_MODULE_AV_AVCODEC) < 0 ||
        sceUtilityLoadModule(PSP_MODULE_AV_ATRAC3PLUS) < 0)
        sceKernelExitGame();
    stream_id = sceAtracSetDataAndGetID(stream, sizeof stream);
    int n, end, remaining;
    // Consume the initial partial block before enabling the display.
    if (stream_id < 0 || sceAtracDecodeData(stream_id, decoded, &n, &end, &remaining) < 0 || n <= 0)
        sceKernelExitGame();
}

static unsigned step(unsigned frame) {
    int n, end, remaining;
    if (sceAtracDecodeData(stream_id, decoded, &n, &end, &remaining) < 0 || n != 1024 || end)
        sceKernelExitGame();
    unsigned hash = 0, left = 0, right = 0, different = 0;
    for (int i = 0; i < n; ++i) {
        left |= decoded[2*i];
        right |= decoded[2*i+1];
        different |= decoded[2*i] ^ decoded[2*i+1];
        hash = (hash * 33u) ^ (decoded[2*i] | ((unsigned)decoded[2*i+1] << 16));
    }
    if (!left || !right || !different)
        sceKernelExitGame();
    memcpy(pcm[frame & 1], decoded, sizeof pcm[0]);
    sceKernelDcacheWritebackRange(pcm[frame & 1], sizeof pcm[0]);
    return hash;
}
