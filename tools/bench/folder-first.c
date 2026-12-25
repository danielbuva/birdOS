// SPDX-License-Identifier: GPL-2.0-or-later
/* Shows on a handheld what exfat-folder-pages.patch gives, before a kernel has it.
 *
 *   folder-first DEVICE PATH...
 *   folder-first /dev/mmcblk0p2 Bird/runtime/RELEASE MUOS/runtime ROMS
 *
 * Linux reads 128 KB of a folder on the data partition before it looks at the first
 * name, 5.4 ms on A for each folder of a path. It leaves that out when the folder's
 * first sector is in memory already. So this reads the first 4 KB of every folder of
 * the paths through the same memory, one after the other, right after the partition was
 * mounted (before that the mount would drop them). It finds them itself in the exFAT
 * structures, and gives up on a path whose name isn't in a folder's first 4 KB.
 * Laboratory only, no build contains it. It writes nothing.
 * Exit status: 0, 1 without device or paths, 2 when it isn't an exFAT volume. */
typedef unsigned char u8;
typedef unsigned int u32;
typedef unsigned long u64;
#define PAGE 4096
#ifdef BIRD_HOST
#include <fcntl.h>
#include <stdio.h>
#include <sys/mman.h>
#include <unistd.h>
static long open_read(const char *path) { return open(path, O_RDONLY | O_CLOEXEC); }
static long at(long fd, void *to, u64 size, u64 where) { return pread((int)fd, to, size, (long)where); }
static u8 *map(long fd, u64 where)
{
    void *p = mmap(0, 2 * PAGE, PROT_READ, MAP_SHARED, (int)fd, (long)where);
    return p == MAP_FAILED || madvise(p, 2 * PAGE, MADV_RANDOM) ? 0 : p;
}
static void found(const char *path, u64 where) { printf("%s %lu\n", path, where); }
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
static long open_read(const char *path) { return syscall4(56, -100, (long)path, 02000000, 0); }
static long at(long fd, void *to, u64 size, u64 where) { return syscall4(67, fd, (long)to, (long)size, (long)where); }
static u8 *map(long fd, u64 where)
{
    register long x0 __asm__("x0") = 0;
    register long x1 __asm__("x1") = 2 * PAGE;
    register long x2 __asm__("x2") = 1;     /* PROT_READ */
    register long x3 __asm__("x3") = 1;     /* MAP_SHARED */
    register long x4 __asm__("x4") = fd;
    register long x5 __asm__("x5") = (long)where;
    register long x8 __asm__("x8") = 222;   /* mmap */
    __asm__ volatile("svc 0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x5), "r"(x8) : "memory", "cc");
    return x0 < 0 && x0 > -4096 ? 0 : syscall4(233, x0, 2 * PAGE, 1, 0) ? 0 : (u8 *)x0;    /* MADV_RANDOM */
}
static void found(const char *path, u64 where) { (void)path; (void)where; }
#endif

static u8 page[PAGE] __attribute__((aligned(8)));

/* A folder's first 4 KB. A plain read leaves pages that the file system doesn't take for
 * its own, and reads on beside them. A page that a program touches is read alone, and
 * in the form that the file system looks for. */
static int first(long fd, u64 where)
{
    const volatile u8 *p = map(fd, where & ~(u64)(PAGE - 1));
    if (!p)
        return 0;
    p += where & (PAGE - 1);
    for (u32 i = 0; i < PAGE; i++)
        page[i] = p[i];
    return 1;
}

static u32 le32(const u8 *p) { return p[0] | (u32)p[1] << 8 | (u32)p[2] << 16 | (u32)p[3] << 24; }
static u32 small(u32 c) { return c >= 'A' && c <= 'Z' ? c + 32 : c; }

/* The first cluster of the folder NAME (LENGTH letters) in the page, or 0. */
static u32 look(const char *name, u32 length)
{
    for (u32 i = 0; i + 64 <= PAGE && page[i]; i += 32) {
        const u8 *stream = page + i + 32;
        u32 more = page[i + 1], n = 0;
        if (page[i] != 0x85 || !(page[i + 4] & 0x10) || stream[0] != 0xc0 || stream[3] != length ||
            i + 32 * (more + 1) > PAGE)
            continue;
        for (; n < length && n / 15 + 2 <= more; n++) {
            const u8 *letter = page + i + 64 + n / 15 * 32 + 2 + n % 15 * 2;
            if (letter[1] || small(letter[0]) != small((u8)name[n]))
                break;
        }
        if (n == length)
            return le32(stream + 20);
    }
    return 0;
}

static int run(long argc, const char *const *argv)
{
    long fd;
    u64 heap, cluster;
    u32 root;
    if (argc < 3 || (fd = open_read(argv[1])) < 0)
        return 1;
    if (at(fd, page, 512, 0) != 512 || page[3] != 'E' || page[4] != 'X' || page[5] != 'F' || page[108] != 9 || page[109] > 16)
        return 2;
    heap = (u64)le32(page + 88) * 512;
    cluster = 512ul << page[109];
    root = le32(page + 96);
    for (long i = 2; i < argc; i++) {
        const char *p = argv[i];
        for (u32 folder = root; folder >= 2;) {
            u32 n = 0;
            u64 where = heap + (folder - 2) * cluster;
            if (!first(fd, where))
                break;
            if (!*p) {
                found(argv[i], where);
                break;
            }
            while (p[n] && p[n] != '/')
                n++;
            folder = look(p, n);
            p += n + (p[n] == '/');
        }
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
