/* What this Cortex-A53 does with short instruction sequences. Offline lab only.
 *
 * core_model.py writes the sequences (core-model.S). This runs each one on one core
 * and prints cycles, instructions and, for the sequences that ask for it, the core's
 * own reasons for waiting. Plain user code: it writes nothing but its output, changes
 * no clock and needs no install. Static, so it runs from /tmp of any unit.
 *
 *     core-model [--core N] [--only WORD] >rows.jsonl
 *     core-model --dry 1        each sequence a few times without counters, for a host
 *     core-model --marks 1      the same loops between two marks, for the model in cycles.c
 */
#define _GNU_SOURCE
#include <linux/perf_event.h>
#include <sched.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <unistd.h>

struct test {
    const char *name;
    void (*run)(uint64_t loops, void *data, void *other);
    uint32_t loops, copies;     /* copies: how often the sequence stands in one loop */
    uint32_t why;               /* 1: also read the reasons for waiting */
    uint32_t shift, shift_other;
};
extern const struct test bird_tests[];
extern const uint32_t bird_test_count;

enum { GROUP = 6, REPEATS = 5, DATA = 16 << 20, CHASE = 64 << 20 };

/* Arm's Cortex-A53 TRM, performance monitor events. The first group runs for every
 * test. A group never holds more than the core's six counters, so nothing is scaled. */
static const uint64_t events[][GROUP] = {
    { 0x08 },
    { 0x08, 0xe0, 0xe1, 0xe3, 0xe4, 0xe5 },
    { 0x08, 0xe6, 0xe7, 0xe8, 0xc7, 0x10 },
    { 0x08, 0x01, 0x03, 0x12, 0x17, 0xc2 },
};
static const char *const names[][GROUP] = {
    { "instructions" },
    { "", "queue_empty", "icache_wait", "predecode", "interlock", "address_wait" },
    { "", "simd_wait", "load_wait", "store_wait", "store_buffer", "mispredicted" },
    { "", "l1i_refill", "l1d_refill", "predicted", "l2_refill", "prefetch" },
};
enum { GROUPS = sizeof(events) / sizeof(events[0]) };
static int fds[GROUPS][GROUP + 1], members[GROUPS];

static int counter(uint32_t type, uint64_t config, int leader)
{
    struct perf_event_attr a = { .type = type, .size = sizeof(a), .config = config,
        .disabled = leader < 0, .exclude_kernel = 1, .exclude_hv = 1, .read_format =
        PERF_FORMAT_GROUP | PERF_FORMAT_TOTAL_TIME_ENABLED | PERF_FORMAT_TOTAL_TIME_RUNNING };
    return (int)syscall(SYS_perf_event_open, &a, 0, -1, leader, PERF_FLAG_FD_CLOEXEC);
}

static void open_groups(void)
{
    for (int g = 0; g < GROUPS; g++) {
        fds[g][0] = counter(PERF_TYPE_HARDWARE, PERF_COUNT_HW_CPU_CYCLES, -1);
        members[g] = 1;
        for (int i = 0; i < GROUP && events[g][i]; i++, members[g]++)
            fds[g][i + 1] = counter(PERF_TYPE_RAW, events[g][i], fds[g][0]);
        for (int i = 0; i < members[g]; i++)
            if (fds[g][i] < 0) {
                perror("core-model: counters");
                exit(1);
            }
    }
}

/* The run with the fewest cycles: an interrupt can only add some. */
static void measure(const struct test *t, int g, void *data, void *other, uint64_t *best)
{
    best[0] = UINT64_MAX;
    for (int r = 0; r < REPEATS; r++) {
        uint64_t v[3 + GROUP + 1] = { 0 };
        ioctl(fds[g][0], PERF_EVENT_IOC_RESET, PERF_IOC_FLAG_GROUP);
        ioctl(fds[g][0], PERF_EVENT_IOC_ENABLE, PERF_IOC_FLAG_GROUP);
        t->run(t->loops, data, other);
        ioctl(fds[g][0], PERF_EVENT_IOC_DISABLE, PERF_IOC_FLAG_GROUP);
        if (read(fds[g][0], v, sizeof(v)) < (ssize_t)((3 + members[g]) * sizeof(v[0])) || v[1] != v[2]) {
            fputs("core-model: the counters were shared\n", stderr);
            exit(1);
        }
        if (v[3] < best[0])
            memcpy(best, v + 3, (size_t)members[g] * sizeof(v[0]));
    }
}

/* Lines of 64 bytes in one random ring, so no prefetcher can guess the next one. */
static void ring(char *base, size_t bytes)
{
    size_t n = bytes / 64;
    uint32_t *order = malloc(n * sizeof(*order)), seed = 1;
    if (!order)
        exit(1);
    for (size_t i = 0; i < n; i++)
        order[i] = (uint32_t)i;
    for (size_t i = n - 1; i; i--) {
        seed = seed * 1664525 + 1013904223;
        size_t j = (seed >> 4) % i;
        uint32_t swap = order[i];
        order[i] = order[j];
        order[j] = swap;
    }
    for (size_t i = 0; i < n; i++)
        *(void **)(base + 64ul * order[i]) = base + 64ul * order[(i + 1) % n];
    free(order);
}

static void chase(char *base)
{
    for (size_t size = 8 << 10; size <= CHASE; size *= 2) {
        ring(base, size);
        uint64_t best = UINT64_MAX, loops = size > (1 << 20) ? 1 << 19 : 1 << 20;
        for (int r = 0; r < 3; r++) {
            uint64_t v[8];
            void *p = base;
            for (size_t i = 0; i < (size / 64 < loops ? size / 64 : loops); i++)
                p = *(void *volatile *)p;
            ioctl(fds[0][0], PERF_EVENT_IOC_RESET, PERF_IOC_FLAG_GROUP);
            ioctl(fds[0][0], PERF_EVENT_IOC_ENABLE, PERF_IOC_FLAG_GROUP);
            for (uint64_t i = 0; i < loops; i++)
                __asm__ volatile("ldr %0, [%0]" : "+r"(p));
            ioctl(fds[0][0], PERF_EVENT_IOC_DISABLE, PERF_IOC_FLAG_GROUP);
            if (read(fds[0][0], v, sizeof(v)) > 0 && v[3] < best)
                best = v[3];
        }
        printf("{\"test\":\"chase/%zuK\",\"cycles\":%.2f}\n", size >> 10, (double)best / (double)loops);
    }
}

/* cycles.c notes its cycle at this hint. The processor ignores it. */
#define MARK() __asm__ volatile("hint #42" ::: "memory")

int main(int argc, char **argv)
{
    int core = -1;
    const char *only = "";
    bool dry = false, marks = false;
    for (int i = 1; i + 1 < argc; i += 2) {
        if (!strcmp(argv[i], "--core"))
            core = atoi(argv[i + 1]);
        else if (!strcmp(argv[i], "--only"))
            only = argv[i + 1];
        else if (!strcmp(argv[i], "--dry"))
            dry = true;
        else if (!strcmp(argv[i], "--marks"))
            marks = true;
    }
    if (core >= 0) {
        cpu_set_t set;
        CPU_ZERO(&set);
        CPU_SET((size_t)core, &set);
        if (sched_setaffinity(0, sizeof(set), &set)) {
            perror("core-model: core");
            return 1;
        }
    }
    char *map = mmap(NULL, CHASE + DATA * 2, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (map == MAP_FAILED)
        return 1;
    madvise(map, CHASE + DATA * 2, MADV_HUGEPAGE);
    /* Far enough apart that the two never share a set by accident. */
    char *data = map + CHASE + 4096, *other = map + CHASE + DATA + 8192 + 1024;
    if (dry) {
        for (uint32_t n = 0; n < bird_test_count; n++)
            bird_tests[n].run(3, data + bird_tests[n].shift, other + bird_tests[n].shift_other);
        printf("%u sequences ran\n", bird_test_count);
        return 0;
    }
    for (uint32_t n = 0; marks && n < bird_test_count; n++) {
        const struct test *t = &bird_tests[n];
        if (!strstr(t->name, only))
            continue;
        uint32_t loops = t->copies > 1 && t->loops > 64 ? 64 : t->loops < 2000 ? t->loops : 2000;
        /* Twice first: then the caches and the branch guesses know this loop. */
        t->run(loops, data + t->shift, other + t->shift_other);
        t->run(loops, data + t->shift, other + t->shift_other);
        MARK();
        t->run(loops, data + t->shift, other + t->shift_other);
        MARK();
        printf("%s %u\n", t->name, loops);
    }
    if (marks)
        return ferror(stdout) || fflush(stdout) ? 1 : 0;
    open_groups();
    uint64_t midr;
    __asm__("mrs %0, midr_el1" : "=r"(midr));
    printf("{\"core_model\":1,\"midr\":\"%08lx\",\"core\":%d,\"tests\":%u}\n",
           (unsigned long)midr, sched_getcpu(), bird_test_count);
    for (uint32_t n = 0; n < bird_test_count; n++) {
        const struct test *t = &bird_tests[n];
        uint64_t v[GROUP + 1];
        if (!strstr(t->name, only))
            continue;
        memset(data, 0, 4096);
        t->run(t->loops < 64 ? t->loops : 64, data + t->shift, other + t->shift_other);
        measure(t, 0, data + t->shift, other + t->shift_other, v);
        printf("{\"test\":\"%s\",\"loops\":%u,\"copies\":%u,\"cycles\":%lu,\"instructions\":%lu",
               t->name, t->loops, t->copies, (unsigned long)v[0], (unsigned long)v[1]);
        for (int g = 1; t->why && g < GROUPS; g++) {
            measure(t, g, data + t->shift, other + t->shift_other, v);
            for (int i = 2; i < members[g]; i++)
                printf(",\"%s\":%lu", names[g][i - 1], (unsigned long)v[i]);
        }
        puts("}");
    }
    if (strstr("chase", only))
        chase(map);
    return ferror(stdout) || fflush(stdout) ? 1 : 0;
}
