// SPDX-License-Identifier: GPL-2.0-or-later
// Compare the actual ARMRun and ARMRunLoop from two mGBA trees. The test
// bus records the arguments and timing of each call using synthetic memory.
// Build each OLD.so and NEW.so with its own include directory.
// gcc -std=gnu11 -mcpu=cortex-a53 -O3 -fwrapv -ffast-math -flto -fPIC -fstack-protector-strong -shared -Wl,-Bsymbolic -I"$src/include" "$src"/src/arm/{arm,isa-arm,isa-thumb}.c -o "$lib"
// gcc -std=gnu11 -O2 -I"$src/include" check-thumb.c -ldl -o check-thumb
// ./check-thumb OLD.so NEW.so [cpu|bus|event]  (a fault must return 3)
#include <dlfcn.h>
#include <mgba/internal/arm/arm.h>

typedef struct ARMCore CPU;
typedef void (*Run)(CPU *);
struct Event { uint32_t kind, address, value, extra, pc, flags, cycles, deadline; };
struct Machine {
    CPU cpu;
    uint32_t words[16];
    unsigned n;
    struct Event events[48];
};
enum { LOAD = 1, STORE8, STORE16, STORE32, LDM, STM, STALL, JUMP, IRQ, SWI, BKPT, ILLEGAL };
static const uint32_t code[16] = {
    0x30016008, 0x420a4140, 0x436a1c42, 0x8808554a, 0x60823225, 0x41884511,
    0x082a5e4a, 0x70180821, 0x68486008, 0x21ff4211, 0x28003001, 0x01c1079a,
    0x88085210, 0x5c605e81, 0x430142a1, 0x98009000
};

static void log_call(CPU *c, unsigned kind, uint32_t addr, uint32_t value, int extra)
{
    struct Machine *m = (struct Machine *)c;
    if (m->n >= sizeof m->events / sizeof *m->events) abort();
    m->events[m->n++] = (struct Event){kind, addr, value, extra, c->gprs[ARM_PC],
                                        c->cpsr.packed, c->cycles, c->nextEvent};
}

#define ACCESS(W) \
static uint32_t load##W(CPU *c, uint32_t addr, int *t) \
{ \
    struct Machine *m = (struct Machine *)c; \
    uint##W##_t v; \
    memcpy(&v, (uint8_t *)m->words + (addr & (64 - sizeof v)), sizeof v); \
    log_call(c, LOAD, addr, W, *t); \
    *t += 3; \
    return v; \
} \
static void store##W(CPU *c, uint32_t addr, int##W##_t value, int *t) \
{ \
    struct Machine *m = (struct Machine *)c; \
    log_call(c, STORE##W, addr, value, *t); \
    memcpy((uint8_t *)m->words + (addr & (64 - sizeof value)), &value, sizeof value); \
    *t += 2; \
}
ACCESS(8)
ACCESS(16)
ACCESS(32)

static uint32_t block(CPU *c, uint32_t addr, int mask, enum LSMDirection dir, int *t, bool load)
{
    log_call(c, load ? LDM : STM, addr, mask, dir);
    if (!mask) mask = 1 << ARM_PC;
    int step = (dir & LSM_D) ? -4 : 4;
    for (unsigned i = 0; i < 16; i++) {
        if (!(mask & (1 << i))) continue;
        if (load) c->gprs[i] = load32(c, addr, t);
        else store32(c, addr, c->gprs[i], t);
        addr += step;
    }
    return addr;
}
static uint32_t ldm(CPU *c, uint32_t a, int mask, enum LSMDirection d, int *t)
{ return block(c, a, mask, d, t, true); }
static uint32_t stm(CPU *c, uint32_t a, int mask, enum LSMDirection d, int *t)
{ return block(c, a, mask, d, t, false); }
static int32_t stall(CPU *c, int32_t n) { log_call(c, STALL, 0, n, 0); return n; }
static void jump(CPU *c, uint32_t a)
{
    log_call(c, JUMP, a, c->prefetch[0], c->prefetch[1]);
    c->memory.activeMask = c->cpsr.t ? 62 : 60;
    c->memory.activeSeqCycles16 = (a >> 4) & 3;
}
static void events(CPU *c)
{
    log_call(c, IRQ, 0, c->prefetch[0], c->prefetch[1]);
    c->nextEvent = c->cycles + 17;
}
static void swi(CPU *c, int i) { log_call(c, SWI, i, 0, 0); c->nextEvent = c->cycles; }
static void bkpt(CPU *c, int i) { log_call(c, BKPT, i, 0, 0); c->nextEvent = c->cycles; }
static void illegal(CPU *c, uint32_t i) { log_call(c, ILLEGAL, i, 0, 0); }

static void init(struct Machine *m, unsigned op, unsigned flags, int budget)
{
    static const uint32_t values[16] = {
        0, 1, 31, 32, 33, 255, 256, 0xffff, 0x10000, 0xffffff, 0x1000000,
        0x7fffffff, 0x80000000, 0xffffff00, 0xfffffeff, 0xffffffff
    };
    memset(m, 0, offsetof(struct Machine, events));
    CPU *c = &m->cpu;
    for (unsigned i = 0; i < 16; i++) {
        c->gprs[i] = values[(i + flags) & 15] ^ (flags & 1 ? op * 0x9123eb5u : 0);
        m->words[i] = 0xf47820abu * (i + 1) ^ op;
    }
    c->executionMode = MODE_THUMB;
    c->privilegeMode = MODE_SYSTEM;
    c->cpsr.packed = (flags << 28) | 0x0a000020 | MODE_SYSTEM;
    c->gprs[ARM_PC] = 0x08000002 + flags * 2;
    c->prefetch[0] = op;
    c->prefetch[1] = 0x3001;
    c->cycles = 11;
    c->nextEvent = 11 + budget;
    c->memory = (struct ARMMemory){
        .load32 = load32, .load16 = load16, .load8 = load8,
        .store32 = store32, .store16 = store16, .store8 = store8,
        .loadMultiple = ldm, .storeMultiple = stm, .stall = stall, .setActiveRegion = jump,
        .activeRegion = code, .activeMask = 62, .activeSeqCycles16 = flags & 3,
        .activeNonseqCycles16 = 5, .activeSeqCycles32 = 4, .activeNonseqCycles32 = 7
    };
    c->irqh = (struct ARMInterruptHandler){
        .processEvents = events, .swi16 = swi, .bkpt16 = bkpt, .hitIllegal = illegal
    };
}

int main(int argc, char **argv)
{
    if (argc != 3 && argc != 4) return 2;
    Run run[2][2];
    for (int i = 0; i < 2; i++) {
        void *lib = dlopen(argv[i + 1], RTLD_NOW | RTLD_LOCAL);
        if (!lib) { fprintf(stderr, "%s\n", dlerror()); return 1; }
        run[i][0] = dlsym(lib, "ARMRun");
        run[i][1] = dlsym(lib, "ARMRunLoop");
        if (!run[i][0] || !run[i][1] || !dlsym(lib, i ? "ARMThumbLoop" : "_thumbTable")) {
            fprintf(stderr, "Missing ARM functions or wrong library order\n");
            return 1;
        }
    }
    unsigned tests = 0;
    for (unsigned op = 0; op < 65536; op++)
    for (unsigned flags = 0; flags < 16; flags++)
    for (unsigned pass = 0; pass < (op == 0 ? 6u : 4u); pass++) {
        struct Machine a, b;
        int budget = pass > 3 ? 0 : 1 + ((op ^ flags) & 15);
        init(&a, op, flags, budget);
        // Repeat at the edge of a mapped page. A sequential prefetch
        // wraps through the mask. A taken branch can change the mask.
        if (pass == 2 || pass == 3)
            a.cpu.gprs[ARM_PC] = 0x08000ffe;
        memcpy(&b, &a, offsetof(struct Machine, events));
        run[0][pass & 1](&a.cpu);
        run[1][pass & 1](&b.cpu);
        if (argc == 4 && op == 0x6000 && b.n) {
            if (!strcmp(argv[3], "cpu")) b.cpu.prefetch[1] ^= 1;
            else if (!strcmp(argv[3], "bus")) b.words[0] ^= 1;
            else if (!strcmp(argv[3], "event")) b.events[0].address ^= 1;
            else return 2;
        }
        const char *bad = memcmp(&a.cpu, &b.cpu, sizeof a.cpu) ? "cpu" :
            memcmp(a.words, b.words, sizeof a.words) ? "bus" :
            a.n != b.n || memcmp(a.events, b.events, a.n * sizeof *a.events) ? "event" : NULL;
        if (bad) {
            fprintf(stderr, "%s mismatch op=%04x flags=%x pass=%u budget=%d\n",
                    bad, op, flags, pass, budget);
            return 3;
        }
        ++tests;
    }
    if (argc == 4) return 1;
    printf("PASS %u cases across all Thumb opcodes and all NZCV values\n", tests);
    return 0;
}
