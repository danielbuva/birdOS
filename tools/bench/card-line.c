// SPDX-License-Identifier: GPL-2.0-or-later
/* Writes down, once a millisecond of a start, what the card is doing.
 *
 *   card-line OUTPUT UNTIL [DEVICE]
 *   card-line /run/bird/card-line.txt 700
 *
 * Started in the early archive before the card is there, it waits for
 * /sys/block/mmcblk0/stat and then copies four of its numbers each millisecond until
 * UNTIL (ms since Linux started). Only at the end it writes them, one line each:
 *
 *   microseconds  reads-done  sectors-read  milliseconds-waited  requests-now
 *
 * requests-now 0 means that nobody asks for anything: the card stands still there,
 * and a read that is needed later could have used that time. Laboratory only, no
 * build contains it. It reads one file and writes one, and changes nothing.
 * Exit status: 0, 1 for bad arguments, 2 when no card came, 3 without the output. */
#define ROOM 4096
#ifdef BIRD_HOST
#include <fcntl.h>
#include <time.h>
#include <unistd.h>
static long open_read(const char *path) { return open(path, O_RDONLY | O_CLOEXEC); }
static long open_new(const char *path) { return open(path, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644); }
static long again(long fd, void *to, long size) { return pread((int)fd, to, (size_t)size, 0); }
static long put(long fd, const void *data, long size) { return write((int)fd, data, (size_t)size); }
static long now_ns(void)
{
    struct timespec t;
    clock_gettime(CLOCK_BOOTTIME, &t);
    return t.tv_sec * 1000000000L + t.tv_nsec;
}
static void rest(long ns)
{
    struct timespec t = { 0, ns };
    nanosleep(&t, 0);
}
#else
static long syscall4(long number, long a0, long a1, long a2, long a3)
{
    register long x0 __asm__("x0") = a0;
    register long x1 __asm__("x1") = a1;
    register long x2 __asm__("x2") = a2;
    register long x3 __asm__("x3") = a3;
    register long x8 __asm__("x8") = number;
    __asm__ volatile("svc 0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x3), "r"(x8) : "memory", "cc");
    return x0;
}
/* arm64: O_CLOEXEC 02000000, O_CREAT 0100, O_TRUNC 01000 */
static long open_read(const char *path) { return syscall4(56, -100, (long)path, 02000000, 0); }
static long open_new(const char *path) { return syscall4(56, -100, (long)path, 02001101, 0644); }
static long again(long fd, void *to, long size) { return syscall4(67, fd, (long)to, size, 0); }
static long put(long fd, const void *data, long size) { return syscall4(64, fd, (long)data, size, 0); }
static long now_ns(void)
{
    long t[2] = { 0, 0 };
    syscall4(113, 7, (long)t, 0, 0);    /* clock_gettime, CLOCK_BOOTTIME */
    return t[0] * 1000000000L + t[1];
}
static void rest(long ns)
{
    long t[2] = { 0, ns };
    syscall4(101, (long)t, 0, 0, 0);
}
#endif

/* Which numbers of the kernel's line are kept (Documentation/block/stat.rst). */
enum { READS = 0, SECTORS = 2, WAITED = 3, NOW = 8, KEPT = 4 };
static struct { long at, kept[KEPT]; } seen[ROOM];

static long number(const char *text)
{
    long n = 0;
    if (!*text)
        return -1;
    for (; *text; text++) {
        if (*text < '0' || *text > '9' || n > 100000000)
            return -1;
        n = n * 10 + *text - '0';
    }
    return n;
}

static int look(long fd, long *kept)
{
    static const char wanted[KEPT] = { READS, SECTORS, WAITED, NOW };
    char text[256];
    long size = again(fd, text, sizeof(text));
    int field = 0, have = 0;
    for (long i = 0; i < size && have < KEPT; field++) {
        long n = 0;
        while (i < size && text[i] == ' ')
            i++;
        if (i == size || text[i] < '0' || text[i] > '9')
            break;
        for (; i < size && text[i] >= '0' && text[i] <= '9'; i++)
            n = n * 10 + text[i] - '0';
        if (field == wanted[have])
            kept[have++] = n;
    }
    return have == KEPT;
}

static char *digits(char *end, long n)
{
    do
        *--end = (char)('0' + n % 10);
    while ((n /= 10));
    return end;
}

static int run(long argc, const char *const *argv)
{
    const char *device = argc == 4 ? argv[3] : "/sys/block/mmcblk0/stat";
    long until, card, output, count = 0;
    if (argc < 3 || argc > 4 || (until = number(argv[2])) < 1)
        return 1;
    until *= 1000000;
    while ((card = open_read(device)) < 0) {
        if (now_ns() > until)
            return 2;
        rest(500000);
    }
    if ((output = open_new(argv[1])) < 0)
        return 3;
    for (long at; count < ROOM && (at = now_ns()) < until; count++) {
        seen[count].at = at / 1000;
        if (!look(card, seen[count].kept))
            break;
        rest(1000000 - (now_ns() - at) % 1000000);
    }
    for (long i = 0; i < count; i++) {
        char line[128], *p = line + sizeof(line);
        *--p = '\n';
        for (int k = KEPT; k-- > 0;) {
            p = digits(p, seen[i].kept[k]);
            *--p = ' ';
        }
        p = digits(p, seen[i].at);
        if (put(output, p, line + sizeof(line) - p) < 0)
            return 3;
    }
    return 0;
}

#ifdef BIRD_HOST
int main(int argc, char **argv) { return run(argc, (const char *const *)argv); }
#else
static void start_c(const long *stack) __attribute__((used, noinline, noreturn));
static void start_c(const long *stack)
{
    int status = run(stack[0], (const char *const *)(stack + 1));
    for (;;)
        syscall4(94, status, 0, 0, 0);
}
__asm__(".globl _start\n_start: mov x0, sp\nb start_c\n");
#endif
