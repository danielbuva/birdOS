// SPDX-License-Identifier: GPL-2.0-or-later
// Separate correctness pass for the *same* executable as window.c.
// AArch64 Linux PPSSPP 2.0.2, QEMU 10. No writes to emulated memory.
#define XXH_INLINE_ALL
#include "ext/xxhash.h"
#include <qemu-plugin.h>
#include <inttypes.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;
enum { Threads = 256, Frames = 16 };
static struct qemu_plugin_register *args[Threads][4];
static uint64_t entry, swap, ram, size, state, samples, mixing, update, length;
static _Atomic uint64_t bias = UINT64_MAX;
static _Atomic unsigned owner;
static unsigned software, picture;
static uint32_t addresses[2];
static GByteArray *buffer, *sound;
static FILE *out;

static void init(qemu_plugin_id_t id, unsigned cpu) {
    if (cpu >= Threads)
        abort();
    GArray *list = qemu_plugin_get_registers();
    for (unsigned i = 0; i < list->len; ++i) {
        qemu_plugin_reg_descriptor reg = g_array_index(list, qemu_plugin_reg_descriptor, i);
        const char *name = reg.name;
        if (name[0] == 'x' && name[1] >= '0' && name[1] <= '3' && !name[2])
            args[cpu][name[1] - '0'] = reg.handle;
    }
    g_array_free(list, TRUE);
}

static uint64_t argument(unsigned cpu, int n) {
    uint64_t value;
    g_byte_array_set_size(buffer, 0);
    if (!args[cpu][n] || qemu_plugin_read_register(args[cpu][n], buffer) != 8)
        abort();
    memcpy(&value, buffer->data, 8);
    return GUINT64_FROM_LE(value);
}

static uint8_t *read_at(uint64_t address, unsigned bytes) {
    if (!qemu_plugin_read_memory_vaddr(address, buffer, bytes))
        abort();
    return buffer->data;
}

static uint64_t pointer(uint64_t offset) {
    uint64_t value;
    memcpy(&value, read_at(bias + offset, 8), 8);
    if (!value)
        abort();
    return GUINT64_FROM_LE(value);
}

static void check(const char *field, uint8_t *data, unsigned bytes) {
    if (!bytes)
        abort();
    XXH128_hash_t a = XXH3_128bits(data, bytes);
    fprintf(out, "%u %s %u %016" PRIx64 "%016" PRIx64, picture, field, bytes,
            (uint64_t)a.high64, (uint64_t)a.low64);
    // Re-hash a one-bit fault in the plugin's private copy on picture 3.
    if (picture == 3) {
        data[bytes / 2] ^= 1;
        XXH128_hash_t b = XXH3_128bits(data, bytes);
        data[bytes / 2] ^= 1;
        fprintf(out, " %016" PRIx64 "%016" PRIx64, (uint64_t)b.high64, (uint64_t)b.low64);
    }
    fputc('\n', out);
}

// Watch the store that ends __AudioUpdate's mixing section. The normal
// headless frontend does not forward this mix to a playback device.
static void store(unsigned cpu, qemu_plugin_meminfo_t info, uint64_t address, void *unused) {
    if (address != bias + mixing || !owner)
        return;
    qemu_plugin_mem_value v = qemu_plugin_mem_get_value(info);
    if (v.type != QEMU_PLUGIN_MEM_VALUE_U8 || cpu + 1 != owner)
        abort();
    if (picture <= Frames && !v.data.u8) {
        const unsigned bytes = 64 * 2 * 4;  // hwBlockSize stereo signed 32-bit pairs.
        g_byte_array_append(sound, read_at(pointer(samples), bytes), bytes);
    }
}

static void capture(unsigned cpu, void *unused) {
    unsigned none = 0;
    if (!atomic_compare_exchange_strong(&owner, &none, cpu + 1) && none != cpu + 1)
        abort();
    uint32_t address = argument(cpu, 1);
    if (!address)
        return;
    uint64_t mips = argument(cpu, 0);
    if (mips != bias + state || argument(cpu, 2) != 512 || argument(cpu, 3) != 3 ||
        picture > Frames || address == addresses[1 - (picture & 1)] ||
        (picture >= 2 && address != addresses[picture & 1]))
        abort();
    addresses[picture & 1] = address;
    if (picture) {
        uint32_t bytes;
        memcpy(&bytes, read_at(bias + size, 4), 4);
        bytes = GUINT32_FROM_LE(bytes);
        if (bytes != 32 << 20 && bytes != 64 << 20)
            abort();
        const uint64_t base = pointer(ram);
        check("sound", sound->data, sound->len);
        check("ram", read_at(base + 0x08000000, bytes), bytes);
        check("scratch", read_at(base + 0x10000, 16384), 16384);
        uint8_t *vram = read_at(base + 0x04000000, 2 << 20);
        check("vram", vram, 2 << 20);
        if (software) {
            // Only the software renderer has authoritative pixels in VRAM.
            unsigned start = address & 0x1fffff;
            if (start + 512 * 272 * 4 > 2 << 20)
                abort();
            for (unsigned y = 0; y < 272; ++y)
                memmove(vram + y * 480 * 4, vram + start + y * 512 * 4, 480 * 4);
            check("picture", vram, 480 * 272 * 4);
        }
        // Pinned MIPSState layout: r, fi, vi, t[16], vfpuCtrl, vt[16],
        // padLoHi, then pc, lo, hi, fcr31 and fpcond. Skip both temp banks.
        uint8_t *regs = read_at(mips, 984);
        check("gpr", regs, 128);
        check("fpr", regs + 128, 128);
        check("vfpu", regs + 256, 512);
        check("prefix", regs + 832, 64);
        uint32_t control[6];
        memcpy(control, regs + 964, 20);
        control[5] = GUINT32_TO_LE(address);
        check("control", (uint8_t *)control, sizeof control);
    }
    ++picture;
    g_byte_array_set_size(sound, 0);
}

static void translate(qemu_plugin_id_t id, struct qemu_plugin_tb *tb) {
    uint64_t pc = qemu_plugin_tb_vaddr(tb);
    if (bias == UINT64_MAX) {
        const char *name = qemu_plugin_insn_symbol(qemu_plugin_tb_get_insn(tb, 0));
        if (!name || strcmp(name, "_start"))
            return;
        if ((pc - entry) & 4095)
            abort();
        bias = pc - entry;
    }
    if (pc - bias == swap)
        qemu_plugin_register_vcpu_tb_exec_cb(tb, capture, QEMU_PLUGIN_CB_R_REGS, NULL);
    if (pc - bias - update < length) {
        for (size_t i = 0; i < qemu_plugin_tb_n_insns(tb); ++i)
            qemu_plugin_register_vcpu_mem_cb(qemu_plugin_tb_get_insn(tb, i), store,
                                             QEMU_PLUGIN_CB_NO_REGS, QEMU_PLUGIN_MEM_W, NULL);
    }
}

static void finish(qemu_plugin_id_t id, void *unused) {
    if (picture != Frames + 1 || fclose(out))
        abort();
    g_byte_array_free(buffer, TRUE);
    g_byte_array_free(sound, TRUE);
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info,
                                           int argc, char **argv) {
    if (argc != 11 || info->system_emulation || strcmp(info->target_name, "aarch64") ||
        sscanf(argv[0], "entry=%" SCNx64, &entry) != 1 ||
        sscanf(argv[1], "swap=%" SCNx64, &swap) != 1 ||
        sscanf(argv[2], "ram=%" SCNx64, &ram) != 1 ||
        sscanf(argv[3], "size=%" SCNx64, &size) != 1 ||
        sscanf(argv[4], "state=%" SCNx64, &state) != 1 ||
        sscanf(argv[5], "samples=%" SCNx64, &samples) != 1 ||
        sscanf(argv[6], "mixing=%" SCNx64, &mixing) != 1 ||
        sscanf(argv[7], "update=%" SCNx64, &update) != 1 ||
        sscanf(argv[8], "length=%" SCNx64, &length) != 1 ||
        sscanf(argv[9], "software=%u", &software) != 1 || software > 1 || strncmp(argv[10], "out=", 4))
        return -1;
    out = fopen(argv[10] + 4, "wx");
    if (!out)
        return -1;
    buffer = g_byte_array_new();
    sound = g_byte_array_new();
    qemu_plugin_register_vcpu_init_cb(id, init);
    qemu_plugin_register_vcpu_tb_trans_cb(id, translate);
    qemu_plugin_register_atexit_cb(id, finish, NULL);
    return 0;
}
