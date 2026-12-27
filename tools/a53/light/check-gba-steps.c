/* SPDX-License-Identifier: GPL-2.0-or-later
 * Run every Thumb instruction and every kind of ARM instruction in the whole mGBA core, from
 * chosen registers, regions, waits and deadlines, and print a digest of all that they leave.
 * Link it to the objects of one build and compare what two builds print. See README.md.
 * check-gba-steps ROUNDS [SEED]             a line for each block of 512 programs
 * check-gba-steps ROUNDS SEED BLOCK         a line for each program of one block */
#undef NDEBUG
#include <assert.h>
#include <mgba/core/core.h>
#include <mgba/core/log.h>
#include <mgba/gba/core.h>
#include <mgba/internal/arm/arm.h>
#include <mgba/internal/arm/isa-inlines.h>
#include <mgba/internal/gba/gba.h>
#include <mgba-util/math.h>
#include <mgba-util/vfs.h>

enum { ROM = 0x180000, BLOCK = 512 };
static uint32_t rom[GBA_SIZE_ROM0 / 4], seed;
static mColor picture[256 * 256];
static uint64_t digest;
static struct mCore *core;
static struct GBA *gba;
static struct ARMCore *cpu;

static uint32_t rnd(void)
{
    seed += 0x9e3779b9;
    uint32_t v = seed;
    v = (v ^ v >> 16) * 0x85ebca6b;
    v = (v ^ v >> 13) * 0xc2b2ae35;
    return v ^ v >> 16;
}
static void add(const void *data, size_t size)
{
    const uint32_t *word = data;
    assert(!(size & 3));
    for (size_t i = 0; i < size / 4; i++) digest = (digest ^ word[i]) * 0x100000001b3u ^ digest >> 29;
}
static void note(uint32_t value) { add(&value, 4); }
static void quiet(struct mLogger *l, int c, enum mLogLevel v, const char *f, va_list a) { (void)l; (void)c; (void)v; (void)f; (void)a; }

/* What the instructions call outside themselves. Events stay out so that each program ends at
 * its own deadline and the clock compares to the cycle. */
static void events(struct ARMCore *c) { note(1); c->nextEvent = c->cycles + 100000; }
static void swi(struct ARMCore *c, int n) { note(2); note(n); note(c->gprs[15]); note(c->cycles); note(c->prefetch[0]); note(c->prefetch[1]); }
static void bkpt(struct ARMCore *c, int n) { note(3); note(n); note(c->gprs[15]); note(c->cycles); c->nextEvent = c->cycles; }
/* MSR can switch to Thumb with ARM words already fetched. That is past the end of mGBA's table. */
static void (*readCPSR)(struct ARMCore *);
static void status(struct ARMCore *c)
{
    note(5);
    note(c->cycles);
    if (c->cpsr.t) for (int i = 0; i < 2; i++) c->prefetch[i] &= 0xffff;
    readCPSR(c);
}
static void illegal(struct ARMCore *c, uint32_t op) { note(4); note(op); note(c->gprs[15]); note(c->cycles); }

static uint32_t address(void)
{
    static const uint8_t region[] = {2, 3, 2, 3, 2, 3, 2, 3, 8, 9, 10, 12, 13, 14, 0, 1, 5, 6, 7, 11, 15, 16, 0x83, 4};
    static const uint32_t end[] = {0x8000, 0x40000, 0x10000, 0x18000, 0x400, 0x4000, 0x20000, 0x1000000, ROM, 0};
    uint32_t r = rnd(), low = r >> 8 & 3 ? rnd() & 0xffffff : end[rnd() % 10] + (rnd() & 63) - 32;
    uint32_t to = region[(r & 127) % sizeof region];
    if (to == 4 && (r >> 10 & 3)) to = 3;
    return (to << 24) + (low & 0xffffff) & (r >> 12 & 3 ? ~3u : ~0u);
}
static uint32_t value(void)
{
    static const uint32_t some[] = {0, 1, 2, 31, 32, 33, 255, 256, 0xffff, 0x10000, 0xffffff, 0x1000000,
        0x7fffffff, 0x80000000, 0x80000001, 0xffffff00, 0xfffffeff, 0xfffeffff, 0xfeffffff, 0xffffffff};
    uint32_t r = rnd();
    if (r & 1) return address();
    return r & 2 ? some[(r >> 2) % 20] : r & 4 ? r >> 24 : rnd();
}
static uint32_t armWord(unsigned slot)
{
    uint32_t op = rnd() & 0x000fff0f, cond = rnd();
    cond = cond & 7 ? 14 : cond >> 3 & 15;
    return cond << 28 | (slot & 0xff0) << 16 | op | (slot & 15) << 4;
}
static void put(uint32_t at, uint32_t word, unsigned size)
{
    uint8_t *to = (at >> 24) == 2 ? (uint8_t *)gba->memory.wram + (at & 0x3ffff) :
                  (at >> 24) == 3 ? (uint8_t *)gba->memory.iwram + (at & 0x7fff) :
                  (at >> 24) == 6 ? (uint8_t *)gba->video.vram + (at & 0xffff) :
                  (uint8_t *)gba->memory.rom + (at & 0x1ffffff) % ROM;
    memcpy(to, &word, size);
}

static void waits(void)
{
    static const uint16_t outer[] = {0x0d00, 0x0d00, 0x0e00, 0x0100};
    GBAAdjustWaitstates(gba, rnd() & 0x5fff);
    GBAAdjustEWRAMWaitstates(gba, outer[rnd() & 3]);
}
static void settings(void)
{
    waits();
    uint32_t r = rnd() & 15;
    gba->idleOptimization = r == 0 ? IDLE_LOOP_DETECT : r < 4 ? IDLE_LOOP_REMOVE : IDLE_LOOP_IGNORE;
    gba->idleLoop = r & 1 ? 0xffffffff : ((8 + (rnd() & 1) * 0x5b) << 24 | (rnd() % 0x8000 & ~1u)) & 0x0fffffff;
    /* The frontend's own way in. It is where options and states can have changed. */
    cpu->nextEvent = cpu->cycles + 1;
    core->runLoop(core);
}

static void program(unsigned test, unsigned round, bool show)
{
    static const uint8_t where[] = {2, 3, 3, 8, 8, 8, 9, 10, 12, 13, 6, 2};
    static const enum PrivilegeMode modes[] = {MODE_SYSTEM, MODE_USER, MODE_IRQ, MODE_SUPERVISOR, MODE_FIQ, MODE_ABORT, MODE_UNDEFINED, MODE_SYSTEM};
    bool thumb = !(round & 1);
    unsigned size = thumb ? 2 : 4;
    uint32_t r = rnd(), at = where[(r & 255) % 12] << 24, first = 0;
    uint32_t span = (at >> 24) == 2 ? 0x40000 : (at >> 24) == 3 ? 0x8000 : (at >> 24) == 6 ? 0x10000 : ROM;
    at += r & 0x700 ? rnd() % (span - 256) & ~3u : span - 32 + (r >> 11 & 28);
    at += thumb ? r >> 14 & 2 : 0;
    if ((at & 0xffffff) >= span) at -= 32;
    for (unsigned i = 0; i < 10; i++) {
        uint32_t op = i ? thumb ? rnd() & 0xffff : armWord(rnd() & 0xfff) : thumb ? test : armWord(test >> 4);
        if (!i) first = op;
        if ((at + i * size & 0xffffff) < span) put(at + i * size, op, size);
    }
    /* As a program can at any time */
    if (!(rnd() & 31)) waits();
    enum PrivilegeMode mode = modes[r >> 16 & 7];
    ARMSetPrivilegeMode(cpu, mode);
    for (int i = 0; i < 15; i++) cpu->gprs[i] = value();
    cpu->spsr.packed = (rnd() & 0xf00000e0) | modes[r >> 19 & 7];
    cpu->cpsr.packed = (rnd() & 0xf00000c0) | mode;
    cpu->executionMode = thumb ? MODE_ARM : MODE_THUMB;
    _ARMSetMode(cpu, thumb ? MODE_THUMB : MODE_ARM);
    cpu->halted = 0;
    cpu->gprs[15] = at;
    cpu->cycles = r >> 22 & 15;
    cpu->nextEvent = 1000;
    cpu->cycles += thumb ? ThumbWritePC(cpu) : ARMWritePC(cpu);
    cpu->nextEvent = cpu->cycles + 1 + (r >> 26);
    if (r & 0x800) ARMRunLoop(cpu);
    else for (int i = 0; i < 3; i++) ARMRun(cpu);
    add(cpu->gprs, sizeof cpu->gprs);
    note(cpu->cpsr.packed);
    note(cpu->spsr.packed);
    note(cpu->cycles);
    note(cpu->nextEvent);
    note(cpu->halted);
    note(cpu->privilegeMode);
    note(cpu->executionMode);
    add(cpu->prefetch, sizeof cpu->prefetch);
    add(cpu->bankedRegisters, sizeof cpu->bankedRegisters);
    add(cpu->bankedSPSRs, sizeof cpu->bankedSPSRs);
    note(cpu->memory.activeMask);
    note(cpu->memory.activeSeqCycles32);
    note(cpu->memory.activeSeqCycles16);
    note(cpu->memory.activeNonseqCycles32);
    note(cpu->memory.activeNonseqCycles16);
    note(gba->memory.activeRegion);
    note(gba->memory.biosPrefetch);
    note(gba->memory.lastPrefetchedPc);
    note(gba->lastJump);
    note(gba->idleLoop);
    note(gba->bus);
    /* Open bus as the next instruction would read it. */
    int wait = 0;
    note(cpu->memory.load32(cpu, 0x01000000, &wait));
    note(cpu->memory.load16(cpu, 0x00004002, &wait));
    note(wait);
    if (show)
        printf("%s %08x at %08x r%016llx pc %08x cpsr %08x cycles %d prefetched %08x\n", thumb ? "thumb" : "arm", first, at,
               (unsigned long long)digest, cpu->gprs[15], cpu->cpsr.packed, cpu->cycles, gba->memory.lastPrefetchedPc);
}

int main(int argc, char **argv)
{
    assert(argc > 1);
    unsigned rounds = atoi(argv[1]), start = argc > 2 ? atoi(argv[2]) : 1;
    long only = argc > 3 ? atol(argv[3]) : -1;
    struct mLogger logger = {.log = quiet};
    mLogSetDefaultLogger(&logger);
    seed = 7;
    for (unsigned i = 0; i < ROM / 4; i++) rom[i] = rnd();
    rom[0] = 0xea00002e;
    memcpy((char *)rom + 0xa0, "BIRDSTEPS   BRDE", 16);
    ((uint8_t *)rom)[0xb2] = 0x96;
    core = GBACoreCreate();
    assert(core && core->init(core));
    mCoreInitConfig(core, NULL);
    core->setVideoBuffer(core, picture, 256);
    assert(core->loadROM(core, VFileMemChunk(rom, sizeof rom)));
    core->reset(core);
    gba = core->board;
    cpu = core->cpu;
    core->runFrame(core);
    /* Say that the cartridge is shorter. The emulator lets a program walk on past its end. */
    gba->memory.romSize = ROM;
    gba->memory.romMask = toPow2(ROM) - 1;
    readCPSR = cpu->irqh.readCPSR;
    cpu->irqh.readCPSR = status;
    cpu->irqh.processEvents = events;
    cpu->irqh.swi16 = cpu->irqh.swi32 = swi;
    cpu->irqh.bkpt16 = cpu->irqh.bkpt32 = bkpt;
    cpu->irqh.hitIllegal = cpu->irqh.hitStub = illegal;
    for (unsigned round = 0; round < rounds; round++)
        for (unsigned block = 0; block < 65536 / BLOCK; block++) {
            unsigned number = round * (65536 / BLOCK) + block;
            seed = start * 1000003 + number * 7919;
            digest = number + 1;
            settings();
            for (unsigned i = 0; i < BLOCK; i++)
                program((block * BLOCK + i) * 40503 & 0xffff, round, number == only);
            add(gba->memory.wram, GBA_SIZE_EWRAM);
            add(gba->memory.iwram, GBA_SIZE_IWRAM);
            add(gba->memory.io, sizeof gba->memory.io);
            add(gba->video.vram, GBA_SIZE_VRAM);
            add(gba->video.palette, sizeof gba->video.palette);
            add(&gba->video.oam, sizeof gba->video.oam);
            printf("block %u %016llx\n", number, (unsigned long long)digest);
            if (number == only) return 0;
        }
    return 0;
}
