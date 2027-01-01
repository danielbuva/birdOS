/* SPDX-License-Identifier: GPL-2.0-or-later
 * QEMU 8.2, H700, -accel tcg,thread=single. Bracket the TF1 command
 * trace with the two program entries. Count all user processes together.
 * Use the exact /init and final bird-init from the image being tested.
 */
#include <qemu-plugin.h>
#include <elf.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;

/* /init begins with two instructions. The supervisor's first block
 * branches to the next word. Check the following ten words too.
 * These are lengths of sequences in birdOS's two startup routines. */
enum { SHORT = 2, FIRST = 7, NEXT = 10 };
struct entry { uint64_t pc; uint32_t code[FIRST + NEXT]; };
static struct entry init, supervisor;

static int entry(int fd, struct entry *target, size_t bytes)
{
    struct stat st;
    Elf64_Ehdr h;
    static const unsigned char magic[] = { ELFMAG0, ELFMAG1, ELFMAG2, ELFMAG3, ELFCLASS64, ELFDATA2LSB };
    if (fstat(fd, &st) || !S_ISREG(st.st_mode) || pread(fd, &h, sizeof h, 0) != sizeof h ||
        memcmp(h.e_ident, magic, sizeof magic) || h.e_type != ET_EXEC || h.e_machine != EM_AARCH64 ||
        h.e_phentsize != sizeof(Elf64_Phdr) || h.e_phnum > 128 || h.e_entry % 4 ||
        h.e_entry >= (1ULL << 48) || h.e_phoff > (uint64_t)st.st_size ||
        h.e_phnum * sizeof(Elf64_Phdr) > (uint64_t)st.st_size - h.e_phoff) return 0;
    for (unsigned i = 0; i < h.e_phnum; i++) {
        Elf64_Phdr p;
        if (pread(fd, &p, sizeof p, h.e_phoff + i * sizeof p) != sizeof p) return 0;
        if (p.p_type != PT_LOAD || !(p.p_flags & PF_X) || p.p_vaddr > h.e_entry) continue;
        uint64_t at = h.e_entry - p.p_vaddr;
        if (p.p_filesz < bytes || at > p.p_filesz - bytes || p.p_offset > (uint64_t)st.st_size ||
            p.p_filesz > (uint64_t)st.st_size - p.p_offset) continue;
        target->pc = h.e_entry;
        return pread(fd, target->code, bytes, p.p_offset + at) == (ssize_t)bytes;
    }
    return 0;
}

static int load(const char *path, struct entry *target, unsigned words)
{
    int fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return 0;
    int ok = entry(fd, target, words * sizeof(uint32_t));
    close(fd);
    return ok;
}

enum { BEGIN = 1, END = 2, CONFIRM = 4, SVC = 8 };
static enum { BEFORE, DURING, CHECK, DONE } phase;
static unsigned stopped_on, starts;
static uint64_t total, calls;

static void step(unsigned cpu, void *data)
{
    uintptr_t tag = (uintptr_t)data;
    if (phase == DONE) return;
    if (phase == CHECK) {
        if (tag & CONFIRM) {
            if (cpu == stopped_on)
                dprintf(2, "INIT checked entries=%u instructions=%" PRIu64 " svc=%" PRIu64 "\n", starts, total, calls);
            phase = DONE;
        }
        return;
    }
    if (tag & BEGIN) {
        /* A child can enter /init again to wait for the mount. */
        if (!starts++) {
            phase = DURING;
            dprintf(2, "INIT begin\n");
        }
    }
    if (phase == BEFORE) return;
    if (tag & END) {
        stopped_on = cpu;
        phase = CHECK;
        dprintf(2, "INIT end\n");
        return;
    }
    total++;
    if (tag & SVC) calls++;
}

static uint32_t word(struct qemu_plugin_tb *tb, size_t i)
{
    struct qemu_plugin_insn *insn = qemu_plugin_tb_get_insn(tb, i);
    uint32_t n;
    memcpy(&n, qemu_plugin_insn_data(insn), sizeof n);
    return n;
}

static int matches(struct qemu_plugin_tb *tb, const uint32_t *code, unsigned words)
{
    if (qemu_plugin_tb_n_insns(tb) < words) return 0;
    for (unsigned i = 0; i < words; i++)
        if (word(tb, i) != code[i]) return 0;
    return 1;
}

static void translate(qemu_plugin_id_t id, struct qemu_plugin_tb *tb)
{
    (void)id;
    uint64_t pc = qemu_plugin_tb_vaddr(tb);
    if (phase == DONE || pc >= (1ULL << 48)) return;
    /* Skip the identity mapping used by firmware and early Linux. */
    if (phase == BEFORE && pc >= 0x40000000 && pc < 0xc0000000 && pc != init.pc) return;
    for (size_t i = 0; i < qemu_plugin_tb_n_insns(tb); i++)
        if (qemu_plugin_insn_size(qemu_plugin_tb_get_insn(tb, i)) != 4) return;
    uintptr_t tag = 0;
    if (pc == init.pc && matches(tb, init.code, SHORT)) tag = BEGIN;
    if (pc == supervisor.pc && matches(tb, supervisor.code, FIRST)) tag = END;
    if (pc == supervisor.pc + 4 * FIRST && matches(tb, supervisor.code + FIRST, NEXT)) tag = CONFIRM;
    for (size_t i = 0; i < qemu_plugin_tb_n_insns(tb); i++) {
        if (word(tb, i) == 0xd4000001) tag |= SVC;
        qemu_plugin_register_vcpu_insn_exec_cb(qemu_plugin_tb_get_insn(tb, i), step,
                                              QEMU_PLUGIN_CB_NO_REGS, (void *)tag);
        tag = 0;
    }
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info, int argc, char **argv)
{
    if (!info->system_emulation || strcmp(info->target_name, "aarch64") || argc != 2 ||
        strncmp(argv[0], "init=", 5) || strncmp(argv[1], "supervisor=", 11) ||
        !load(argv[0] + 5, &init, SHORT) || !load(argv[1] + 11, &supervisor, FIRST + NEXT) ||
        init.pc == supervisor.pc || supervisor.code[FIRST - 1] != 0x14000001) return -1;
    qemu_plugin_register_vcpu_tb_trans_cb(id, translate);
    return 0;
}
