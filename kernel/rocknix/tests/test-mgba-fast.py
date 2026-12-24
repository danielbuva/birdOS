#!/usr/bin/env python3
"""mgba-fast.patch: whole tiles are drawn as pixel by pixel, and the short memory paths
answer like the core's full switch: same value, same clock, same bytes, or not at all."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

PATCH = Path(__file__).resolve().parents[3] / "tools/system/mgba-fast.patch"
new = "".join(line[1:] + "\n" for line in PATCH.read_text().splitlines()
              if line[:1] in ("+", " ") and not line.startswith("+++"))


def between(first, last):
    start = new.index(first)
    return new[start:new.index(last, start)]


PROGRAM = """
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define LIKELY(x) (x)
#define ATTRIBUTE_NOINLINE
#define FLAG_REBLEND 0x04000000
#define FLAG_OBJWIN 0x01000000
typedef uint16_t mColor;
""" + between("typedef uint32_t Pixels", "#define WHOLE_TILES_NoBlend_NO") + """
enum { BASE_OFFSET = 24, WORD_SIZE_THUMB = 2, ARM_PC = 15, GBA_REGION_EWRAM = 2, GBA_REGION_IWRAM, GBA_REGION_ROM0 = 8, GBA_REGION_ROM2_EX = 13,
       GBA_SIZE_EWRAM = 0x40000, GBA_SIZE_IWRAM = 0x8000, GBA_SIZE_ROM0 = 0x2000000 };
#define ROR(I, ROTATE) ((((uint32_t) (I)) >> ROTATE) | ((uint32_t) (I) << ((-ROTATE) & 31)))
#define LOAD_32(D, A, P) D = *(uint32_t *)((uintptr_t)(P) + (A))
#define LOAD_16(D, A, P) D = *(uint16_t *)((uintptr_t)(P) + (A))
#define STORE_32(S, A, P) *(uint32_t *)((uintptr_t)(P) + (A)) = S
#define STORE_16(S, A, P) *(uint16_t *)((uintptr_t)(P) + (A)) = S
struct GBAMemory { uint32_t *wram, *iwram, *rom; size_t romSize; char waitstatesNonseq32[256], waitstatesNonseq16[256]; int activeRegion; bool prefetch; uint32_t lastPrefetchedPc; };
struct GBA { struct GBAMemory memory; };
struct ARMCore { uint32_t gprs[16]; void *master; struct { int activeSeqCycles16, activeNonseqCycles16; } memory; };
static int slow;
#define ANY(n) static uint32_t _loadAny##n(struct ARMCore *c, uint32_t a, int *t); static void _storeAny##n(struct ARMCore *c, uint32_t a, int##n##_t v, int *t);
ANY(32) ANY(16) ANY(8)
""" + between("static inline int32_t _memoryStall(", "uint32_t GBALoadBad(") + """
#define SLOW(n) static uint32_t _loadAny##n(struct ARMCore *c, uint32_t a, int *t) { slow++; return 0; } static void _storeAny##n(struct ARMCore *c, uint32_t a, int##n##_t v, int *t) { slow++; }
SLOW(32) SLOW(16) SLOW(8)
static uint32_t noise32(void) { return (uint32_t)rand() << 17 ^ (uint32_t)rand() << 3 ^ (uint32_t)rand() >> 9; }

static int tiles(void)
{
    for (int turn = 0; turn < 300000; turn++) {
        uint32_t want[8], got[8], tile = noise32() & (rand() & 64 ? noise32() : ~0u), flags = noise32() & 0xFE000000;
        mColor colors[16];
        for (int n = 0; n < 16; n++) colors[n] = noise32();
        for (int n = 0; n < 8; n++) want[n] = got[n] = rand() & 64 ? noise32() & 0xFF00FFFF : rand() & 64 ? 0xFC000000 | (noise32() & 0xFFFF) : flags | (noise32() & 0xFFFF);
        _drawTile16(got, tile, colors, flags);
        for (int n = 0; n < 8; n++) {
            uint32_t index = tile >> 4 * n & 15, current = want[n], color = colors[index] | flags;
            if (!index || !(current & 0xFE000000)) continue;
            want[n] = color >= current ? current & (0x00FFFFFF | FLAG_REBLEND | FLAG_OBJWIN) : color;
        }
        if (memcmp(want, got, sizeof(want))) { puts("a tile differs"); return 1; }
    }
    return 0;
}

int main(void)
{
    static struct GBA gba; static struct ARMCore cpu; struct GBAMemory *m = &gba.memory;
    cpu.master = &gba;
    /* Exact allocations: the sanitizer sees one byte too many. */
    m->romSize = 0x12344; m->wram = malloc(GBA_SIZE_EWRAM); m->iwram = malloc(GBA_SIZE_IWRAM); m->rom = malloc(m->romSize);
    for (int n = 0; n < GBA_SIZE_EWRAM / 4; n++) m->wram[n] = noise32();
    for (int n = 0; n < GBA_SIZE_IWRAM / 4; n++) m->iwram[n] = noise32();
    for (unsigned n = 0; n < m->romSize / 4; n++) m->rom[n] = noise32();
    for (int n = 0; n < 16; n++) { m->waitstatesNonseq32[n] = rand() % 18; m->waitstatesNonseq16[n] = rand() % 9; }
    if (tiles()) return 1;
    int fast = 0;
    for (int turn = 0; turn < 3000000; turn++) {
        uint32_t region = rand() % 17, address = region << 24 | (noise32() & (rand() & 64 ? 0xFFFFFF : 0x1FFFF)), value = noise32();
        int size = 1 << rand() % 3, store = rand() & 1, clock = 100, wait = store ? 1 : 2;
        m->activeRegion = rand() % 14; m->prefetch = rand() & 1; cpu.gprs[15] = noise32();
        m->lastPrefetchedPc = cpu.gprs[15] + rand() % 40 - 8;
        cpu.memory.activeSeqCycles16 = 1 + rand() % 8; cpu.memory.activeNonseqCycles16 = 2 + rand() % 8;
        /* What the switch over every region does. */
        uint8_t *place = NULL; const char *waits = size == 4 ? m->waitstatesNonseq32 : m->waitstatesNonseq16; uint32_t pc = m->lastPrefetchedPc;
        switch (region) {
        case 2: place = (uint8_t *)m->wram + (address & 0x3FFFF & -size); wait += waits[2]; break;
        case 3: place = (uint8_t *)m->iwram + (address & 0x7FFF & -size); break;
        case 8: case 9: case 10: case 11: case 12:
            if (!store && (address & 0x1FFFFFF & -size) < m->romSize) { place = (uint8_t *)m->rom + (address & 0x1FFFFFF & -size); wait += waits[region]; } break;
        }
        bool timed = rand() & 7;
        if (!timed) place = NULL;
        uint32_t old = 0, want = 0, after;
        if (place) {
            memcpy(&old, place, size); want = old;
            if (size > 1) { int turnBy = (address & (size - 1)) * 8; if (turnBy) want = old >> turnBy | old << (32 - turnBy); }
            if (region < 8) { uint32_t keep = m->lastPrefetchedPc; wait = GBAMemoryStall(&cpu, wait); pc = m->lastPrefetchedPc; m->lastPrefetchedPc = keep; }
        }
        slow = 0; uint32_t got = 0; int *t = timed ? &clock : NULL;
        if (store) { if (size == 4) GBAStore32(&cpu, address, value, t); else if (size == 2) GBAStore16(&cpu, address, value, t); else GBAStore8(&cpu, address, value, t); }
        else got = size == 4 ? GBALoad32(&cpu, address, t) : size == 2 ? GBALoad16(&cpu, address, t) : GBALoad8(&cpu, address, t);
        bool good = slow == !place && clock == (place ? 100 + wait : 100) && (!place || m->lastPrefetchedPc == pc);
        if (place && store) { after = 0; memcpy(&after, place, size); good = good && !((after ^ value) << (32 - 8 * size)); }
        if (place && !store) good = good && got == want;
        if (!good) { printf("%s of %d bytes at %08x differs\\n", store ? "write" : "read", size, address); return 1; }
        fast += place != NULL;
    }
    return fast < 300000;
}
"""
cc = shutil.which("clang") or shutil.which("cc")
if not cc:
    print("SKIP: no C compiler")
    sys.exit(77)
PROGRAM = PROGRAM.replace(between("static inline int32_t _memoryStall(", "uint32_t GBALoadBad("),
                          between("static inline int32_t _memoryStall(", "uint32_t GBALoadBad(") +
                          "\nstatic int32_t GBAMemoryStall(struct ARMCore *cpu, int32_t wait) { return _memoryStall(cpu, wait); }\n")
with tempfile.TemporaryDirectory() as folder:
    source = Path(folder) / "fast.c"
    source.write_text(PROGRAM)
    for flags in (["-O2"], ["-O1", "-g", "-fsanitize=address,undefined", "-fno-sanitize-recover=all"]):
        subprocess.run([cc, "-std=gnu11", "-funsigned-char", "-fno-strict-aliasing", *flags, source, "-o", source.with_suffix("")], check=True)
        subprocess.run([source.with_suffix("")], check=True)
print("PASS mGBA's whole tiles and short memory paths do what the long ways do")
