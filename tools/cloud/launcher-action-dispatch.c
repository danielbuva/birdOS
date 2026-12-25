/* SPDX-License-Identifier: GPL-2.0-or-later
 * Offline launcher action fixture: guest instruction dispatch, not retirement.
 * One single-threaded, non-PIE fixture action per process.
 */
#include <errno.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <qemu-plugin.h>

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;

enum entry { NORMAL, BEGIN, END, BARRIER };
static const enum entry entries[] = { NORMAL, BEGIN, END, BARRIER };
static uint64_t begin, end, barrier, count, before;
static bool have_barrier, seen_barrier, active, begun, ended;
static atomic_bool invalid;
/* Test-film series: bounded per-poll spans and display barriers. */
#define SERIES_LIMIT 200000000ULL
#define SERIES_LOOPS 256
#define SERIES_FRAMES 512
static bool series;
static unsigned loops, frames, loop_frames;
static uint64_t frame_start;
static struct { unsigned loop, ordinal; uint64_t count; } frame_rows[SERIES_FRAMES];
static struct { unsigned barriers; uint64_t count; bool overflow; } loop_rows[SERIES_LOOPS];
static bool overflow;

static void dispatch_series(enum entry kind)
{
    if (kind == BEGIN) {
        if (active || loops >= SERIES_LOOPS) { atomic_store(&invalid, true); return; }
        active = true;
        count = frame_start = 0;
        loop_frames = 0;
        overflow = false;
    } else if (kind == END) {
        if (!active || loops >= SERIES_LOOPS) { atomic_store(&invalid, true); return; }
        loop_rows[loops].barriers = loop_frames;
        loop_rows[loops].count = count;
        loop_rows[loops].overflow = overflow;
        ++loops;
        active = false;
    } else if (active) {
        if (kind == BARRIER) {
            if (frames >= SERIES_FRAMES) { atomic_store(&invalid, true); return; }
            frame_rows[frames].loop = loops + 1;
            frame_rows[frames].ordinal = ++loop_frames;
            frame_rows[frames].count = overflow ? 0 : count - frame_start;
            ++frames;
            frame_start = count;
        }
        if (count >= SERIES_LIMIT) { overflow = true; return; }
        ++count;
    }
}


/* Count actual instruction callbacks, rather than translated block lengths.
 * Exclude marker entry instructions exactly like the one-insn-per-TB trace.
 */
static void dispatch(unsigned cpu, void *data)
{
    enum entry kind = *(const enum entry *)data;
    if (cpu != 0) {
        atomic_store(&invalid, true);
        return;
    }
    if (series) { dispatch_series(kind); return; }
    if (kind == BEGIN) {
        if (begun || active || ended) {
            atomic_store(&invalid, true);
            return;
        }
        begun = active = true;
    } else if (kind == END) {
        if (!active || !begun || ended) {
            atomic_store(&invalid, true);
            return;
        }
        active = false;
        ended = true;
    } else if (active) {
        if (kind == BARRIER && !seen_barrier) {
            before = count;
            seen_barrier = true;
        }
        /* No unbounded count or output: preserve the existing record ceiling. */
        if (count >= 9999999) {
            atomic_store(&invalid, true);
            return;
        }
        ++count;
    }
}

static void translate(qemu_plugin_id_t id, struct qemu_plugin_tb *tb)
{
    (void)id;
    for (size_t i = 0; i < qemu_plugin_tb_n_insns(tb); ++i) {
        struct qemu_plugin_insn *insn = qemu_plugin_tb_get_insn(tb, i);
        uint64_t pc = qemu_plugin_insn_vaddr(insn);
        enum entry kind = pc == begin ? BEGIN : pc == end ? END :
                          have_barrier && pc == barrier ? BARRIER : NORMAL;
        qemu_plugin_register_vcpu_insn_exec_cb(insn, dispatch, QEMU_PLUGIN_CB_NO_REGS,
                                              (void *)&entries[kind]);
    }
}

static void finish(qemu_plugin_id_t id, void *data)
{
    (void)id;
    (void)data;
    if (series) {
        if (atomic_load(&invalid) || active || !loops) {
            fputs("bird-held-dispatch: invalid\n", stderr);
            return;
        }
        for (unsigned i = 0; i < loops; ++i)
            fprintf(stderr, "bird-held-loop: %u %u %" PRIu64 " %u\n", i + 1,
                    loop_rows[i].barriers, loop_rows[i].count, loop_rows[i].overflow);
        for (unsigned i = 0; i < frames; ++i)
            fprintf(stderr, "bird-held-frame: %u %u %" PRIu64 "\n", frame_rows[i].loop,
                    frame_rows[i].ordinal, frame_rows[i].count);
        return;
    }
    if (atomic_load(&invalid) || !begun || !ended || active || !count ||
        (have_barrier && !seen_barrier)) {
        fputs("bird-action-dispatch: invalid\n", stderr);
        return;
    }
    fprintf(stderr, "bird-action-dispatch: 1 1 %" PRIu64 " ", count);
    if (have_barrier)
        fprintf(stderr, "%" PRIu64 "\n", before);
    else
        fputs("-\n", stderr);
}

static bool address(const char *s, uint64_t *out)
{
    char *tail;
    if (strncmp(s, "0x", 2) || !s[2])
        return false;
    for (const char *p = s + 2; *p; ++p)
        if (!g_ascii_isxdigit(*p))
            return false;
    errno = 0;
    *out = strtoull(s, &tail, 16);
    return !errno && !*tail && *out;
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id,
                                           const qemu_info_t *info,
                                           int argc, char **argv)
{
    if (info->system_emulation || (argc != 2 && argc != 3 && argc != 4) ||
        strncmp(argv[0], "begin=", 6) || strncmp(argv[1], "end=", 4) ||
        !address(argv[0] + 6, &begin) || !address(argv[1] + 4, &end) ||
        begin == end)
        return -1;
    if (argc >= 3) {
        if (argc == 3 && !strcmp(argv[2], "series=1")) {
            series = true;
        } else {
            if (strncmp(argv[2], "barrier=", 8) || !address(argv[2] + 8, &barrier) ||
                barrier == begin || barrier == end)
                return -1;
            have_barrier = true;
        }
    }
    if (argc == 4) {
        if (strcmp(argv[3], "series=1")) return -1;
        series = true;
    }
    qemu_plugin_register_vcpu_tb_trans_cb(id, translate);
    qemu_plugin_register_atexit_cb(id, finish, NULL);
    return 0;
}
