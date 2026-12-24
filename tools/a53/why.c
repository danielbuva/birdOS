/* Why does this program take its cycles? Offline lab only.
 *
 * The Cortex-A53 counts the cycles in which it starts nothing, by cause. This runs a
 * command once per set of causes (six counters fit at a time) and prints one JSON line
 * with user cycles, instructions and the share of each cause. Kernel time is not in it.
 * Causes are the core's own (Arm DDI 0500, events 0xe0 to 0xe8). What is left is
 * "working": cycles that no cause claimed, which start one or two instructions.
 *
 *     why [--core N] [--rounds N] LABEL COMMAND [ARGUMENT...]
 *
 * The command must do the same work every time. Its output goes to /dev/null. */
#define _GNU_SOURCE
#include <fcntl.h>
#include <linux/perf_event.h>
#include <sched.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>

enum { SETS = 3, EACH = 6, ROUNDS = 32 };
static const struct { uint16_t event; const char *name; } sets[SETS][EACH] = {
    { { 0x08, "instructions" }, { 0xe0, "queue_empty" }, { 0xe1, "icache_wait" },
      { 0xe4, "interlock" }, { 0xe5, "address_wait" }, { 0xe7, "load_wait" } },
    { { 0xe8, "store_wait" }, { 0xe6, "simd_wait" }, { 0xe2, "itlb_wait" }, { 0xe3, "predecode" },
      { 0x10, "mispredicted" }, { 0x12, "predicted" } },
    { { 0x01, "l1i_refill" }, { 0x03, "l1d_refill" }, { 0x17, "l2_refill" }, { 0x04, "l1d_access" },
      { 0xc7, "store_buffer" }, { 0x05, "dtlb_refill" } },
};
static const int waits[][2] = { {0,1}, {0,2}, {0,3}, {0,4}, {0,5}, {1,0}, {1,1}, {1,2}, {1,3} };

static int counter(uint32_t type, uint64_t config, pid_t pid)
{
    struct perf_event_attr a = { .type = type, .size = sizeof(a), .config = config, .disabled = 1,
        .enable_on_exec = 1, .inherit = 1, .exclude_kernel = 1, .exclude_hv = 1,
        .read_format = PERF_FORMAT_TOTAL_TIME_ENABLED | PERF_FORMAT_TOTAL_TIME_RUNNING };
    return (int)syscall(SYS_perf_event_open, &a, pid, -1, -1, PERF_FLAG_FD_CLOEXEC);
}

static uint64_t value(int fd)
{
    uint64_t v[3];
    if (read(fd, v, sizeof(v)) != sizeof(v) || v[1] != v[2]) {
        fputs("why: a counter was shared or lost\n", stderr);
        exit(1);
    }
    close(fd);
    return v[0];
}

static void run(char **command, int set, int core, uint64_t *cycles, uint64_t *counts)
{
    int go[2], fds[EACH + 1], status;
    if (pipe2(go, O_CLOEXEC))
        exit(1);
    pid_t child = fork();
    if (child < 0)
        exit(1);
    if (!child) {
        char c;
        int null = open("/dev/null", O_WRONLY);
        cpu_set_t one;
        CPU_ZERO(&one);
        if (core >= 0) {
            CPU_SET((size_t)core, &one);
            if (sched_setaffinity(0, sizeof(one), &one))
                _exit(126);
        }
        if (read(go[0], &c, 1) != 1 || dup2(null, 1) < 0)
            _exit(126);
        execvp(command[0], command);
        _exit(127);
    }
    fds[EACH] = counter(PERF_TYPE_HARDWARE, PERF_COUNT_HW_CPU_CYCLES, child);
    for (int i = 0; i < EACH; i++)
        fds[i] = counter(PERF_TYPE_RAW, sets[set][i].event, child);
    for (int i = 0; i <= EACH; i++)
        if (fds[i] < 0) {
            perror("why: counters");
            kill(child, SIGKILL);
            exit(1);
        }
    if (write(go[1], "x", 1) != 1 || waitpid(child, &status, 0) != child ||
            !WIFEXITED(status) || WEXITSTATUS(status)) {
        fputs("why: the command failed\n", stderr);
        exit(1);
    }
    close(go[0]);
    close(go[1]);
    *cycles = value(fds[EACH]);
    for (int i = 0; i < EACH; i++)
        counts[i] = value(fds[i]);
}

static int order(const void *a, const void *b)
{
    uint64_t x = *(const uint64_t *)a, y = *(const uint64_t *)b;
    return x < y ? -1 : x > y;
}

int main(int argc, char **argv)
{
    int core = -1, rounds = 3, at = 1;
    for (; at + 1 < argc && !strncmp(argv[at], "--", 2); at += 2) {
        if (!strcmp(argv[at], "--core"))
            core = atoi(argv[at + 1]);
        else if (!strcmp(argv[at], "--rounds"))
            rounds = atoi(argv[at + 1]);
        else
            return 2;
    }
    if (argc - at < 2 || rounds < 1 || rounds > ROUNDS)
        return 2;
    uint64_t cycles[SETS * ROUNDS], counts[SETS][EACH] = { 0 }, best[SETS];
    for (int s = 0; s < SETS; s++) {
        best[s] = UINT64_MAX;
        for (int r = 0; r < rounds; r++) {
            uint64_t now[EACH], *c = &cycles[s * rounds + r];
            run(argv + at + 1, s, core, c, now);
            if (*c < best[s]) {     /* the least disturbed run of this set */
                best[s] = *c;
                memcpy(counts[s], now, sizeof(now));
            }
        }
    }
    int n = SETS * rounds;
    qsort(cycles, (size_t)n, sizeof(cycles[0]), order);
    printf("{\"why\":\"%s\",\"runs\":%d,\"cycles\":%lu,\"cycles_min\":%lu,\"cycles_max\":%lu", argv[at], n,
           (unsigned long)cycles[n / 2], (unsigned long)cycles[0], (unsigned long)cycles[n - 1]);
    for (int s = 0; s < SETS; s++)
        for (int i = 0; i < EACH; i++)
            printf(",\"%s\":%lu", sets[s][i].name, (unsigned long)counts[s][i]);
    double waited = 0;
    printf(",\"pct\":{");
    for (size_t i = 0; i < sizeof(waits) / sizeof(waits[0]); i++) {
        int s = waits[i][0], e = waits[i][1];
        double pct = 100.0 * (double)counts[s][e] / (double)best[s];
        waited += pct;
        printf("\"%s\":%.1f,", sets[s][e].name, pct);
    }
    printf("\"working\":%.1f}}\n", 100 - waited);
    return 0;
}
