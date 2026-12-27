// SPDX-License-Identifier: GPL-2.0-or-later
// Compare the actual ARMRun and ARMRunLoop from two mGBA trees. The test
// bus records the arguments and timing of each call using synthetic memory.
// Build each OLD.so and NEW.so with its own include directory.
// gcc -std=gnu11 -mcpu=cortex-a53 -O3 -fwrapv -ffast-math -flto -fPIC -fstack-protector-strong -shared -Wl,-Bsymbolic -I"$src/include" "$src"/src/arm/{arm,isa-arm,isa-thumb}.c -o "$lib"
// gcc -std=gnu11 -O2 -I"$src/include" check-thumb.c -ldl -o check-thumb
// ./check-thumb [--arm] OLD.so NEW.so [cpu|bus|event]  (a fault must return 3)
#include <dlfcn.h>
#include <mgba/internal/arm/arm.h>

typedef struct ARMCore CPU;
typedef void (*Run)(CPU *);
struct Event {
    uint32_t kind, address, value, extra, pc, flags, cycles, deadline;
    uint32_t privilege, mode, first, second;
};
struct Machine {
    CPU cpu;
    uint32_t words[16];
    unsigned n;
    Run raiseIRQ;
    struct Event events[48];
};
enum { LOAD = 1, STORE8, STORE16, STORE32, LDM, STM, STALL, JUMP, IRQ, SWI, BKPT, ILLEGAL,
       SWI32, BKPT32, STUB, CPSR, MRC, MCR, CDP, RESET };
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
        c->cpsr.packed, c->cycles, c->nextEvent, c->privilegeMode, c->executionMode,
        c->prefetch[0], c->prefetch[1]};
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
    struct Machine *m = (struct Machine *)c;
    log_call(c, IRQ, 0, c->prefetch[0], c->prefetch[1]);
    if (m->raiseIRQ) {
        m->raiseIRQ(c);
        m->raiseIRQ = NULL;
    }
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

// After the first ARM instruction, run a short program that exercises flags,
// conditional execution, multiply, register shifts and the synthetic bus.
static const uint32_t armCode[16] = {
    0xe2800001, 0xe2511001, 0xe5820004, 0xe5923004,
    0x00834005, 0x10436005, 0xe0070899, 0xe029a00b,
    0xe2911020, 0xe1a0b21a, 0xe1c2a0b0, 0xe1d2c0b0,
    0xe1a00370, 0xe1500001, 0x23a08008, 0xe1a00000
};

static void arm_jump(CPU *c, uint32_t a)
{
    jump(c, a);
    c->memory.activeRegion = c->cpsr.t ? code : armCode;
    if (a & 64) {
        c->memory.activeRegion += 8;
        c->memory.activeMask &= 31;
    }
    c->memory.activeSeqCycles32 = (a >> 2) & 7;
    c->memory.activeNonseqCycles32 = c->memory.activeSeqCycles32 + 3;
}
static void swi32(CPU *c, int i) { log_call(c, SWI32, i, 0, 0); c->nextEvent = c->cycles; }
static void bkpt32(CPU *c, int i) { log_call(c, BKPT32, i, 0, 0); c->nextEvent = c->cycles; }
static void stub(CPU *c, uint32_t op) { log_call(c, STUB, op, 0, 0); }
static void read_cpsr(CPU *c) { log_call(c, CPSR, c->privilegeMode, c->spsr.packed, 0); }
static void reset(CPU *c) { log_call(c, RESET, 0, 0, 0); }
static int32_t mrc(CPU *c, int n, int m, int x, int y)
{
    log_call(c, MRC, n, m, x * 8 + y);
    return 0x12340000 | (n << 12) | (m << 8) | (x << 4) | y;
}
static void mcr(CPU *c, int n, int m, int x, int y, int32_t v)
{ log_call(c, MCR, n * 16 + m, v, x * 8 + y); }
static void cdp(CPU *c, int n, int m, int d, int x, int y)
{ log_call(c, CDP, n * 16 + m, d, x * 8 + y); }

static void init_arm(struct Machine *m, unsigned op, unsigned flags, int budget, bool edge)
{
    static const unsigned shifts[] = {0, 1, 31, 32, 33, 63, 64, 255};
    static const enum PrivilegeMode modes[] = {MODE_IRQ, MODE_USER, MODE_FIQ, MODE_SYSTEM};
    init(m, op, flags, budget);
    CPU *c = &m->cpu;
    c->executionMode = MODE_ARM;
    c->privilegeMode = modes[(flags >> 1) & 3];
    c->cpsr.packed = (flags << 28) | 0x0a000000 | c->privilegeMode;
    c->spsr.packed = ((flags ^ 15) << 28) | MODE_SYSTEM | ((flags & 1) << 5);
    for (unsigned i = 0; i < 6; i++) {
        c->bankedSPSRs[i] = MODE_SYSTEM | (i << 28);
        for (unsigned j = 0; j < 7; j++) c->bankedRegisters[i][j] = op ^ (i * 7 + j);
    }
    unsigned rs = (op >> 8) & 15;
    if ((op & 0x0e000090) == 0x10 && rs != ARM_PC) c->gprs[rs] = shifts[flags & 7];
    if (op == 0xe12fff11) c->gprs[1] = 0x08000ffc | (flags & 1); // BX
    if (op == 0xe121f001) c->gprs[1] = MODE_SYSTEM | ((flags & 1) << 5); // MSR
    c->gprs[ARM_PC] = edge ? 0x08000ffc : 0x08000004 + ((op ^ flags) & 56);
    c->prefetch[1] = armCode[(c->gprs[ARM_PC] & 60) >> 2];
    c->memory.activeRegion = armCode;
    c->memory.activeMask = 60;
    c->memory.activeSeqCycles32 = flags & 7;
    c->memory.activeNonseqCycles32 = (flags & 7) + 3;
    c->memory.setActiveRegion = arm_jump;
    c->irqh.swi32 = swi32;
    c->irqh.bkpt32 = bkpt32;
    c->irqh.hitStub = stub;
    c->irqh.readCPSR = read_cpsr;
    c->irqh.reset = reset;
    // Both present and absent coprocessors exercise the same dispatch slots.
    for (unsigned i = flags & 1; i < 16; i += 2)
        c->cp[i] = (struct ARMCoprocessor){.mrc = mrc, .mcr = mcr, .cdp = cdp};
}

static int compare(struct Machine *a, struct Machine *b, unsigned op, unsigned flags,
                   unsigned pass, int budget, const char *fault)
{
    if (fault && b->n) {
        if (!strcmp(fault, "cpu")) b->cpu.prefetch[1] ^= 1;
        else if (!strcmp(fault, "bus")) b->words[0] ^= 1;
        else if (!strcmp(fault, "event")) b->events[0].address ^= 1;
        else return 2;
    }
    const char *bad = memcmp(&a->cpu, &b->cpu, sizeof a->cpu) ? "cpu" :
        memcmp(a->words, b->words, sizeof a->words) ? "bus" :
        a->n != b->n || memcmp(a->events, b->events, a->n * sizeof *a->events) ? "event" : NULL;
    if (!bad) return 0;
    fprintf(stderr, "%s mismatch op=%04x flags=%x pass=%u budget=%d\n",
            bad, op, flags, pass, budget);
    return 3;
}

// A store that overlaps the instruction stream must leave both prefetched
// words alone. A later fetch must see the new word. Use the same address
// for both runs so the full CPU comparison still includes activeRegion.
static int check_fetch(Run run[2][2])
{
    struct Machine m, old;
    const unsigned store = 0xe5820000; // str r0, [r2]
    for (unsigned target = 1; target <= 4; ++target) {
        for (int side = 0; side < 2; ++side) {
            init_arm(&m, store, 0, 12, false);
            CPU *c = &m.cpu;
            for (unsigned i = 0; i < 16; ++i) m.words[i] = 0xe1a00000; // nop
            m.words[0] = store;
            c->memory.activeRegion = m.words;
            c->memory.activeNonseqCycles32 = c->memory.activeSeqCycles32 = 0;
            c->gprs[ARM_PC] = 0x03000004;
            c->prefetch[1] = m.words[1];
            c->gprs[0] = 0xe3a03077; // mov r3, #0x77
            c->gprs[2] = 0x03000000 + target * 4;
            c->gprs[3] = 0x11;
            run[side][1](c);
            if (m.words[target] != 0xe3a03077 || c->gprs[3] != (target <= 2 ? 0x11 : 0x77)) {
                fprintf(stderr, "prefetch mismatch in core %d at word %u\n", side, target);
                return 3;
            }
            if (!side) memcpy(&old, &m, sizeof m);
        }
        int rc = compare(&old, &m, store, 0, target, 12, NULL);
        if (rc) return rc;
    }
    puts("PASS stores over two prefetched words and two future instructions");
    return 0;
}

static int check_arm(Run run[2][2], Run raiseIRQ[2], const char *fault)
{
    // Repeat specific instructions on both sides of a page boundary and
    // with an event due on entry. Some cases also take a real CPU interrupt.
    static const unsigned probes[] = {
        0xe5820004, 0xe1b00112, 0xe1b00132, 0xe1b00152, 0xe1b00172,
        0xe12fff11, 0xe121f001, 0xe1b0f00e, 0xe8f08000, 0xe590f004,
        0xe8b00000, 0xe92dffff, 0xeafffffe, 0xef000001, 0xe1200070
    };
    unsigned tests = 0;
    unsigned extra = sizeof probes / sizeof *probes;
    for (unsigned index = 0; index < extra + 4096 * 16; index++) {
        bool probe = index < extra;
        unsigned key = probe ? 0 : index - extra;
        unsigned slot = key >> 4;
        unsigned cond = key & 15;
        for (unsigned flags = 0; flags < 16; flags++) {
            unsigned sample = (index << 4) | flags;
            unsigned bits = (sample * 0x9e3779b9u) ^ (sample >> 3);
            // ARM uses bits 27..20 and 7..4 for its 12-bit dispatch slot.
            unsigned op = probe ? probes[index] : (cond << 28) | ((slot & 0xff0) << 16) |
                ((slot & 15) << 4) | (bits & 0xfff0f);
            for (unsigned pass = 0; pass < (probe ? 8u : 2u); pass++) {
                struct Machine a, b;
                int budget = pass >= 4 ? 0 : 1 + ((bits >> 16) & 31);
                bool edge = probe ? (pass & 2) != 0 : (bits & 0x1000) != 0;
                init_arm(&a, op, flags, budget, edge);
                memcpy(&b, &a, offsetof(struct Machine, events));
                if (pass >= 6 || (!probe && !(bits & 63))) {
                    a.raiseIRQ = raiseIRQ[0];
                    b.raiseIRQ = raiseIRQ[1];
                }
                run[0][pass & 1](&a.cpu);
                run[1][pass & 1](&b.cpu);
                int rc = compare(&a, &b, op, flags, pass, budget, pass == 1 ? fault : NULL);
                if (rc) return rc;
                ++tests;
            }
        }
    }
    if (fault) return 1;
    printf("PASS %u ARM cases across all dispatch slots, conditions and NZCV values\n", tests);
    return 0;
}

int main(int argc, char **argv)
{
    bool arm = argc > 1 && !strcmp(argv[1], "--arm");
    if (arm) { --argc; ++argv; }
    if (argc != 3 && argc != 4) return 2;
    Run run[2][2];
    Run raiseIRQ[2] = {0};
    const char *fault = argc == 4 ? argv[3] : NULL;
    for (int i = 0; i < 2; i++) {
        void *lib = dlopen(argv[i + 1], RTLD_NOW | RTLD_LOCAL);
        if (!lib) { fprintf(stderr, "%s\n", dlerror()); return 1; }
        run[i][0] = dlsym(lib, "ARMRun");
        run[i][1] = dlsym(lib, "ARMRunLoop");
        const char *symbol = arm ? (i ? "ARMInstructionLoop" : "_armTable") :
                                   (i ? "ARMThumbLoop" : "_thumbTable");
        if (arm) raiseIRQ[i] = dlsym(lib, "ARMRaiseIRQ");
        if (!run[i][0] || !run[i][1] || !dlsym(lib, symbol) || (arm && !raiseIRQ[i]) ||
            (arm && i == 0 && dlsym(lib, "ARMInstructionLoop"))) {
            fprintf(stderr, "Missing ARM functions or wrong library order\n");
            return 1;
        }
    }
    if (arm) {
        int rc = check_fetch(run);
        return rc ? rc : check_arm(run, raiseIRQ, fault);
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
        int rc = compare(&a, &b, op, flags, pass, budget, op == 0x6000 ? fault : NULL);
        if (rc) return rc;
        ++tests;
    }
    if (argc == 4) return 1;
    printf("PASS %u cases across all Thumb opcodes and all NZCV values\n", tests);
    return 0;
}
