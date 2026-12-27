// SPDX-License-Identifier: GPL-2.0-or-later
#include <stdint.h>
#include <pspdisplay.h>
#include <pspgu.h>
#ifdef VAG
#define SAS 1
#endif
#include "probe.h"

PSP_MODULE_INFO("CPU probe", 0, 1, 0);
PSP_MAIN_THREAD_ATTR(PSP_THREAD_ATTR_USER | PSP_THREAD_ATTR_VFPU);

static unsigned list[65536] __attribute__((aligned(64)));
#if defined(INTEGER) || defined(VECTOR)
static unsigned data[4096] __attribute__((aligned(64)));
#endif

#ifdef TEXTURES
#include "textures.h"
#elif defined(GEOMETRY)
#include "geometry.h"
#elif defined(UPLOAD)
#include "upload.h"
#endif

#if defined(SAS)
#include "sas.h"
#elif defined(ATRAC)
#include "atrac.h"
#elif defined(CALLS)
#include "calls.h"
#elif defined(TRANSFER)
#include "transfer.h"
#elif defined(INTEGER)
// Mix shifts, field extraction, indexed loads and stores across a 16 KiB table.
static unsigned step(unsigned frame) {
    unsigned x = frame + 1;
    for (unsigned i = 0; i < (frame == 11 ? 65536 : 32768); i++) {
        unsigned a = (x >> 8) & 4095;
        unsigned b = data[a] + i;
        x ^= (b << 9) | (b >> 23);
        x = x * 33 + (x >> 13);
        data[a] = x + (b ^ 0x5a5a);
    }
    return x;
}
#elif defined(VECTOR)
// A row of four independent weighted sums. Store the complete accumulator
// and dot result, including the low bits that never make it to the picture.
static float v[256][4] __attribute__((aligned(64)));
static unsigned step(unsigned frame) {
    for (int i = 0; i < 256; i++)
        for (int j = 0; j < 4; j++)
            v[i][j] = (float)(i + j + 1 + frame) * (1.0f / 512);
    for (int pass = 0; pass < (frame == 11 ? 64 : 32); pass++) {
        v[pass][0] += 1.0f / 256;
        for (int i = 0; i < 256; i += 4) {
            asm volatile(
                "lv.q C000, 0(%0)\n"
                "lv.q C010, 16(%0)\n"
                "lv.q C020, 32(%0)\n"
                "lv.q C030, 48(%0)\n"
                "vmul.q C100, C000, C020\n"
                "vmul.q C110, C010, C030\n"
                "vadd.q C120, C100, C110\n"
                "vsub.q C130, C100, C110\n"
                "vdot.q S200, C120, C130\n"
                "vdot.q S201, C000, C010\n"
                "vdot.q S202, C020, C030\n"
                "vdot.q S203, C110, C120\n"
                "sv.q C120, 0(%1)\n"
                "sv.q C130, 16(%1)\n"
                "sv.q C200, 32(%1)\n"
                : : "r"(&v[i]), "r"(&data[i*4]) : "memory");
        }
    }
    return data[(frame*16) + 8];
}
#else
static unsigned step(unsigned frame) {
    return (frame + 1) * 0x321103;
}
#endif

typedef struct { unsigned color; short x, y, z, pad; } Vertex;
static void draw(unsigned frame, unsigned seed) {
#ifdef QUEUED
    // Submit the whole list at once. A bone change can now split the
    // decode of one batch without a list stall after the first strip.
    sceGuStart(GU_CALL, list);
#else
    sceGuStart(GU_DIRECT, list);
#endif
    sceGuScissor(0, 0, 480, 272);
    sceGuClearColor(0xff000000 | (seed & 0xffffff));
    sceGuClear(GU_COLOR_BUFFER_BIT);
#ifdef TRANSFER
    transfer_images();
#endif
#ifdef TEXTURES
    textured_grid(frame);
#elif defined(GEOMETRY)
    geometry(frame);
#elif defined(UPLOAD)
    upload(frame);
#elif defined(DRAWS)
    int n = frame == 11 ? 1024 : 512;
#else
    int n = 8;
#endif
#if !defined(TEXTURES) && !defined(GEOMETRY) && !defined(UPLOAD)
    for (int i = 0; i < n; i++) {
        Vertex *p = sceGuGetMemory(2*sizeof(Vertex));
        int x = (i*17 + frame) % 466, y = (i*29 + frame*7) % 258;
        unsigned c = 0xa0000000 | ((seed ^ (i*13571)) & 0xffffff);
        p[0] = (Vertex){ c, x, y, 0, 0 };
        p[1] = (Vertex){ c, x+12, y+12, 0, 0 };
        sceGuScissor(i & 7, 0, 480, 272);
        sceGuPixelMask((i & 2) ? 0xff : 0);
        sceGuShadeModel((i & 4) ? GU_FLAT : GU_SMOOTH);
        sceGuDrawArray(GU_SPRITES, GU_COLOR_8888 | GU_VERTEX_16BIT |
                       GU_TRANSFORM_2D, 2, 0, p);
    }
    sceGuPixelMask(0);
#endif
    sceGuFinish();
#ifdef QUEUED
    static unsigned submit[128] __attribute__((aligned(64)));
    sceKernelDcacheWritebackAll();
    sceGuStart(GU_DIRECT, submit);
    sceGuCallList(list);
    sceGuFinish();
#endif
    sceGuSync(GU_SYNC_FINISH, GU_SYNC_WHAT_DONE);
}

int main(void) {
    signal_init();
#ifdef SAS
    voices_init();
#elif defined(ATRAC)
    stream_init();
#elif defined(TEXTURES)
    images_init();
#elif defined(GEOMETRY)
    mesh_init();
#elif defined(TRANSFER)
    transfer_init();
#elif defined(UPLOAD)
    upload_init();
#endif
    sceGuInit();
    sceGuStart(GU_DIRECT, list);
    sceGuDrawBuffer(GU_PSM_8888, (void *)0, 512);
    sceGuDispBuffer(480, 272, (void *)(512*272*4), 512);
    sceGuOffset(2048-240, 2048-136);
    sceGuViewport(2048, 2048, 480, 272);
    sceGuEnable(GU_SCISSOR_TEST);
    sceGuEnable(GU_BLEND);
    sceGuBlendFunc(GU_ADD, GU_SRC_ALPHA, GU_ONE_MINUS_SRC_ALPHA, 0, 0);
    sceGuFinish();
    sceGuSync(GU_SYNC_FINISH, GU_SYNC_WHAT_DONE);
    sceDisplayWaitVblankStart();
    sceGuDisplay(GU_TRUE);
    for (unsigned i = 0; i < PICTURES; i++) {
        unsigned result = step(i);
        draw(i, result);
        signal_frame(i, result);
        sceDisplayWaitVblankStart();
        sceGuSwapBuffers();
    }
    sceGuTerm();
#ifdef ATRAC
    sceAtracReleaseAtracID(stream_id);
#endif
    sceKernelExitGame();
    return 0;
}
