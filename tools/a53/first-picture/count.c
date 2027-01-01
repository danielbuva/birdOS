/* SPDX-License-Identifier: GPL-2.0-or-later */
/* QEMU 8.2, AArch64 system emulation with -icount (single-threaded TCG).
 * Count instruction executions, including the kernel, other tasks and
 * the observer. Stop at the return from the wait for the refresh carrying
 * the first game picture. Sampling those pixels takes more work afterward. */
#include <inttypes.h>
#include <stdio.h>
#include <string.h>
#include <qemu-plugin.h>

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;
static uint64_t total, start, refresh;
static unsigned waits;

static void mark(unsigned cpu, void *data)
{
    (void)cpu;
    switch ((uintptr_t)data) {
    case 1:
        start = total;
        refresh = waits = 0;
        break;
    case 2:
        refresh = total;
        ++waits;
        break;
    case 3:
        if (start && refresh > start && waits) {
            printf("INSTRUCTIONS %" PRIu64 " waits=%u sample=%" PRIu64 "\n",
                   refresh - start, waits, total - refresh);
            fflush(stdout);
        }
        start = refresh = 0;
        break;
    }
}

static void translate(qemu_plugin_id_t id, struct qemu_plugin_tb *tb)
{
    size_t n = qemu_plugin_tb_n_insns(tb);
    (void)id;
    for (size_t i = 0; i < n; ++i) {
        struct qemu_plugin_insn *op = qemu_plugin_tb_get_insn(tb, i);
        uint64_t addr = qemu_plugin_insn_vaddr(op);
        qemu_plugin_register_vcpu_insn_exec_inline(op, QEMU_PLUGIN_INLINE_ADD_U64, &total, 1);
        /* The static observer has three 'mov xzr, #imm' instructions in
         * its text. Check both the address range and the actual bytes. */
        if (addr >= 0x400000 && addr < 0x500000 && qemu_plugin_insn_size(op) == 4) {
            uint32_t word;
            memcpy(&word, qemu_plugin_insn_data(op), 4);
            uint32_t code = (word >> 5) & 0xffffu;
            if ((word & 0xffe0001f) == 0xd280001f && code >= 0xb171 && code <= 0xb173)
                qemu_plugin_register_vcpu_insn_exec_cb(op, mark, QEMU_PLUGIN_CB_NO_REGS,
                        (void *)(uintptr_t)(code - 0xb170));
        }
    }
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info,
                                          int argc, char **argv)
{
    (void)argv;
    if (argc || !info->system_emulation || strcmp(info->target_name, "aarch64"))
        return 1;
    qemu_plugin_register_vcpu_tb_trans_cb(id, translate);
    return 0;
}
