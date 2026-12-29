// SPDX-License-Identifier: GPL-2.0-or-later
// Direct calls and tail calls to the main executable's AArch64 PLT.
// Capture byte counts, never pointers or the contents of a copy.
#include <qemu-plugin.h>
#include <inttypes.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "probe.h"

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;
enum { Frames = 16, Threads = 256 };
static struct qemu_plugin_register *size_reg[Threads];
static GByteArray *value;
static FILE *output;
static uint64_t plt[2], entry;
static _Atomic uint64_t load_bias = UINT64_MAX;
static _Atomic unsigned owner;
static unsigned frame, pictures;
static GHashTable *sites;
struct Stats {
    uint64_t count, bytes, largest;
};

static void init(qemu_plugin_id_t id, unsigned cpu) {
    if (cpu >= Threads)
        abort();
    GArray *regs = qemu_plugin_get_registers();
    for (unsigned i = 0; i < regs->len; ++i) {
        qemu_plugin_reg_descriptor reg = g_array_index(regs, qemu_plugin_reg_descriptor, i);
        if (!strcmp(reg.name, "x2"))
            size_reg[cpu] = reg.handle;
    }
    g_array_free(regs, TRUE);
    if (!size_reg[cpu])
        abort();
}

static void boundary(qemu_plugin_id_t id, unsigned cpu, int64_t nr, uint64_t magic,
                     uint64_t op, uint64_t picture, uint64_t b, uint64_t c,
                     uint64_t unused1, uint64_t unused2, uint64_t unused3) {
    if (nr != 172 || magic != BIRD_MAGIC || op != 2)
        return;
    // Only the thread marking swaps accesses the counters, even on GLES.
    if (!owner)
        owner = cpu + 1;
    if (owner != cpu + 1 || picture > Frames || (picture && picture != pictures + 1) ||
        !!frame == !!picture)
        abort();
    pictures += !!picture;
    frame = picture;
}

static void copy(unsigned cpu, void *site) {
    if (owner != cpu + 1 || !frame)
        return;
    g_byte_array_set_size(value, 0);
    if (qemu_plugin_read_register(size_reg[cpu], value) != 8)
        abort();
    uint64_t bytes;
    memcpy(&bytes, value->data, sizeof bytes);
    struct Stats *all = g_hash_table_lookup(sites, site);
    if (!all) {
        all = g_new0(struct Stats, Frames);
        g_hash_table_insert(sites, site, all);
    }
    struct Stats *s = &all[frame - 1];
    ++s->count;
    s->bytes += GUINT64_FROM_LE(bytes);
    s->largest = MAX(s->largest, GUINT64_FROM_LE(bytes));
}

static void translate(qemu_plugin_id_t id, struct qemu_plugin_tb *tb) {
    // QEMU 10 Linux user mode lacks qemu_plugin_start_code. Recover the
    // relocation from the unstripped executable's entry point instead.
    if (load_bias == UINT64_MAX) {
        const char *symbol = qemu_plugin_insn_symbol(qemu_plugin_tb_get_insn(tb, 0));
        if (!symbol || strcmp(symbol, "_start"))
            return;
        uint64_t bias = qemu_plugin_tb_vaddr(tb) - entry;
        if (bias & 4095)
            abort();
        load_bias = bias;
    }
    // A direct B or BL ends the translation block.
    struct qemu_plugin_insn *last = qemu_plugin_tb_get_insn(tb, qemu_plugin_tb_n_insns(tb) - 1);
    uint64_t pc = qemu_plugin_insn_vaddr(last);
    uint64_t base = load_bias;
    uint32_t op;
    if (qemu_plugin_insn_data(last, &op, sizeof op) != 4)
        abort();
    op = GUINT32_FROM_LE(op);
    if ((op & 0x7c000000) != 0x14000000)
        return;
    int64_t imm = (op & 0x03ffffff) ^ 0x02000000;
    uint64_t target = pc - base + (imm - 0x02000000) * 4;
    for (unsigned kind = 0; kind < 2; ++kind) {
        if (target == plt[kind]) {
            void *site = (void *)(uintptr_t)((pc - base) | kind);
            qemu_plugin_register_vcpu_insn_exec_cb(last, copy, QEMU_PLUGIN_CB_R_REGS, site);
        }
    }
}

static void finish(qemu_plugin_id_t id, void *unused) {
    if (frame || pictures != Frames || !g_hash_table_size(sites))
        abort();
    fprintf(output, "picture,site,function,calls,bytes,largest\n");
    GHashTableIter it;
    gpointer site, data;
    g_hash_table_iter_init(&it, sites);
    while (g_hash_table_iter_next(&it, &site, &data)) {
        uintptr_t pc = (uintptr_t)site;
        for (unsigned i = 0; i < Frames; ++i) {
            struct Stats s = ((struct Stats *)data)[i];
            if (s.count)
                fprintf(output, "%u,%" PRIxPTR ",%s,%" PRIu64 ",%" PRIu64 ",%" PRIu64 "\n",
                        i + 1, pc & ~(uintptr_t)1, pc & 1 ? "memmove" : "memcpy",
                        s.count, s.bytes, s.largest);
        }
    }
    if (fclose(output))
        abort();
    g_byte_array_free(value, TRUE);
    g_hash_table_destroy(sites);
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info,
                                           int argc, char **argv) {
    if (argc != 4 || strcmp(info->target_name, "aarch64") || info->system_emulation ||
        sscanf(argv[0], "memcpy=%" SCNx64, &plt[0]) != 1 ||
        sscanf(argv[1], "memmove=%" SCNx64, &plt[1]) != 1 ||
        sscanf(argv[2], "entry=%" SCNx64, &entry) != 1 ||
        plt[0] == plt[1] || strncmp(argv[3], "out=", 4))
        return -1;
    output = fopen(argv[3] + 4, "wx");
    if (!output)
        return -1;
    value = g_byte_array_sized_new(8);
    sites = g_hash_table_new_full(g_direct_hash, g_direct_equal, NULL, g_free);
    qemu_plugin_register_vcpu_init_cb(id, init);
    qemu_plugin_register_vcpu_tb_trans_cb(id, translate);
    qemu_plugin_register_vcpu_syscall_cb(id, boundary);
    qemu_plugin_register_atexit_cb(id, finish, NULL);
    return 0;
}
