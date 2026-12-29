// SPDX-License-Identifier: GPL-2.0-or-later
// Count paths through dynamically translated AArch64 blocks, QEMU 10 user mode.
// Only totals leave this process. Do not report PCs, opcodes or register values.
#include <qemu-plugin.h>
#include <inttypes.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "probe.h"

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;
enum { Frames = 16, MaxRanges = 8 };
static _Atomic unsigned nranges, owner, frame;
static unsigned pictures;
static struct Range { uint64_t fixed, start, end; } ranges[MaxRanges];
static FILE *out;

enum { Direct, Time, Hit, Indirect, Other };
struct Block {
    uint64_t pc, last, target, entry;
    unsigned kind, length, words;
    unsigned cbz16, to_fixed;
    struct Block *next;
    uint8_t regs[];
};
static _Atomic(struct Block *) blocks;
static const struct Block *previous;

struct Stats {
    uint64_t insns, jumps, checks, near, middle, far, returns;
    uint64_t time[3], hit[3];
    uint64_t fixed, stub;
    uint64_t words[64];
};
static struct Stats stats[Frames];

static void mark(qemu_plugin_id_t id, unsigned cpu, int64_t nr, uint64_t magic,
                 uint64_t op, uint64_t a, uint64_t b, uint64_t c,
                 uint64_t unused1, uint64_t unused2, uint64_t unused3) {
    if (nr != 172 || magic != BIRD_MAGIC)
        return;
    if (op == 1) {
        if (nranges >= MaxRanges || !(a < b && b < c))
            abort();
        ranges[nranges] = (struct Range){a, b, c};
        ++nranges;
    } else if (op == 2) {
        if (!owner)
            owner = cpu + 1;
        if (owner != cpu + 1 || (!!frame == !!a) || a > Frames || (a && a != pictures + 1))
            abort();
        pictures += !!a;
        previous = NULL;
        frame = a;
    }
}

static void visit(unsigned cpu, void *data) {
    unsigned f = frame;
    if (!f || owner != cpu + 1)
        return;
    struct Stats *s = stats + f - 1;
    const struct Block *b = data, *p = previous;
    previous = b->length ? b : NULL;
    s->insns += b->length;
    for (unsigned i = 0; i < b->words; ++i)
        ++s->words[b->regs[i]];
    s->jumps += b->kind == Direct;
    s->returns += b->kind == Indirect;
    if (b->kind == Time)
        ++s->time[0];
    if (b->kind == Hit)
        ++s->hit[0];
    if (!p)
        return;
    // A linked B followed by the target's downcount check.
    // Reach is measured from the original B to the *normal* entry.
    if (p->kind == Direct && p->target == b->pc && b->entry) {
        int64_t delta = (int64_t)b->entry - (int64_t)p->last;
        ++s->checks;
        if (-32768 <= delta && delta < 32768)
            ++s->near;
        else if (-1048576 <= delta && delta < 1048576)
            ++s->middle;
        else
            ++s->far;
    }
    if ((p->kind == Time || p->kind == Hit) && p->target != p->last + 4) {
        uint64_t *outcomes = p->kind == Time ? s->time : s->hit;
        if (b->pc == p->target) {
            ++outcomes[1];
            // CBZ W16 directly into fixed code, or over ADD and BR
            // into a single B to fixed code. Count executed edges only.
            if (p->cbz16 && !b->length)
                ++s->fixed;
            if (p->cbz16 && b->pc == p->last + 12 && b->length == 1 && b->to_fixed)
                ++s->stub;
        } else if (b->pc == p->last + 4)
            ++outcomes[2];
    }
}

static uint64_t dest(uint64_t pc, uint32_t bits, unsigned width) {
    int64_t sign = INT64_C(1) << (width - 1);
    int64_t offset = (bits & (2 * sign - 1)) ^ sign;
    return pc + 4 * (offset - sign);
}

static void translate(qemu_plugin_id_t id, struct qemu_plugin_tb *tb) {
    uint64_t pc = qemu_plugin_tb_vaddr(tb);
    unsigned r = 0, n = nranges;
    while (r < n && (pc < ranges[r].fixed || pc >= ranges[r].end))
        ++r;
    if (r == n)
        return;
    size_t len = qemu_plugin_tb_n_insns(tb);
    struct Block *b = g_malloc0(sizeof(*b) + 2 * len);
    b->pc = pc;
    // A branch out to a fixed helper has a known destination too.
    // Track that edge, leaving the helper out of the block/word counts.
    b->length = pc >= ranges[r].start ? len : 0;
    b->last = pc + 4 * (len - 1);
    uint32_t op = 0;
    for (unsigned i = 0; i < b->length; ++i) {
        struct qemu_plugin_insn *insn = qemu_plugin_tb_get_insn(tb, i);
        if (qemu_plugin_insn_vaddr(insn) != pc + 4 * i || qemu_plugin_insn_data(insn, &op, 4) != 4)
            abort();
        op = GUINT32_FROM_LE(op);
        if (!i && (op & 0xfff8001f) == 0x36f80019)  // TBZ W25, #31
            b->entry = dest(pc, op >> 5, 14);
        if (!i && (op & 0xfff8001f) == 0x37f80019)  // TBNZ W25, #31
            b->entry = pc + 4;

        // MIPSState::r starts at X27. Record *words*, counting each side
        // of LDP/STP separately. Slots 0..31 are loads, 32..63 stores.
        unsigned bank = op & (1u << 22) ? 0 : 32;
        if ((op & 0xff8003e0) == 0xb9000360) {  // LDR/STR Wt,[X27,#imm12*4]
            unsigned reg = (op >> 10) & 4095;
            if (reg < 32)
                b->regs[b->words++] = bank + reg;
        } else if ((op & 0xff8003e0) == 0x29000360) {  // LDP/STP Wt,Wt2,[X27,#imm7*4]
            int reg = (int)(((op >> 15) & 127) ^ 64) - 64;
            for (int j = reg; j <= reg + 1; ++j)
                if (0 <= j && j < 32)
                    b->regs[b->words++] = bank + j;
        }
    }
    b->kind = Other;
    if ((op & 0xfc000000) == 0x14000000) {
        b->kind = Direct;
        b->target = dest(b->last, op, 26);
        b->to_fixed = b->target >= ranges[r].fixed && b->target < ranges[r].start;
    } else if ((op & 0xfef8001f) == 0x36f80019) {  // TBZ/TBNZ W25, #31
        b->kind = Time;
        b->target = dest(b->last, op >> 5, 14);
    } else if ((op & 0xfe00001f) == 0x34000010) {  // CBZ/CBNZ W16
        b->kind = Hit;
        b->target = dest(b->last, op >> 5, 19);
        b->cbz16 = (op & (1u << 24)) == 0;
    } else if (op == 0xd61f0200) {  // BR X16
        b->kind = Indirect;
    }
    b->next = atomic_load(&blocks);
    while (!atomic_compare_exchange_weak(&blocks, &b->next, b)) {}
    qemu_plugin_register_vcpu_tb_exec_cb(tb, visit, QEMU_PLUGIN_CB_NO_REGS, b);
}

static void finish(qemu_plugin_id_t id, void *unused) {
    if (frame || pictures != Frames)
        abort();
    fprintf(out, "picture,insns,b,checked,near,middle,far,br16,t25,t25_jump,t25_next,c16,c16_jump,c16_next,c16_fixed,c16_stub");
    for (unsigned j = 0; j < 64; ++j)
        fprintf(out, ",%s%u", j < 32 ? "load" : "store", j % 32);
    for (unsigned i = 0; i < Frames; ++i) {
        const struct Stats *s = stats + i;
        fprintf(out, "\n%u,%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64
                     ",%" PRIu64, i + 1, s->insns, s->jumps, s->checks, s->near, s->middle, s->far, s->returns);
        for (unsigned j = 0; j < 3; ++j)
            fprintf(out, ",%" PRIu64, s->time[j]);
        for (unsigned j = 0; j < 3; ++j)
            fprintf(out, ",%" PRIu64, s->hit[j]);
        fprintf(out, ",%" PRIu64 ",%" PRIu64, s->fixed, s->stub);
        for (unsigned j = 0; j < 64; ++j)
            fprintf(out, ",%" PRIu64, s->words[j]);
    }
    fprintf(out, "\n");
    if (fclose(out))
        abort();
    for (struct Block *b = blocks, *next; b; b = next) {
        next = b->next;
        g_free(b);
    }
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info,
                                           int argc, char **argv) {
    if (argc != 1 || strncmp(argv[0], "out=", 4) || info->system_emulation || strcmp(info->target_name, "aarch64"))
        return -1;
    out = fopen(argv[0] + 4, "wx");
    if (!out)
        return -1;
    qemu_plugin_register_vcpu_tb_trans_cb(id, translate);
    qemu_plugin_register_vcpu_syscall_cb(id, mark);
    qemu_plugin_register_atexit_cb(id, finish, NULL);
    return 0;
}
