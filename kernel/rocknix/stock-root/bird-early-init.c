/* SPDX-License-Identifier: GPL-2.0-or-later
 * /init of an early archive in two parts (docs/KERNEL_SPLIT.md#the-archive-in-two).
 *
 * The first part has this, the menu and its picture. This mounts what the menu
 * needs, starts it, makes the files of the second part, which holds BusyBox,
 * its library and the disk checker, and runs /bird-init-shell. That is the
 * ordinary /init from there on: BIRD's check, the rescue, the release's check,
 * storage and the hand-over are its own, as in a start with one part.
 *
 * Nothing runs without the second part, so whatever goes wrong here ends in a
 * restart. The loader has counted this start and leads the next one to U-Boot.
 */
#define SYS_faccessat 48
#define SYS_symlinkat 36
#define SYS_umask 166
#define SYS_reboot 142
#define SYS_openat 56
#define SYS_close 57
#define SYS_pipe2 59
#define SYS_read 63
#define SYS_write 64
#define SYS_dup3 24
#define SYS_nanosleep 101
#define SYS_getpid 172
#define SYS_clone 220
#define SYS_execve 221
#define SYS_exit 93
#define SYS_kill 129
#define SYS_wait4 260
#define SYS_statx 291
#define STATX_SIZE 0x0200
#define O_RDONLY 0
#define O_WRONLY 1
#define O_CREAT 0100
#define O_EXCL 0200
#define O_TRUNC 01000
#define O_APPEND 02000
#define O_CLOEXEC 02000000
#define SIGCHLD 17
#define SIGKILL 9

#ifdef BIRD_EARLY_INIT_HOST
extern long bird_test_call(long, long, long, long, long, long);
#define call bird_test_call
#else
static long call(long nr, long a, long b, long c, long d, long e) {
    register long x0 __asm__("x0") = a;
    register long x1 __asm__("x1") = b;
    register long x2 __asm__("x2") = c;
    register long x3 __asm__("x3") = d;
    register long x4 __asm__("x4") = e;
    register long x8 __asm__("x8") = nr;
    __asm__ volatile("svc 0" : "+r"(x0)
                     : "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x8)
                     : "memory", "cc");
    return x0;
}
#endif

#include "bird-early-mounts.h"

static const char SHELL[] = "/bird-init-shell";
static const char READY_ARG[] = "--bird-native-ready";
static const char SECOND_PART[] = "/proc/bird-archive";
static const char BUSYBOX[] = "/usr/bin/busybox";
/* The shell's own deadline takes over once it runs. */
#define GUARD_SECONDS 10
#define ENOENT 2
#define EEXIST 17
#define EINTR 4
static const char LOG[] = "/run/bird/initramfs-launcher.log";
static const char WATCHDOG_FILE[] = "/run/bird/boot-watchdog.pid";
static const char LAUNCHER_FILE[] = "/run/bird/initramfs-launcher.pid";
static const char STORAGE_MARKER[] = "/run/bird/bird-storage-anchor-ready";
static const char WAIT_ARG[] = "--bird-native-wait-storage";
#ifndef BIRD_EARLY_PANEL
#define BIRD_EARLY_PANEL "/sys/class/backlight/backlight"
#endif
static unsigned length(const char *text) {
    unsigned n = 0;
    while (text[n]) ++n;
    return n;
}
/*
 * root-ready still opens and holds the FIFO and owns timeout diagnostics
 * and retirement. Only PID1's generated loop disarms the watchdog after
 * a successful acknowledgement and mount move. This helper replaces
 * only the 500 one-millisecond polls' BusyBox subprocesses.
 * Linux statx's fixed UAPI layout supplies the same size test as test -s.
 * Return 1 before waiting if this ABI is unavailable, 2 on timeout.
 */
struct anchor_stat {
    unsigned mask, block_size;
    unsigned long attributes;
    unsigned nlink, uid, gid;
    unsigned short mode, spare;
    unsigned long inode, size, remaining[26];
};
_Static_assert(sizeof(struct anchor_stat) == 256 &&
               __builtin_offsetof(struct anchor_stat, size) == 40,
               "statx UAPI layout");
static int wait_storage_anchor(void) {
    struct anchor_stat st;
    for (int i = 0; i < 500; ++i) {
        st.mask = 0;
        long result = call(SYS_statx, AT_FDCWD, (long)STORAGE_MARKER, 0,
                           STATX_SIZE, (long)&st);
        if (!result && (st.mask & STATX_SIZE) && st.size > 0) return 0;
        if (!i && (result == -38 || result == -22 || result == -95 ||
                   result == -1 || (!result && !(st.mask & STATX_SIZE))))
            return 1; /* ENOSYS or incomplete statx: use legacy wait. */
        long pause[2] = {0, 1000000}, remaining[2];
        long slept;
        while ((slept = call(SYS_nanosleep, (long)pause, (long)remaining, 0, 0, 0)) == -4) {
            pause[0] = remaining[0];
            pause[1] = remaining[1];
        }
        if (slept) return 1; /* No shortened timeout on wait failure. */
    }
    return 2;
}
static long open_path(const char *path, long flags, long mode) {
    return call(SYS_openat, AT_FDCWD, (long)path, flags | O_CLOEXEC, mode, 0);
}
static void close_fd(long fd) {
    if (fd >= 0) call(SYS_close, fd, 0, 0, 0, 0);
}
static int write_all(long fd, const char *bytes, unsigned n) {
    while (n) {
        long wrote = call(SYS_write, fd, (long)bytes, n, 0, 0);
        if (wrote == -4) continue; /* EINTR */
        if (wrote <= 0 || (unsigned long)wrote > n) return 0;
        n -= (unsigned)wrote;
        bytes += wrote;
    }
    return 1;
}
static int put(const char *path, const char *value) {
    long fd = open_path(path, O_WRONLY, 0);
    if (fd < 0) return 0;
    int ok = write_all(fd, value, length(value));
    close_fd(fd);
    return ok;
}
static int pid_record(long fd, long pid) {
    char number[24];
    unsigned n = sizeof(number);
    if (pid <= 0) return 0;
    number[--n] = '\n';
    do {
        number[--n] = (char)('0' + pid % 10);
        pid /= 10;
    } while (pid);
    return write_all(fd, number + n, sizeof(number) - n);
}
static void kill_child(long pid) {
    int status;
    if (pid <= 0) return;
    call(SYS_kill, pid, SIGKILL, 0, 0, 0);
    while (call(SYS_wait4, pid, (long)&status, 0, 0, 0) == -4) {}
}
/* Publish a live child PID before allowing any menu or watchdog work.
 * A failed record cannot leave an untracked second launcher. */
static long spawn(const char *path, const char *arg, long fd, long record, char **envp) {
    int barrier[2], result[2];
    if (call(SYS_pipe2, (long)barrier, O_CLOEXEC, 0, 0, 0) != 0)
        return -1;
    if (call(SYS_pipe2, (long)result, O_CLOEXEC, 0, 0, 0) != 0) {
        close_fd(barrier[0]); close_fd(barrier[1]);
        return -1;
    }
    long pid = call(SYS_clone, SIGCHLD, 0, 0, 0, 0);
#ifndef BIRD_EARLY_INIT_HOST
    if (pid == 0) {
        const char *argv[] = {path, arg, 0};
        char token;
        long n;
        close_fd(barrier[1]); close_fd(result[0]);
        do n = call(SYS_read, barrier[0], (long)&token, 1, 0, 0);
        while (n == -4);
        close_fd(barrier[0]);
        int good = n == 1 && token == '1' &&
                   call(SYS_dup3, fd, 1, 0, 0, 0) >= 0 &&
                   call(SYS_dup3, fd, 2, 0, 0, 0) >= 0;
        close_fd(fd);
        if (good) call(SYS_execve, (long)path, (long)argv, (long)envp, 0, 0);
        /* Successful exec closed this descriptor. Report actual failure. */
        (void)write_all(result[1], "!", 1);
        for (;;) call(SYS_exit, 127, 0, 0, 0, 0);
    }
#else
    (void)path; (void)arg; (void)fd; (void)envp;
#endif
    close_fd(barrier[0]); close_fd(result[1]);
    int ok = pid > 0 && pid_record(record, pid) &&
             write_all(barrier[1], "1", 1);
    close_fd(barrier[1]);
    if (!ok) {
        close_fd(result[0]);
        kill_child(pid);
        return -1;
    }
    char failure;
    long n;
    do n = call(SYS_read, result[0], (long)&failure, 1, 0, 0);
    while (n == -4);
    close_fd(result[0]);
    if (n != 0) {
        kill_child(pid);
        return -1;
    }
    int status;
    do n = call(SYS_wait4, pid, (long)&status, 1, 0, 0); /* WNOHANG */
    while (n == -4);
    if (n != 0) {
        if (n < 0) kill_child(pid);
        return -1;
    }
    return pid;
}

#ifndef BIRD_EARLY_INIT_HOST
/* Without /proc only the second way is left. */
static __attribute__((noreturn)) void restart(const char *why) {
    static const long pause[2] = {1, 0};
    const char *const say[] = {"<2>bird-early-init: ", why, ", starting over\n"};
    char line[96];
    unsigned n = 0;
    for (unsigned i = 0; i < 3; ++i)
        for (const char *c = say[i]; *c && n < sizeof(line) - 1; ++c) line[n++] = *c;
    line[n] = 0;
    put("/dev/kmsg", line);
    put("/proc/sysrq-trigger", "b");
    for (;;) {
        call(SYS_reboot, 0xfee1dead, 672274793, 0x01234567, 0, 0);
        call(SYS_nanosleep, (long)pause, 0, 0, 0, 0);
    }
}
static __attribute__((noreturn)) void guard_start(void) {
    static const long wait[2] = {GUARD_SECONDS, 0};
    call(SYS_nanosleep, (long)wait, 0, 0, 0, 0);
    restart("nothing went on for 10 s");
}
#endif

/* The second part: newc, read once from front to end. */
static char part[65536];
static unsigned part_at, part_end;

static int more(long fd) {
    long n;
    do n = call(SYS_read, fd, (long)part, sizeof(part), 0, 0);
    while (n == -EINTR);
    part_at = 0;
    part_end = n > 0 && (unsigned long)n <= sizeof(part) ? (unsigned)n : 0;
    return part_end != 0;
}
/* n bytes to memory, or to a file, or to nowhere. */
static int take(long fd, char *to, long file, unsigned n) {
    while (n) {
        if (part_at == part_end && !more(fd)) return 0;
        unsigned now = part_end - part_at < n ? part_end - part_at : n;
        if (to) {
            for (unsigned i = 0; i < now; ++i) *to++ = part[part_at + i];
        } else if (file >= 0 && !write_all(file, part + part_at, now)) return 0;
        part_at += now;
        n -= now;
    }
    return 1;
}
static int number(const char *text, unsigned *value) {
    unsigned n = 0;
    for (unsigned i = 0; i < 8; ++i) {
        char c = text[i];
        if (c >= '0' && c <= '9') n = n << 4 | (unsigned)(c - '0');
        else if (c >= 'a' && c <= 'f') n = n << 4 | (unsigned)(c - 'a' + 10);
        else if (c >= 'A' && c <= 'F') n = n << 4 | (unsigned)(c - 'A' + 10);
        else return 0;
    }
    *value = n;
    return 1;
}
static int same(const char *a, const char *b) {
    while (*a && *a == *b) ++a, ++b;
    return *a == *b;
}
/* tools/kernel-split/second.py has refused everything else, and every name
 * the first part has. So a file that is there already is a fault. */
static int make(long fd) {
    static char head[110], name[256], target[256];
    for (;;) {
        unsigned mode, links, size, named;
        if (!take(fd, head, -1, sizeof(head))) return 0;
        for (unsigned i = 0; i < 6; ++i)
            if (head[i] != "070701"[i]) return 0;
        if (!number(head + 14, &mode) || !number(head + 38, &links) ||
            !number(head + 54, &size) || !number(head + 94, &named) ||
            !named || named > sizeof(name) || !take(fd, name, -1, named) ||
            name[named - 1] || !take(fd, 0, -1, -(sizeof(head) + named) & 3))
            return 0;
        if (same(name, "TRAILER!!!")) return 1;
        if ((mode & 0170000) == 0040000) {
            long made = call(SYS_mkdirat, AT_FDCWD, (long)name, mode & 07777, 0, 0);
            if (size || (made && made != -EEXIST)) return 0;
        } else if ((mode & 0170000) == 0100000 && links == 1) {
            long file = open_path(name, O_WRONLY | O_CREAT | O_EXCL, mode & 07777);
            if (file < 0) return 0;
            int good = take(fd, 0, file, size);
            if (call(SYS_close, file, 0, 0, 0, 0) || !good) return 0;
        } else if ((mode & 0170000) == 0120000 && size && size < sizeof(target)) {
            if (!take(fd, target, -1, size)) return 0;
            target[size] = 0;
            if (call(SYS_symlinkat, (long)target, AT_FDCWD, (long)name, 0, 0)) return 0;
        } else return 0;
        if (!take(fd, 0, -1, -size & 3)) return 0;
    }
}
/* Linux lets the read begin when all of it is there and right. With a kernel
 * in one piece the whole archive is, and there is nothing to make. */
static int second_part(void) {
    long fd = open_path(SECOND_PART, O_RDONLY, 0);
    if (fd == -ENOENT) return !call(SYS_faccessat, AT_FDCWD, (long)BUSYBOX, 0, 0, 0);
    if (fd < 0) return 0;
    long mask = call(SYS_umask, 0, 0, 0, 0, 0);
    int good = make(fd);
    call(SYS_umask, mask, 0, 0, 0, 0);
    close_fd(fd);
    return good;
}

/* 0, or why this start can't go on. */
static const char *prepare(char **envp, long *guard) {
    long console, log = -1, null = -1, watch_file = -1, menu_file = -1;
    if (early_mount_and_fifo()) return "no early mounts";
    /* Before anything that may hang, and nothing else ends such a start:
     * Linux's driver has stopped the loader's watchdog by now. */
    *guard = call(SYS_clone, SIGCHLD, 0, 0, 0, 0);
#ifndef BIRD_EARLY_INIT_HOST
    if (!*guard) guard_start();
#endif
    if (*guard < 0) return "no guard";
    put("/sys/kernel/rcu_expedited", "1\n");
    console = open_path("/dev/console", O_WRONLY, 0);
    if (console >= 0) {
        static const char clear[] = "\033[H\033[J\033[?25l";
        (void)write_all(console, clear, sizeof(clear) - 1);
        close_fd(console);
    }
    put("/sys/devices/virtual/graphics/fbcon/cursor_blink", "0\n");

    log = open_path(LOG, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    null = open_path("/dev/null", O_WRONLY, 0);
    watch_file = open_path(WATCHDOG_FILE, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    menu_file = open_path(LAUNCHER_FILE, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (log < 3 || null < 3 || watch_file < 3 || menu_file < 3) return "no early files";
    /* Set the level before the launcher starts. On the RG35XX SP the panel
     * may still be asleep. Let DRM unblank it after the first picture. */
    if (!put(BIRD_EARLY_PANEL "/brightness", "250\n"))
        (void)write_all(log, "early brightness unavailable\n", sizeof("early brightness unavailable\n")-1);
#ifndef BIRD_PANEL_CONTROLS_BACKLIGHT
    if (!put(BIRD_EARLY_PANEL "/bl_power", "0\n"))
        (void)write_all(log, "early backlight unavailable\n", sizeof("early backlight unavailable\n")-1);
#endif
    /* The launcher appends, so that nothing it or a child wrote is lost. */
    close_fd(log);
    log = open_path(LOG, O_WRONLY | O_APPEND, 0);
    if (log < 3 || spawn("/opt/bird/bird-launcher", 0, log, menu_file, envp) <= 0) return "no menu";
    if (!second_part()) return "no second part";
    /* The shell's deadline runs before the guard's ends. */
    if (spawn("/bird-early.sh", "watchdog", null, watch_file, envp) <= 0) return "no deadline";
    kill_child(*guard);
    close_fd(log); close_fd(null); close_fd(watch_file); close_fd(menu_file);
    put("/dev/kmsg", "bird-early-init: the menu runs, both parts are there\n");
    return 0;
}

#ifndef BIRD_EARLY_INIT_HOST
static void start_c(const long *stack) __attribute__((used, noinline, noreturn));
static void start_c(const long *stack) {
    char **envp = (char **)(stack + 2 + stack[0]);
    const char *wrong;
    long guard = 0;
    if (call(SYS_getpid, 0, 0, 0, 0, 0) != 1) {
        int status = 1;
        if (stack[0] == 2) {
            const char *arg = (const char *)stack[2];
            unsigned i = 0;
            while (WAIT_ARG[i] && arg[i] == WAIT_ARG[i]) ++i;
            if (!WAIT_ARG[i] && !arg[i]) status = wait_storage_anchor();
        }
        for (;;) call(SYS_exit, status, 0, 0, 0, 0);
    }
    wrong = prepare(envp, &guard);
    if (!wrong) {
        const char *argv[] = {SHELL, READY_ARG, 0};
#ifdef BIRD_ONWARD
        /* Try this only in an archive built with the program. Keep the script as the way back. */
        call(SYS_execve, (long)"/usr/sbin/bird-onward", (long)argv, (long)envp, 0, 0);
#endif
        call(SYS_execve, (long)SHELL, (long)argv, (long)envp, 0, 0);
        wrong = "no shell";
    }
    restart(wrong);
}
__asm__(".globl _start\n_start: mov x0, sp\nb start_c\n");
#endif
