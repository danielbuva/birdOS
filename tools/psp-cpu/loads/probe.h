// SPDX-License-Identifier: GPL-2.0-or-later
#include <pspaudio.h>
#include <pspkernel.h>

enum { PICTURES = 16, SAMPLES = 704 };
static short pcm[2][2 * SAMPLES] __attribute__((aligned(64)));

// A stereo test signal, deliberately different on the two sides. Two buffers
// so the PSP never writes to the buffer still in use by the mixer.
static void signal_frame(unsigned frame, unsigned value) {
    short *buf = pcm[frame & 1];
#if !defined(SAS) && !defined(ATRAC)
    for (unsigned i = 0; i < SAMPLES; i++) {
        buf[2*i] = (int)((value + i*31) & 8191) - 4096;
        buf[2*i+1] = (int)((frame*71 + i*13) & 4095) - 2048;
    }
    sceKernelDcacheWritebackRange(buf, sizeof pcm[0]);
#endif
    if (sceAudioOutputBlocking(0, PSP_AUDIO_VOLUME_MAX, buf) < 0)
        sceKernelExitGame();
}

static void signal_init(void) {
    if (sceAudioChReserve(0, SAMPLES, PSP_AUDIO_FORMAT_STEREO) != 0)
        sceKernelExitGame();
}
