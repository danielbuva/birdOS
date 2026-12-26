// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * QEMU plugin: which instructions read from which pages.
 *   qemu-aarch64 -plugin gpu-reads.so,out=OUT PROGRAM...
 * writes OUT, lines "address page reads", and OUT.maps. gpu_reads.py makes a report of them.
 */
#include <glib.h>
#include <inttypes.h>
#include <stdio.h>
#include <qemu-plugin.h>

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;

struct row {
    uint64_t at, page, reads;
};

static GHashTable *rows;
static GMutex lock;
static char *out;

static guint hash(gconstpointer p)
{
    const struct row *r = p;
    return (guint)((r->at * 0x9e3779b97f4a7c15u ^ r->page * 0xc2b2ae3d27d4eb4fu) >> 32);
}

static gboolean same(gconstpointer a, gconstpointer b)
{
    const struct row *x = a, *y = b;
    return x->at == y->at && x->page == y->page;
}

static void on_read(unsigned cpu, qemu_plugin_meminfo_t info, uint64_t where, void *at)
{
    (void)cpu, (void)info;
    struct row key = {(uint64_t)(uintptr_t)at, where >> 12, 0};
    g_mutex_lock(&lock);
    struct row *r = g_hash_table_lookup(rows, &key);
    if (!r) {
        r = g_new(struct row, 1);
        *r = key;
        g_hash_table_add(rows, r);
    }
    r->reads++;
    g_mutex_unlock(&lock);
}

static void on_block(qemu_plugin_id_t id, struct qemu_plugin_tb *block)
{
    (void)id;
    for (size_t i = 0; i < qemu_plugin_tb_n_insns(block); i++) {
        struct qemu_plugin_insn *insn = qemu_plugin_tb_get_insn(block, i);
        qemu_plugin_register_vcpu_mem_cb(insn, on_read, QEMU_PLUGIN_CB_NO_REGS, QEMU_PLUGIN_MEM_R,
                                         (void *)(uintptr_t)qemu_plugin_insn_vaddr(insn));
    }
}

static void at_exit(qemu_plugin_id_t id, void *data)
{
    (void)id, (void)data;
    g_autofree char *maps = g_strconcat(out, ".maps", NULL), *now = NULL;
    gsize size;
    if (g_file_get_contents("/proc/self/maps", &now, &size, NULL))
        g_file_set_contents(maps, now, (gssize)size, NULL);
    FILE *f = fopen(out, "w");
    if (!f) return;
    GHashTableIter i;
    void *key;
    g_hash_table_iter_init(&i, rows);
    while (g_hash_table_iter_next(&i, &key, NULL)) {
        const struct row *r = key;
        fprintf(f, "%" PRIx64 " %" PRIx64 " %" PRIu64 "\n", r->at, r->page, r->reads);
    }
    fclose(f);
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info, int argc, char **argv)
{
    (void)info;
    for (int i = 0; i < argc; i++)
        if (g_str_has_prefix(argv[i], "out=")) out = g_strdup(argv[i] + 4);
    if (!out) return -1;
    rows = g_hash_table_new(hash, same);
    qemu_plugin_register_vcpu_tb_trans_cb(id, on_block);
    qemu_plugin_register_atexit_cb(id, at_exit, NULL);
    return 0;
}
