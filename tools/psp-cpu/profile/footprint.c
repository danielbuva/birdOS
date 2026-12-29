// SPDX-License-Identifier: GPL-2.0-or-later
// AArch64, QEMU 10 Linux user mode. Count executed paths in one JIT area.
// No addresses, opcodes or guest memory in the output.
#define _GNU_SOURCE
#include <qemu-plugin.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "probe.h"

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;

struct Block {
    uint64_t hits[2];
    uint64_t offset;
    unsigned region, count, direct, test, indirect, move;
    unsigned context, wide, relative, call;
    struct Block *next;
};
static _Atomic(struct Block *) blocks;
static _Atomic unsigned frame, owner, regions;
static struct Region { uint64_t start, limit; } ranges[8];
static int fixed;
static FILE *output;

static void mark(qemu_plugin_id_t id, unsigned cpu, int64_t nr, uint64_t magic,
                 uint64_t op, uint64_t a, uint64_t b, uint64_t c,
                 uint64_t unused1, uint64_t unused2, uint64_t unused3) {
    if (nr != 172 || magic != BIRD_MAGIC)
        return;
    if (op == 1) {
        // Range publication is serialized at JIT initialization.
        if (regions >= 8 || !(a < b && b < c))
            abort();
        ranges[regions] = fixed ? (struct Region){a, b} : (struct Region){b, c};
        ++regions;
    } else if (op == 2) {
        if (a > 16)
            abort();
        owner = cpu;
        frame = a;
    }
}

static void execute(unsigned cpu, void *data) {
    unsigned f = frame;
    // Only the emulation thread updates the counters.
    if (f && cpu == owner)
        ((struct Block *)data)->hits[f != 1]++;
}

static void translate(qemu_plugin_id_t id, struct qemu_plugin_tb *tb) {
    uint64_t pc = qemu_plugin_tb_vaddr(tb);
    unsigned r = 0, n = regions;
    while (r < n && (pc < ranges[r].start || pc >= ranges[r].limit))
        ++r;
    if (r == n)
        return;
    struct Block *block = calloc(1, sizeof(*block));
    if (!block)
        abort();
    block->region = r;
    // Preserve alignment relative to a 64-byte boundary.
    block->offset = pc - (ranges[r].start & ~UINT64_C(63));
    block->count = qemu_plugin_tb_n_insns(tb);
    for (unsigned i = 0; i < block->count; ++i) {
        struct qemu_plugin_insn *insn = qemu_plugin_tb_get_insn(tb, i);
        uint32_t op;
        if (qemu_plugin_insn_vaddr(insn) != pc + i * 4 ||
            qemu_plugin_insn_data(insn, &op, sizeof op) != 4)
            abort();
        op = GUINT32_FROM_LE(op);
        block->direct += (op & 0xfc000000) == 0x14000000;    // B
        block->test += (op & 0xfff8001f) == 0x36f80019;      // TBZ W25, #31
        block->indirect += (op & 0xfffffc1f) == 0xd61f0000;  // BR Xn
        block->move += (op & 0xffe0ffe0) == 0x2a0003e0;      // MOV Wd, Wm
        // X27 holds MIPSState. The argument slots below also have other
        // uses, so compare deltas while checking the call count separately.
        unsigned reg = op & 31;
        if (reg == 0 || reg == 1 || reg == 3) {
            block->context += (op & 0xffffffe0) == 0xaa1b03e0;  // MOV Xd, X27
            uint32_t kind = op & 0xff800000;
            block->wide += kind == 0xd2800000 || kind == 0xf2800000 || kind == 0x92800000;
            block->relative += (op & 0x1f000000) == 0x10000000; // ADR or ADRP
        }
        block->call += (op & 0xfc000000) == 0x94000000 || (op & 0xfffffc1f) == 0xd63f0000;
    }
    block->next = atomic_load(&blocks);
    while (!atomic_compare_exchange_weak(&blocks, &block->next, block)) {}
    qemu_plugin_register_vcpu_tb_exec_cb(tb, execute, QEMU_PLUGIN_CB_NO_REGS, block);
}

static void finish(qemu_plugin_id_t id, void *data) {
    fprintf(output, "%s,offset,count,first,later,b,tbz,br,mov,context,wide,relative,call\n",
            fixed ? "fixed" : "region");
    struct Block *block = blocks;
    while (block) {
        if (block->hits[0] || block->hits[1])
            fprintf(output, "%u,%lu,%u,%lu,%lu,%u,%u,%u,%u,%u,%u,%u,%u\n", block->region, block->offset,
                    block->count, block->hits[0], block->hits[1], block->direct, block->test,
                    block->indirect, block->move, block->context, block->wide, block->relative, block->call);
        struct Block *next = block->next;
        free(block);
        block = next;
    }
    if (fclose(output))
        abort();
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info,
                                           int argc, char **argv) {
    if (argc == 2 && !strcmp(argv[0], "area=fixed")) {
        fixed = 1;
        --argc;
        ++argv;
    }
    if (argc != 1 || strcmp(info->target_name, "aarch64") || info->system_emulation ||
        strncmp(argv[0], "out=", 4))
        return -1;
    output = fopen(argv[0] + 4, "wx");
    if (!output)
        return -1;
    qemu_plugin_register_vcpu_tb_trans_cb(id, translate);
    qemu_plugin_register_vcpu_syscall_cb(id, mark);
    qemu_plugin_register_atexit_cb(id, finish, NULL);
    return 0;
}
