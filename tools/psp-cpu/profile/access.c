// SPDX-License-Identifier: GPL-2.0-or-later
// QEMU 10 Linux user mode. Track producer accesses to the vertex push
// buffer and the selected scratch buffer. Never read them or log addresses.
#include <qemu-plugin.h>
#include <inttypes.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "probe.h"

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;

static FILE *out;
static _Atomic unsigned owner;
static unsigned chunks, producer, emulation;
static unsigned frame_owner;
static uint64_t scratch, scratch_size;
static struct {
    uint64_t base, size, mapped, reads, stores, bytes, high;
    uint64_t scratch_reads, scratch_read_bytes, scratch_stores, scratch_store_bytes;
    uint8_t *written;
} span;

static void mark(qemu_plugin_id_t id, unsigned cpu, int64_t nr, uint64_t magic,
                 uint64_t op, uint64_t base, uint64_t bytes, uint64_t mapped,
                 uint64_t other1, uint64_t other2, uint64_t other3) {
    if (nr != 172 || magic != BIRD_MAGIC)
        return;
    if (op == 2 && base) {
        if (emulation && emulation != cpu + 1)
            abort();
        emulation = cpu + 1;
    } else if (op == 9) {
        // A frame may open more than one vertex buffer, but never two
        // at a time. The scratch buffer stays the same through a rollover.
        if (owner)
            abort();
        if (base) {
            if (frame_owner || !bytes || base + bytes < base)
                abort();
            frame_owner = cpu + 1;
        } else {
            if (frame_owner != cpu + 1 || bytes)
                abort();
            frame_owner = 0;
        }
        scratch = base;
        scratch_size = bytes;
    } else if (op == 7) {
        if (owner || !base || !bytes || bytes > (512ULL << 20) || base + bytes < base || mapped > 1)
            abort();
        if (cpu + 1 != frame_owner || (base < scratch + scratch_size && scratch < base + bytes))
            abort();
        span.base = base;
        span.size = bytes;
        span.mapped = mapped;
        span.written = g_malloc0(bytes);
        owner = cpu + 1;
    } else if (op == 8) {
        if (owner != cpu + 1 || span.base != base || bytes > span.size || span.mapped != mapped)
            abort();
        owner = 0;
        if (bytes) {
            if (producer && producer != cpu + 1)
                abort();
            producer = cpu + 1;
            uint64_t written = 0;
            for (uint64_t i = 0; i < bytes; ++i)
                written += span.written[i];
            uint64_t tail = span.high > bytes ? span.high - bytes : 0;
            fprintf(out, "%u,%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64
                    ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64
                    ",%" PRIu64 "\n", ++chunks, mapped, span.size,
                    bytes, span.reads, span.stores, span.bytes, written, tail, span.scratch_reads,
                    span.scratch_read_bytes, span.scratch_stores, span.scratch_store_bytes);
        } else if (span.reads || span.stores || span.scratch_reads || span.scratch_stores) {
            abort();
        }
        g_free(span.written);
        memset(&span, 0, sizeof(span));
    }
}

static int within(uint64_t address, uint64_t size, uint64_t start, uint64_t len) {
    if (address < start) {
        if (start - address < size)
            abort();
        return 0;
    }
    if (address - start >= len)
        return 0;
    if (size > len - (address - start))
        abort();
    return 1;
}

// Only the producer updates the coverage map between its two markers.
// The render thread can work on other buffers during the same interval.
static void access_buffer(unsigned cpu, qemu_plugin_meminfo_t info, uint64_t addr, void *unused) {
    if (cpu + 1 != atomic_load_explicit(&owner, memory_order_relaxed))
        return;
    uint64_t size = UINT64_C(1) << qemu_plugin_mem_size_shift(info);
    if (within(addr, size, scratch, scratch_size)) {
        if (qemu_plugin_mem_is_store(info)) {
            ++span.scratch_stores;
            span.scratch_store_bytes += size;
        } else {
            ++span.scratch_reads;
            span.scratch_read_bytes += size;
        }
        return;
    }
    if (!within(addr, size, span.base, span.size))
        return;
    if (qemu_plugin_mem_is_store(info)) {
        uint64_t offset = addr - span.base;
        memset(span.written + offset, 1, size);
        ++span.stores;
        span.bytes += size;
        if (offset + size > span.high)
            span.high = offset + size;
    } else {
        ++span.reads;
    }
}

static void translate(qemu_plugin_id_t id, struct qemu_plugin_tb *tb) {
    size_t count = qemu_plugin_tb_n_insns(tb);
    for (size_t i = 0; i < count; ++i)
        qemu_plugin_register_vcpu_mem_cb(qemu_plugin_tb_get_insn(tb, i), access_buffer,
                                         QEMU_PLUGIN_CB_NO_REGS, QEMU_PLUGIN_MEM_RW, NULL);
}

static void finish(qemu_plugin_id_t id, void *unused) {
    if (owner || frame_owner || !chunks || producer != emulation || fclose(out))
        abort();
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info,
                                           int argc, char **argv) {
    if (argc != 1 || strncmp(argv[0], "out=", 4) || info->system_emulation || strcmp(info->target_name, "aarch64"))
        return -1;
    out = fopen(argv[0] + 4, "wx");
    if (!out)
        return -1;
    fprintf(out, "chunk,mapped,capacity,used,reads,stores,store_bytes,written,tail,"
                 "scratch_reads,scratch_read_bytes,scratch_stores,scratch_store_bytes\n");
    qemu_plugin_register_vcpu_syscall_cb(id, mark);
    qemu_plugin_register_vcpu_tb_trans_cb(id, translate);
    qemu_plugin_register_atexit_cb(id, finish, NULL);
    return 0;
}
