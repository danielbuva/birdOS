// SPDX-License-Identifier: GPL-2.0-or-later
/* Presses buttons at chosen moments of a start, for a trial without a hand on the handheld.
 *
 *   early-press DEVICE [AT CODE]...
 *   early-press /dev/input/event4 330 316 370 305     Menu at 330 ms, A at 370 ms
 *
 * AT is the time since Linux started, CODE a button of the input driver (305 A, 304 B,
 * 316 Menu). An event written to the device reaches every reader as if the driver had
 * sent it, only the button itself and its driver are left out. Each press is held for
 * 20 ms. A time that has passed already is pressed at once, so the order always holds.
 * What was pressed, and when, goes to the kernel log.
 *
 * Laboratory only: no build contains it. It runs from the early archive of a start from
 * memory, where nothing but system calls is there (docs/HANDHELD_CHECKS.md, B42).
 * Exit status: 0, 1 for bad arguments or no device, 2 when a press was not taken. */
#ifdef BIRD_HOST
#include <fcntl.h>
#include <time.h>
#include <unistd.h>
#define NOTES "notes"
static long open_write(const char *path) { return open(path, O_WRONLY | O_NONBLOCK | O_CLOEXEC); }
static long put(long fd, const void *data, long size) { return write((int)fd, data, (size_t)size); }
static long now_ns(void)
{
    struct timespec t;
    clock_gettime(CLOCK_BOOTTIME, &t);
    return t.tv_sec * 1000000000L + t.tv_nsec;
}
static void rest(long ns)
{
    struct timespec t = { ns / 1000000000L, ns % 1000000000L };
    nanosleep(&t, 0);
}
#else
#define NOTES "/dev/kmsg"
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
/* arm64: O_WRONLY 01, O_NONBLOCK 04000, O_CLOEXEC 02000000 */
static long open_write(const char *path) { return syscall4(56, -100, (long)path, 02004001, 0); }
static long put(long fd, const void *data, long size) { return syscall4(64, fd, (long)data, size, 0); }
static long now_ns(void)
{
    long t[2] = { 0, 0 };
    syscall4(113, 7, (long)t, 0, 0);    /* clock_gettime, CLOCK_BOOTTIME */
    return t[0] * 1000000000L + t[1];
}
static void rest(long ns)
{
    long t[2] = { ns / 1000000000L, ns % 1000000000L };
    syscall4(101, (long)t, 0, 0, 0);
}
#endif

struct event { long seconds, microseconds; unsigned short type, code; int value; };

static long number(const char *text)
{
    long n = 0;
    if (!*text)
        return -1;
    for (; *text; text++) {
        if (*text < '0' || *text > '9' || n > 1000000)
            return -1;
        n = n * 10 + *text - '0';
    }
    return n;
}

static int change(long device, long code, int value)
{
    struct event e[2] = { { 0, 0, 1, (unsigned short)code, value }, { 0, 0, 0, 0, 0 } };  /* EV_KEY, SYN_REPORT */
    return put(device, e, sizeof(e)) == sizeof(e);
}

static char *digits(char *end, long n)
{
    do
        *--end = (char)('0' + n % 10);
    while ((n /= 10));
    return end;
}

static void note(long log, long code, long ns)
{
    /* "early-press code=316 at_us=330012\n", built from its end. */
    static const char middle[] = " at_us=", start[] = "early-press code=";
    char line[80], *p = line + sizeof(line);
    *--p = '\n';
    p = digits(p, ns / 1000);
    for (int i = sizeof(middle) - 2; i >= 0; i--)
        *--p = middle[i];
    p = digits(p, code);
    for (int i = sizeof(start) - 2; i >= 0; i--)
        *--p = start[i];
    put(log, p, line + sizeof(line) - p);
}

static int run(long argc, const char *const *argv)
{
    long device, log;
    if (argc < 4 || argc % 2)
        return 1;
    for (long i = 2; i < argc; i++)
        if (number(argv[i]) < (i % 2) || (i % 2 && number(argv[i]) > 767))
            return 1;
    if ((device = open_write(argv[1])) < 0)
        return 1;
    log = open_write(NOTES);
    for (long i = 2; i < argc; i += 2) {
        long code = number(argv[i + 1]), wait = number(argv[i]) * 1000000 - now_ns();
        if (wait > 0)
            rest(wait);
        long at = now_ns();
        if (!change(device, code, 1))
            return 2;
        rest(20000000);
        if (!change(device, code, 0))
            return 2;
        note(log, code, at);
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
