/* SPDX-License-Identifier: GPL-2.0-or-later */
/*
 * QEMU plugin: writes where every kernel block starts, in the order of its first run.
 * needed.py makes the list of functions that belong in front from it.
 *   -plugin first.so,out=FILE
 */
#include <glib.h>
#include <qemu-plugin.h>
#include <stdio.h>
#include <string.h>

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;

static GHashTable *seen;
static GMutex lock;
static FILE *out;

static void translated(qemu_plugin_id_t id, struct qemu_plugin_tb *tb)
{
	uint64_t at = qemu_plugin_tb_vaddr(tb);

	if (at >> 32 != 0xffff8000)	/* the fixed address of our kernel's own code */
		return;
	g_mutex_lock(&lock);
	if (g_hash_table_add(seen, GUINT_TO_POINTER((guint)at))) {
		fprintf(out, "%lx\n", (unsigned long)at);
		fflush(out);
	}
	g_mutex_unlock(&lock);
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info, int argc, char **argv)
{
	for (int i = 0; i < argc; i++)
		if (!strncmp(argv[i], "out=", 4))
			out = fopen(argv[i] + 4, "w");
	if (!out)
		return 1;
	seen = g_hash_table_new(NULL, NULL);
	qemu_plugin_register_vcpu_tb_trans_cb(id, translated);
	return 0;
}
