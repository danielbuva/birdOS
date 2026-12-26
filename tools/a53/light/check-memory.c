// SPDX-License-Identifier: GPL-2.0-or-later
// Generate memory-paths.h with check-memory.py and add it to the include path.
// Only the short paths are under test. A fall through to the full bus is recorded.
#include <mgba/internal/arm/arm.h>
#include <mgba/internal/arm/macros.h>
#include <mgba/internal/gba/gba.h>
#include <mgba-util/memory.h>
#include <stdio.h>

typedef struct ARMCore CPU;
static CPU cpu[2];
static struct GBA gba[2];
static uint32_t ext[2][GBA_SIZE_EWRAM/4], in[2][GBA_SIZE_IWRAM/4], rom[1024];
struct Call { unsigned kind, address, value, timed; };
static struct Call call[2];

static void _changeActiveRegion(CPU *c, uint32_t addr)
{
    call[c - cpu] = (struct Call){1, addr, 0, 0};
}
#define TRAP(width) \
static uint32_t _loadAny##width(CPU *c, uint32_t addr, int *n) \
{ \
    call[c - cpu] = (struct Call){width, addr, 0, n != NULL}; \
    return 0xabba; \
} \
static void _storeAny##width(CPU *c, uint32_t addr, int##width##_t v, int *n) \
{ \
    call[c - cpu] = (struct Call){width + 1, addr, v, n != NULL}; \
}
TRAP(8)
TRAP(16)
TRAP(32)
#include "memory-paths.h"

static uint32_t random_word(void)
{
    static uint32_t s = 43;
    s ^= s << 13;
    s ^= s >> 17;
    return s ^= s << 5;
}

static int bad(const char *what, unsigned test)
{
    fprintf(stderr, "%s mismatch at case %u\n", what, test);
    return 3;
}

int main(int argc, char **argv)
{
    const char *fault = argc == 2 ? argv[1] : "";
    static const int seq[] = {0, 1, 2, 4, 8}, nonseq[] = {2, 3, 4, 8};
    static const int long_wait[] = {81, 96, 97, 127, 128, 255, 256, 511, 512, 513, 1023, 1024, 32767};
    static const unsigned sizes[] = {0, 1, 4093, 4096, 0x1000123, GBA_SIZE_ROM0};
    static const uint32_t pc[] = {0, 2, 0x03007ffc, 0x08000000, 0x0cfffffe, 0xfffffffc};
    for (int i = 0; i < 2; ++i) {
        cpu[i].master = &gba[i].d;
        gba[i].cpu = &cpu[i];
        gba[i].memory.wram = ext[i];
        gba[i].memory.iwram = in[i];
        gba[i].memory.rom = rom;
    }
    for (unsigned i = 0; i < sizeof rom / sizeof *rom; ++i)
        rom[i] = random_word();
    unsigned cases = 0;
    for (int region = -1; region <= 14; ++region)
    for (int enabled = 0; enabled < 2; ++enabled)
    for (int s = 0; s < 5; ++s)
    for (int n = 0; n < 4; ++n)
    for (int p = 0; p < 6; ++p)
    for (int d = -2; d <= 18; ++d)
    for (int w = -1; w < 81 + (int)(sizeof long_wait / sizeof *long_wait); ++w) {
        int wait = w <= 80 ? w : long_wait[w - 81];
        for (int i = 0; i < 2; ++i) {
            cpu[i].gprs[ARM_PC] = pc[p];
            cpu[i].memory.activeSeqCycles16 = seq[s];
            cpu[i].memory.activeNonseqCycles16 = nonseq[n];
            gba[i].memory.activeRegion = region;
            gba[i].memory.prefetch = enabled;
            gba[i].memory.lastPrefetchedPc = pc[p] + d;
        }
        int a = old__memoryStall(cpu, wait), b = new__memoryStall(cpu + 1, wait);
        if (region == 8 && enabled && s == 1 && p == 3 && d == 6 && wait == 2) {
            if (!strcmp(fault, "wait")) ++b;
            if (!strcmp(fault, "prefetch")) gba[1].memory.lastPrefetchedPc ^= 2;
        }
        if (a != b) return bad("wait", cases);
        if (gba[0].memory.lastPrefetchedPc != gba[1].memory.lastPrefetchedPc)
            return bad("prefetch", cases);
        ++cases;
    }
    printf("ok - %u waits and prefetch positions\n", cases);

    enum { mixed = 2000000, total = mixed + 2000000 };
    unsigned short_jumps = 0, ram = 0, fall = 0;
    for (unsigned t = 0; t < total; ++t) {
        uint32_t bits = random_word(), delta = random_word(), value = random_word();
        unsigned bank = (bits >> 4) & 15;
        // Give all six access types a full turn in each work RAM.
        if (t >= mixed) {
            bank = (t / 6) & 1 ? GBA_REGION_IWRAM : GBA_REGION_EWRAM;
            bits |= 8;
        }
        uint32_t addr = (bank << 24) | ((bits & 4) ? delta & 0xffffff : delta & 0xfff);
        if (!(t & 127)) addr = (bank << 24) | (0xffc + (t >> 7) % 9);
        int cycles[] = {37, 37};
        uint32_t out[] = {0, 0};
        memset(call, 0, sizeof call);
        for (int i = 0; i < 2; ++i) {
            CPU *c = &cpu[i];
            struct GBA *g = &gba[i];
            c->executionMode = (bits & 2) ? MODE_THUMB : MODE_ARM;
            c->cpsr.packed = (bits & 0xf0000000) | ((bits & 2) << 4) | MODE_SYSTEM;
            c->memory.activeMask = delta & ~1u;
            c->memory.activeSeqCycles16 = seq[1 + ((bits >> 16) & 3)];
            c->memory.activeNonseqCycles16 = nonseq[(bits >> 18) & 3];
            c->gprs[ARM_PC] = ((bits >> 8) & 15) * 0x1000000 + (delta & 0xfffe);
            c->prefetch[0] = delta;
            c->prefetch[1] = value;
            g->bus = bits;
            g->performingDMA = (bits & 0x3000) == 0;
            g->dmaPC = c->gprs[ARM_PC] - ((bits >> 20) & 7);
            g->idleLoop = (bits & 0x4000) ? addr : addr + 2;
            g->idleOptimization = (int)(delta % 3) - 1;
            g->lastJump = value;
            g->memory.romSize = sizes[value % 6];
            g->memory.activeRegion = (bits & 0x8000) ? bank : (bits >> 8) & 15;
            g->memory.prefetch = bits & 1;
            g->memory.lastPrefetchedPc = c->gprs[ARM_PC] + ((bits >> 23) & 31) - 4;
            g->memory.waitstatesNonseq16[bank] = (value >> 8) & 15;
            g->memory.waitstatesNonseq32[bank] = (value >> 16) & 31;
            if (i) new_GBASetActiveRegion(c, addr);
            else old_GBASetActiveRegion(c, addr);
        }
        if (!call[1].kind && !strcmp(fault, "jump")) cpu[1].memory.activeMask ^= 2;
        if (memcmp(call, call + 1, sizeof *call) || gba[0].lastJump != gba[1].lastJump ||
            cpu[0].memory.activeMask != cpu[1].memory.activeMask ||
            gba[0].memory.lastPrefetchedPc != gba[1].memory.lastPrefetchedPc)
            return bad("jump", t);
        short_jumps += !call[0].kind;
        memset(call, 0, sizeof call);
        for (int i = 0; i < 2; ++i) {
            CPU *c = &cpu[i];
            int *clock = bits & 8 ? &cycles[i] : NULL;
            gba[i].memory.romSize = sizeof rom;
            // Reestablish an overlap independently of the jump.
            gba[i].memory.lastPrefetchedPc = c->gprs[ARM_PC] + ((bits >> 23) & 31) - 4;
#define ACCESS(side) \
            switch (t % 6) { \
            case 0: out[i] = side##_GBALoad32(c, addr, clock); break; \
            case 1: side##_GBAStore32(c, addr, value, clock); break; \
            case 2: out[i] = side##_GBALoad16(c, addr, clock); break; \
            case 3: side##_GBAStore16(c, addr, value, clock); break; \
            case 4: out[i] = side##_GBALoad8(c, addr, clock); break; \
            case 5: side##_GBAStore8(c, addr, value, clock); break; \
            }
            if (i) { ACCESS(new) } else { ACCESS(old) }
#undef ACCESS
        }
        fall += !!call[0].kind;
        ram += !call[0].kind && (bank == 2 || bank == 3);
        if (!call[1].kind && bank == 3 && !(t % 6) && !strcmp(fault, "memory")) out[1] ^= 1;
        unsigned x = (addr & (GBA_SIZE_EWRAM - 4)) >> 2, y = (addr & (GBA_SIZE_IWRAM - 4)) >> 2;
        if (out[0] != out[1] || cycles[0] != cycles[1] || memcmp(call, call + 1, sizeof *call) ||
            ext[0][x] != ext[1][x] || in[0][y] != in[1][y] ||
            gba[0].memory.lastPrefetchedPc != gba[1].memory.lastPrefetchedPc)
            return bad("memory", t);
        uint32_t bus = new_GBALoadBad(cpu + 1);
        if (t == 42 && !strcmp(fault, "bus")) bus ^= 1;
        if (old_GBALoadBad(cpu) != bus || cpu[0].cpsr.packed != cpu[1].cpsr.packed ||
            memcmp(cpu[0].prefetch, cpu[1].prefetch, sizeof cpu[0].prefetch))
            return bad("bus", t);
    }
    if (memcmp(ext[0], ext[1], sizeof ext[0]) || memcmp(in[0], in[1], sizeof in[0]))
        return bad("RAM", total);
    printf("ok - %u jumps, accesses and open bus reads (%u short jumps, %u RAM, %u fallbacks)\n",
           total, short_jumps, ram, fall);
    if (ram < total - mixed || !fall || !short_jumps || argc != 1) return 1;
    return 0;
}
