// SPDX-License-Identifier: GPL-2.0-or-later
/* The end of /init in one small program, in two calls:
 *
 *   bird-hand-over /sysroot                     the menu is alive or has left what comes
 *                                               next, /dev, /proc, /sys and /run move,
 *                                               link for modules
 *   exec bird-hand-over /sysroot PID1 [ARG...]  what BusyBox's switch_root does
 *
 * The first replaces six programs, a second read of bird-early.sh and a
 * digest. It answers 0 when all is done, 1 when only the link is left to
 * SYSTEM's kernel-overlays-setup, 2 when /init has to do everything itself.
 * It never judges a user's own modules or firmware: any file there, and any
 * path that isn't what we expect, is left to that script. That the script
 * is the one this link stands in for is settled when SYSTEM is built
 * (tools/system/console.sh).
 *
 * The second hands any doubt to BusyBox before it has changed anything. The
 * early files are deleted by a child, beside SYSTEM's PID 1, which reaps it. */
#ifdef BIRD_HOST
#include <errno.h>
#include <sys/syscall.h>
#include <unistd.h>
static long call6(long n, long a, long b, long c, long d, long e)
{
    long r = syscall(n, a, b, c, d, e);
    return r < 0 ? -errno : r;
}
#else
enum { SYS_unlinkat = 35, SYS_symlinkat = 36, SYS_mount = 40, SYS_chdir = 49,
       SYS_fchdir = 50, SYS_chroot = 51, SYS_openat = 56, SYS_close = 57,
       SYS_getdents64 = 61, SYS_lseek = 62, SYS_read = 63, SYS_write = 64,
       SYS_exit = 93, SYS_kill = 129, SYS_setpriority = 140, SYS_uname = 160,
       SYS_getpid = 172, SYS_clone = 220, SYS_execve = 221, SYS_statx = 291,
       SYS_openat2 = 437 };
static long call6(long n, long a, long b, long c, long d, long e)
{
    register long x0 __asm__("x0") = a;
    register long x1 __asm__("x1") = b;
    register long x2 __asm__("x2") = c;
    register long x3 __asm__("x3") = d;
    register long x4 __asm__("x4") = e;
    register long x8 __asm__("x8") = n;
    __asm__ volatile("svc 0" : "+r"(x0)
                     : "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x8)
                     : "memory", "cc");
    return x0;
}
#endif
#define call(n, a, b, c, d, e) call6(n, (long)(a), (long)(b), (long)(c), (long)(d), (long)(e))

#ifndef PID_FILE
#define PID_FILE "/run/bird/initramfs-launcher.pid"
#endif
#ifndef ACTION_FILE
#define ACTION_FILE "/run/bird/bird-launch-action"
#endif
#define BASE "/usr/lib/kernel-overlays/base/lib"
#ifndef KERNEL
#define KERNEL "7.0.11"
#endif
#define BUSYBOX "/usr/bin/busybox"

#ifdef __aarch64__
enum { O_DIR = 040000, O_NOLINK = 0100000 };
#else
enum { O_DIR = 0200000, O_NOLINK = 0400000 };
#endif
enum { O_WR = 1, O_CLOSE = 02000000, O_PATHONLY = 010000000,
       HERE = -100, SAME_MOUNT = 1, NO_LINKS = 4, MOVE = 8192, NOT_THERE = -2,
       REMOVE_DIR = 0x200, KIND = 0170000, FILE = 0100000, FOLDER = 040000,
       ENTRY_DIR = 4 };

/* Folder NAME below AT, no symbolic link anywhere on the way. */
static long folder(long at, const char *name, long flags, long limits)
{
    struct { unsigned long flags, mode, resolve; } how = { (unsigned long)(O_DIR | O_CLOSE | flags), 0, (unsigned long)limits };
    return call(SYS_openat2, at, name, &how, sizeof(how), 0);
}

struct entry { unsigned long inode; long next; unsigned short size; unsigned char kind; char name[]; };

static int is_dots(const char *n)
{
    return n[0] == '.' && (!n[1] || (n[1] == '.' && !n[2]));
}

static int ends_in_conf(const char *n)
{
    long end = 0;
    while (n[end])
        end++;
    return end >= 5 && n[end-5] == '.' && n[end-4] == 'c' && n[end-3] == 'o' && n[end-2] == 'n' && n[end-1] == 'f';
}

/* Nothing in a user's folder that the script would act on. Not there is the
 * usual answer. Hidden files don't count, as in the script's pattern. */
static int empty(long root, const char *name, int only_conf)
{
    char block[2048] __attribute__((aligned(8)));
    long n, fd = folder(root, name, 0, NO_LINKS);
    if (fd == NOT_THERE)
        return 1;
    if (fd < 0)
        return 0;
    int clean = 1;
    while (clean && (n = call(SYS_getdents64, fd, block, sizeof(block), 0, 0)) > 0)
        for (long at = 0; at < n; at += ((struct entry *)(block + at))->size) {
            struct entry *e = (struct entry *)(block + at);
            if (e->name[0] != '.' && (!only_conf || ends_in_conf(e->name)))
                clean = 0;
        }
    call(SYS_close, fd, 0, 0, 0, 0);
    return clean && !n;
}

static int our_kernel(void)
{
    char names[6 * 65];
    if (call(SYS_uname, names, 0, 0, 0, 0))
        return 0;
    const char *have = names + 2 * 65, *want = KERNEL;
    while (*want && *have == *want)
        have++, want++;
    return !*want && !*have;
}

static int link_modules(const char *sysroot)
{
    long run, root = folder(HERE, sysroot, O_PATHONLY, NO_LINKS);
    if (root < 0 || !our_kernel())
        return 0;
    run = folder(root, "storage", O_PATHONLY, NO_LINKS);
    if (run < 0)
        return 0;
    call(SYS_close, run, 0, 0, 0, 0);
    if (!empty(root, "storage/.cache/kernel-overlays", 1) || !empty(root, "storage/.config/firmware", 0))
        return 0;
    run = folder(root, "run", O_PATHONLY, NO_LINKS);
    /* Refuses anything that is already there. */
    return run >= 0 && call(SYS_symlinkat, BASE, run, "kernel-overlays", 0, 0) >= 0;
}

/* bird-early.sh handoff: one positive decimal number and a newline. */
static int menu_alive(void)
{
    char text[16];
    long n, pid = 0, i = 0, fd = call(SYS_openat, HERE, PID_FILE, O_CLOSE, 0, 0);
    if (fd < 0)
        return 0;
    n = call(SYS_read, fd, text, sizeof(text), 0, 0);
    call(SYS_close, fd, 0, 0, 0, 0);
    for (; i < n && i < 10 && text[i] >= '0' && text[i] <= '9'; i++)
        pid = pid * 10 + text[i] - '0';
    return pid > 0 && text[0] != '0' && i == n - 1 && text[i] == '\n' && call(SYS_kill, pid, 0, 0, 0, 0) >= 0;
}

static unsigned long device(const char *path, unsigned kind);

/* A start straight into a game, or somebody quicker than the card: the menu has ended, and said
 * with this file, whole from its first moment, what is to be done. A menu that ended without a
 * word goes through bird-early.sh, which writes that down. */
static int menu_done(void)
{
    return device(ACTION_FILE, FILE) != 0;
}

static long marks;
#define mark(name) call(SYS_write, marks, "bird-handoff mark=" name "\n", sizeof("bird-handoff mark=" name "\n") - 1, 0, 0)

static int hand_over(const char *sysroot)
{
    static const char *const moved[] = { "/dev", "/proc", "/sys", "/run" };
    long target = folder(HERE, sysroot, O_PATHONLY, NO_LINKS);
    if (target < 0 || (!menu_alive() && !menu_done()))
        return 2;
    marks = call(SYS_openat, HERE, "/dev/kmsg", O_WR | O_CLOSE, 0, 0);
    mark("before-moves");
    if (call(SYS_fchdir, target, 0, 0, 0, 0) < 0)
        return 2;
    for (int i = 0; i < 4; i++)
        if (call(SYS_mount, moved[i], moved[i] + 1, 0, MOVE, 0) < 0)
            return 2;
    mark("overlays-enter");
    if (!link_modules(sysroot))
        return 1;
    mark("overlays-direct");
    mark("overlays-exit");
    return 0;
}

/* Everything on this one mount. A folder something else is mounted on, or
 * that is still SYSTEM's place, is not entered and stays. */
static void delete_all(long fd)
{
    char block[2048] __attribute__((aligned(8)));
    long n;
    int gone;
    do {
        gone = 0;
        call(SYS_lseek, fd, 0, 0, 0, 0);
        while ((n = call(SYS_getdents64, fd, block, sizeof(block), 0, 0)) > 0)
            for (long at = 0; at < n; at += ((struct entry *)(block + at))->size) {
                struct entry *e = (struct entry *)(block + at);
                if (is_dots(e->name))
                    continue;
                if (e->kind == ENTRY_DIR) {
                    long inner = folder(fd, e->name, 0, NO_LINKS | SAME_MOUNT);
                    if (inner < 0)
                        continue;
                    delete_all(inner);
                    call(SYS_close, inner, 0, 0, 0, 0);
                }
                gone |= call(SYS_unlinkat, fd, e->name, e->kind == ENTRY_DIR ? REMOVE_DIR : 0, 0, 0) >= 0;
            }
    } while (gone);
}

/* Major and minor device in one number, 0 for no answer. */
static unsigned long device(const char *path, unsigned kind)
{
    struct { unsigned mask, block; unsigned long attributes; unsigned links, uid, gid;
             unsigned short mode, pad; unsigned long rest[12]; unsigned rdev[2], dev[2]; unsigned long more[14]; } about;
    _Static_assert(__builtin_offsetof(__typeof__(about), mode) == 0x1c, "statx mode");
    _Static_assert(__builtin_offsetof(__typeof__(about), dev) == 0x88, "statx device");
    _Static_assert(sizeof(about) == 256, "statx size");
    if (call(SYS_statx, HERE, path, 0, 0x7ff, &about) < 0 || (about.mode & KIND) != kind)
        return 0;
    return ((unsigned long)about.dev[0] << 32 | about.dev[1]) + 1;
}

static void switch_root(char **argv, char **env)
{
    const char *sysroot = argv[1];
    unsigned long old = device("/", FOLDER), new = device(sysroot, FOLDER);
    long root = call(SYS_openat, HERE, "/", O_DIR | O_CLOSE, 0, 0);
    /* The same questions as BusyBox: PID 1, an early archive, another
     * file system in the new place. */
    if (call(SYS_getpid, 0, 0, 0, 0, 0) == 1 && old && new && old != new && root >= 0 && device("/init", FILE) == old &&
        call(SYS_chdir, sysroot, 0, 0, 0, 0) >= 0) {
        /* The child keeps the old root as its own. */
        long child = call(SYS_clone, 17 /* SIGCHLD */, 0, 0, 0, 0);
        if (!child) {
            call(SYS_setpriority, 0, 0, 10, 0, 0);
            delete_all(root);
            call(SYS_exit, 0, 0, 0, 0, 0);
        }
        if (child > 0) {
            if (call(SYS_mount, ".", "/", 0, MOVE, 0) >= 0 && call(SYS_chroot, ".", 0, 0, 0, 0) >= 0) {
                call(SYS_chdir, "/", 0, 0, 0, 0);
                call(SYS_execve, argv[2], argv + 2, env, 0, 0);
            }
            return;
        }
    }
    argv[0] = "switch_root";
    call(SYS_execve, BUSYBOX, argv, env, 0, 0);
}

#ifdef BIRD_ONWARD /* tools/system/early-onward.c does both in its own process. */
int bird_hand_over(const char *sysroot);
void bird_switch_root(char **argv, char **env);
int bird_hand_over(const char *sysroot) { return hand_over(sysroot); }
void bird_switch_root(char **argv, char **env) { switch_root(argv, env); }
#elif !defined BIRD_HOST
__attribute__((used)) static void start(long *stack)
{
    long argc = stack[0], status = 2;
    char **argv = (char **)(stack + 1);
    if (argc == 2)
        status = hand_over(argv[1]);
    else if (argc > 2)
        switch_root(argv, argv + argc + 1);
    for (;;)
        call(SYS_exit, status, 0, 0, 0, 0);
}
__asm__(".globl _start\n_start:\n mov x0, sp\n mov x29, xzr\n b start\n");
#endif
