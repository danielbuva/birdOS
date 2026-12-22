/* Lab only, never in SYSTEM. Describes a stretch of play on a unit in one
 * JSON line: every thread's CPU time, wakeups, core moves, cycles and cache
 * misses, every CPU's interrupts and clock, the pictures on the display and
 * how many stayed too long, and a modelled energy index. It needs root and
 * nothing the shipped kernel lacks: no ftrace, schedstats or debugfs.
 *
 *   play-trace [--seconds N] [--warm MS] [--top N] [--label GAME] [--arm TEXT]
 *              [--no-counters] [--tlb] [--lead US] [--place NAME=CPUS[,fifo:N|,nice:N]]...
 *   play-trace --cost
 *
 * Start it while the game runs. Who ran where comes from the perf events'
 * context-switch records, merged in time order. Pictures come from asking
 * the display, once per refresh, which framebuffer it holds.
 *
 * --place moves a running game's threads for this one window and puts them
 * back, so a placement can be compared with none in the same scene. NAME is
 * a thread or process name, "*" at its end matches the rest. CPUS is a hex
 * mask. --arm names whatever else this run tries (a build, a setting, a
 * refresh), so the reader can compare it. --tlb counts address-translation misses in place
 * of cache misses: the six counters can't hold both. --cost measures what tracing adds to a
 * context switch.
 * See README.md "Play trace" and docs/SCHEDULING.md. */
#define _GNU_SOURCE
#include <dirent.h>
#include <drm/drm.h>
#include <drm/drm_mode.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/perf_event.h>
#include <sched.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdarg.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <sys/utsname.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

/* The CPU steps and their voltages have one home, the launch owner's. */
#define BIRD_RUN "/run/bird"
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-function"
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../system/bird-perf.h"
#pragma GCC diagnostic pop
#include "play-trace.h"

#ifndef PERF_RECORD_MISC_SWITCH_OUT_PREEMPT
#define PERF_RECORD_MISC_SWITCH_OUT_PREEMPT (1 << 14)
#endif
#define RING_PAGES 64          /* 256 KiB a CPU: over 6000 switches */
#define DRAIN_NS 250000000ull
#define STEPS 16
#define RULES 8
#define GPU "/sys/devices/platform/soc/1800000.gpu/"
#define BATTERY "/sys/class/power_supply/battery/"

static uint64_t now_ns(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint64_t)t.tv_sec * 1000000000u + (uint64_t)t.tv_nsec;
}

static void sleep_until(uint64_t at)
{
    struct timespec t = { (time_t)(at / 1000000000u), (long)(at % 1000000000u) };
    clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &t, NULL);
}

static _Noreturn void die(const char *what)
{
    fprintf(stderr, "play-trace: %s: %s\n", what, strerror(errno));
    exit(1);
}

static ssize_t slurp(const char *path, char *text, size_t size)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    size_t used = 0;
    ssize_t n;
    if (fd < 0)
        return -1;
    while (used < size - 1 && (n = read(fd, text + used, size - 1 - used)) > 0)
        used += (size_t)n;
    close(fd);
    text[used] = 0;
    return (ssize_t)used;
}

/* A number in a file, or -1. Nothing we read is negative in ordinary use. */
static long long number(const char *path)
{
    char text[64];
    return slurp(path, text, sizeof(text)) > 0 ? strtoll(text, NULL, 10) : -1;
}

/* --- counters ----------------------------------------------------------- */

/* The Cortex-A53 has six counters and a cycle counter. Each thread's group
 * takes four and each CPU's group three, so nothing is shared by turns. */
enum { CYCLES, INSTRUCTIONS, L1D_REFILL, L2_REFILL, EVENTS };
static struct { uint32_t type; uint64_t config; } events[EVENTS] = {
    { PERF_TYPE_HARDWARE, PERF_COUNT_HW_CPU_CYCLES },
    { PERF_TYPE_HARDWARE, PERF_COUNT_HW_INSTRUCTIONS },
    { PERF_TYPE_RAW, 0x03 },
    { PERF_TYPE_RAW, 0x17 },
};
/* --tlb: data and instruction translations that missed the first-level TLB.
 * The A53 can't say how many of them went on to walk the page tables. */
static const uint64_t tlb_events[2] = { 0x05, 0x02 };
static bool tlb;

struct group {
    int fd[EVENTS];
    bool open;
    double base[EVENTS], value[EVENTS]; /* value < 0: not counted */
    double share; /* of the time, 1 when nothing was multiplexed */
    uint64_t enabled, running;
};

static int perf_open(struct perf_event_attr *a, int tid, int cpu, int leader)
{
    a->size = sizeof(*a);
    return (int)syscall(SYS_perf_event_open, a, tid, cpu, leader, PERF_FLAG_FD_CLOEXEC);
}

static void group_open(struct group *g, int tid, int cpu, bool whole_cpu)
{
    g->open = false;
    for (int i = 0; i < EVENTS; i++) {
        g->fd[i] = -1;
        if ((i && g->fd[0] < 0) || (whole_cpu && i == L1D_REFILL))
            continue;
        struct perf_event_attr a = { .type = events[i].type, .config = events[i].config,
            .read_format = PERF_FORMAT_TOTAL_TIME_ENABLED | PERF_FORMAT_TOTAL_TIME_RUNNING };
        a.pinned = whole_cpu && !i;
        g->fd[i] = perf_open(&a, tid, cpu, i ? g->fd[0] : -1);
        g->open |= !i && g->fd[0] >= 0;
    }
}

static void group_read(struct group *g, bool first)
{
    for (int i = 0; i < EVENTS; i++) {
        uint64_t v[3];
        bool good = g->fd[i] >= 0 && read(g->fd[i], v, sizeof(v)) == sizeof(v);
        double value = good && v[2] ? (double)v[0] * ((double)v[1] / (double)v[2]) : 0;
        if (first) {
            g->base[i] = value;
            if (!i) {
                g->enabled = good ? v[1] : 0;
                g->running = good ? v[2] : 0;
            }
            continue;
        }
        g->value[i] = good ? value - g->base[i] : -1;
        if (g->value[i] < 0 && good)
            g->value[i] = 0;
        if (!i)
            g->share = good && v[1] > g->enabled ?
                (double)(v[2] - g->running) / (double)(v[1] - g->enabled) : 1;
    }
}

/* --- threads ------------------------------------------------------------ */

struct rule {
    char name[32];
    unsigned long mask;
    int fifo, nice;
    bool set_nice, seen;
    /* What the first match had, for threads born under the rule. */
    unsigned long old_mask;
    struct sched_param old_param;
    int old_policy, old_nice;
};

struct identity {
    bool known, placed;
    char name[17], process[17];
    int policy, raw_policy, priority, nice;
    unsigned long mask;
    int old_policy, old_nice;
    struct sched_param old_param;
    unsigned long old_mask;
    struct group group;
};

static struct pt_timeline line;
static struct identity who[PT_THREADS];
static struct rule rules[RULES];
static unsigned rule_count;
static bool counters = true;
static int cpus;
static volatile sig_atomic_t stopped;

static void on_signal(int signal)
{
    (void)signal;
    stopped = 1;
}

static void comm(int tid, char out[17])
{
    char path[48], text[32];
    snprintf(path, sizeof(path), "/proc/%d/comm", tid);
    if (slurp(path, text, sizeof(text)) <= 0)
        return;
    text[strcspn(text, "\n")] = 0;
    snprintf(out, 17, "%.16s", text);
}

static unsigned long mask_of(int tid)
{
    unsigned long mask = 0;
    return syscall(SYS_sched_getaffinity, tid, sizeof(mask), &mask) > 0 ? mask : 0;
}

static void describe(struct identity *w, int tid, int pid)
{
    struct sched_param param = { 0 };
    comm(tid, w->name);
    comm(pid > 0 ? pid : tid, w->process);
    int policy = sched_getscheduler(tid);
    if (policy < 0)
        return; /* gone: keep what we saw before */
    w->raw_policy = policy;
    w->policy = policy & ~SCHED_RESET_ON_FORK; /* PipeWire sets it */
    sched_getparam(tid, &param);
    w->priority = param.sched_priority;
    w->nice = getpriority(PRIO_PROCESS, (id_t)tid);
    w->mask = mask_of(tid);
}

static bool matches(const char *pattern, const char *name)
{
    size_t n = strlen(pattern);
    if (n && pattern[n - 1] == '*')
        return !strncmp(pattern, name, n - 1);
    return !strcmp(pattern, name);
}

static void place(struct identity *w, int tid)
{
    for (unsigned i = 0; i < rule_count && !w->placed; i++) {
        struct rule *r = &rules[i];
        if (tid == getpid() || (!matches(r->name, w->name) && !matches(r->name, w->process)))
            continue;
        if (!r->seen) {
            r->seen = true;
            r->old_policy = w->raw_policy;
            r->old_param.sched_priority = w->priority;
            r->old_nice = w->nice;
            r->old_mask = w->mask;
        }
        /* A thread that was born under the rule already carries it. */
        bool born = w->mask == r->mask && r->old_mask != r->mask;
        w->old_policy = born ? r->old_policy : w->raw_policy;
        w->old_param.sched_priority = born ? r->old_param.sched_priority : w->priority;
        w->old_nice = born ? r->old_nice : w->nice;
        w->old_mask = born ? r->old_mask : w->mask;
        syscall(SYS_sched_setaffinity, tid, sizeof(r->mask), &r->mask);
        if (r->fifo && w->policy == SCHED_OTHER) {
            struct sched_param param = { .sched_priority = r->fifo };
            sched_setscheduler(tid, SCHED_FIFO, &param);
        }
        if (r->set_nice && w->policy == SCHED_OTHER)
            setpriority(PRIO_PROCESS, (id_t)tid, r->nice);
        w->placed = true;
    }
}

static void put_back(void)
{
    for (unsigned i = 0; i < PT_THREADS; i++)
        if (who[i].placed) {
            int tid = line.thread[i].tid;
            sched_setscheduler(tid, who[i].old_policy, &who[i].old_param);
            setpriority(PRIO_PROCESS, (id_t)tid, who[i].old_nice);
            syscall(SYS_sched_setaffinity, tid, sizeof(who[i].old_mask), &who[i].old_mask);
            who[i].placed = false;
        }
}

static void meet(struct pt_thread *t)
{
    struct identity *w = &who[t - line.thread];
    if (w->known)
        return;
    w->known = true;
    describe(w, t->tid, t->pid);
    if (rule_count)
        place(w, t->tid);
    if (counters)
        group_open(&w->group, t->tid, -1, false);
}

/* Threads that sleep through the warm-up must still be placed, or they
 * would run their first burst of the window in the old place. */
static void meet_all(void)
{
    DIR *proc = opendir("/proc"), *tasks;
    struct dirent *p, *t;
    char path[300];
    while (proc && (p = readdir(proc))) {
        int pid = atoi(p->d_name);
        snprintf(path, sizeof(path), "/proc/%.20s/task", p->d_name);
        if (pid <= 0 || !(tasks = opendir(path)))
            continue;
        while ((t = readdir(tasks))) {
            struct pt_thread *thread = pt_find(&line, atoi(t->d_name), true);
            if (thread) {
                thread->pid = pid;
                meet(thread);
            }
        }
        closedir(tasks);
    }
    if (proc)
        closedir(proc);
}

/* --- switch records ----------------------------------------------------- */

struct ring {
    int fd;
    struct perf_event_mmap_page *page;
    unsigned char *data;
    uint64_t mask, tail, head;
};

struct switch_record {
    struct perf_event_header header;
    uint32_t other_pid, other_tid;
    uint32_t pid, tid;
    uint64_t time;
    uint32_t cpu, reserved;
};

static struct ring rings[PT_CPUS];
static uint64_t records, lost;

static void rings_open(void)
{
    size_t page = (size_t)sysconf(_SC_PAGESIZE);
    for (int i = 0; i < cpus; i++) {
        struct perf_event_attr a = { .type = PERF_TYPE_SOFTWARE, .config = PERF_COUNT_SW_DUMMY,
            .sample_type = PERF_SAMPLE_TID | PERF_SAMPLE_TIME | PERF_SAMPLE_CPU,
            .sample_id_all = 1, .context_switch = 1, .use_clockid = 1,
            .clockid = CLOCK_MONOTONIC, .watermark = 1,
            .wakeup_watermark = 0x7fffffff }; /* we look by ourselves */
        struct ring *r = &rings[i];
        r->fd = perf_open(&a, -1, i, -1);
        if (r->fd < 0)
            die("context-switch records (root needed)");
        void *map = mmap(NULL, (1 + RING_PAGES) * page, PROT_READ | PROT_WRITE, MAP_SHARED, r->fd, 0);
        if (map == MAP_FAILED)
            die("ring");
        r->page = map;
        r->data = (unsigned char *)map + page;
        r->mask = RING_PAGES * page - 1;
    }
}

/* Until a CPU switches we cannot say what is on it, and an idle one may not
 * for a second. Visiting each once makes every CPU write its first record. */
static void visit_all(void)
{
    unsigned long own = mask_of(0), one;
    for (int i = 0; i < cpus; i++) {
        one = 1ul << i;
        syscall(SYS_sched_setaffinity, 0, sizeof(one), &one);
        sleep_until(now_ns() + 100000);
    }
    syscall(SYS_sched_setaffinity, 0, sizeof(own), &own);
}

static void rings_close(void)
{
    for (int i = 0; i < cpus; i++) {
        munmap(rings[i].page, (1 + RING_PAGES) * (size_t)sysconf(_SC_PAGESIZE));
        close(rings[i].fd);
        rings[i] = (struct ring){ 0 };
    }
}

/* The next switch in a ring, leaving it there. Other records are skipped. */
static bool peek(struct ring *r, struct switch_record *out)
{
    while (r->tail < r->head) {
        struct perf_event_header h;
        memcpy(&h, r->data + (r->tail & r->mask), sizeof(h)); /* 8-byte aligned */
        if (h.type == PERF_RECORD_SWITCH_CPU_WIDE && h.size == sizeof(*out)) {
            for (size_t i = 0; i < sizeof(*out); i += 8)
                memcpy((char *)out + i, r->data + ((r->tail + i) & r->mask), 8);
            return true;
        }
        if (h.type == PERF_RECORD_LOST) {
            uint64_t n;
            memcpy(&n, r->data + ((r->tail + 16) & r->mask), 8);
            lost += n;
        }
        if (h.size < 8)
            break;
        r->tail += h.size;
    }
    return false;
}

/* Replay everything up to `until` in time order over the CPUs. */
static void drain(uint64_t until)
{
    struct switch_record next[PT_CPUS];
    bool have[PT_CPUS] = { false };
    for (int i = 0; i < cpus; i++) {
        rings[i].head = __atomic_load_n(&rings[i].page->data_head, __ATOMIC_ACQUIRE);
        have[i] = peek(&rings[i], &next[i]);
    }
    for (;;) {
        int first = -1;
        for (int i = 0; i < cpus; i++)
            if (have[i] && next[i].time <= until && (first < 0 || next[i].time < next[first].time))
                first = i;
        if (first < 0)
            break;
        struct switch_record *s = &next[first];
        struct pt_thread *t = pt_switch(&line, first, s->time, (int)s->pid, (int)s->tid,
            (int)s->other_tid, s->header.misc & PERF_RECORD_MISC_SWITCH_OUT,
            s->header.misc & PERF_RECORD_MISC_SWITCH_OUT_PREEMPT);
        records++;
        if (t)
            meet(t);
        rings[first].tail += sizeof(*s);
        have[first] = peek(&rings[first], &next[first]);
    }
    for (int i = 0; i < cpus; i++)
        __atomic_store_n(&rings[i].page->data_tail, rings[i].tail, __ATOMIC_RELEASE);
}

/* --- pictures ----------------------------------------------------------- */

struct display {
    int fd;
    uint32_t crtc, planes[16];
    unsigned plane_count;
    uint64_t period, vblank;
    double hz;
    char client[17];
};

/* Opening a card nobody uses would make us its master and closing it would
 * reset the menu's picture, so only look at one that a program has open. */
static int card_in_use(char client[17])
{
    DIR *proc = opendir("/proc"), *fds;
    struct dirent *p, *f;
    int found = -1;
    while (proc && (p = readdir(proc))) {
        char path[300], target[64];
        int pid = atoi(p->d_name);
        snprintf(path, sizeof(path), "/proc/%.20s/fd", p->d_name);
        if (pid <= 0 || pid == getpid() || !(fds = opendir(path)))
            continue;
        while ((f = readdir(fds))) {
            snprintf(path, sizeof(path), "/proc/%.20s/fd/%.20s", p->d_name, f->d_name);
            ssize_t n = readlink(path, target, sizeof(target) - 1);
            if (n <= 13 || strncmp(target, "/dev/dri/card", 13))
                continue;
            target[n] = 0;
            /* The card with a display, not the GPU's. */
            int fd = open(target, O_RDWR | O_CLOEXEC);
            struct drm_mode_card_res res = { 0 };
            if (fd < 0)
                continue;
            if (ioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, &res) || !res.count_crtcs) {
                close(fd);
                continue;
            }
            /* seatd holds it for the compositor. Prefer the one that draws. */
            if (found < 0 || !strcmp(client, "seatd")) {
                *client = 0;
                comm(pid, client);
            }
            if (found < 0)
                found = fd;
            else
                close(fd);
        }
        closedir(fds);
    }
    if (proc)
        closedir(proc);
    return found;
}

static bool display_sequence(struct display *d, uint64_t *sequence)
{
    struct drm_crtc_get_sequence s = { .crtc_id = d->crtc };
    if (ioctl(d->fd, DRM_IOCTL_CRTC_GET_SEQUENCE, &s) || !s.active)
        return false;
    *sequence = s.sequence;
    d->vblank = (uint64_t)s.sequence_ns;
    return true;
}

static bool display_open(struct display *d)
{
    uint32_t crtcs[8], ids[32];
    struct drm_set_client_cap cap = { DRM_CLIENT_CAP_UNIVERSAL_PLANES, 1 };
    struct drm_mode_card_res res = { .crtc_id_ptr = (uintptr_t)crtcs, .count_crtcs = 8 };
    struct drm_mode_get_plane_res planes = { .plane_id_ptr = (uintptr_t)ids, .count_planes = 32 };
    uint64_t sequence;
    d->fd = card_in_use(d->client);
    if (d->fd < 0)
        return false;
    ioctl(d->fd, DRM_IOCTL_DROP_MASTER, 0); /* in case its user just left */
    ioctl(d->fd, DRM_IOCTL_SET_CLIENT_CAP, &cap);
    if (ioctl(d->fd, DRM_IOCTL_MODE_GETRESOURCES, &res) || res.count_crtcs > 8 ||
        ioctl(d->fd, DRM_IOCTL_MODE_GETPLANERESOURCES, &planes) || planes.count_planes > 32)
        goto fail;
    for (unsigned i = 0; i < res.count_crtcs; i++) {
        struct drm_mode_crtc c = { .crtc_id = crtcs[i] };
        if (ioctl(d->fd, DRM_IOCTL_MODE_GETCRTC, &c) || !c.mode_valid || !c.mode.clock)
            continue;
        d->crtc = c.crtc_id;
        d->hz = c.mode.clock * 1000.0 / c.mode.htotal / c.mode.vtotal;
        d->period = (uint64_t)(1e9 / d->hz);
        for (unsigned j = 0; j < planes.count_planes; j++) {
            struct drm_mode_get_plane p = { .plane_id = ids[j] };
            if (!ioctl(d->fd, DRM_IOCTL_MODE_GETPLANE, &p) && p.possible_crtcs >> i & 1 &&
                d->plane_count < 16)
                d->planes[d->plane_count++] = ids[j];
        }
        if (d->plane_count && display_sequence(d, &sequence))
            return true;
    }
fail:
    close(d->fd);
    d->fd = -1;
    return false;
}

static uint64_t display_picture(struct display *d)
{
    uint64_t picture = 14695981039346656037ull;
    for (unsigned i = 0; i < d->plane_count; i++) {
        struct drm_mode_get_plane p = { .plane_id = d->planes[i] };
        ioctl(d->fd, DRM_IOCTL_MODE_GETPLANE, &p);
        picture = (picture ^ (p.crtc_id == d->crtc ? p.fb_id : 0)) * 1099511628211ull;
    }
    return picture;
}

/* --- system readings ---------------------------------------------------- */

struct reading {
    struct pt_irq irq[192];
    unsigned irqs;
    unsigned khz[STEPS];
    uint64_t clock[STEPS]; /* 10 ms units */
    unsigned steps;
    uint64_t irq_ticks[PT_CPUS], softirq_ticks[PT_CPUS], switches;
    long long gpu_active_ms, pressure_us;
    long long down_us[PT_CPUS], downs[PT_CPUS]; /* cores without power, -1: no such state */
};

static struct reading before, after;

static void take(struct reading *r)
{
    static char text[1 << 16];
    char *save, *row;
    memset(r, 0, sizeof(*r));
    if (slurp("/proc/interrupts", text, sizeof(text)) > 0)
        for (row = strtok_r(text, "\n", &save); row; row = strtok_r(NULL, "\n", &save)) {
            struct pt_irq one;
            if (!pt_irq_row(row, cpus, &one))
                continue;
            unsigned i = 0;
            while (i < r->irqs && strcmp(r->irq[i].name, one.name))
                i++;
            if (i == r->irqs) {
                if (r->irqs == sizeof(r->irq) / sizeof(*r->irq))
                    continue;
                r->irq[r->irqs++] = one;
            } else {
                for (int c = 0; c < cpus; c++)
                    r->irq[i].count[c] += one.count[c];
            }
        }
    if (slurp("/proc/stat", text, sizeof(text)) > 0)
        for (row = strtok_r(text, "\n", &save); row; row = strtok_r(NULL, "\n", &save)) {
            unsigned cpu;
            unsigned long long hard, soft;
            if (sscanf(row, "cpu%u %*u %*u %*u %*u %*u %llu %llu", &cpu, &hard, &soft) == 3 &&
                cpu < PT_CPUS) {
                r->irq_ticks[cpu] = hard;
                r->softirq_ticks[cpu] = soft;
            }
            sscanf(row, "ctxt %llu", (unsigned long long *)&r->switches);
        }
    if (slurp(PERF_CPU "stats/time_in_state", text, sizeof(text)) > 0)
        for (row = strtok_r(text, "\n", &save); row && r->steps < STEPS; row = strtok_r(NULL, "\n", &save))
            r->steps += sscanf(row, "%u %llu", &r->khz[r->steps],
                               (unsigned long long *)&r->clock[r->steps]) == 2;
    for (int i = 0; i < cpus; i++) {
        char path[80];
        snprintf(path, sizeof(path), "/sys/devices/system/cpu/cpu%d/cpuidle/state1/time", i);
        r->down_us[i] = number(path);
        memcpy(strrchr(path, '/'), "/usage", sizeof("/usage"));
        r->downs[i] = number(path);
    }
    r->gpu_active_ms = number(GPU "power/runtime_active_time");
    r->pressure_us = -1;
    if (slurp("/proc/pressure/cpu", text, sizeof(text)) > 0 && (row = strstr(text, "total=")))
        r->pressure_us = strtoll(row + 6, NULL, 10);
}

struct slow { /* sampled a few times a second */
    double volts, celsius, hottest, gpu_khz;
    unsigned n, volt_n, heat_n, gpu_n;
};

static void sample(struct slow *s)
{
    long long v;
    if (s->n++ % 8 == 0 && (v = number(BATTERY "voltage_now")) > 0) {
        s->volts += (double)v / 1000;
        s->volt_n++;
    }
    if ((v = number(GPU "devfreq/1800000.gpu/cur_freq")) > 0) {
        s->gpu_khz += (double)v / 1000;
        s->gpu_n++;
    }
    if ((v = number("/sys/class/thermal/thermal_zone0/temp")) > 0) {
        s->celsius += (double)v / 1000;
        s->heat_n++;
        if ((double)v / 1000 > s->hottest)
            s->hottest = (double)v / 1000;
    }
}

/* --- output ------------------------------------------------------------- */

/* "Name:   123 kB" in a /proc file, or -1. */
static long long field(const char *path, const char *name)
{
    char text[8192], *row;
    if (slurp(path, text, sizeof(text)) <= 0 || !(row = strstr(text, name)))
        return -1;
    return strtoll(row + strlen(name), NULL, 10);
}

static bool comma;
static void key(const char *name)
{
    printf("%s\"%s\":", comma ? "," : "", name);
    comma = true;
}
static void open_(char c) { putchar(c); comma = false; }
static void close_(char c) { putchar(c); comma = true; }
static void next_(void) { if (comma) putchar(','); comma = true; }
static void num(const char *name, double v, int digits)
{
    key(name);
    printf("%.*f", digits, v);
}
static void maybe(const char *name, bool have, double v, int digits)
{
    if (have) {
        num(name, v, digits);
    } else {
        key(name);
        fputs("null", stdout);
    }
}
static void string(const char *s)
{
    putchar('"');
    for (; *s; s++)
        if (*s == '"' || *s == '\\')
            printf("\\%c", *s);
        else if ((unsigned char)*s < 32 || (unsigned char)*s > 126)
            putchar('?');
        else
            putchar(*s);
    putchar('"');
}
static void text(const char *name, const char *s)
{
    key(name);
    string(s);
}

static const char *class_of(const struct identity *w, char out[24])
{
    const char *name = w->policy == SCHED_FIFO ? "fifo" : w->policy == SCHED_RR ? "rr" :
        w->policy == SCHED_BATCH ? "batch" : w->policy == SCHED_IDLE ? "idle" :
        w->policy == 6 ? "deadline" : "normal";
    if (w->policy == SCHED_FIFO || w->policy == SCHED_RR)
        snprintf(out, 24, "%s:%d", name, w->priority);
    else
        snprintf(out, 24, "%s:%d", name, w->nice);
    return out;
}

static int by_time(const void *a, const void *b)
{
    uint64_t x = pt_cpu_time(&line.thread[*(const unsigned *)a]);
    uint64_t y = pt_cpu_time(&line.thread[*(const unsigned *)b]);
    return x < y ? 1 : x > y ? -1 : 0;
}

static void counted(const struct group *g)
{
    maybe("mcycles", g->open && g->value[CYCLES] >= 0, g->value[CYCLES] / 1e6, 2);
    bool ran = g->open && g->value[CYCLES] > 0 && g->value[INSTRUCTIONS] > 0;
    maybe("ipc", ran, ran ? g->value[INSTRUCTIONS] / g->value[CYCLES] : 0, 3);
    if (tlb) {
        if (g->fd[L1D_REFILL] >= 0)
            maybe("dtlb_miss_per_kinst", ran, ran ? g->value[L1D_REFILL] / g->value[INSTRUCTIONS] * 1000 : 0, 3);
        if (g->fd[L2_REFILL] >= 0)
            maybe("itlb_miss_per_kinst", ran, ran ? g->value[L2_REFILL] / g->value[INSTRUCTIONS] * 1000 : 0, 3);
        return;
    }
    if (g->fd[L1D_REFILL] >= 0)
        maybe("l1d_miss_per_kinst", ran, ran ? g->value[L1D_REFILL] / g->value[INSTRUCTIONS] * 1000 : 0, 2);
    if (g->fd[L2_REFILL] >= 0) {
        maybe("l2_miss_per_kinst", ran, ran ? g->value[L2_REFILL] / g->value[INSTRUCTIONS] * 1000 : 0, 3);
        maybe("l2_refill_mb", g->value[L2_REFILL] >= 0, g->value[L2_REFILL] * 64 / 1e6, 2);
    }
}

/* --- what tracing costs ------------------------------------------------- */

/* Two threads on one CPU pass a byte back and forth: two switches a turn. */
static void *echo(void *arg)
{
    int *fd = arg;
    char byte;
    while (read(fd[0], &byte, 1) == 1 && byte != 'q')
        if (write(fd[3], &byte, 1) != 1)
            break;
    return NULL;
}

static double switch_ns(void)
{
    enum { TURNS = 4000 };
    int a[2], b[2];
    char byte = 'x';
    if (pipe(a) || pipe(b))
        die("pipe");
    int fds[4] = { a[0], a[1], b[0], b[1] };
    pid_t pid = fork();
    if (!pid) {
        echo(fds);
        _exit(0);
    }
    uint64_t best = ~0ull;
    if (counters) {
        static struct group mine, theirs;
        group_open(&mine, getpid(), -1, false);
        group_open(&theirs, pid, -1, false);
    }
    for (int round = 0; round < 5; round++) {
        uint64_t start = now_ns();
        for (int i = 0; i < TURNS; i++)
            if (write(a[1], &byte, 1) != 1 || read(b[0], &byte, 1) != 1)
                die("ping");
        uint64_t took = now_ns() - start;
        if (took < best)
            best = took;
        for (int i = 0; i < cpus && rings[i].page; i++) /* keep the ring open */
            __atomic_store_n(&rings[i].page->data_tail,
                __atomic_load_n(&rings[i].page->data_head, __ATOMIC_ACQUIRE), __ATOMIC_RELEASE);
    }
    byte = 'q';
    if (write(a[1], &byte, 1) == 1)
        waitpid(pid, NULL, 0);
    for (int i = 0; i < 4; i++)
        close(fds[i]);
    return (double)best / TURNS / 2;
}

static int cost(void)
{
    unsigned long mask = 1ul << (cpus - 1);
    syscall(SYS_sched_setaffinity, 0, sizeof(mask), &mask);
    counters = false;
    double plain = switch_ns();
    rings_open();
    double recorded = switch_ns();
    counters = true;
    double counted_too = switch_ns();
    rings_close();
    open_('{');
    num("switch_ns", plain, 0);
    num("records_add_ns", recorded - plain, 0);
    num("counters_add_ns", counted_too - recorded, 0);
    puts("}");
    return 0;
}

/* --- the trace ---------------------------------------------------------- */

static bool parse_rule(const char *s)
{
    struct rule *r = &rules[rule_count];
    const char *eq = strchr(s, '=');
    char *end;
    if (rule_count == RULES || !eq || eq == s || (size_t)(eq - s) >= sizeof(r->name))
        return false;
    memcpy(r->name, s, (size_t)(eq - s));
    r->mask = strtoul(eq + 1, &end, 16);
    if (!r->mask || r->mask >> cpus)
        return false;
    if (!strncmp(end, ",fifo:", 6)) {
        r->fifo = (int)strtol(end + 6, &end, 10);
        /* Sound runs at 83 and 88 and interrupt threads at 50. */
        if (r->fifo < 1 || r->fifo > 49)
            return false;
    } else if (!strncmp(end, ",nice:", 6)) {
        r->nice = (int)strtol(end + 6, &end, 10);
        r->set_nice = true;
        if (r->nice < -20 || r->nice > 19)
            return false;
    }
    if (*end)
        return false;
    rule_count++;
    return true;
}

int main(int argc, char **argv)
{
    double seconds = 10, warm = 1000, lead = 1000;
    unsigned top = 24;
    const char *label = "", *arm = "";
    bool measure_cost = false;
    cpus = (int)sysconf(_SC_NPROCESSORS_CONF);
    if (cpus < 1 || cpus > PT_CPUS || sysconf(_SC_NPROCESSORS_ONLN) != cpus) {
        fputs("play-trace: expects one to four CPUs, all online\n", stderr);
        return 1;
    }
    for (int i = 1; i < argc; i++) {
        const char *a = argv[i], *v = i + 1 < argc ? argv[i + 1] : NULL;
        if (!strcmp(a, "--no-counters")) counters = false;
        else if (!strcmp(a, "--cost")) measure_cost = true;
        else if (!strcmp(a, "--tlb")) {
            tlb = true;
            events[L1D_REFILL].config = tlb_events[0];
            events[L2_REFILL].config = tlb_events[1];
        }
        else if (v && !strcmp(a, "--seconds")) seconds = atof(argv[++i]);
        else if (v && !strcmp(a, "--warm")) warm = atof(argv[++i]);
        else if (v && !strcmp(a, "--lead")) lead = atof(argv[++i]);
        else if (v && !strcmp(a, "--top")) top = (unsigned)atoi(argv[++i]);
        else if (v && !strcmp(a, "--label")) label = argv[++i];
        else if (v && !strcmp(a, "--arm")) arm = argv[++i];
        else if (v && !strcmp(a, "--place") && parse_rule(v)) i++;
        else {
            fprintf(stderr, "play-trace: bad argument %s\n", a);
            return 2;
        }
    }
    if (seconds < 1 || seconds > 1800 || warm < 250 || warm > 60000 || lead < 100 || lead > 8000) {
        fputs("play-trace: 1 to 1800 seconds, 250 to 60000 ms warm, 100 to 8000 us lead\n", stderr);
        return 2;
    }
    struct rlimit files = { 16384, 16384 };
    setrlimit(RLIMIT_NOFILE, &files);
    if (measure_cost)
        return cost();

    struct sigaction action = { .sa_handler = on_signal };
    sigaction(SIGINT, &action, NULL);
    sigaction(SIGTERM, &action, NULL);
    sigaction(SIGHUP, &action, NULL);
    setvbuf(stdout, NULL, _IOFBF, 1 << 16);

    static struct group per_cpu[PT_CPUS];
    static struct pt_pictures pictures;
    struct display display = { .fd = -1 };
    struct slow slow = { 0 };
    uint64_t late_looks = 0;
    pt_begin(&line, now_ns());
    if (counters)
        for (int i = 0; i < cpus; i++)
            group_open(&per_cpu[i], -1, i, true);
    rings_open();
    visit_all();
    bool shown = display_open(&display);
    meet_all();

    uint64_t start = now_ns() + (uint64_t)(warm * 1e6), end = start + (uint64_t)(seconds * 1e9);
    uint64_t next_drain = now_ns() + DRAIN_NS, from = 0, own = 0;
    struct timespec used;
    bool tracing = false;
    for (;;) {
        uint64_t now = now_ns();
        if (!tracing && now >= start && !stopped) {
            /* Meet whoever the warm-up saw, then count from here. */
            drain(now);
            for (unsigned i = 0; counters && i < PT_THREADS; i++)
                if (who[i].group.open)
                    group_read(&who[i].group, true);
            for (int i = 0; i < cpus && counters; i++)
                group_read(&per_cpu[i], true);
            take(&before);
            clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &used);
            own = (uint64_t)used.tv_sec * 1000000000u + (uint64_t)used.tv_nsec;
            records = lost = 0;
            memset(&pictures, 0, sizeof(pictures));
            from = now_ns();
            drain(from);
            pt_reset(&line, from);
            end = from + (uint64_t)(seconds * 1e9);
            tracing = true;
        }
        if (now >= end || stopped)
            break;
        if (now >= next_drain) {
            drain(now - 200000); /* a CPU may still be writing the last ones */
            if (tracing)
                sample(&slow);
            next_drain = now + DRAIN_NS;
        }
        uint64_t next = next_drain < end ? next_drain : end;
        if (!tracing && start < next)
            next = start;
        if (shown) {
            uint64_t picture = display_picture(&display), sequence;
            if (display_sequence(&display, &sequence)) {
                now = now_ns();
                if (tracing) {
                    /* Just after a refresh we may see the next picture. */
                    late_looks += now - display.vblank < display.period / 2;
                    pt_picture(&pictures, sequence, picture);
                }
                uint64_t look = display.vblank + display.period - (uint64_t)(lead * 1e3);
                while (look <= now + 500000)
                    look += display.period;
                next = look;
            } else {
                next = now + DRAIN_NS / 4; /* the screen is off */
            }
        }
        sleep_until(next);
    }

    uint64_t until = now_ns();
    clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &used);
    own = (uint64_t)used.tv_sec * 1000000000u + (uint64_t)used.tv_nsec - own;
    take(&after);
    for (unsigned i = 0; counters && i < PT_THREADS; i++)
        if (who[i].group.open)
            group_read(&who[i].group, false);
    for (int i = 0; i < cpus && counters; i++)
        group_read(&per_cpu[i], false);
    drain(until);
    pt_settle(&line, until);
    /* Names set after a thread's first run, and what a rule changed. */
    for (unsigned i = 0; i < PT_THREADS; i++)
        if (line.thread[i].tid && pt_cpu_time(&line.thread[i]))
            describe(&who[i], line.thread[i].tid, line.thread[i].pid);
    put_back();
    rings_close();
    if (display.fd >= 0)
        close(display.fd);
    if (!tracing) {
        fputs("play-trace: stopped before the window began\n", stderr);
        return 1;
    }

    double window = (double)(until - from) / 1e9;
    unsigned uv[STEPS] = { 0 };
    uint64_t clocked[STEPS] = { 0 }, clock_sum = 0;
    for (unsigned i = 0; i < after.steps; i++)
        clock_sum += clocked[i] = after.clock[i] - before.clock[i];
    /* 1512 MHz is a user's own setting and has no voltage in our table. */
    unsigned steps = after.steps;
    while (steps && after.khz[steps - 1] > 1416000 && !clocked[steps - 1])
        steps--;
    double cycle_cost = pt_voltages(after.khz, uv, steps) ? pt_cycle_cost(after.khz, uv, clocked, steps) : 0;
    double cycles = 0;
    bool all_counted = counters && line.unknown == 0;
    for (int i = 0; i < cpus; i++) {
        all_counted &= per_cpu[i].open && per_cpu[i].value[CYCLES] >= 0;
        cycles += per_cpu[i].value[CYCLES];
    }

    /* An idle A53 stops its clock and with it the counter. An emulator does
     * not. Cycles far beyond the busy time would make the index nonsense. */
    double busy_cycles = 0, mean_khz = 0;
    for (unsigned i = 0; i < after.steps && clock_sum; i++)
        mean_khz += after.khz[i] * ((double)clocked[i] / (double)clock_sum);
    for (int i = 0; i < cpus; i++)
        busy_cycles += ((double)line.cpu[i].busy_ns / 1e6 +
                        (double)(after.irq_ticks[i] + after.softirq_ticks[i] - before.irq_ticks[i] -
                                 before.softirq_ticks[i]) * 1000 / (double)sysconf(_SC_CLK_TCK)) * mean_khz;
    bool sane = cycles < busy_cycles * 1.25 + 1e7 * window;

    struct utsname kernel;
    uname(&kernel);
    open_('{');
    num("play_trace", 1, 0);
    text("label", label);
    text("arm", arm);
    text("kernel", kernel.release);
    num("seconds", window, 3);
    if (stopped)
        num("stopped_early", 1, 0);
    key("place");
    open_('[');
    for (unsigned i = 0; i < rule_count; i++) {
        char what[96];
        int n = snprintf(what, sizeof(what), "%s=%lx", rules[i].name, rules[i].mask);
        if (rules[i].fifo)
            snprintf(what + n, sizeof(what) - (size_t)n, ",fifo:%d", rules[i].fifo);
        if (rules[i].set_nice)
            snprintf(what + n, sizeof(what) - (size_t)n, ",nice:%d", rules[i].nice);
        next_();
        string(what);
    }
    close_(']');

    key("pictures");
    if (shown && pictures.started) {
        open_('{');
        text("client", display.client);
        num("mode_hz", display.hz, 4);
        num("refreshes", (double)pictures.refreshes, 0);
        num("shown", (double)pictures.pictures, 0);
        num("per_second", (double)pictures.pictures / window, 2);
        num("usual_stay", pt_usual_stay(&pictures), 0);
        num("late", (double)pt_late(&pictures), 0);
        num("longest_stay", (double)pictures.longest, 0);
        key("stays");
        open_('{');
        for (unsigned i = 1; i < PT_STAYS; i++)
            if (pictures.stayed[i]) {
                char name[8];
                snprintf(name, sizeof(name), "%u%s", i, i == PT_STAYS - 1 ? "+" : "");
                num(name, (double)pictures.stayed[i], 0);
            }
        close_('}');
        num("refreshes_not_looked_at", (double)pictures.missed, 0);
        num("looked_late", (double)late_looks, 0);
        close_('}');
    } else {
        fputs("null", stdout);
    }

    key("cpu");
    open_('{');
    key("busy_pct");
    open_('[');
    for (int i = 0; i < cpus; i++) {
        next_();
        printf("%.1f", (double)line.cpu[i].busy_ns / window / 1e7);
    }
    close_(']');
    key("idle_exits_per_s");
    open_('[');
    for (int i = 0; i < cpus; i++) {
        next_();
        printf("%.0f", (double)line.cpu[i].idle_exits / window);
    }
    close_(']');
    num("all_idle_exits_per_s", (double)line.whole_idle_exits / window, 0);
    key("cpus_busy_pct"); /* share of time with 0, 1, 2, 3, 4 busy */
    open_('[');
    for (int i = 0; i <= cpus; i++) {
        next_();
        printf("%.1f", (double)line.together_ns[i] / window / 1e7);
    }
    close_(']');
    key("irq_pct");
    open_('[');
    for (int i = 0; i < cpus; i++) {
        next_();
        printf("%.1f", (double)(after.irq_ticks[i] + after.softirq_ticks[i] -
                                before.irq_ticks[i] - before.softirq_ticks[i]) *
                           100 / (double)sysconf(_SC_CLK_TCK) / window);
    }
    close_(']');
    key("powered_down_pct"); /* cores the kernel let lose power while idle */
    if (before.down_us[cpus - 1] >= 0) {
        open_('[');
        for (int i = 0; i < cpus; i++) {
            next_();
            printf("%.1f", (double)(after.down_us[i] - before.down_us[i]) / window / 1e4);
        }
        close_(']');
        key("power_downs_per_s");
        open_('[');
        for (int i = 0; i < cpus; i++) {
            next_();
            printf("%.0f", (double)(after.downs[i] - before.downs[i]) / window);
        }
        close_(']');
    } else {
        fputs("null", stdout);
    }
    num("switches_per_s", (double)(after.switches - before.switches) / window, 0);
    maybe("waiting_pct", after.pressure_us >= 0,
          (double)(after.pressure_us - before.pressure_us) / window / 1e4, 2);
    key("clock_pct");
    if (clock_sum) {
        open_('{');
        for (unsigned i = 0; i < after.steps; i++)
            if (clocked[i]) {
                char name[16];
                snprintf(name, sizeof(name), "%u", after.khz[i] / 1000);
                num(name, (double)clocked[i] * 100 / (double)clock_sum, 1);
            }
        close_('}');
    } else {
        fputs("null", stdout);
    }
    close_('}');

    if (counters) {
        key("counters");
        open_('[');
        for (int i = 0; i < cpus; i++) {
            next_();
            open_('{');
            counted(&per_cpu[i]);
            close_('}');
        }
        close_(']');
    }
    key("energy_model"); /* a model, never a measurement */
    if (all_counted && cycle_cost > 0 && sane) {
        open_('{');
        num("index", pt_energy_index(cycles, cycle_cost, window), 4);
        num("cycle_cost", cycle_cost, 4);
        close_('}');
    } else {
        fputs("null", stdout);
    }

    key("threads");
    open_('[');
    static unsigned order[PT_THREADS];
    unsigned count = 0;
    for (unsigned i = 0; i < PT_THREADS; i++)
        if (line.thread[i].tid && pt_cpu_time(&line.thread[i]))
            order[count++] = i;
    qsort(order, count, sizeof(*order), by_time);
    double rest_cpu = 0, rest_wakes = 0;
    for (unsigned n = 0; n < count; n++) {
        struct pt_thread *t = &line.thread[order[n]];
        struct identity *w = &who[order[n]];
        double cpu = (double)pt_cpu_time(t) / window / 1e7;
        char class[24];
        if (n >= top) {
            rest_cpu += cpu;
            rest_wakes += (double)t->wakes / window;
            continue;
        }
        next_();
        open_('{');
        text("name", w->name);
        text("process", w->process);
        num("tid", t->tid, 0);
        text("class", class_of(w, class));
        key("cpus");
        printf("\"%lx\"", w->mask);
        num("cpu_pct", cpu, 2);
        key("on_cpu_pct");
        open_('[');
        for (int i = 0; i < cpus; i++) {
            next_();
            printf("%.0f", (double)t->cpu_ns[i] * 100 / (double)pt_cpu_time(t));
        }
        close_(']');
        num("wakes_per_s", (double)t->wakes / window, 1);
        num("every_ms", pt_percentile(&t->gaps, .5) / 1000, 2);
        num("burst_us_p50", pt_percentile(&t->bursts, .5), 0);
        num("burst_us_p99", pt_percentile(&t->bursts, .99), 0);
        num("burst_us_max", (double)t->max_burst_ns / 1000, 0);
        num("moves_per_s", (double)t->moves / window, 1);
        num("preempted_per_s", (double)t->preemptions / window, 1);
        num("wait_us_max", (double)t->max_wait_ns / 1000, 0);
        if (counters) {
            counted(&w->group);
            maybe("energy_index", w->group.open && cycle_cost > 0 && w->group.value[CYCLES] >= 0,
                  pt_energy_index(w->group.value[CYCLES], cycle_cost, window), 4);
            if (w->group.open && w->group.share < .995)
                num("counted_share", w->group.share, 3);
        }
        close_('}');
    }
    close_(']');
    key("other_threads");
    open_('{');
    num("count", count > top ? count - top : 0, 0);
    num("cpu_pct", rest_cpu, 2);
    num("wakes_per_s", rest_wakes, 1);
    close_('}');

    key("interrupts_per_s");
    open_('{');
    for (unsigned i = 0; i < after.irqs; i++) {
        struct pt_irq was = { 0 };
        double sum = 0;
        for (unsigned j = 0; j < before.irqs; j++)
            if (!strcmp(before.irq[j].name, after.irq[i].name))
                was = before.irq[j];
        for (int c = 0; c < cpus; c++)
            sum += (double)(after.irq[i].count[c] - was.count[c]) / window;
        if (sum < .1)
            continue;
        next_();
        string(after.irq[i].name);
        putchar(':');
        open_('[');
        for (int c = 0; c < cpus; c++) {
            next_();
            printf("%.1f", (double)(after.irq[i].count[c] - was.count[c]) / window);
        }
        close_(']');
    }
    close_('}');

    key("gpu");
    open_('{');
    maybe("awake_pct", after.gpu_active_ms >= 0,
          (double)(after.gpu_active_ms - before.gpu_active_ms) / window / 10, 1);
    maybe("mhz_mean", slow.gpu_n, slow.gpu_n ? slow.gpu_khz / slow.gpu_n / 1000 : 0, 0);
    close_('}');
    char status[32] = "";
    if (slurp(BATTERY "status", status, sizeof(status)) > 0)
        status[strcspn(status, "\n")] = 0;
    key("battery");
    open_('{');
    text("status", status);
    maybe("mv_mean", slow.volt_n, slow.volt_n ? slow.volts / slow.volt_n : 0, 1);
    maybe("percent", number(BATTERY "capacity") >= 0, (double)number(BATTERY "capacity"), 0);
    close_('}');
    maybe("celsius_mean", slow.heat_n, slow.heat_n ? slow.celsius / slow.heat_n : 0, 1);
    maybe("celsius_max", slow.heat_n, slow.hottest, 1);

    /* Page tables: all of them, and those of the busiest thread's process. The
     * stack sits at the top of the address space, so it shows the width. */
    char status_path[48];
    snprintf(status_path, sizeof(status_path), "/proc/%d/status", count ? line.thread[order[0]].pid : 0);
    long long tables = field("/proc/meminfo", "PageTables:"), game = field(status_path, "VmPTE:");
    key("page_tables");
    open_('{');
    num("address_bits", 64 - __builtin_clzll((uint64_t)(uintptr_t)status_path), 0);
    maybe("kb", tables >= 0, (double)tables, 0);
    maybe("busiest_kb", game >= 0, (double)game, 0);
    close_('}');

    key("trace");
    open_('{');
    num("cpu_pct", (double)own / window / 1e7, 2);
    num("records", (double)records, 0);
    num("lost", (double)lost, 0);
    num("out_of_order", (double)line.late_events, 0);
    num("threads_seen", line.used, 0);
    num("threads_dropped", line.dropped, 0);
    num("unknown_ms", (double)line.unknown / 1e6, 1);
    close_('}');
    puts("}");
    return 0;
}
