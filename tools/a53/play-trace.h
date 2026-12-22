/* The arithmetic behind play-trace.c, kept free of system calls so a host
 * test can replay events through it: who ran where, for how long, how often
 * each thread woke, which pictures stayed too long, and the energy model.
 * Times are CLOCK_MONOTONIC nanoseconds. */
#ifndef BIRD_PLAY_TRACE_H
#define BIRD_PLAY_TRACE_H
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define PT_CPUS 4
#define PT_THREADS 1024 /* a power of two */
#define PT_BUCKETS 232

/* Eight buckets per power of two from 1 us to 9 minutes, each read as its
 * middle, so a percentile is within 6%. */
struct pt_hist {
    uint32_t bucket[PT_BUCKETS];
    uint64_t count;
};

static unsigned pt_bucket(uint64_t ns)
{
    uint64_t parts = ns / 125; /* eighths of a microsecond */
    if (parts < 8)
        return 0;
    unsigned top = 63 - (unsigned)__builtin_clzll(parts);
    unsigned at = (top - 3) * 8 + (unsigned)(parts >> (top - 3) & 7);
    return at < PT_BUCKETS ? at : PT_BUCKETS - 1;
}

/* The middle of a bucket in microseconds. */
static double pt_bucket_us(unsigned at)
{
    return (double)(1ull << at / 8) * (1 + (at % 8 + .5) / 8);
}

static void pt_add(struct pt_hist *h, uint64_t ns)
{
    h->bucket[pt_bucket(ns)]++;
    h->count++;
}

static double pt_percentile(const struct pt_hist *h, double p)
{
    uint64_t want = (uint64_t)(p * (double)h->count + 0.999999), seen = 0;
    if (!h->count)
        return 0;
    for (unsigned i = 0; i < PT_BUCKETS; i++)
        if ((seen += h->bucket[i]) >= want && h->bucket[i])
            return pt_bucket_us(i);
    return pt_bucket_us(PT_BUCKETS - 1);
}

struct pt_thread {
    int tid; /* 0 marks a free slot: the idle tasks are never stored */
    int pid;
    int last_cpu;      /* -1 before the first run */
    bool preempted;    /* left while it still wanted to run */
    uint64_t left_ns;  /* when it last left a CPU */
    uint64_t woke_ns;  /* when its last wakeup was served */
    uint64_t burst_ns; /* CPU time since that wakeup */
    uint64_t cpu_ns[PT_CPUS];
    uint64_t wakes, preemptions, moves, max_burst_ns, wait_ns, max_wait_ns;
    struct pt_hist bursts, gaps;
};

struct pt_cpu {
    int tid; /* -1 unknown, 0 idle */
    bool busy;
    uint64_t since;
    uint64_t busy_ns, unknown_ns, idle_exits;
};

struct pt_timeline {
    struct pt_thread thread[PT_THREADS];
    struct pt_cpu cpu[PT_CPUS];
    unsigned used, dropped;
    unsigned busy;            /* CPUs with something on them */
    uint64_t busy_since;
    uint64_t together_ns[PT_CPUS + 1]; /* time with exactly n CPUs busy */
    uint64_t whole_idle_exits;
    uint64_t unknown;         /* set by pt_settle: ns nobody could be named for */
    uint64_t late_events;     /* arrived out of order: should stay 0 */
    uint64_t now;
};

/* t starts zeroed: clearing it here would touch 2 MB nobody needs. */
static void pt_begin(struct pt_timeline *t, uint64_t now)
{
    for (int i = 0; i < PT_CPUS; i++) {
        t->cpu[i].tid = -1;
        t->cpu[i].since = now;
    }
    t->busy_since = t->now = now;
}

/* NULL when the table is full or make is false and tid is new. */
static struct pt_thread *pt_find(struct pt_timeline *t, int tid, bool make)
{
    unsigned at = (unsigned)tid * 2654435761u >> 22;
    if (tid <= 0)
        return NULL;
    for (unsigned i = 0; i < PT_THREADS; i++, at++) {
        struct pt_thread *p = &t->thread[at % PT_THREADS];
        if (p->tid == tid)
            return p;
        if (p->tid)
            continue;
        if (!make || t->used >= PT_THREADS - 1) {
            t->dropped += make;
            return NULL;
        }
        t->used++;
        p->tid = tid;
        p->last_cpu = -1;
        return p;
    }
    return NULL;
}

/* Close the span a CPU has been in and count it. */
static void pt_charge(struct pt_timeline *t, int cpu, uint64_t now)
{
    struct pt_cpu *c = &t->cpu[cpu];
    uint64_t span = now > c->since ? now - c->since : 0;
    c->since = now;
    if (c->tid < 0)
        c->unknown_ns += span;
    if (c->busy)
        c->busy_ns += span;
    struct pt_thread *p = pt_find(t, c->tid, false);
    if (p) {
        p->cpu_ns[cpu] += span;
        p->burst_ns += span;
    }
}

static void pt_level(struct pt_timeline *t, uint64_t now)
{
    t->together_ns[t->busy] += now > t->busy_since ? now - t->busy_since : 0;
    t->busy_since = now;
}

static void pt_set_busy(struct pt_timeline *t, struct pt_cpu *c, bool busy, uint64_t now)
{
    if (c->busy == busy)
        return;
    pt_level(t, now);
    c->busy = busy;
    if (busy) {
        c->idle_exits++;
        t->whole_idle_exits += !t->busy++;
    } else {
        t->busy--;
    }
}

/* One context-switch record. The kernel writes a pair on the same CPU: the
 * old task going out, then the new one coming in, each naming the other.
 * tid 0 is that CPU's idle task. preempted: the task still wanted to run.
 * Records must come in time order over all CPUs. */
static struct pt_thread *pt_switch(struct pt_timeline *t, int cpu, uint64_t now, int pid,
                                   int tid, int other, bool out, bool preempted)
{
    struct pt_cpu *c = &t->cpu[cpu];
    struct pt_thread *p = pt_find(t, tid, true);
    if (now < t->now) {
        t->late_events++;
        now = t->now;
    }
    t->now = now;
    if (p)
        p->pid = pid;
    if (out) {
        /* It ran here even if its way in was lost or came before us. */
        pt_charge(t, cpu, now);
        /* Between the two records of one switch the CPU is not idle. */
        pt_set_busy(t, c, other != 0, now);
        c->tid = 0;
        if (!p)
            return NULL;
        p->last_cpu = cpu;
        p->left_ns = now;
        p->preempted = preempted;
        p->preemptions += preempted;
        if (!preempted) {
            pt_add(&p->bursts, p->burst_ns);
            if (p->burst_ns > p->max_burst_ns)
                p->max_burst_ns = p->burst_ns;
            p->burst_ns = 0;
        }
        return p;
    }
    pt_charge(t, cpu, now);
    c->tid = tid;
    pt_set_busy(t, c, tid != 0, now);
    if (!p)
        return NULL;
    if (p->last_cpu >= 0 && p->last_cpu != cpu)
        p->moves++;
    if (p->preempted) {
        uint64_t wait = now > p->left_ns ? now - p->left_ns : 0;
        p->wait_ns += wait;
        if (wait > p->max_wait_ns)
            p->max_wait_ns = wait;
    } else {
        p->wakes++;
        if (p->woke_ns)
            pt_add(&p->gaps, now - p->woke_ns);
        p->woke_ns = now;
    }
    p->preempted = false;
    p->last_cpu = cpu;
    return p;
}

/* Charge every CPU up to now without changing who runs. */
static void pt_settle(struct pt_timeline *t, uint64_t now)
{
    for (int i = 0; i < PT_CPUS; i++)
        pt_charge(t, i, now);
    pt_level(t, now);
    t->now = now;
    t->unknown = 0;
    for (int i = 0; i < PT_CPUS; i++)
        t->unknown += t->cpu[i].unknown_ns;
}

/* Forget what was counted during the warm-up. Who runs where stays known. */
static void pt_reset(struct pt_timeline *t, uint64_t now)
{
    pt_settle(t, now);
    for (int i = 0; i < PT_CPUS; i++)
        t->cpu[i].busy_ns = t->cpu[i].unknown_ns = t->cpu[i].idle_exits = 0;
    memset(t->together_ns, 0, sizeof(t->together_ns));
    t->whole_idle_exits = t->late_events = 0;
    for (unsigned i = 0; i < PT_THREADS; i++) {
        struct pt_thread *p = &t->thread[i];
        if (!p->tid)
            continue;
        memset(p->cpu_ns, 0, sizeof(p->cpu_ns));
        p->wakes = p->preemptions = p->moves = p->max_burst_ns = 0;
        p->wait_ns = p->max_wait_ns = p->burst_ns = 0;
        memset(&p->bursts, 0, sizeof(p->bursts));
        memset(&p->gaps, 0, sizeof(p->gaps));
    }
}

static uint64_t pt_cpu_time(const struct pt_thread *p)
{
    uint64_t sum = 0;
    for (int i = 0; i < PT_CPUS; i++)
        sum += p->cpu_ns[i];
    return sum;
}

/* Pictures. Once per refresh, just before it, the caller passes the refresh
 * counter and a number that changes with every new picture (the ids of the
 * framebuffers on screen). A picture is late when it stays longer than most:
 * a game that draws 30 a second shows each picture twice, and that is on
 * time. */
#define PT_STAYS 16
struct pt_pictures {
    bool started;
    uint64_t sequence, picture;
    uint64_t refreshes, pictures, missed, stay;
    uint64_t stayed[PT_STAYS]; /* [n]: pictures shown for n refreshes */
    uint64_t longest;
};

static void pt_picture(struct pt_pictures *f, uint64_t sequence, uint64_t picture)
{
    if (!f->started) {
        f->started = true;
        f->sequence = sequence;
        f->picture = picture;
        return;
    }
    uint64_t passed = sequence - f->sequence;
    if (!passed)
        return;
    f->sequence = sequence;
    f->refreshes += passed;
    f->missed += passed - 1; /* refreshes nobody looked at */
    if (picture == f->picture) {
        f->stay += passed;
        return;
    }
    /* The first picture's start was not seen. */
    if (f->pictures++) {
        uint64_t stay = f->stay + 1;
        f->stayed[stay < PT_STAYS ? stay : PT_STAYS - 1]++;
        if (stay > f->longest)
            f->longest = stay;
    }
    f->stay = passed - 1;
    f->picture = picture;
}

static unsigned pt_usual_stay(const struct pt_pictures *f)
{
    unsigned usual = 0;
    for (unsigned i = 1; i < PT_STAYS; i++)
        if (f->stayed[i] > (usual ? f->stayed[usual] : 0))
            usual = i;
    return usual;
}

static uint64_t pt_late(const struct pt_pictures *f)
{
    uint64_t late = 0;
    for (unsigned i = pt_usual_stay(f) + 1; i < PT_STAYS; i++)
        late += f->stayed[i];
    return late;
}

/* One /proc/interrupts row. Counts follow the first colon, the name follows
 * the last run of two spaces. */
struct pt_irq {
    char name[48];
    uint64_t count[PT_CPUS];
};

static bool pt_irq_row(const char *line, int cpus, struct pt_irq *row)
{
    const char *p = strchr(line, ':'), *name;
    memset(row, 0, sizeof(*row));
    if (!p || cpus > PT_CPUS)
        return false;
    p++;
    for (int i = 0; i < cpus; i++) {
        char *end;
        row->count[i] = strtoull(p, &end, 10);
        if (end == p)
            return false; /* the header, or Err: with one number */
        p = end;
    }
    size_t length = strcspn(p, "\n");
    while (length && p[length - 1] == ' ')
        length--;
    name = p + length;
    while (name > p + 1 && !(name[-1] == ' ' && name[-2] == ' '))
        name--;
    length -= (size_t)(name - p);
    if (!length || name <= p + 1) { /* no name: keep the row's own label */
        name = line + strspn(line, " ");
        length = strcspn(name, ":");
    }
    if (length >= sizeof(row->name))
        length = sizeof(row->name) - 1;
    memcpy(row->name, name, length);
    return true;
}

/* The energy model: a cycle at voltage V costs V^2, against 1.10 V. An idle
 * core's clock stops, so its cycles do not count. Leakage, memory, GPU,
 * panel and radios are not in it. time[i] is the clock residency in any
 * unit; busy cycles are assumed to spread over the steps as time does.
 * Returns the cost of a cycle, 0 when a step has no known voltage. */
#define PT_FULL_KHZ 1416000.0
#define PT_FULL_UV 1100000.0
static double pt_cycle_cost(const unsigned *khz, const unsigned *uv, const uint64_t *time, unsigned n)
{
    double cycles = 0, cost = 0;
    for (unsigned i = 0; i < n; i++) {
        double c = (double)khz[i] * (double)time[i], v = uv[i] / PT_FULL_UV;
        if (c > 0 && !uv[i])
            return 0;
        cycles += c;
        cost += c * v * v;
    }
    return cycles > 0 ? cost / cycles : 0;
}

/* 1.0 is one core busy for the whole window at 1416 MHz and 1.10 V. */
static double pt_energy_index(double cycles, double cycle_cost, double seconds)
{
    return seconds > 0 ? cycles * cycle_cost / (PT_FULL_KHZ * 1000 * seconds) : 0;
}

/* The unit's bin from the steps it offers, against the table we ship in
 * bird-perf.h, then the voltage of each step. False when no bin fits. */
static bool pt_voltages(const unsigned *khz, unsigned *uv, unsigned n)
{
    for (unsigned bin = 0; bin < 6; bin++) {
        unsigned steps = 0, have = 0;
        for (size_t i = 0; i < PERF_STEPS; i++)
            steps += perf_steps[i].bins >> bin & 1;
        for (unsigned i = 0; i < n; i++) {
            uv[i] = 0;
            for (size_t j = 0; j < PERF_STEPS; j++)
                if (perf_steps[j].khz == khz[i] && perf_steps[j].bins >> bin & 1) {
                    uv[i] = perf_steps[j].uv[bin];
                    have++;
                }
        }
        if (have == steps && have)
            return true;
    }
    return false;
}
#endif
