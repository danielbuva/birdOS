/* Host checks for tools/system/bird-perf.h against a fake sysfs root.
 * Built by test-perf-modes.sh with BIRD_PERF_ROOT and BIRD_RUN in a
 * temporary directory. */
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include <sys/wait.h>
#include <sys/syscall.h>
static void settling(void);
#define PERF_SETTLE_HOOK() settling()
#include "bird-perf.h"

#define CPU_MAX PERF_CPU "scaling_max_freq"
#define OFFER PERF_CPU "scaling_available_frequencies"

static void put(const char *path, const char *text)
{
    FILE *f = fopen(path, "w");
    assert(f && fputs(text, f) >= 0 && !fclose(f));
}

static const char *get(const char *path)
{
    static char text[256];
    if (perf_read(path, text, sizeof(text)) < 0)
        return "(absent)";
    return text;
}

static bool exists(const char *path)
{
    return !access(path, F_OK);
}

static void expect(const char *path, const char *want)
{
    if (strcmp(get(path), want)) {
        fprintf(stderr, "%s: got '%s', want '%s'\n", path, get(path), want);
        exit(1);
    }
}

/* The steps the kernel offers each bin (1512 left out), from the table. */
static const char *const offers[6] = {
    "480000 720000 936000 1008000 1104000 1200000 1320000 1416000",
    "480000 600000 792000 1008000 1200000",
    "480000 720000 936000 1008000 1104000 1200000 1320000 1416000",
    "480000 720000 936000 1008000 1104000 1200000 1320000 1416000 1512000",
    "480000 600000 792000 1008000 1200000 1320000",
    "480000 720000 1008000 1104000 1200000 1320000 1416000 1512000",
};

/* Is there something for settle() to do? */
static bool owed(void)
{
    return bird_perf.cap_khz || bird_perf.hold;
}

static void fresh(void)
{
    put(CPU_MAX, "1416000\n");
    put(PERF_CPU "cpuinfo_max_freq", "1416000\n");
    put(OFFER, "480000 720000 1008000 1104000 1200000 1320000 1416000 \n"  /* C */);
    put(PERF_GPU, "simple_ondemand\n");
    unlink(PERF_MODE);
    unlink(PERF_RECORD);
    bird_perf.cap_khz = 0;
}

static bool lives(void) { return true; }
static bool gone(void) { return false; }

/* The other program, which has to wait for the lock: it is not done 100 ms on. */
static pid_t other;
static void begin_other(void (*does)(void))
{
    int status;
    other = fork();
    assert(other >= 0);
    if (!other) {
        /* A real one is another program: it has none of the lock's descriptors. */
        syscall(SYS_close_range, 3u, ~0u, 0);
        does();
        _exit(0);
    }
    usleep(100000);
    assert(!waitpid(other, &status, WNOHANG));
}
static void end_other(void)
{
    int status;
    assert(waitpid(other, &status, 0) == other && !status);
    other = 0;
}
static void owner_ends(void) { bird_perf_end(); }
static void menu_changes(void) { assert(bird_perf_now("gambatte", "balanced", lives)); }

/* The game ends between the menu's record and its writes: the owner waits. */
static bool ends_meanwhile(void)
{
    begin_other(owner_ends);
    return true;
}

static bool change_in_settle;
static void settling(void)
{
    if (change_in_settle) {
        change_in_settle = false;
        begin_other(menu_changes);
    }
}

int main(void)
{
    /* The idle floor candidate per bin (IDLE_POWER.md). Saver's cap is 1008 on all. */
    static const unsigned idle[6] = { 936000, 792000, 936000, 936000, 600000, 1008000 };
    for (int bin = 0; bin < 6; bin++) {
        assert(perf_step(offers[bin], 0) == idle[bin]);
        assert(perf_step(offers[bin], PERF_FLOOR_KHZ) == 1008000);
    }
    assert(perf_step("480000 1008000 1416000", 0) == 0);          /* no such bin */
    assert(perf_step("480000 720000 999000 1416000", 0) == 0);    /* unknown step */
    assert(perf_step("", 0) == 0);
    assert(perf_step("480000 x", 0) == 0);

    /* Balanced, the default: nothing is written and no record exists. */
    fresh();
    bird_perf_begin("gambatte", false);
    assert(!owed() && !exists(PERF_RECORD));
    expect(PERF_GPU, "simple_ondemand");
    put(PERF_MODE, "balanced\n");
    bird_perf_begin("mupen64plus_next", false);
    assert(!exists(PERF_RECORD));
    put(PERF_MODE, "turbo\n");                                     /* unknown word */
    bird_perf_begin("gambatte", false);
    assert(!exists(PERF_RECORD));
    bird_perf_end();                                               /* no record: no-op */
    expect(CPU_MAX, "1416000");

    /* Performance: the GPU is held once the game runs, and given back after. */
    fresh();
    put(PERF_MODE, "performance\n");
    bird_perf_begin("mupen64plus_next", false);
    expect(PERF_RECORD, "version=1 cpu=0 gpu=simple_ondemand");
    expect(PERF_GPU, "simple_ondemand");
    assert(owed());
    bird_perf_settle();
    expect(PERF_GPU, "performance");
    assert(!owed());
    bird_perf_end();
    assert(!owed());
    expect(PERF_GPU, "simple_ondemand");
    expect(CPU_MAX, "1416000");
    assert(!exists(PERF_RECORD));

    /* Saver: a light core is capped only at settle; launch is full speed. */
    fresh();
    put(PERF_MODE, "saver");
    bird_perf_begin("gambatte", false);
    expect(PERF_RECORD, "version=1 cpu=1 gpu=");
    expect(CPU_MAX, "1416000");
    expect(PERF_GPU, "simple_ondemand");
    assert(owed());
    bird_perf_settle();
    expect(CPU_MAX, "1008000");
    expect(PERF_GPU, "simple_ondemand");
    assert(!owed());
    /* Heat lowered the effective limit meanwhile. The menu gets the top. */
    put(CPU_MAX, "1008000\n");
    bird_perf_end();
    expect(CPU_MAX, "1416000");
    assert(!exists(PERF_RECORD));

    /* Saver leaves heavy and unknown cores alone; the reader is capped. */
    fresh();
    put(PERF_MODE, "saver\n");
    bird_perf_begin("flycast", false);
    bird_perf_begin("mupen64plus_next", false);
    assert(!exists(PERF_RECORD) && !owed());
    bird_perf_begin("koreader", true);
    assert(exists(PERF_RECORD) && owed());
    bird_perf_end();
    assert(!owed());                                /* exit before settle */
    expect(CPU_MAX, "1416000");

    /* An unknown bin keeps full speed but still records and restores. */
    fresh();
    put(PERF_MODE, "saver\n");
    put(OFFER, "480000 999000 1416000\n");
    bird_perf_begin("snes9x", false);
    assert(!owed() && exists(PERF_RECORD));
    bird_perf_end();
    assert(!exists(PERF_RECORD));

    /* A dead owner's record is restored before a new launch records. */
    fresh();
    put(PERF_RECORD, "version=1 cpu=0 gpu=simple_ondemand\n");
    put(PERF_GPU, "performance\n");
    put(PERF_MODE, "saver\n");
    bird_perf_begin("mgba", false);
    expect(PERF_GPU, "simple_ondemand");
    expect(PERF_RECORD, "version=1 cpu=1 gpu=");
    bird_perf_end();

    /* A damaged record lifts the CPU ceiling and leaves the GPU alone. */
    fresh();
    put(CPU_MAX, "1008000\n");
    put(PERF_GPU, "performance\n");
    put(PERF_RECORD, "garbage");
    bird_perf_end();
    expect(CPU_MAX, "1416000");
    expect(PERF_GPU, "performance");
    assert(!exists(PERF_RECORD));
    fresh();
    put(PERF_RECORD, "");
    put(CPU_MAX, "1008000\n");
    bird_perf_end();
    expect(CPU_MAX, "1416000");
    assert(!exists(PERF_RECORD));
    /* A GPU value that is not a governor name is never written back. */
    fresh();
    put(PERF_RECORD, "version=1 cpu=0 gpu=../../x\n");
    bird_perf_end();
    expect(PERF_GPU, "simple_ondemand");

    /* No record can be written: nothing changes. */
    fresh();
    put(PERF_MODE, "performance\n");
    assert(!chmod(BIRD_RUN, 0500));
    if (access(BIRD_RUN "/probe", F_OK) && open(BIRD_RUN "/probe", O_CREAT | O_WRONLY, 0644) < 0) {
        bird_perf_begin("gambatte", false);
        expect(PERF_GPU, "simple_ondemand");
        assert(!exists(PERF_RECORD));
    }
    assert(!chmod(BIRD_RUN, 0755));
    /* The in-game menu changes a running game: the CPU at once, the GPU once it goes on,
     * and both put back after the game. */
    put(PERF_MODE, "balanced\n");
    fresh();
    assert(bird_perf_now("gambatte", "performance", lives));
    expect(PERF_GPU, "simple_ondemand");                           /* not while the menu is up */
    expect(CPU_MAX, "1416000");
    expect(PERF_RECORD, "version=1 cpu=1 gpu=simple_ondemand live=1");
    bird_perf_gpu("performance", lives);
    expect(PERF_GPU, "performance");
    assert(bird_perf_now("gambatte", "saver", lives));
    expect(CPU_MAX, "1008000");
    bird_perf_gpu("saver", lives);
    expect(PERF_GPU, "simple_ondemand");                           /* what it was, not what we set */
    assert(bird_perf_now("mupen64plus_next", "saver", lives));     /* Saver slows light cores only */
    expect(CPU_MAX, "1416000");
    assert(bird_perf_now("gambatte", "saver", lives) && bird_perf_now("gambatte", "balanced", lives));
    expect(CPU_MAX, "1416000");
    assert(bird_perf_now("gambatte", "saver", lives));
    bird_perf_end();
    expect(CPU_MAX, "1416000");
    expect(PERF_GPU, "simple_ondemand");
    assert(!exists(PERF_RECORD));
    bird_perf_gpu("performance", lives);                           /* after the game: nothing */
    expect(PERF_GPU, "simple_ondemand");

    /* A game that is gone, or closing behind the menu, is not changed. */
    assert(!bird_perf_now("gambatte", "saver", gone));
    assert(!exists(PERF_RECORD));
    expect(CPU_MAX, "1416000");
    put(PERF_CLOSING, "closing\n");
    assert(!bird_perf_now("gambatte", "saver", lives));
    assert(!exists(PERF_RECORD));
    expect(CPU_MAX, "1416000");
    assert(!unlink(PERF_CLOSING));
    assert(bird_perf_now("gambatte", "performance", lives));
    put(PERF_CLOSING, "closing\n");
    bird_perf_gpu("performance", lives);
    expect(PERF_GPU, "simple_ondemand");
    assert(!unlink(PERF_CLOSING));
    bird_perf_end();

    /* The owner's end between the menu's record and its writes. */
    assert(bird_perf_now("gambatte", "saver", ends_meanwhile));
    end_other();
    expect(CPU_MAX, "1416000");
    assert(!exists(PERF_RECORD));

    /* A change between the settle's reading and its writing: the change stays. */
    fresh();
    perf_override = "saver";
    bird_perf_begin("gambatte", false);
    change_in_settle = true;
    bird_perf_settle();
    end_other();
    expect(CPU_MAX, "1416000");
    bird_perf_end();

    /* Chosen in the game before the start's own mode was due: that one is dropped. */
    fresh();
    perf_override = "saver";
    bird_perf_begin("gambatte", false);
    assert(owed());
    assert(bird_perf_now("gambatte", "balanced", lives));
    bird_perf_settle();
    assert(!owed());
    expect(CPU_MAX, "1416000");
    bird_perf_end();
    assert(!exists(PERF_RECORD));
    fresh();
    perf_override = "performance";
    bird_perf_begin("gambatte", false);
    assert(bird_perf_now("gambatte", "saver", lives));
    bird_perf_settle();
    expect(PERF_GPU, "simple_ondemand");
    expect(CPU_MAX, "1008000");
    bird_perf_end();
    expect(CPU_MAX, "1416000");
    perf_override = NULL;

    puts("perf modes ok");
    return 0;
}
