// SPDX-License-Identifier: GPL-2.0-or-later
// QEMU 8.2.2, single-threaded TCG only. Addresses for the study's exact pair.
#include <qemu-plugin.h>
#include <stdio.h>
#include <stdlib.h>

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;
#define PA 0x40200000ULL
#define VA 0xffff800080000000ULL
#define LENGTH 0xf20000
#define SLOTS (1U << 23)
static uint64_t seen[SLOTS];
static uint32_t last[4];
static int closing[4];

static void record(char kind, uint32_t from, uint32_t to)
{
    uint64_t key = ((uint64_t)kind << 48) | ((uint64_t)from << 24) | to;
    unsigned slot = (key * 11400714819323198485ULL) >> 41;
    while (seen[slot] && seen[slot] != key)
        slot = (slot + 1) % SLOTS;
    seen[slot] = key;
}

static void execute(unsigned cpu, void *arg)
{
    uint64_t pc = (uintptr_t)arg;
    if (pc == 0x212c20) // close after successful open of first-frame marker
        closing[cpu] = 1;
    if (pc == 0x212c24 && closing[cpu]) {
        for (unsigned i = 0; i < SLOTS; i++)
            if (seen[i])
                printf("%c %x %x\n", (int)(seen[i] >> 48),
                       (unsigned)(seen[i] >> 24) & 0xffffff, (unsigned)seen[i] & 0xffffff);
        fflush(stdout);
        _Exit(0);
    }
    uint64_t off = pc >= VA ? pc - VA : pc - PA;
    if (off < LENGTH) {
        if (last[cpu] && last[cpu] - 1 + 4 != off)
            record('X', last[cpu] - 1, off);
        record('I', off, off);
        last[cpu] = off + 1;
    } else {
        last[cpu] = 0;
    }
}

static void memory(unsigned cpu, qemu_plugin_meminfo_t info, uint64_t addr, void *arg)
{
    struct qemu_plugin_hwaddr *hw = qemu_plugin_get_hwaddr(info, addr);
    if (!hw || qemu_plugin_hwaddr_is_io(hw))
        return;
    uint64_t off = qemu_plugin_hwaddr_phys_addr(hw) - PA;
    if (off < LENGTH) {
        char kind = qemu_plugin_mem_is_store(info) ? 'W' : 'R';
        record(kind, (uintptr_t)arg, off);
        off += (1U << qemu_plugin_mem_size_shift(info)) - 1;
        if (off < LENGTH)
            record(kind, (uintptr_t)arg, off);
    }
}

static void translate(qemu_plugin_id_t id, struct qemu_plugin_tb *tb)
{
    for (size_t i = 0; i < qemu_plugin_tb_n_insns(tb); i++) {
        struct qemu_plugin_insn *insn = qemu_plugin_tb_get_insn(tb, i);
        uint64_t pc = qemu_plugin_insn_vaddr(insn);
        uint64_t off = pc >= VA ? pc - VA : pc - PA;
        if (off < LENGTH || !i || pc == 0x212c20 || pc == 0x212c24)
            qemu_plugin_register_vcpu_insn_exec_cb(insn, execute, QEMU_PLUGIN_CB_NO_REGS, (void *)pc);
        if (off < LENGTH)
            qemu_plugin_register_vcpu_mem_cb(insn, memory, QEMU_PLUGIN_CB_NO_REGS,
                                             QEMU_PLUGIN_MEM_RW, (void *)off);
    }
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info,
                                          int argc, char **argv)
{
    qemu_plugin_register_vcpu_tb_trans_cb(id, translate);
    return 0;
}
