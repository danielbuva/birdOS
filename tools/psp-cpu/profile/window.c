// SPDX-License-Identifier: GPL-2.0-or-later
// QEMU 10 AArch64 Linux user mode. No source probes in the emulator.
// Sample only the thread entering sceDisplaySetFramebuf. Use a separate
// process for time, with no per-block runtime counters enabled.
#define _GNU_SOURCE
#include <qemu-plugin.h>
#include <inttypes.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;
enum { Frames = 16, Threads = 256 };
struct Counts {
    uint64_t insns, memory;
};
static struct Sample {
    uint64_t wall, cpu, insns, memory;
    uint32_t address;
} samples[Frames + 1];
static struct qemu_plugin_register *regs[Threads][3];
static struct qemu_plugin_scoreboard *scores;
static qemu_plugin_u64 instructions, memory;
static FILE *output;
static GByteArray *value;
static uint64_t entry, target;
static _Atomic uint64_t bias = UINT64_MAX;
static _Atomic unsigned owner;
static unsigned boundaries;
static bool count;

#ifdef BIRD_INTERPRET
#include "interpret.h"
#endif

static uint64_t now(clockid_t clock) {
    struct timespec ts;
    if (clock_gettime(clock, &ts))
        abort();
    return (uint64_t)ts.tv_sec * 1000000000 + ts.tv_nsec;
}

#ifdef BIRD_CALL_SITE
// A second plugin, site.so. Measure one direct call including its callees.
// The counter increment at the start of the caller TB includes the BL.
// Read after that increment and before the increment for the return site.
static uint64_t site;
static unsigned expected, calls;
static bool active;
static struct Sample start, sum;

static struct Sample sample(unsigned cpu) {
    if (count)
        return (struct Sample){.insns = qemu_plugin_u64_get(instructions, cpu),
                              .memory = qemu_plugin_u64_get(memory, cpu)};
    return (struct Sample){.cpu = now(CLOCK_THREAD_CPUTIME_ID), .wall = now(CLOCK_MONOTONIC)};
}

static void enter(unsigned cpu, void *unused) {
    if (!owner)
        return;
    if (cpu + 1 != owner || active)
        abort();
    if (boundaries >= 1 && boundaries <= Frames) {
        active = true;
        start = sample(cpu);
    }
}

static void leave(unsigned cpu, void *unused) {
    // Other branches can also reach the instruction following a BL.
    if (cpu + 1 != owner || !active)
        return;
    struct Sample end = sample(cpu);
    sum.insns += end.insns - start.insns;
    sum.memory += end.memory - start.memory;
    sum.cpu += end.cpu - start.cpu;
    sum.wall += end.wall - start.wall;
    active = false;
    ++calls;
}

static void watch(struct qemu_plugin_tb *tb, uint64_t offset) {
    if (offset == site + 4)
        qemu_plugin_register_vcpu_tb_exec_cb(tb, leave, QEMU_PLUGIN_CB_NO_REGS, NULL);
    struct qemu_plugin_insn *last = qemu_plugin_tb_get_insn(tb, qemu_plugin_tb_n_insns(tb) - 1);
    if (qemu_plugin_insn_vaddr(last) - bias == site) {
        uint32_t op;
        if (qemu_plugin_insn_data(last, &op, sizeof op) != 4 ||
            (GUINT32_FROM_LE(op) >> 26) != 0x25)  // A64 BL immediate
            abort();
        qemu_plugin_register_vcpu_insn_exec_cb(last, enter, QEMU_PLUGIN_CB_NO_REGS, NULL);
    }
}
#endif

static void init(qemu_plugin_id_t id, unsigned cpu) {
    if (cpu >= Threads)
        abort();
    GArray *list = qemu_plugin_get_registers();
    const char *names[] = {"x1", "x2", "x3"};
    for (unsigned i = 0; i < list->len; ++i) {
        qemu_plugin_reg_descriptor reg = g_array_index(list, qemu_plugin_reg_descriptor, i);
#ifdef BIRD_INTERPRET
        if (!strcmp(reg.name, "x30"))
            link_reg[cpu] = reg.handle;
#endif
        for (int r = 0; r < 3; ++r)
            if (!strcmp(names[r], reg.name))
                regs[cpu][r] = reg.handle;
    }
    g_array_free(list, TRUE);
}

static uint32_t argument(unsigned cpu, int r) {
    uint32_t word;
    g_byte_array_set_size(value, 0);
    if (!regs[cpu][r] || qemu_plugin_read_register(regs[cpu][r], value) != 8)
        abort();
    memcpy(&word, value->data, sizeof word);
    return GUINT32_FROM_LE(word);
}

static void swap(unsigned cpu, void *unused) {
    unsigned none = 0;
    if (!atomic_compare_exchange_strong(&owner, &none, cpu + 1) && none != cpu + 1)
        abort();
    // X0 is the MIPSState pointer. Ignore calls that turn the display off.
    uint32_t address = argument(cpu, 0);
    if (!address)
        return;
    if (boundaries > Frames || argument(cpu, 1) != 512 || argument(cpu, 2) != 3)
        abort();
    if ((boundaries && address == samples[boundaries-1].address) ||
        (boundaries >= 2 && address != samples[boundaries-2].address))
        abort();
    struct Sample *s = &samples[boundaries++];
#ifdef BIRD_CALL_SITE
    if (active || calls != (boundaries > 1 ? expected : 0))
        abort();
    calls = 0;
    *s = sum;
    s->address = address;
#else
    s->address = address;
    if (count) {
        s->insns = qemu_plugin_u64_get(instructions, cpu);
        s->memory = qemu_plugin_u64_get(memory, cpu);
    } else {
        s->cpu = now(CLOCK_THREAD_CPUTIME_ID);
        s->wall = now(CLOCK_MONOTONIC);
    }
#endif
}

static void translate(qemu_plugin_id_t id, struct qemu_plugin_tb *tb) {
    uint64_t pc = qemu_plugin_tb_vaddr(tb);
    if (bias == UINT64_MAX) {
        const char *symbol = qemu_plugin_insn_symbol(qemu_plugin_tb_get_insn(tb, 0));
        if (!symbol || strcmp(symbol, "_start"))
            return;
        uint64_t base = pc - entry;
        if (base & 4095)
            abort();
        bias = base;
    }
    if (pc - bias == target)
        qemu_plugin_register_vcpu_tb_exec_cb(tb, swap, QEMU_PLUGIN_CB_R_REGS, NULL);
#ifdef BIRD_CALL_SITE
    watch(tb, pc - bias);
#elif defined(BIRD_INTERPRET)
    if (pc - bias == trampoline)
        qemu_plugin_register_vcpu_tb_exec_cb(tb, interpret, QEMU_PLUGIN_CB_R_REGS, NULL);
#endif
    if (!count)
        return;
    uint64_t n = qemu_plugin_tb_n_insns(tb), mem = 0;
    for (size_t i = 0; i < n; ++i) {
        uint32_t op;
        if (qemu_plugin_insn_data(qemu_plugin_tb_get_insn(tb, i), &op, sizeof op) != 4)
            abort();
        mem += (GUINT32_FROM_LE(op) & 0x0a000000) == 0x08000000;
    }
    qemu_plugin_register_vcpu_tb_exec_inline_per_vcpu(tb, QEMU_PLUGIN_INLINE_ADD_U64, instructions, n);
    if (mem)
        qemu_plugin_register_vcpu_tb_exec_inline_per_vcpu(tb, QEMU_PLUGIN_INLINE_ADD_U64, memory, mem);
}

static void finish(qemu_plugin_id_t id, void *unused) {
    if (boundaries != Frames + 1)
        abort();
    fprintf(output, "picture,instructions,memory,cpu_ns,wall_ns\n");
    for (unsigned i = 1; i <= Frames; ++i) {
        struct Sample a = samples[i - 1], b = samples[i];
        if (count ? b.insns <= a.insns : (b.cpu <= a.cpu || b.wall <= a.wall))
            abort();
        fprintf(output, "%u,%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 "\n",
                i, b.insns - a.insns, b.memory - a.memory, b.cpu - a.cpu, b.wall - a.wall);
#ifdef BIRD_INTERPRET
        const uint64_t *v = forms[i - 1];
        fprintf(stderr, "BIRD_INTERPRET %u %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",
                i, v[Direct], v[Page], v[PageAdd], v[Other]);
#endif
    }
    if (fclose(output))
        abort();
    if (scores)
        qemu_plugin_scoreboard_free(scores);
    g_byte_array_free(value, TRUE);
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info,
                                           int argc, char **argv) {
#ifdef BIRD_CALL_SITE
    if (argc != 5 || sscanf(argv[3], "site=%" SCNx64 ":%u", &site, &expected) != 2 || !expected)
        return -1;
#elif defined(BIRD_INTERPRET)
    if (argc != 5 || strcmp(argv[2], "mode=count") ||
        sscanf(argv[3], "interpret=%" SCNx64, &trampoline) != 1 || !trampoline)
        return -1;
#else
    if (argc != 4)
        return -1;
#endif
    if (strcmp(info->target_name, "aarch64") || info->system_emulation ||
        sscanf(argv[0], "entry=%" SCNx64, &entry) != 1 ||
        sscanf(argv[1], "swap=%" SCNx64, &target) != 1 ||
        (strcmp(argv[2], "mode=count") && strcmp(argv[2], "mode=time")) || strncmp(argv[argc-1], "out=", 4))
        return -1;
    output = fopen(argv[argc-1] + 4, "wx");
    if (!output)
        return -1;
    count = !strcmp(argv[2], "mode=count");
    if (count) {
        scores = qemu_plugin_scoreboard_new(sizeof(struct Counts));
        instructions = qemu_plugin_scoreboard_u64_in_struct(scores, struct Counts, insns);
        memory = qemu_plugin_scoreboard_u64_in_struct(scores, struct Counts, memory);
    }
    value = g_byte_array_sized_new(8);
    qemu_plugin_register_vcpu_init_cb(id, init);
    qemu_plugin_register_vcpu_tb_trans_cb(id, translate);
    qemu_plugin_register_atexit_cb(id, finish, NULL);
    return 0;
}
