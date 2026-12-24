/*
 * Read SYSTEM's folder and inode lists ahead, in one piece.
 *
 *   bird-tables SYSTEM
 *
 * SYSTEM is a SquashFS file. Its lists stand together at the end, 244 KB in
 * build 18, and the start fetches them in about 30 reads of 4 to 24 KB, each
 * one waited for. This asks Linux for all of them and leaves: the card
 * delivers while the release is still being checked, and mounting SYSTEM and
 * opening programs find them in memory. What the mount itself reads, the last
 * tables and the root folder's entry, is asked for first and like any other
 * read. Only the rest has idle card priority, so the check's own reads go
 * first: a mount that waits for an idle read would wait for the whole check.
 * Nothing depends on it, nothing stays open.
 * A file that does not look like SYSTEM is left alone.
 * Exit status: 0 asked, 1 nothing asked. Freestanding AArch64 Linux.
 */
typedef unsigned char u8;
typedef unsigned long long u64;

/* Four times today's lists. More than that is not what this was made for. */
#define MOST (1024 * 1024ull)
#define BLOCK (8192 + 2ull) /* A block of a list, with its length. */

#ifdef BIRD_HOST
#include <fcntl.h>
#include <stdio.h>
#include <unistd.h>
static long open_file(const char *path) { return open(path, O_RDONLY | O_CLOEXEC); }
static long read_at(long fd, void *to, u64 size, u64 at) { return pread((int)fd, to, size, (off_t)at); }
static void idle(void) { puts("idle"); }
static long ask(long fd, u64 at, u64 size) { (void)fd; return printf("%llu %llu\n", at, size) < 0; }
#else
static long syscall4(long number, long a0, long a1, long a2, long a3) {
    register long x0 __asm__("x0") = a0;
    register long x1 __asm__("x1") = a1;
    register long x2 __asm__("x2") = a2;
    register long x3 __asm__("x3") = a3;
    register long x8 __asm__("x8") = number;
    __asm__ volatile("svc 0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x3), "r"(x8) : "memory", "cc");
    return x0;
}
static long open_file(const char *path) { return syscall4(56, -100, (long)path, 02000000, 0); }
static long read_at(long fd, void *to, u64 size, u64 at) { return syscall4(67, fd, (long)to, (long)size, (long)at); }
static void idle(void) { syscall4(30, 1, 0, 3 << 13, 0); } /* ioprio_set: this process */
static long ask(long fd, u64 at, u64 size) { return syscall4(213, fd, (long)at, (long)size, 0); } /* readahead */
#endif

static u64 le(const u8 *p, int bytes) {
    u64 value = 0;
    while (bytes--) value = value << 8 | p[bytes];
    return value;
}

static int run(long argc, const char *const *argv) {
    u8 head[96];
    u64 used, lists, root, last;
    long fd;
    if (argc != 2 || (fd = open_file(argv[1])) < 0) return 1;
    if (read_at(fd, head, sizeof head, 0) != (long)sizeof head) return 1;
    /* "hsqs", version 4.0, its length, and where the inode list begins. */
    if (le(head, 4) != 0x73717368 || le(head + 28, 4) != 4) return 1;
    used = le(head + 40, 8);
    lists = le(head + 64, 8);
    if (lists < sizeof head || lists >= used || used - lists > MOST) return 1;
    /* The root's inode block, and from the fragments' index to the end. */
    root = lists + (le(head + 32, 8) >> 16);
    last = le(head + 80, 8);
    if (root < used && last > lists && last < used) {
        ask(fd, last, used - last);
        ask(fd, root, used - root < BLOCK ? used - root : BLOCK);
    }
    idle();
    return ask(fd, lists, used - lists) != 0;
}

#ifdef BIRD_HOST
int main(int argc, char **argv) { return run(argc, (const char *const *)argv); }
#else
static void start_c(const long *stack) __attribute__((used, noinline, noreturn));
static void start_c(const long *stack) {
    int status = run(stack[0], (const char *const *)(stack + 1));
    for (;;) syscall4(93, status, 0, 0, 0);
}
__asm__(".globl _start\n_start: mov x0, sp\nb start_c\n");
#endif
