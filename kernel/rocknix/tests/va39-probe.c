/* Guest half of tools/cloud/check-va39-guest.sh. Asks a kernel for memory the
 * way our emulators do and says what they got, how much page table a process
 * holds and what fork, exec and page faults cost. Same source, any width.
 *
 *   va39-probe maps     each program's own mapping pattern, from its source
 *   va39-probe game     a process laid out like a PSP game, its page tables
 *   va39-probe cost     nanoseconds, medians of nine rounds
 *   va39-probe nothing  exits, for the exec test, and "wait" sleeps
 */
#define _GNU_SOURCE
#include <errno.h>
#include <pthread.h>
#include <spawn.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define GIB (1ull << 30)
#define NONE (MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE)
#define ANON (MAP_PRIVATE | MAP_ANONYMOUS)
#define RW (PROT_READ | PROT_WRITE)

static int width(void) /* of our own addresses: the stack sits at the top */
{
    int here;
    return 64 - __builtin_clzll((unsigned long long)(uintptr_t)&here);
}

static int failed;
static void say(const char *who, int good, const char *what, const void *at)
{
    printf("MAP %-14s %-4s %s %p\n", who, good ? "ok" : "FAIL", what, at);
    failed |= !good;
}

/* A reservation with memory laid into it at both ends, as fastmem does. */
static void window(const char *who, uint64_t size, uint64_t align)
{
    char *all = mmap(NULL, size + align, PROT_NONE, NONE, -1, 0), *base = all;
    int fd = memfd_create("ram", 0);
    if (base == MAP_FAILED || fd < 0 || ftruncate(fd, 8 << 20)) {
        say(who, 0, strerror(errno), base);
        return;
    }
    if (align)
        base = (char *)(((uintptr_t)base + align - 1) & ~(uintptr_t)(align - 1));
    char *low = mmap(base + 0x08000000 % size, 8 << 20, RW, MAP_SHARED | MAP_FIXED, fd, 0);
    char *high = mmap(base + size - (8 << 20), 8 << 20, RW, MAP_SHARED | MAP_FIXED, fd, 0);
    int good = low != MAP_FAILED && high != MAP_FAILED;
    if (good) {
        low[4096] = 42;
        good = high[4096] == 42;
    }
    say(who, good, "reserved, both ends share one page", base);
    munmap(all, size + align);
    close(fd);
}

/* A hint: the program takes what it gets. Wanted 0 means anywhere. */
static void hint(const char *who, uint64_t at, size_t size, int needs_it)
{
    void *got = mmap((void *)(uintptr_t)at, size, RW, ANON, -1, 0);
    int there = got == (void *)(uintptr_t)at;
    say(who, got != MAP_FAILED && (there || !needs_it), there ? "got the address" : "got another one", got);
    if (got != MAP_FAILED)
        munmap(got, size);
}

static int maps(void)
{
    static char bss[16 << 20];
    printf("WIDTH %d\n", width());
    window("ppsspp", 4 * GIB, 4 * GIB);         /* MemArenaPosix.cpp Find4GBBase */
    window("flycast", 4 * GIB, 0x10000);        /* vmem_utils.cpp, 4 GB and a context */
    window("dsperate", 4 * GIB, 0);             /* fastmem.h RESERVE */
    window("parallel-rsp", GIB, 0);             /* jit_allocator.cpp block_size */
    hint("ppsspp-jit", ((uintptr_t)&failed & ~4095ull) - 0x20000000, 16 << 20, 0);
    hint("pcsx-jit", ((uintptr_t)&bss[sizeof(bss) - 1] + 0xffffff) & ~0xffffffull, 32 << 20, 0);
    hint("picodrive", 0x02000000, 8 << 20, 0);  /* cart.c, 32x.c */
    hint("pcsx-gpu", 0x50000000, 2 << 20, 0);
    hint("box86", 0x40000000, 64 << 20, 1);     /* 32-bit programs live below 4 GB */
    hint("box64-program", 0x100000000, 64 << 20, 1);
    hint("box64-libs", width() >= 47 ? 0x7fff00000000 : 0x3f00000000, 64 << 20, 1);
    hint("box64-x86-47", 0x7f0000000000, 1 << 20, 0);
    /* Code areas made executable in place, as mupen64plus and Flycast do. */
    char *code = (char *)(((uintptr_t)bss + 0xffff) & ~0xffffull);
    say("bss-jit", !mprotect(code, 8 << 20, RW | PROT_EXEC), "executable", code);
    /* What nothing in the image may ask for: a fixed address above 39 bits. */
    void *got = mmap((void *)0x700000000000, 4096, RW, ANON | MAP_FIXED, -1, 0);
    printf("ABOVE39 %s\n", got == MAP_FAILED ? strerror(errno) : "ok");
    uint64_t most = 0;
    for (uint64_t step = 1ull << 47; step >= GIB; step >>= 1) {
        void *all = mmap(NULL, most + step, PROT_NONE, NONE, -1, 0);
        if (all != MAP_FAILED) {
            most += step;
            munmap(all, most);
        }
    }
    printf("LARGEST_GIB %llu\n", (unsigned long long)(most / GIB));
    return failed;
}

static long field(const char *path, const char *name)
{
    char row[256];
    long value = -1;
    FILE *f = fopen(path, "r");
    while (f && fgets(row, sizeof(row), f))
        if (!strncmp(row, name, strlen(name)))
            value = strtol(row + strlen(name), NULL, 10);
    if (f)
        fclose(f);
    return value;
}

static void *thread(void *arg)
{
    char stack[65536];
    memset(stack, 1, sizeof(stack));
    __asm__ volatile("" : : "r"(stack) : "memory");
    pause();
    return arg;
}

static int game(void)
{
    char *view = mmap(NULL, 4 * GIB, PROT_NONE, NONE, -1, 0);
    int fd = memfd_create("ram", 0);
    if (view == MAP_FAILED || fd < 0 || ftruncate(fd, 36 << 20))
        return 1;
    for (int i = 0; i < 4; i++) /* RAM and its mirrors, touched here and there */
        if (mmap(view + 0x08000000 + i * 0x40000000ull, 32 << 20, RW, MAP_SHARED | MAP_FIXED, fd, 0) == MAP_FAILED)
            return 1;
    memset(view + 0x08000000, 1, 32 << 20);
    for (int i = 1; i < 4; i++)
        memset(view + 0x08000000 + i * 0x40000000ull, 1, 1 << 20);
    char *heap = malloc(96 << 20);
    memset(heap, 1, 96 << 20);
    __asm__ volatile("" : : "r"(heap) : "memory");
    for (int i = 0; i < 8; i++) {
        pthread_t t;
        if (pthread_create(&t, NULL, thread, NULL))
            return 1;
    }
    usleep(300000);
    printf("GAME vmpte %ld rss %ld\n", field("/proc/self/status", "VmPTE:"), field("/proc/self/status", "VmRSS:"));
    fflush(stdout);
    _exit(0);
}

static double now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (double)t.tv_sec * 1e9 + (double)t.tv_nsec;
}

static int order(const void *a, const void *b)
{
    double x = *(const double *)a, y = *(const double *)b;
    return (x > y) - (x < y);
}

static void timed(const char *name, void (*work)(void), int per_round)
{
    double round[9];
    work();
    for (int i = 0; i < 9; i++) {
        double start = now();
        work();
        round[i] = (now() - start) / per_round;
    }
    qsort(round, 9, sizeof(*round), order);
    printf("COST %s %.0f %.0f %.0f\n", name, round[4], round[0], round[8]);
}

static void do_fork(void)
{
    for (int i = 0; i < 20; i++) {
        pid_t p = fork();
        if (!p)
            _exit(0);
        waitpid(p, NULL, 0);
    }
}

static void do_exec(void)
{
    extern char **environ;
    char *argv[] = { (char *)"va39-probe", (char *)"nothing", NULL };
    for (int i = 0; i < 20; i++) {
        pid_t p;
        if (posix_spawn(&p, "/proc/self/exe", NULL, NULL, argv, environ))
            abort();
        waitpid(p, NULL, 0);
    }
}

static void do_faults(void) /* 4 KiB pages, 8 MiB */
{
    char *p = mmap(NULL, 8 << 20, RW, ANON, -1, 0);
    madvise(p, 8 << 20, MADV_NOHUGEPAGE);
    for (size_t i = 0; i < 8 << 20; i += 4096)
        p[i] = 1;
    munmap(p, 8 << 20);
}

static void do_map(void)
{
    for (int i = 0; i < 200; i++) {
        char *p = mmap(NULL, 65536, RW, ANON, -1, 0);
        p[0] = 1;
        munmap(p, 65536);
    }
}

int main(int argc, char **argv)
{
    const char *what = argc > 1 ? argv[1] : "";
    setvbuf(stdout, NULL, _IOLBF, 0);
    if (!strcmp(what, "nothing"))
        return 0;
    if (!strcmp(what, "wait"))
        return pause();
    if (!strcmp(what, "maps"))
        return maps();
    if (!strcmp(what, "game"))
        return game();
    if (!strcmp(what, "cost")) {
        timed("fork_exit", do_fork, 20);
        timed("exec_exit", do_exec, 20);
        timed("page_fault", do_faults, 2048);
        timed("map_touch_unmap", do_map, 200);
        return 0;
    }
    return 2;
}
