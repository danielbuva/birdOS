// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once

// The target is a Linux AArch64 *test binary*. The plug-in recognizes the
// no-op MOVZs, splitting the block at each marker. Nested work is exclusive.
enum BirdPart {
    BirdOther, BirdBlock, BirdFixed, BirdCompile, BirdVertex, BirdSkin, BirdTransform, BirdDraw, BirdState, BirdMix, BirdRender,
    BirdDot, BirdMulti, BirdTexture, BirdPalette, BirdSas, BirdVoice, BirdSyscall,
    BirdInterpret, BirdQuad, BirdIR, BirdKernelLoad, BirdKernelStore,
    BirdBounds, BirdSoftware, BirdProject, BirdClip, BirdFlush, BirdSubmit,
    BirdTexHash, BirdClutHash, BirdDepth, BirdVag,
    BirdEmpty, BirdThrough, BirdSimple, BirdFlat, BirdClipped, BirdFallback, BirdParts
};
#define BIRD_MAGIC 0x50535042
#define BIRD_TAG 0xb100
#define BIRD_END 0xff
#ifdef __cplusplus
#include <sys/syscall.h>
#include <unistd.h>
template <int Part> struct BirdScope {
    BirdScope() { asm volatile("movz xzr, %0" :: "i"(BIRD_TAG + Part) : "memory"); }
    ~BirdScope() { asm volatile("movz xzr, %0" :: "i"(BIRD_TAG + BIRD_END) : "memory"); }
};

// Point event. It counts an occurrence without changing the active scope.
template <int Part> static inline void birdEvent() {
    static_assert(Part >= BirdEmpty && Part < BirdParts && BirdParts < 127);
    asm volatile("movz xzr, %0" :: "i"(BIRD_TAG + 128 + Part) : "memory");
}

// Linux ignores getpid's extra arguments. Pass JIT bounds once, outside
// the hot loop, and a picture number at each buffer swap.
static inline void birdMark(long op, long a, long b = 0, long c = 0) {
    syscall(SYS_getpid, (long)BIRD_MAGIC, op, a, b, c);
}
#endif
