/*
 * Read the part of SYSTEM's folder and inode lists that a start needs ahead, in one piece.
 *
 *   bird-tables SYSTEM
 *
 * SYSTEM is a SquashFS file. Its lists stand together at the end, 220 to 240 KB,
 * and a start fetches about 17 pieces of 4 KB from them, one after the other,
 * each one waited for. mksquashfs writes the inodes of all files, then those of
 * the folders, and then the folders' names. So what a start looks at, which is
 * the folders on the way to its programs, lies around the place where the names
 * begin. Beside that it needs the first inodes (the files that
 * system-boot-order.txt puts in front), the root folder's names at the end, and
 * the last tables, which the mount reads. That is 120 KB.
 *
 * This asks Linux for those and leaves. It waits for nothing but the first 4 KB
 * of SYSTEM, which the mount reads anyway. Asking for all of the lists gained
 * nothing: the rest delays the release check as much as it helps later.
 * check-start-lists.py says whether a built SYSTEM still fits.
 *
 * Nothing depends on it, nothing stays open. A file that does not look like
 * SYSTEM is left alone.
 * Exit status: 0 asked, 1 nothing asked. Freestanding AArch64 Linux.
 */
typedef unsigned char u8;
typedef unsigned long long u64;

/* Four times today's lists. More than that is not what this was made for. */
#define MOST (1024 * 1024ull)
/* check-start-lists.py reads these four. */
#define FIRST (4 * 1024ull)     /* from the first inode on */
#define BEFORE (36 * 1024ull)   /* the folders' inodes, in front of the names */
#define BEHIND (64 * 1024ull)   /* and the names behind that place */
#define LAST (16 * 1024ull)     /* in front of the last tables: the root folder's names */

#ifdef BIRD_HOST
#include <fcntl.h>
#include <stdio.h>
#include <unistd.h>
static long open_file(const char *path) { return open(path, O_RDONLY | O_CLOEXEC); }
static long read_at(long fd, void *to, u64 size, u64 at) { return pread((int)fd, to, size, (off_t)at); }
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
static long ask(long fd, u64 at, u64 size) { return syscall4(213, fd, (long)at, (long)size, 0); } /* readahead */
#endif

static u64 le(const u8 *p, int bytes) {
    u64 value = 0;
    while (bytes--) value = value << 8 | p[bytes];
    return value;
}

static int run(long argc, const char *const *argv) {
    u8 head[96];
    u64 used, lists, names, last, from, to;
    long fd;
    if (argc != 2 || (fd = open_file(argv[1])) < 0) return 1;
    if (read_at(fd, head, sizeof head, 0) != (long)sizeof head) return 1;
    /* "hsqs", version 4.0, its length, where the inodes begin, the names, and the fragments' index. */
    if (le(head, 4) != 0x73717368 || le(head + 28, 4) != 4) return 1;
    used = le(head + 40, 8);
    lists = le(head + 64, 8);
    names = le(head + 72, 8);
    last = le(head + 80, 8);
    if (lists < sizeof head || used - lists > MOST || lists >= names || names >= last || last >= used) return 1;
    from = names - lists > BEFORE ? names - BEFORE : lists;
    to = last - names > BEHIND ? names + BEHIND : last;
    if (ask(fd, from, to - from)) return 1;
    if (from > lists) ask(fd, lists, FIRST);
    from = last - to > LAST ? last - LAST : to;
    ask(fd, from, used - from);
    return 0;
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
