/* SPDX-License-Identifier: GPL-2.0-or-later
 * QEMU 8.2. Count instructions in the linked kernel. check-bird-boot.py
 * stops the guest at the end of the test, so keep the counters in a
 * shared file. No guest code, timestamps or serial traffic are added.
 */
#include <qemu-plugin.h>
#include <fcntl.h>
#include <stdint.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;

struct area { uint64_t first, end, *hits; };
static struct area areas[128];
static unsigned count;

static void record(unsigned cpu, void *where)
{
    (void)cpu;
    __atomic_fetch_add((uint64_t *)where, 1, __ATOMIC_RELAXED);
}

static void translated(qemu_plugin_id_t id, struct qemu_plugin_tb *tb)
{
    (void)id;
    for (size_t i = 0; i < qemu_plugin_tb_n_insns(tb); i++) {
        struct qemu_plugin_insn *insn = qemu_plugin_tb_get_insn(tb, i);
        uint64_t pc = qemu_plugin_insn_vaddr(insn);
        if (pc < areas[0].first || pc >= areas[count - 1].end) continue;
        for (unsigned j = 0; j < count && areas[j].first <= pc; j++) {
            if (pc >= areas[j].end) continue;
            uint64_t *at = areas[j].hits + (pc - areas[j].first) / 4;
            qemu_plugin_register_vcpu_insn_exec_cb(insn, record, QEMU_PLUGIN_CB_NO_REGS, at);
            break;
        }
    }
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info, int argc, char **argv)
{
    struct stat st;
    if (!info->system_emulation || strcmp(info->target_name, "aarch64") ||
        argc != 1 || strncmp(argv[0], "counts=", 7)) return -1;
    int fd = open(argv[0] + 7, O_RDWR);
    if (fd < 0) return -1;
    if (fstat(fd, &st) || !S_ISREG(st.st_mode) || st.st_size < 8 ||
        st.st_size > (16 << 20) || st.st_size % 8) {
        close(fd);
        return -1;
    }
    uint64_t *words = mmap(NULL, st.st_size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    close(fd);
    if (words == MAP_FAILED) return -1;

    /* Native u64s: number of ranges, pairs of addresses, then a zero
     * for every A64 instruction in those ranges, in the same order. */
    size_t n = st.st_size / 8;
    if (!words[0] || words[0] > sizeof areas / sizeof *areas) return -1;
    count = words[0];
    size_t next = 1 + count * 2;
    if (next > n) return -1;
    for (unsigned i = 0; i < count; i++) {
        uint64_t start = words[i * 2 + 1], end = words[i * 2 + 2];
        if (end <= start || ((start | end) & 3) || (end - start) / 4 > n - next ||
            (i && start < areas[i - 1].end)) return -1;
        areas[i] = (struct area){ start, end, words + next };
        next += (end - start) / 4;
    }
    if (next != n) return -1;
    qemu_plugin_register_vcpu_tb_trans_cb(id, translated);
    return 0;
}
