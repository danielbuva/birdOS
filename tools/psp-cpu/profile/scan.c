// SPDX-License-Identifier: GPL-2.0-or-later
// Check all 10 initialized four-lane accumulators of ScanBoundingBox, before
// reduction to the cull decision. Run only on the pinned ARM64 unit test.
#include <qemu-plugin.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;
static struct qemu_plugin_register *arg;
static GByteArray *data;
static FILE *out;
static uint64_t state, insns, calls, mem;

static void init(qemu_plugin_id_t id, unsigned cpu) {
    if (cpu)
        return;
    GArray *list = qemu_plugin_get_registers();
    for (unsigned i = 0; i < list->len; ++i) {
        qemu_plugin_reg_descriptor reg = g_array_index(list, qemu_plugin_reg_descriptor, i);
        if (!strcmp(reg.name, "x0"))
            arg = reg.handle;
    }
    g_array_free(list, TRUE);
    if (!arg)
        abort();
}

static void enter(unsigned cpu, void *opaque) {
    if (cpu)
        abort();
    if (!state) {
        // AAPCS64 passes the reference to the accumulator object in X0.
        g_byte_array_set_size(data, 0);
        if (qemu_plugin_read_register(arg, data) != 8)
            abort();
        memcpy(&state, data->data, 8);
    }
    insns += (uintptr_t)opaque & 65535;
    mem += (uintptr_t)opaque >> 16;
}

static void leave(unsigned cpu, void *opaque) {
    // Each path ends with RET, after all stores into the result object.
    if (!state || !qemu_plugin_read_memory_vaddr(state, data, 160) ||
        fwrite(data->data, 160, 1, out) != 1)
        abort();
    state = 0;
    ++calls;
}

static void translate(qemu_plugin_id_t id, struct qemu_plugin_tb *tb) {
    struct qemu_plugin_insn *first = qemu_plugin_tb_get_insn(tb, 0);
    const char *symbol = qemu_plugin_insn_symbol(first);
    if (!symbol || !g_str_has_prefix(symbol, "_Z15ScanBoundingBoxI"))
        return;
    size_t n = qemu_plugin_tb_n_insns(tb);
    size_t m = 0;
    uint32_t op = 0;
    if (n > UINT16_MAX)
        abort();
    for (size_t i = 0; i < n; ++i) {
        if (qemu_plugin_insn_data(qemu_plugin_tb_get_insn(tb, i), &op, sizeof op) != 4)
            abort();
        m += (op & 0x0a000000) == 0x08000000;
    }
    qemu_plugin_register_vcpu_insn_exec_cb(first, enter, QEMU_PLUGIN_CB_R_REGS, (void *)(n | (m << 16)));
    if (op == 0xd65f03c0)
        qemu_plugin_register_vcpu_insn_exec_cb(qemu_plugin_tb_get_insn(tb, n - 1), leave, QEMU_PLUGIN_CB_NO_REGS, NULL);
}

static void finish(qemu_plugin_id_t id, void *unused) {
    fprintf(stderr, "Scans %" PRIu64 ", instructions %" PRIu64 ", memory instructions %" PRIu64 "\n",
            calls, insns, mem);
    if (state || calls != 50007 || fclose(out))
        abort();
    g_byte_array_free(data, TRUE);
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info,
                                           int argc, char **argv) {
    if (argc != 1 || strncmp(argv[0], "out=", 4) || strcmp(info->target_name, "aarch64") || info->system_emulation)
        return -1;
    out = fopen(argv[0] + 4, "wx");
    if (!out)
        return -1;
    data = g_byte_array_sized_new(160);
    qemu_plugin_register_vcpu_init_cb(id, init);
    qemu_plugin_register_vcpu_tb_trans_cb(id, translate);
    qemu_plugin_register_atexit_cb(id, finish, NULL);
    return 0;
}
