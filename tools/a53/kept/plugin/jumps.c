/*
 * QEMU plugin for the kept code laboratory (tools/a53/kept): how often control went from one
 * piece of straight-line code to another. From it region.py knows which block of translated
 * game code follows which, also through jumps whose target is computed.
 *
 *   qemu-aarch64 -plugin jumps.so,out=FILE ...
 *
 * FILE gets one line per pair: address of the last instruction before, address of the first
 * instruction after, count.
 */
#include <glib.h>
#include <inttypes.h>
#include <qemu-plugin.h>
#include <stdio.h>
#include <stdlib.h>

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;

struct pair { uint64_t from, to, count; };
struct piece { uint64_t first, last, seen_from; struct pair *seen; };

static const char *name = "jumps.txt";
static GHashTable *pairs;
static GMutex lock;
static uint64_t before[64];     /* per virtual processor: last instruction of the piece that ran before */

static guint pair_hash(gconstpointer p)
{
    const struct pair *x = p;
    return (guint)((x->from * 0x9e3779b97f4a7c15ull) ^ (x->to * 0xc2b2ae3d27d4eb4full)) ^ (guint)(x->from >> 32);
}

static gboolean pair_equal(gconstpointer a, gconstpointer b)
{
    const struct pair *x = a, *y = b;
    return x->from == y->from && x->to == y->to;
}

static void on_run(unsigned int cpu, void *data)
{
    struct piece *p = data;
    uint64_t from = before[cpu & 63];
    before[cpu & 63] = p->last;
    if (from == 0)
        return;
    if (p->seen != NULL && p->seen_from == from) {
        p->seen->count++;
        return;
    }
    struct pair key = { from, p->first, 0 };
    g_mutex_lock(&lock);
    struct pair *x = g_hash_table_lookup(pairs, &key);
    if (x == NULL) {
        x = g_new(struct pair, 1);
        *x = key;
        g_hash_table_add(pairs, x);
    }
    x->count++;
    g_mutex_unlock(&lock);
    p->seen = x;
    p->seen_from = from;
}

static void on_translate(qemu_plugin_id_t id, struct qemu_plugin_tb *tb)
{
    (void)id;
    size_t n = qemu_plugin_tb_n_insns(tb);
    struct piece *p = g_new0(struct piece, 1);
    p->first = qemu_plugin_tb_vaddr(tb);
    p->last = qemu_plugin_insn_vaddr(qemu_plugin_tb_get_insn(tb, n - 1));
    qemu_plugin_register_vcpu_tb_exec_cb(tb, on_run, QEMU_PLUGIN_CB_NO_REGS, p);
}

static void on_exit_(qemu_plugin_id_t id, void *u)
{
    (void)id;
    (void)u;
    FILE *out = fopen(name, "w");
    if (out == NULL)
        return;
    GHashTableIter it;
    gpointer key;
    g_hash_table_iter_init(&it, pairs);
    while (g_hash_table_iter_next(&it, &key, NULL)) {
        const struct pair *x = key;
        fprintf(out, "%" PRIx64 " %" PRIx64 " %" PRIu64 "\n", x->from, x->to, x->count);
    }
    fclose(out);
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info, int argc, char **argv)
{
    (void)info;
    for (int a = 0; a < argc; a++)
        if (g_str_has_prefix(argv[a], "out="))
            name = g_strdup(argv[a] + 4);
    pairs = g_hash_table_new(pair_hash, pair_equal);
    qemu_plugin_register_vcpu_tb_trans_cb(id, on_translate);
    qemu_plugin_register_atexit_cb(id, on_exit_, NULL);
    return 0;
}
