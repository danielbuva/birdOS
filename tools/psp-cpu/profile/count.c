// SPDX-License-Identifier: GPL-2.0-or-later
// QEMU 10 Linux user plugin. One process per load. No global hot-path lock.
#define _GNU_SOURCE
#include <qemu-plugin.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include "probe.h"

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;

static const char *const names[BirdParts] = {
    "other", "block", "fixed", "compile", "vertex", "skin", "transform",
    "draw", "state", "mix", "render", "dot", "multi",
    "texture", "palette", "sas", "voice", "syscall",
    "interpret", "quad", "ir", "kernel_load", "kernel_store",
    "bounds", "software", "project", "clip", "flush", "submit",
    "texhash", "cluthash", "depth", "vag",
    "empty", "through", "simple", "flat", "clipped", "fallback",
};
enum { Frames = 16, Threads = 256 };
typedef struct {
    uint64_t insns, memory, ns, entries;
} Bucket;
typedef struct {
    Bucket bucket[Frames + 1][BirdParts];
    unsigned stack[32], depth, last_part, last_frame;
    uint64_t last_time;
    int tid;
} Thread;
static Thread threads[Threads];
static _Atomic unsigned frame, owner;
// The main CPU and Media Engine each install a JIT. Publish both ranges.
// A load runs in one process, and registers its regions serially at startup.
static struct Region {
    uint64_t base, start, limit, dot, multi;
} jit[8];
static _Atomic unsigned regions;
static FILE *output;

static uint64_t cpu_time(void) {
    struct timespec ts;
    if (clock_gettime(CLOCK_THREAD_CPUTIME_ID, &ts))
        abort();
    return (uint64_t)ts.tv_sec * 1000000000 + ts.tv_nsec;
}

static Thread *local(unsigned cpu) {
    if (cpu >= Threads)
        abort();
    Thread *t = &threads[cpu];
    if (!t->tid)
        t->tid = gettid();
    return t;
}

// Attribute elapsed thread CPU at scope changes, never elapsed wall time
// across a blocking wait. QEMU translation and instrumentation cost is in
// these times. Use the independent, plugin-free run for picture timings.
static void change(Thread *t, unsigned f, unsigned part) {
    if (f != t->last_frame || part != t->last_part) {
        uint64_t now = cpu_time();
        if (t->last_frame)
            t->bucket[t->last_frame][t->last_part].ns += now - t->last_time;
        t->last_time = now;
        t->last_frame = f;
        t->last_part = part;
    }
}

static void segment(unsigned cpu, void *opaque) {
    uintptr_t data = (uintptr_t)opaque;
    Thread *t = local(cpu);
    unsigned f = atomic_load_explicit(&frame, memory_order_relaxed);
    unsigned tag = data >> 32 & 255;
    if (tag == BIRD_END) {
        if (!t->depth)
            abort();
        --t->depth;
    } else if (tag >= 128) {
        tag -= 128;
        if (tag < BirdEmpty || tag >= BirdParts)
            abort();
        if (f)
            t->bucket[f][tag].entries++;
    } else if (tag) {
        if (tag >= BirdParts || t->depth >= 31)
            abort();
        t->stack[++t->depth] = tag;
        if (f)
            t->bucket[f][tag].entries++;
    }
    unsigned part = data >> 40;
    if (!part)
        part = t->stack[t->depth];
    change(t, f, part);
    if (f) {
        Bucket *b = &t->bucket[f][part];
        b->insns += data & 65535;
        b->memory += data >> 16 & 65535;
    }
}

static void attach(struct qemu_plugin_insn *first, unsigned n, unsigned mem,
                   unsigned tag, unsigned part) {
    uintptr_t data = n | ((uintptr_t)mem << 16) | ((uintptr_t)tag << 32) | ((uintptr_t)part << 40);
    qemu_plugin_register_vcpu_insn_exec_cb(first, segment, QEMU_PLUGIN_CB_NO_REGS, (void *)data);
}

static void translate(qemu_plugin_id_t id, struct qemu_plugin_tb *tb) {
    uint64_t pc = qemu_plugin_tb_vaddr(tb);
    unsigned part = BirdOther;
    unsigned count = atomic_load(&regions);
    for (unsigned i = 0; i < count; ++i) {
        const struct Region *r = &jit[i];
        if (pc >= r->base && pc < r->limit) {
            part = pc >= r->start ? BirdBlock : pc >= r->multi ? BirdMulti :
                   pc >= r->dot ? BirdDot : BirdFixed;
            break;
        }
    }
    struct qemu_plugin_insn *first = NULL;
    unsigned n = 0, mem = 0, tag = 0;
    for (size_t i = 0; i < qemu_plugin_tb_n_insns(tb); ++i) {
        struct qemu_plugin_insn *insn = qemu_plugin_tb_get_insn(tb, i);
        uint32_t op;
        if (qemu_plugin_insn_data(insn, &op, sizeof op) != 4)
            abort();
        if ((op & 0xffffe01f) == (0xd280001fU | (BIRD_TAG << 5))) {
            if (first)
                attach(first, n, mem, tag, part);
            first = insn;
            n = mem = 0;
            tag = op >> 5 & 255;
        } else {
            if (!first)
                first = insn;
            ++n;
            // A64 load/store major encoding, including pairs and prefetch.
            mem += (op & 0x0a000000) == 0x08000000;
        }
    }
    if (first)
        attach(first, n, mem, tag, part);
}

static void mark(qemu_plugin_id_t id, unsigned cpu, int64_t nr, uint64_t magic,
                 uint64_t op, uint64_t a, uint64_t b, uint64_t c,
                 uint64_t unused1, uint64_t unused2, uint64_t unused3) {
    if (nr != 172 || magic != BIRD_MAGIC)  // AArch64 Linux getpid
        return;
    if (op == 1) {
        if (regions >= 8 || !(a < b && b < c))
            abort();
        jit[regions] = (struct Region){.base = a, .start = b, .limit = c};
    } else if (op == 3) {
        if (regions >= 8 || !(jit[regions].base < a && a < b && b < jit[regions].start))
            abort();
        jit[regions].dot = a;
        jit[regions].multi = b;
        ++regions;
    } else if (op == 2) {
        if (a > Frames)
            abort();
        owner = cpu;
        frame = a;
        change(local(cpu), a, BirdOther);
    }
}

static void finish(qemu_plugin_id_t id, void *data) {
    fprintf(output, "picture,thread,tid,emu,part,insns,mem_ops,cpu_ns,calls\n");
    for (unsigned f = 1; f <= Frames; ++f)
        for (unsigned cpu = 0; cpu < Threads; ++cpu)
            for (unsigned p = 0; p < BirdParts; ++p) {
                Bucket b = threads[cpu].bucket[f][p];
                if (b.insns || b.entries)
                    fprintf(output, "%u,%u,%d,%u,%s,%lu,%lu,%lu,%lu\n", f, cpu,
                            threads[cpu].tid, cpu == owner, names[p], b.insns, b.memory, b.ns, b.entries);
            }
    if (fclose(output))
        abort();
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info,
                                           int argc, char **argv) {
    if (argc != 1 || strcmp(info->target_name, "aarch64") || info->system_emulation)
        return -1;
    if (strncmp(argv[0], "out=", 4))
        return -1;
    output = fopen(argv[0] + 4, "wx");
    if (!output)
        return -1;
    qemu_plugin_register_vcpu_tb_trans_cb(id, translate);
    qemu_plugin_register_vcpu_syscall_cb(id, mark);
    qemu_plugin_register_atexit_cb(id, finish, NULL);
    return 0;
}
