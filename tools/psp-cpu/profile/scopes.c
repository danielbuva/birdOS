// SPDX-License-Identifier: GPL-2.0-or-later
// QEMU 10, unmodified AArch64 executable. Follow calls from the display
// thread only. Count children inside each parent, including tail calls.
#define _GNU_SOURCE
#include <qemu-plugin.h>
#include <inttypes.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;
enum { Frames = 16, Threads = 256, MaxRules = 128, MaxDepth = 32 };
enum { None, Swap, Hash, VS, FS, State, Load, Palette, Texture, Scan, Transform, Run, Transfer, Flush,
       Tag, Notify, Pending, Mark, Heads, Parts };
static const char *labels[] = {
    "other", "swap", "xxh3", "vs", "fs", "state", "load", "palette", "texture", "scan", "transform", "run",
    "transfer", "flush", "tag", "notify", "pending", "mark", "heads",
};
static struct Rule {
    uint64_t pc;
    unsigned part;
} rules[MaxRules];
static unsigned nrules, picture, depth;
static uint64_t entry, limit;
static _Atomic uint64_t bias = UINT64_MAX;
static _Atomic unsigned owner;
static struct qemu_plugin_register *link_reg[Threads], *arg_reg[Threads];
static GByteArray *value;
static struct qemu_plugin_scoreboard *scores;
static qemu_plugin_u64 insns, memory;
static FILE *out;

struct Stats {
    uint64_t n, m, ns, calls, bytes;
};
static struct Stats totals[Frames + 1][Parts][Parts];
static struct Frame {
    uint64_t stop;
    unsigned part, parent;
    struct Stats begin;
} stack[MaxDepth];

static void init(qemu_plugin_id_t id, unsigned cpu) {
    if (cpu >= Threads)
        abort();
    GArray *regs = qemu_plugin_get_registers();
    for (unsigned i = 0; i < regs->len; ++i) {
        qemu_plugin_reg_descriptor r = g_array_index(regs, qemu_plugin_reg_descriptor, i);
        if (!strcmp(r.name, "x30"))
            link_reg[cpu] = r.handle;
        if (!strcmp(r.name, "x1"))
            arg_reg[cpu] = r.handle;
    }
    g_array_free(regs, TRUE);
}

static uint64_t read_reg(struct qemu_plugin_register *r) {
    uint64_t x;
    g_byte_array_set_size(value, 0);
    if (!r || qemu_plugin_read_register(r, value) != 8)
        abort();
    memcpy(&x, value->data, 8);
    return GUINT64_FROM_LE(x);
}

static struct Stats sample(unsigned cpu) {
    struct timespec ts;
    if (clock_gettime(CLOCK_THREAD_CPUTIME_ID, &ts))
        abort();
    return (struct Stats){qemu_plugin_u64_get(insns, cpu), qemu_plugin_u64_get(memory, cpu),
                          (uint64_t)ts.tv_sec * 1000000000 + ts.tv_nsec, 0, 0};
}

static void visit(unsigned cpu, void *data) {
    uint64_t pc = (uintptr_t)data & UINT32_MAX;
    unsigned part = (uintptr_t)data >> 32;
    if (part == Swap) {
        unsigned none = 0;
        if (!atomic_compare_exchange_strong(&owner, &none, cpu + 1) && none != cpu + 1)
            abort();
        if (read_reg(arg_reg[cpu])) {
            if (depth || ++picture > Frames + 1)
                abort();
        }
        return;
    }
    if (owner != cpu + 1 || !picture || picture > Frames)
        return;
    while (depth && pc == stack[depth - 1].stop) {
        const struct Frame *f = &stack[--depth];
        struct Stats end = sample(cpu);
        struct Stats *sum = &totals[picture][f->part][f->parent];
        sum->n += end.n - f->begin.n;
        sum->m += end.m - f->begin.m;
        sum->ns += end.ns - f->begin.ns;
        sum->bytes += f->begin.bytes;
        ++sum->calls;
    }
    if (part) {
        uint64_t link = read_reg(link_reg[cpu]) - bias;
        if (link >= limit || depth == MaxDepth)
            abort();
        struct Frame *f = &stack[depth];
        f->parent = depth ? stack[depth - 1].part : None;
        f->part = part;
        f->stop = link;
        f->begin = sample(cpu);
        if (part == Hash)
            f->begin.bytes = read_reg(arg_reg[cpu]);
        ++depth;
    }
}

static void translate(qemu_plugin_id_t id, struct qemu_plugin_tb *tb) {
    uint64_t pc = qemu_plugin_tb_vaddr(tb);
    if (bias == UINT64_MAX) {
        const char *name = qemu_plugin_insn_symbol(qemu_plugin_tb_get_insn(tb, 0));
        if (!name || strcmp(name, "_start"))
            return;
        if ((pc - entry) & 4095)
            abort();
        bias = pc - entry;
    }
    uint64_t offset = pc - bias;
    if (offset < limit) {
        unsigned tag = None;
        for (unsigned i = 0; i < nrules; ++i) {
            if (offset == rules[i].pc) {
                tag = rules[i].part;
                break;
            }
        }
        uintptr_t data = offset | ((uintptr_t)tag << 32);
        qemu_plugin_register_vcpu_tb_exec_cb(tb, visit, tag ? QEMU_PLUGIN_CB_R_REGS : QEMU_PLUGIN_CB_NO_REGS,
                                            (void *)data);
    }
    uint64_t n = qemu_plugin_tb_n_insns(tb), mem = 0;
    for (size_t i = 0; i < n; ++i) {
        uint32_t op;
        if (qemu_plugin_insn_data(qemu_plugin_tb_get_insn(tb, i), &op, sizeof op) != 4)
            abort();
        mem += (GUINT32_FROM_LE(op) & 0x0a000000) == 0x08000000;
    }
    qemu_plugin_register_vcpu_tb_exec_inline_per_vcpu(tb, QEMU_PLUGIN_INLINE_ADD_U64, insns, n);
    if (mem)
        qemu_plugin_register_vcpu_tb_exec_inline_per_vcpu(tb, QEMU_PLUGIN_INLINE_ADD_U64, memory, mem);
}

static void finish(qemu_plugin_id_t id, void *unused) {
    if (picture != Frames + 1 || depth)
        abort();
    fprintf(out, "picture,part,parent,calls,bytes,instructions,memory,cpu_ns\n");
    for (unsigned i = 1; i <= Frames; ++i)
        for (unsigned j = Hash; j < Parts; ++j)
            for (unsigned k = 0; k < Parts; ++k) {
                struct Stats s = totals[i][j][k];
                if (s.calls)
                    fprintf(out, "%u,%s,%s,%lu,%lu,%lu,%lu,%lu\n", i, labels[j], labels[k],
                            s.calls, s.bytes, s.n, s.m, s.ns);
            }
    if (fclose(out))
        abort();
    g_byte_array_free(value, TRUE);
    qemu_plugin_scoreboard_free(scores);
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info,
                                           int argc, char **argv) {
    if (info->system_emulation || strcmp(info->target_name, "aarch64") || argc < 5 || argc > 3 + MaxRules ||
        sscanf(argv[0], "entry=%" SCNx64, &entry) != 1 || sscanf(argv[1], "limit=%" SCNx64, &limit) != 1 ||
        limit > UINT32_MAX || strncmp(argv[argc - 1], "out=", 4))
        return -1;
    for (int i = 2; i < argc - 1; ++i) {
        char key[32];
        uint64_t pc;
        if (sscanf(argv[i], "%31[^=]=%" SCNx64, key, &pc) != 2 || pc >= limit)
            return -1;
        unsigned part = 1;
        while (part < Parts && strcmp(key, labels[part]))
            ++part;
        if (part == Parts)
            return -1;
        rules[nrules++] = (struct Rule){pc, part};
    }
    out = fopen(argv[argc - 1] + 4, "wx");
    if (!out)
        return -1;
    value = g_byte_array_new();
    scores = qemu_plugin_scoreboard_new(sizeof(struct Stats));
    insns = qemu_plugin_scoreboard_u64_in_struct(scores, struct Stats, n);
    memory = qemu_plugin_scoreboard_u64_in_struct(scores, struct Stats, m);
    qemu_plugin_register_vcpu_init_cb(id, init);
    qemu_plugin_register_vcpu_tb_trans_cb(id, translate);
    qemu_plugin_register_atexit_cb(id, finish, NULL);
    return 0;
}
