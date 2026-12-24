/* How fast can Linux's page records be written on this handheld? Offline lab only.
 *
 * Linux describes every 4 KB of memory in a record of 64 bytes and the start waits until
 * all of them are filled (docs/LINUX_BEFORE_MENU.md, row 2). This fills 15 sections of
 * 32768 records, 30 MB of its own memory, the way Linux 7.0.11 does (three walks) and in
 * other ways, with 1, 2 and 4 cores. All ways must leave the same bytes. The two "zero"
 * ways and "read" show what the memory itself allows. Prints the fastest, the middle and
 * the slowest time. Nothing else may run.
 *
 *     page-records [ROUNDS]
 *
 * tools/a53/page-records.sh runs it at two clocks. */
#define _GNU_SOURCE
#include <pthread.h>
#include <sched.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#define SECTIONS 15
#define PER 32768
#define BLOCK 1024
typedef uint64_t u64;
#define FLAGS (1ull << 62)
#define NI __attribute__((noinline))
/* The three walks, with the instructions of GCC 14's build of 7.0.11. */
NI static void one(void *p, u64 zone) {
    asm volatile("mov w4,#1\n str w4,[%0,#52]\n mov w3,#-1\n str w3,[%0,#48]\n add x1,%0,#8\n str "
                 "x1,[%0,#8]\n"
                 "lsl x2,%1,#62\n str x2,[%0]\n str x1,[%0,#16]\n stp xzr,xzr,[%0,#24]\n str "
                 "xzr,[%0,#40]\n str xzr,[%0,#56]" ::"r"(p),
                 "r"(zone)
                 : "x1", "x2", "x3", "x4", "memory");
}
static void first(char *b) {
    for (int i = 0; i < BLOCK; i++)
        one(b + i * 64, 1);
}
static void second(char *b) {
    char *e = b + BLOCK * 64;
    u64 t;
    asm volatile(
        "1: ldr %1,[%0]\n add %0,%0,#64\n stur wzr,[%0,#-12]\n and %1,%1,#0xffffffffffffdfff\n"
        "stur %1,[%0,#-64]\n cmp %0,%2\n b.ne 1b"
        : "+r"(b), "=&r"(t)
        : "r"(e)
        : "memory", "cc");
}
static void third(char *b) {
    char *e = b + BLOCK * 64;
    u64 t, m = 0xc1ffffffffe00000ull;
    asm volatile("1: cbnz wzr,2f\n nop\n ldr %1,[%0]\n and %1,%1,%3\n str %1,[%0]\n add "
                 "%0,%0,#64\n cmp %0,%2\n b.ne 1b\n2:"
                 : "+r"(b), "=&r"(t)
                 : "r"(e), "r"(m)
                 : "memory", "cc");
}
static void w_linux(char *b) {
    first(b);
    second(b);
    third(b);
}
static void w_two(char *b) {
    first(b);
    second(b);
}
/* One walk that writes the final record. */
static void w_pairs(char *b) {
    char *e = b + BLOCK * 64;
    u64 l, m = 0xffffffffull, f = FLAGS;
    asm volatile("add %1,%0,#8\n1: stp %4,%1,[%0]\n stp %1,xzr,[%0,#16]\n stp xzr,xzr,[%0,#32]\n "
                 "stp %3,xzr,[%0,#48]\n"
                 "add %0,%0,#64\n add %1,%1,#64\n cmp %0,%2\n b.ne 1b"
                 : "+r"(b), "=&r"(l)
                 : "r"(e), "r"(m), "r"(f)
                 : "memory", "cc");
}
static void w_stnp(char *b) {
    char *e = b + BLOCK * 64;
    u64 l, m = 0xffffffffull, f = FLAGS;
    asm volatile("add %1,%0,#8\n1: stnp %4,%1,[%0]\n stnp %1,xzr,[%0,#16]\n stnp "
                 "xzr,xzr,[%0,#32]\n stnp %3,xzr,[%0,#48]\n"
                 "add %0,%0,#64\n add %1,%1,#64\n cmp %0,%2\n b.ne 1b"
                 : "+r"(b), "=&r"(l)
                 : "r"(e), "r"(m), "r"(f)
                 : "memory", "cc");
}
static void w_zva(char *b) {
    char *e = b + BLOCK * 64;
    u64 l, m = 0xffffffffull, f = FLAGS;
    asm volatile("add %1,%0,#8\n1: dc zva,%0\n stp %4,%1,[%0]\n str %1,[%0,#16]\n str %3,[%0,#48]\n"
                 "add %0,%0,#64\n add %1,%1,#64\n cmp %0,%2\n b.ne 1b"
                 : "+r"(b), "=&r"(l)
                 : "r"(e), "r"(m), "r"(f)
                 : "memory", "cc");
}
/* The floor: the same memory, only zeros. */
static void w_zero(char *b) {
    char *e = b + BLOCK * 64;
    asm volatile("1: dc zva,%0\n add %0,%0,#64\n cmp %0,%1\n b.ne 1b"
                 : "+r"(b)
                 : "r"(e)
                 : "memory", "cc");
}
static void w_zeropairs(char *b) {
    char *e = b + BLOCK * 64;
    asm volatile("1: stp xzr,xzr,[%0]\n stp xzr,xzr,[%0,#16]\n stp xzr,xzr,[%0,#32]\n stp "
                 "xzr,xzr,[%0,#48]\n add %0,%0,#64\n cmp %0,%1\n b.ne 1b"
                 : "+r"(b)
                 : "r"(e)
                 : "memory", "cc");
}
static void w_read(char *b) {
    char *e = b + BLOCK * 64;
    u64 t;
    asm volatile("1: ldr %1,[%0],#64\n cmp %0,%2\n b.ne 1b"
                 : "+r"(b), "=&r"(t)
                 : "r"(e)
                 : "memory", "cc");
}
static struct {
    const char *name;
    void (*f)(char *);
    int same;
} ways[] = {{"linux", w_linux, 1},
            {"two", w_two, 1},
            {"pairs", w_pairs, 1},
            {"stnp", w_stnp, 1},
            {"zva", w_zva, 1},
            {"zero-zva", w_zero, 0},
            {"zero-pairs", w_zeropairs, 0},
            {"read", w_read, 0}};
static char *mem;
static atomic_int next;
static void (*fn)(char *);
static pthread_barrier_t bar;
static int threads, quit;
static u64 now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC_RAW, &t);
    return t.tv_sec * 1000000000ull + t.tv_nsec;
}
static u64 t0, ends[4];
static void pin(int c) {
    cpu_set_t s;
    CPU_ZERO(&s);
    CPU_SET(c, &s);
    sched_setaffinity(0, sizeof s, &s);
}
static void body(int c) {
    int s;
    if (c < threads)
        while ((s = atomic_fetch_add(&next, 1)) < SECTIONS)
            for (int b = 0; b < PER / BLOCK; b++)
                fn(mem + ((long)s * PER + b * BLOCK) * 64);
    ends[c] = now();
}
static void *worker(void *a) {
    int c = (long)a;
    pin(c);
    for (;;) {
        pthread_barrier_wait(&bar);
        if (quit)
            return 0;
        body(c);
        pthread_barrier_wait(&bar);
    }
}
static int cmp(const void *a, const void *b) {
    double x = *(double *)a, y = *(double *)b;
    return (x > y) - (x < y);
}
int main(int argc, char **argv) {
    int rounds = argc > 1 ? atoi(argv[1]) : 5;
    if (rounds < 1 || rounds > 32)
        return 2;
    long size = (long)SECTIONS * PER * 64;
    char *raw =
        mmap(0, size + (2 << 20), PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    mem = (char *)(((uintptr_t)raw + (2 << 20) - 1) & ~((2ul << 20) - 1));
    madvise(mem, size, MADV_HUGEPAGE);
    memset(mem, 1, size);
    pthread_t t[4];
    pthread_barrier_init(&bar, 0, 4);
    for (long c = 1; c < 4; c++)
        pthread_create(&t[c], 0, worker, (void *)c);
    pin(0);
    for (unsigned w = 0; w < sizeof ways / sizeof *ways; w++)
        for (threads = 1; threads <= 4; threads++) {
            if (threads == 3)
                continue;
            double ms[32];
            fn = ways[w].f;
            for (int r = 0; r < rounds; r++) {
                atomic_store(&next, 0);
                pthread_barrier_wait(&bar);
                t0 = now();
                body(0);
                pthread_barrier_wait(&bar);
                u64 e = 0;
                for (int c = 0; c < threads; c++)
                    if (ends[c] > e)
                        e = ends[c];
                ms[r] = (e - t0) / 1e6;
            }
            int bad = 0;
            if (ways[w].same)
                for (int b = 0; b < size / 65536; b++) {
                    u64 *p = (u64 *)(mem + b * 65536L);
                    for (int i = 0; i < BLOCK; i++, p += 8)
                        if (p[0] != FLAGS || p[1] != (u64)(p + 1) || p[2] != p[1] || p[3] || p[4] ||
                            p[5] || p[6] != 0xffffffff || p[7])
                            bad++;
                }
            qsort(ms, rounds, sizeof *ms, cmp);
            printf("%-10s cores %d  ms %6.2f %6.2f %6.2f  %5.2f GB/s%s\n", ways[w].name, threads,
                   ms[0], ms[rounds / 2], ms[rounds - 1], size / ms[rounds / 2] / 1e6,
                   ways[w].same ? bad ? "  WRONG" : "  same" : "");
        }
    char line[256];
    FILE *f = fopen("/proc/self/smaps", "r");
    long huge = 0, k;
    while (fgets(line, 256, f))
        if (sscanf(line, "AnonHugePages: %ld", &k) == 1)
            huge += k;
    printf("huge %ld KB\n", huge);
    quit = 1;
    pthread_barrier_wait(&bar);
    return 0;
}
