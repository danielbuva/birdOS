// SPDX-License-Identifier: GPL-2.0-or-later
// QEMU 10, AArch64 Linux. Count leaf libc transfers at the actual entry,
// including indirect calls and shared-library callers. Record neither
// data pointers nor copy contents. Keep the renderer separate at all times.
#include <qemu-plugin.h>
#include <inttypes.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "probe.h"

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;
enum { Frames = 16, Threads = 256, Large = 16384 };
struct Image { uint64_t start, end, base; };
static struct Image main_text, libc_text;
static uint64_t targets[3];
static _Atomic unsigned ready, owner, frame;
static unsigned pictures;
static FILE *out;

struct Stats {
    uint64_t calls, bytes, largest, large_calls, large_bytes, insns;
};
static struct Cpu {
    struct qemu_plugin_register *lr, *size;
    GByteArray *value;
    GHashTable *sites;
    struct Stats *active;
    uint64_t link;
    int render;
} cpus[Threads];
struct Block {
    uint64_t pc;
    unsigned count, ret;
    struct Block *next;
};
static _Atomic(struct Block *) blocks;

static int contains(struct Image image, uint64_t pc) {
    return image.start <= pc && pc < image.end;
}

static void init(qemu_plugin_id_t id, unsigned cpu) {
    if (cpu >= Threads)
        abort();
    struct Cpu *c = &cpus[cpu];
    GArray *regs = qemu_plugin_get_registers();
    for (unsigned i = 0; i < regs->len; ++i) {
        qemu_plugin_reg_descriptor reg = g_array_index(regs, qemu_plugin_reg_descriptor, i);
        if (!strcmp(reg.name, "x30"))
            c->lr = reg.handle;
        if (!strcmp(reg.name, "x2"))
            c->size = reg.handle;
    }
    g_array_free(regs, TRUE);
    if (!c->lr || !c->size)
        abort();
    if (!c->value) {
        c->value = g_byte_array_sized_new(8);
        c->sites = g_hash_table_new_full(g_direct_hash, g_direct_equal, NULL, g_free);
    }
}

static void boundary(qemu_plugin_id_t id, unsigned cpu, int64_t nr, uint64_t magic,
                     uint64_t op, uint64_t a, uint64_t b, uint64_t c,
                     uint64_t unused1, uint64_t unused2, uint64_t unused3) {
    if (nr != 172 || magic != BIRD_MAGIC)
        return;
    if (op == 4 || op == 5) {
        struct Image *image = op == 4 ? &main_text : &libc_text;
        if (ready || image->end || a >= b || a < c)
            abort();
        *image = (struct Image){a, b, c};
    } else if (op == 6) {
        if (ready || !main_text.end || !contains(libc_text, a) ||
            !contains(libc_text, b) || !contains(libc_text, c) || a == c || b == c)
            abort();
        targets[0] = a;
        targets[1] = b;
        targets[2] = c;
        ready = 1;
    } else if (op == 2) {
        if (!owner)
            owner = cpu + 1;
        if (!ready || owner != cpu + 1 || cpus[cpu].active || a > Frames ||
            (!!frame == !!a) || (a && a != pictures + 1))
            abort();
        pictures += !!a;
        frame = a;
    }
}

static void render(unsigned cpu, void *unused) {
    cpus[cpu].render = 1;
}

static uint64_t read_reg(struct Cpu *c, struct qemu_plugin_register *reg) {
    uint64_t x;
    g_byte_array_set_size(c->value, 0);
    if (qemu_plugin_read_register(reg, c->value) != 8)
        abort();
    memcpy(&x, c->value->data, 8);
    return GUINT64_FROM_LE(x);
}

static void visit(unsigned cpu, void *data) {
    struct Cpu *c = &cpus[cpu];
    const struct Block *block = data;
    if (!ready || !contains(libc_text, block->pc))
        return;
    if (!c->active) {
        unsigned pic = frame;
        if (!pic || (owner != cpu + 1 && !c->render))
            return;
        unsigned mask = 0;
        for (unsigned i = 0; i < 3; ++i)
            if (block->pc == targets[i])
                mask |= 1u << i;
        if (!mask)
            return;
        c->link = read_reg(c, c->lr);
        uint64_t n = read_reg(c, c->size);
        // X30 points after BL/BLR. Tail branches can leave the outer site.
        uint64_t pc = c->link - 4;
        uint64_t site = contains(main_text, pc) ? pc - main_text.base : 0;
        void *key = (void *)(uintptr_t)((site << 3) | mask);
        struct Stats *series = g_hash_table_lookup(c->sites, key);
        if (!series) {
            series = g_new0(struct Stats, Frames);
            g_hash_table_insert(c->sites, key, series);
        }
        c->active = series + pic - 1;
        ++c->active->calls;
        c->active->bytes += n;
        c->active->largest = MAX(c->active->largest, n);
        if (n >= Large) {
            ++c->active->large_calls;
            c->active->large_bytes += n;
        }
    }
    c->active->insns += block->count;
    if (block->ret) {
        if (read_reg(c, c->lr) != c->link)
            abort();  // This pass expects a leaf, never count through a nested return.
        c->active = NULL;
    }
}

static uint32_t word(struct qemu_plugin_tb *tb, size_t i) {
    uint32_t op;
    if (qemu_plugin_insn_data(qemu_plugin_tb_get_insn(tb, i), &op, 4) != 4)
        abort();
    return GUINT32_FROM_LE(op);
}

static void translate(qemu_plugin_id_t id, struct qemu_plugin_tb *tb) {
    uint64_t pc = qemu_plugin_tb_vaddr(tb);
    size_t n = qemu_plugin_tb_n_insns(tb);
    // Previously translated code may execute after the images are published.
    int early = !ready;
    if (early || contains(main_text, pc)) {
        for (size_t i = 0; i < n; ++i) {
            if (word(tb, i) == (0xd280001fU | ((BIRD_TAG + BirdRender) << 5)))
                qemu_plugin_register_vcpu_insn_exec_cb(qemu_plugin_tb_get_insn(tb, i),
                    render, QEMU_PLUGIN_CB_NO_REGS, NULL);
        }
    }
    if (early || contains(libc_text, pc)) {
        struct Block *block = g_new(struct Block, 1);
        block->pc = pc;
        block->count = n;
        block->ret = word(tb, n - 1) == 0xd65f03c0;  // RET X30
        block->next = atomic_load(&blocks);
        while (!atomic_compare_exchange_weak(&blocks, &block->next, block)) {}
        qemu_plugin_register_vcpu_tb_exec_cb(tb, visit, QEMU_PLUGIN_CB_R_REGS, block);
    }
}

static void finish(qemu_plugin_id_t id, void *unused) {
    if (frame || pictures != Frames || !owner)
        abort();
    fprintf(out, "picture,thread,role,mask,entry,site,calls,bytes,largest,large_calls,large_bytes,insns\n");
    for (unsigned cpu = 0; cpu < Threads; ++cpu) {
        struct Cpu *c = &cpus[cpu];
        if (!c->sites)
            continue;
        if (c->active || (cpu + 1 == owner && c->render))
            abort();
        gpointer key, data;
        GHashTableIter it;
        g_hash_table_iter_init(&it, c->sites);
        while (g_hash_table_iter_next(&it, &key, &data)) {
            uintptr_t site = (uintptr_t)key >> 3;
            unsigned mask = (uintptr_t)key & 7;
            uint64_t entry = targets[mask & 1 ? 0 : mask & 2 ? 1 : 2] - libc_text.base;
            for (unsigned i = 0; i < Frames; ++i) {
                struct Stats *s = (struct Stats *)data + i;
                if (s->calls)
                    fprintf(out, "%u,%u,%s,%u,%" PRIx64 ",%" PRIxPTR ",%" PRIu64 ",%" PRIu64
                            ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 "\n", i + 1,
                            cpu, cpu + 1 == owner ? "emu" : "render", mask, entry, site,
                            s->calls, s->bytes, s->largest, s->large_calls, s->large_bytes, s->insns);
            }
        }
        g_hash_table_destroy(c->sites);
        g_byte_array_free(c->value, TRUE);
    }
    for (struct Block *b = blocks, *next; b; b = next) {
        next = b->next;
        g_free(b);
    }
    if (fclose(out))
        abort();
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info,
                                           int argc, char **argv) {
    if (argc != 1 || info->system_emulation || strcmp(info->target_name, "aarch64") ||
        strncmp(argv[0], "out=", 4))
        return -1;
    out = fopen(argv[0] + 4, "wx");
    if (!out)
        return -1;
    qemu_plugin_register_vcpu_init_cb(id, init);
    qemu_plugin_register_vcpu_syscall_cb(id, boundary);
    qemu_plugin_register_vcpu_tb_trans_cb(id, translate);
    qemu_plugin_register_atexit_cb(id, finish, NULL);
    return 0;
}
