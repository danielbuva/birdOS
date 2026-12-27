// SPDX-License-Identifier: GPL-2.0-or-later
#include <pspsascore.h>
#include <psputility.h>

static SceSasCore core __attribute__((aligned(64)));
#ifdef VAG
static unsigned char samples[32][32][16] __attribute__((aligned(64)));
#else
static short samples[32][1024] __attribute__((aligned(64)));
#endif

static void checked(int result) {
    if (result < 0)
        sceKernelExitGame();
}

static void voices_init(void) {
    checked(sceUtilityLoadModule(PSP_MODULE_AV_AVCODEC));
    checked(sceUtilityLoadModule(PSP_MODULE_AV_SASCORE));
    checked(__sceSasInit(&core, SAMPLES, 32, PSP_SAS_OUTPUTMODE_STEREO, PSP_SAS_SAMPLE_RATE));
    for (unsigned v = 0; v < 32; ++v) {
#ifdef VAG
        // Raw 16-byte VAG blocks. Exercise all five predictors with a
        // deterministic test signal. Each block yields 28 sample values.
        unsigned state = v + 1;
        for (int i = 0; i < 32; ++i) {
            unsigned char *b = samples[v][i];
            b[0] = (((v + i) % 5) << 4) | (6 + (i & 3));
            b[1] = i == 0 ? 6 : i == 30 ? 3 : i == 31 ? 7 : 2;
            for (int j = 2; j < 16; ++j) {
                state = state * 1664525u + 1013904223u;
                b[j] = state >> 24;
            }
        }
        sceKernelDcacheWritebackRange(samples[v], sizeof samples[v]);
        checked(__sceSasSetVoice(&core, v, samples[v], sizeof samples[v], 1));
#else
        // Fixed, non-musical PCM probes, with distinct loop positions and rates.
        for (unsigned i = 0; i < 1024; ++i)
            samples[v][i] = (int)((i * (v + 3) * 17 + 73*v) & 4095) - 2048;
        sceKernelDcacheWritebackRange(samples[v], sizeof samples[v]);
        checked(__sceSasSetVoicePCM(&core, v, samples[v], 1024, v * 8));
#endif
        checked(__sceSasSetVolume(&core, v, 512 + 32*v, 1536 - 32*v, 0, 0));
        checked(__sceSasSetPitch(&core, v, 0x800 + 123*v));
        checked(__sceSasSetADSR(&core, v, PSP_SAS_ADSR_ATTACK, PSP_SAS_ENVELOPE_FREQ_MAX, 0, 0, 0));
        checked(__sceSasSetKeyOn(&core, v));
    }
}

static unsigned step(unsigned frame) {
    short *buf = pcm[frame & 1];
    checked(__sceSasSetPitch(&core, frame, 0xe00 + 61*frame));
    checked(__sceSasCore(&core, buf));
    if (__sceSasGetEndFlag(&core) != 0)
        sceKernelExitGame();
    return ((unsigned)(unsigned short)buf[170] << 16) | (unsigned short)buf[65];
}
