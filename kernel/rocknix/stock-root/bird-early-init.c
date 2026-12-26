/* SPDX-License-Identifier: GPL-2.0-or-later
 * Experimental native entry for the fixed source early archive.
 *
 * Own the menu/watchdog dispatch and the later read-only anchor wait.
 * The original generated shell still owns the FAT gate, rescue, release
 * check, mount/storage repair, and root handover, and is always on the
 * trusted archive. This is deliberately not a new boot or trust policy.
 */
#define SYS_faccessat 48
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
static const char MOUNTED_ARG[] = "--bird-native-mounted";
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
    /* We have not mounted the card. Retire our own child before allowing
     * the old shell to dispatch a replacement. */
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

/* Refuse the native startup for a different platform-init hook. The fixed
 * source archive supplies an empty /device.init and no /platform_init.
 * The entire previous script remains available for every other layout.
 */
static int fixed_start(void) {
    char c;
    long fd = open_path("/device.init", O_RDONLY, 0);
    if (fd < 0) return 0;
    long n = call(SYS_read, fd, (long)&c, 1, 0, 0);
    close_fd(fd);
    return n == 0 && call(SYS_faccessat, AT_FDCWD,
                         (long)"/platform_init", 0, 0, 0) == -2; /* ENOENT */
}

/* Native mount table + early display/log setup. On a dispatch failure,
 * retire children and pass only the mounted state to the original shell.
 * It recreates the startup logs/FIFO in its current normal way.
 */
static const char *prepare(char **envp) {
    long console, log = -1, null = -1, watch_file = -1, menu_file = -1;
    long watchdog = -1, launcher = -1;
    int mount_result;
    if (!fixed_start()) return 0;
    mount_result = early_mount_and_fifo();
    if (mount_result == 1) return 0;
    /* No second mount pass after an incomplete unwind. */
    if (mount_result == 2) return (const char *)-1;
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
    if (log < 3 || null < 3 || watch_file < 3 || menu_file < 3) goto fail;
    /* Same initial brightness and unblank order as bird-early.sh. These
     * sysfs handles can be absent; they do not authorize any card access. */
    if (!put(BIRD_EARLY_PANEL "/brightness", "250\n"))
        (void)write_all(log, "early brightness unavailable\n", sizeof("early brightness unavailable\n")-1);
    if (!put(BIRD_EARLY_PANEL "/bl_power", "0\n"))
        (void)write_all(log, "early backlight unavailable\n", sizeof("early backlight unavailable\n")-1);

    watchdog = spawn("/bird-early.sh", "watchdog", null, watch_file, envp);
    if (watchdog <= 0) goto fail;
    /* Shell used append for the launcher; the descriptor must not truncate
     * diagnostics a child may have appended. */
    close_fd(log);
    log = open_path(LOG, O_WRONLY | O_APPEND, 0);
    if (log < 3) goto fail;
    launcher = spawn("/opt/bird/bird-launcher", 0, log, menu_file, envp);
    if (launcher <= 0) goto fail;
    close_fd(log); close_fd(null); close_fd(watch_file); close_fd(menu_file);
    put("/dev/kmsg", "bird-early-init native-dispatch\n");
    return READY_ARG;

fail:
    kill_child(launcher);
    kill_child(watchdog);
    close_fd(log); close_fd(null); close_fd(watch_file); close_fd(menu_file);
    return MOUNTED_ARG;
}

#ifndef BIRD_EARLY_INIT_HOST
static __attribute__((noreturn)) void stop(void) {
    long pause[2] = {1, 0};
    long failed = open_path("/run/bird/boot-failed", O_WRONLY | O_CREAT, 0644);
    close_fd(failed);
    put("/dev/kmsg", "bird-early-init: could not enter immutable shell; stopped\n");
    put("/dev/console", "The system could not start; stop and repair card.\n");
    /* Do not transfer to partially initialized storage or run card code.
     * Only called if immutable initramfs startup itself cannot continue. */
    for (;;) call(SYS_nanosleep, (long)pause, 0, 0, 0, 0);
}
static void start_c(const long *stack) __attribute__((used, noinline, noreturn));
static void start_c(const long *stack) {
    char **envp = (char **)(stack + 2 + stack[0]);
    const char *stage;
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
    stage = prepare(envp);
    if (stage == (const char *)-1) stop();
    const char *argv[] = {SHELL, stage, 0};
    call(SYS_execve, (long)SHELL, (long)argv, (long)envp, 0, 0);
    stop();
}
__asm__(".globl _start\n_start: mov x0, sp\nb start_c\n");
#endif
