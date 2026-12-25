// SPDX-License-Identifier: GPL-2.0-or-later
/* Lab only. A QEMU plugin: the instruction count at each mark a program leaves.
 *
 * A mark is the system call MARK, which Linux does not have: mark(tag, value). The
 * plugin writes one record for each to the file named by out=FILE: tag, value and
 * the instructions this thread has run so far. Counts are the same on every host.
 * They say nothing about cache misses or time. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <qemu-plugin.h>

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;

#define MARK 1000

struct record { uint32_t tag, value; uint64_t instructions; };

static qemu_plugin_u64 count;
static FILE *out;

static void translated(qemu_plugin_id_t id, struct qemu_plugin_tb *tb)
{
    (void)id;
    qemu_plugin_register_vcpu_tb_exec_inline_per_vcpu(tb, QEMU_PLUGIN_INLINE_ADD_U64, count,
                                                      qemu_plugin_tb_n_insns(tb));
}

static void called(qemu_plugin_id_t id, unsigned int cpu, int64_t number, uint64_t a1, uint64_t a2, uint64_t a3,
                   uint64_t a4, uint64_t a5, uint64_t a6, uint64_t a7, uint64_t a8)
{
    (void)id, (void)a3, (void)a4, (void)a5, (void)a6, (void)a7, (void)a8;
    if (number != MARK)
        return;
    struct record r = { (uint32_t)a1, (uint32_t)a2, qemu_plugin_u64_get(count, cpu) };
    fwrite(&r, sizeof(r), 1, out);
}

static void ended(qemu_plugin_id_t id, void *data)
{
    (void)id, (void)data;
    fclose(out);
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info, int argc, char **argv)
{
    (void)info;
    for (int i = 0; i < argc; i++)
        if (!strncmp(argv[i], "out=", 4))
            out = fopen(argv[i] + 4, "wb");
    if (!out) {
        fprintf(stderr, "line-count: out=FILE is missing or can't be written\n");
        return 1;
    }
    setvbuf(out, NULL, _IOFBF, 1 << 20);
    count = qemu_plugin_scoreboard_u64(qemu_plugin_scoreboard_new(sizeof(uint64_t)));
    qemu_plugin_register_vcpu_tb_trans_cb(id, translated);
    qemu_plugin_register_vcpu_syscall_cb(id, called);
    qemu_plugin_register_atexit_cb(id, ended, NULL);
    return 0;
}
