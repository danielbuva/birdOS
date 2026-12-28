/* Host checks for tools/a53/play-trace.h: known switches, pictures,
 * interrupt rows and clocks in, known answers out. No device, no kernel. */
#include <fcntl.h>
#include <errno.h>
#include <unistd.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#pragma GCC diagnostic ignored "-Wunused-function"
#include "bird-perf.h"
#include "../a53/play-trace.h"

static int failed;
#define CHECK(x) do { if (!(x)) { failed = 1; printf("line %d: %s\n", __LINE__, #x); } } while (0)
#define US 1000ull
#define MS 1000000ull

static bool near(double a, double b, double part)
{
    return a >= b * (1 - part) && a <= b * (1 + part);
}

/* Both records of one switch: from leaves, to arrives. */
static void swap(struct pt_timeline *t, int cpu, uint64_t at, int from, int to, bool preempted)
{
    pt_switch(t, cpu, at, from, from, to, true, preempted);
    pt_switch(t, cpu, at + 1 * US, to, to, from, false, false);
}

static void timeline(void)
{
    struct pt_timeline *t = calloc(1, sizeof(*t));
    pt_begin(t, 0);
    /* 7 wakes on CPU 1, is pushed out by 9 for 300 us, moves to CPU 2. */
    swap(t, 1, 10 * MS, 0, 7, false);
    CHECK(pt_find(t, 7, false)->wakes == 1 && t->busy == 1);
    swap(t, 1, 11 * MS, 7, 9, true);
    CHECK(t->busy == 1 && t->cpu[1].idle_exits == 1);
    pt_switch(t, 2, 11 * MS + 301 * US, 7, 7, 0, false, false);
    CHECK(t->busy == 2 && t->whole_idle_exits == 1);
    struct pt_thread *seven = pt_find(t, 7, false), *nine = pt_find(t, 9, false);
    CHECK(seven->moves == 1 && seven->wakes == 1 && seven->preemptions == 1);
    CHECK(seven->wait_ns == 301 * US && seven->max_wait_ns == 301 * US);
    swap(t, 2, 12 * MS + 301 * US, 7, 0, false);
    swap(t, 1, 13 * MS, 9, 0, false);
    CHECK(t->busy == 0);
    /* One wakeup's work is one burst, across the preemption and the move. */
    CHECK(seven->bursts.count == 1 && near(pt_percentile(&seven->bursts, .5), 1999, .07));
    CHECK(seven->cpu_ns[1] == 999 * US && seven->cpu_ns[2] == 1 * MS);
    CHECK(nine->max_burst_ns == 2 * MS - 1 * US);
    pt_settle(t, 20 * MS);
    /* CPUs 0 and 3 never wrote a record, so what they did is unknown. */
    CHECK(t->unknown == 2 * 20 * MS + 10 * MS + 11 * MS + 301 * US);
    uint64_t sum = 0;
    for (int i = 0; i <= PT_CPUS; i++)
        sum += t->together_ns[i];
    CHECK(sum == 20 * MS);
    CHECK(near((double)t->together_ns[2], 1 * MS, .01));

    /* The warm-up is forgotten, who runs is not: 5 runs into the window. */
    swap(t, 0, 21 * MS, 0, 5, false);
    pt_reset(t, 30 * MS);
    pt_settle(t, 40 * MS);
    CHECK(pt_cpu_time(pt_find(t, 5, false)) == 10 * MS && !pt_cpu_time(seven));
    CHECK(t->cpu[0].busy_ns == 10 * MS && t->together_ns[1] == 10 * MS);
    /* Out of order is counted and never runs time backwards. */
    pt_switch(t, 0, 39 * MS, 5, 5, 0, true, false);
    CHECK(t->late_events == 1 && t->busy == 0 && pt_cpu_time(pt_find(t, 5, false)) == 10 * MS);
    /* A lost way in: the way out still says who ran. */
    pt_switch(t, 3, 50 * MS, 6, 6, 0, true, false);
    CHECK(t->busy == 0 && pt_find(t, 6, false)->last_cpu == 3);
    free(t);

    /* A 60 Hz thread and a full table. */
    t = calloc(1, sizeof(*t));
    pt_begin(t, 0);
    for (int i = 1; i <= 100; i++) {
        swap(t, 0, (uint64_t)i * 16667 * US, 0, 60, false);
        swap(t, 0, (uint64_t)i * 16667 * US + 2500 * US, 60, 0, false);
    }
    struct pt_thread *p = pt_find(t, 60, false);
    CHECK(p->wakes == 100 && near(pt_percentile(&p->gaps, .5), 16667, .065));
    CHECK(near(pt_percentile(&p->bursts, .99), 2500, .065) && t->cpu[0].idle_exits == 100);
    for (int i = 1; i < 3000; i++)
        pt_find(t, i, true);
    CHECK(t->used == PT_THREADS - 1 && t->dropped > 0 && pt_find(t, 60, false) == p);
    CHECK(!pt_find(t, 0, true) && !pt_find(t, -1, true));
    free(t);
}

static void histogram(void)
{
    for (double us = 1; us < 1e8; us *= 1.037)
        CHECK(near(pt_bucket_us(pt_bucket((uint64_t)(us * 1000))), us, .065));
    CHECK(pt_bucket(~0ull) == PT_BUCKETS - 1 && pt_bucket(0) == 0);
}

static void pictures(void)
{
    /* 60 a second with one held for three: one late picture. */
    struct pt_pictures f = { 0 };
    uint64_t picture = 0;
    for (uint64_t s = 1; s <= 100; s++)
        pt_picture(&f, s, s == 50 || s == 51 ? picture : ++picture);
    CHECK(f.refreshes == 99 && f.missed == 0 && pt_usual_stay(&f) == 1);
    CHECK(pt_late(&f) == 1 && f.longest == 3 && f.stayed[3] == 1);

    /* 30 a second is on time at two refreshes each. */
    memset(&f, 0, sizeof(f));
    for (uint64_t s = 1; s <= 100; s++)
        pt_picture(&f, s, s / 2);
    CHECK(pt_usual_stay(&f) == 2 && pt_late(&f) == 0);

    /* Refreshes nobody looked at are owned up to, not called late frames. */
    memset(&f, 0, sizeof(f));
    for (uint64_t s = 1; s <= 100; s += s == 40 ? 3 : 1)
        pt_picture(&f, s, s);
    CHECK(f.refreshes == 99 && f.missed == 2);
    pt_picture(&f, 100, 12345); /* the same refresh again: nothing */
    CHECK(f.refreshes == 99);
}

static void interrupts(void)
{
    struct pt_irq r;
    /* Rows as Linux 7.0 prints them on arm64 (guest, four CPUs). */
    CHECK(pt_irq_row(" 11:        430        348        316        528     GICv2  27 Level     arch_timer\n", 4, &r));
    CHECK(!strcmp(r.name, "arch_timer") && r.count[0] == 430 && r.count[3] == 528);
    CHECK(pt_irq_row(" 45:   9 0 0 0     GICv2  95 Level     5070000.adc, other name\n", 4, &r));
    CHECK(!strcmp(r.name, "5070000.adc, other name"));
    CHECK(pt_irq_row("IPI0:         12          3          0          7       Rescheduling interrupts\n", 4, &r));
    CHECK(!strcmp(r.name, "Rescheduling interrupts") && r.count[1] == 3);
    CHECK(!pt_irq_row("           CPU0       CPU1       CPU2       CPU3       \n", 4, &r));
    CHECK(!pt_irq_row("Err:          0\n", 4, &r));
}

static void energy(void)
{
    /* Bin 5, B's: 1008 MHz at 0.95 V, 1416 at 1.15. The index counts from 1.10 V. */
    const unsigned five[] = { 480000, 720000, 1008000, 1104000, 1200000, 1320000, 1416000 };
    const unsigned strange[] = { 480000, 999000 };
    unsigned uv[7];
    CHECK(pt_voltages(five, uv, 7) && uv[2] == 950000 && uv[6] == 1150000);
    uint64_t top[7] = { [6] = 1000 }, low[7] = { [2] = 1000 }, half[7] = { [2] = 1416, [6] = 1008 };
    CHECK(near(pt_cycle_cost(five, uv, top, 7), 1.3225 / 1.21, 1e-9));
    CHECK(near(pt_cycle_cost(five, uv, low, 7), .9025 / 1.21, 1e-9));
    CHECK(near(pt_cycle_cost(five, uv, half, 7), (1.3225 + .9025) / 1.21 / 2, 1e-9));
    CHECK(near(pt_energy_index(1.416e10, 1, 10), 1, 1e-9));
    CHECK(!pt_voltages(strange, uv, 2));
    uv[6] = 0;
    CHECK(pt_cycle_cost(five, uv, top, 7) == 0); /* unknown voltage: no answer */
    CHECK(pt_cycle_cost(five, uv, (uint64_t[7]){ 0 }, 7) == 0);
}

int main(void)
{
    timeline();
    histogram();
    pictures();
    interrupts();
    energy();
    puts(failed ? "FAILED" : "play-trace arithmetic: ok");
    return failed;
}
