/* birdOS PID 1. Experiment: see docs/SUPERVISOR.md.
 *
 * One fixed service table (bird-init.h), no unit parser, no generators, no
 * bus. Idle blocks in epoll with no timer armed unless a restart or a stop
 * deadline is pending. Each service runs in its own cgroup2 directory so a
 * stop reaches every process it left behind.
 *
 * Outside PID 1 (BIRD_INIT_ROOT set) it becomes a child subreaper and skips
 * mounts, sysctls and reboot, so a guest or container can test the table.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <sched.h>
#include <signal.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <linux/random.h>
#include <net/if.h>
#include <sys/epoll.h>
#include <sys/ioctl.h>
#include <sys/klog.h>
#include <sys/mount.h>
#include <sys/prctl.h>
#include <sys/random.h>
#include <sys/reboot.h>
#include <sys/resource.h>
#include <sys/mman.h>
#include <sys/signalfd.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/sysmacros.h>
#include <sys/timerfd.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include <dirent.h>

#define ARRAY(a) (sizeof(a) / sizeof((a)[0]))
#define MS 1000000LL

enum kind { ONESHOT, SIMPLE };
enum restart { NEVER, ON_FAILURE, ALWAYS };
enum state { WAITING, RUNNING, DONE, FAILED, STOPPED, SKIPPED, RESTARTING, STOPPING };

struct service {
    const char *name;
    enum kind kind;
    const char *const *argv;
    const char *const *post;    /* run once after the main process exits */
    const char *after;          /* space separated names: ordering only */
    const char *requires;       /* names that must not have failed */
    const char *if_exists;      /* start only if this path exists */
    const char *unless_exists;  /* start only if this path is missing */
    enum restart restart;
    int restart_ms;
    bool restart_backs_off;     /* doubles the pause each time, up to 30 s; a minute up resets it */
    int stop_ms;                /* SIGTERM to SIGKILL */
    int wait_ms;                /* ONESHOT: what comes after it waits no longer, it may go on */
    int nice;
    bool idle_io;               /* card reads wait for everyone else's */
    bool on_demand;             /* only from the control socket */
    bool leaves;                /* what it started goes on without it: a stop is its own */
    bool private_mounts;        /* own mount namespace */
    bool ignore_failure;        /* a nonzero exit still counts as done */
    const char *const *binds;   /* "SRC DST" binds, or "ro PATH"; implies private mounts */
    const char *const *env;     /* added to the common environment */
    const char *ready_path;     /* SIMPLE: up once this exists, not at fork */
    const char *ready_bus;      /* SIMPLE: up once this name is on the system bus */
    const char *counts;         /* on demand: starts once this kernel file no longer says 0 */
};

#ifdef BIRD_INIT_TABLE
#include BIRD_INIT_TABLE
#else
#include "bird-init.h"
#endif
#include "bird-unfinished.h"
#if __has_include("bird-charger-start.h") /* the image's build: -I/contract */
#include "bird-charger-start.h"
#else
#include "../../launcher/bird-charger-start.h"
#endif

/* Transient services from systemd-run: a fixed pool after the table,
 * each with its own copy of the request. */
#define TABLE_N ARRAY(services)
#define TRANSIENTS 16
#define N (TABLE_N + TRANSIENTS)
static struct service transient[TRANSIENTS];
static struct {
    char buf[16384];
    const char *argv[256], *env[48];
} transient_store[TRANSIENTS];
static const struct service *svc_at(size_t i)
{
    return i < TABLE_N ? &services[i] : &transient[i - TABLE_N];
}
#define SVC(i) (*svc_at(i))

static struct {
    enum state state;
    pid_t pid, post_pid, check_pid;
    int status;
    int pause_ms;               /* the next restart's, when it backs off */
    long long deadline;         /* restart or kill time, monotonic ns */
    long long started, ready;
    bool requested;             /* asked for on the socket: an on-demand start */
    bool start_after_stop;      /* a start arrived while stopping: queue it, as systemd */
    int counts_fd;              /* 1 + the open file of .counts, -1 once that has been settled */
} run[N];

static const char *root = "";
static bool pid1, shutting_down;
/* Services get this long to end, KILL included. The longest stop_ms is 20 s. */
#ifndef SHUTDOWN_LIMIT_MS
#define SHUTDOWN_LIMIT_MS 60000
#endif
static long long shutdown_limit;
/* A card that stopped answering during a power off: requests wait, and none has
 * finished for this long. A slow card finishes some. 30 s until our cards'
 * longest pause is measured (tools/system/card-pause.py). */
#ifndef CARD_STUCK_MS
#define CARD_STUCK_MS 30000
#endif
#ifndef CARD_IDLE_MS
#define CARD_IDLE_MS 60000  /* It is being put away, nothing is asked of it, and still no end. */
#endif
/* The device tree's aliases fix the numbers: the slots are 0 and 1, Wi-Fi is 2. */
#ifndef CARDS
#define CARDS "mmcblk0", "mmcblk1"
#endif
#ifndef SECOND_DEVICE
#define SECOND_DEVICE "/dev/mmcblk1"
#endif
enum { FIRST_CARD, SECOND_CARD };
static long long card_asked;    /* looked at */
static long long card_started;  /* the power off */
static long long card_away;     /* being put away: from here on something is asked of it */
static int shutdown_how;
/* From supervisor.sh, whose own shell can send a signal without starting a
 * program: a power off or restart begins, or was refused. Plain numbers, as C
 * libraries count SIGRTMIN differently. */
enum { LEAVING_OFF = 50, LEAVING_RESTART, STAYING };
static int epfd, sigfd, timerfd, ctlfd, logfd = -1;
static long long boot_ns;

static long long now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000000000LL + t.tv_nsec;
}

/* Keep pre-schedule marks in memory: don't add log writes to the path
 * being measured. CLOCK_BOOTTIME shares the readiness /proc/uptime origin. */
static struct { const char *label; long long us; } boot_marks[12];
static size_t boot_mark_count;
static void boot_mark(const char *label)
{
    struct timespec t;
    if (pid1 && boot_mark_count < ARRAY(boot_marks) && !clock_gettime(CLOCK_BOOTTIME, &t)) {
        boot_marks[boot_mark_count].label = label;
        boot_marks[boot_mark_count++].us = (long long)t.tv_sec * 1000000LL + t.tv_nsec / 1000;
    }
}

static void say(const char *fmt, ...)
{
    char line[512];
    long long t = now() - boot_ns;
    int n = snprintf(line, sizeof line, "%lld.%03lld ", t / 1000000000LL, t / MS % 1000);
    va_list ap;
    va_start(ap, fmt);
    n += vsnprintf(line + n, sizeof line - n - 1, fmt, ap);
    va_end(ap);
    if (n > (int)sizeof line - 2)
        n = sizeof line - 2;
    line[n++] = '\n';
    if (logfd >= 0 && write(logfd, line, n) < 0) { /* nothing left to tell */ }
}

static char *path(const char *rel)
{
    static char buf[4][PATH_MAX];
    static int k;
    char *b = buf[k++ & 3];
    snprintf(b, PATH_MAX, "%s%s", root, rel);
    return b;
}

static int index_of(const char *name, size_t len)
{
    for (size_t i = 0; i < N; i++)
        if (SVC(i).name && strlen(SVC(i).name) == len && !memcmp(SVC(i).name, name, len))
            return (int)i;
    return -1;
}

/* Calls fn for each name in a space separated list. Stops on false. */
static bool each(const char *list, bool (*fn)(int))
{
    if (!list)
        return true;
    for (const char *p = list; *p;) {
        size_t n = strcspn(p, " ");
        if (n) {
            int i = index_of(p, n);
            if (i < 0 || !fn(i))
                return false;
        }
        p += n + (p[n] == ' ');
    }
    return true;
}

/* An on-demand service nobody asked for orders nothing: as with systemd,
 * After= alone does not pull it in. */
static bool settled(int i)
{
    enum state s = run[i].state;
    return s == DONE || s == FAILED || s == SKIPPED || s == STOPPED ||
           (s == RUNNING && run[i].ready) ||
           (s == WAITING && SVC(i).on_demand && !run[i].requested);
}

/* Requires= pulls an on-demand service in, as with systemd, also one
 * that was stopped. */
static bool pulled;
static bool pull(int i)
{
    if (SVC(i).on_demand && ((run[i].state == WAITING && !run[i].requested) || run[i].state == STOPPED)) {
        run[i].state = WAITING;
        run[i].requested = true;
        pulled = true;
    }
    return true;
}

static bool not_failed(int i)
{
    return settled(i) && run[i].state != FAILED;
}

static bool write_file(const char *file, const char *text)
{
    int fd = open(file, O_WRONLY | O_CLOEXEC);
    if (fd < 0)
        return false;
    bool ok = write(fd, text, strlen(text)) >= 0;
    if (!ok)
        say("write %s: %s", file, strerror(errno));
    close(fd);
    return ok;
}

static void cgroup_of(int i, char *buf, size_t n)
{
    snprintf(buf, n, "%s/sys/fs/cgroup/bird/%s", root, SVC(i).name);
}

/* The common environment, then the service's own additions. */
static void build_env(const struct service *s, char **out, size_t max)
{
    size_t n = 0;
    for (size_t k = 0; common_env[k] && n < max - 1; k++)
        out[n++] = (char *)common_env[k];
    for (size_t k = 0; s->env && s->env[k] && n < max - 1; k++)
        out[n++] = (char *)s->env[k];
    out[n] = NULL;
}

static pid_t spawn(int i, const char *const *argv)
{
    const struct service *s = &SVC(i);
    char cg[PATH_MAX], log[PATH_MAX];
    cgroup_of(i, cg, sizeof cg);
    mkdir(cg, 0755);
    snprintf(log, sizeof log, "%s/run/bird/log/%s", root, (size_t)i < TABLE_N ? s->name : "transient");

    pid_t pid = fork();
    if (pid)
        return pid;

    sigset_t all;
    sigemptyset(&all);
    sigprocmask(SIG_SETMASK, &all, NULL);
    setsid();
    char self[32];
    snprintf(self, sizeof self, "%d\n", getpid());
    strncat(cg, "/cgroup.procs", sizeof cg - strlen(cg) - 1);
    write_file(cg, self);
    if ((s->private_mounts || s->binds) &&
        (unshare(CLONE_NEWNS) || mount(NULL, "/", NULL, MS_REC | MS_PRIVATE, NULL)))
        _exit(126);
    for (size_t k = 0; s->binds && s->binds[k]; k++) {
        char src[PATH_MAX], dst[PATH_MAX];
        if (sscanf(s->binds[k], "%4095s %4095s", src, dst) != 2)
            _exit(126);
        bool ro = !strcmp(src, "ro");
        if (mount(ro ? dst : src, dst, NULL, MS_BIND, NULL) ||
            (ro && mount(NULL, dst, NULL, MS_BIND | MS_REMOUNT | MS_RDONLY, NULL)))
            _exit(126);
    }
    if (s->nice)
        setpriority(PRIO_PROCESS, 0, s->nice);
    if (s->idle_io)
        syscall(SYS_ioprio_set, 1 /* this process */, 0, 3 << 13 /* idle class */);
    int in = open("/dev/null", O_RDONLY);
    int out = open(log, O_WRONLY | O_CREAT | O_APPEND, 0640);
    if (in < 0 || out < 0 || dup2(in, 0) < 0 || dup2(out, 1) < 0 || dup2(out, 2) < 0)
        _exit(126);
    char *env[64];
    build_env(s, env, ARRAY(env));
    execve(argv[0], (char *const *)argv, env);
    _exit(127);
}

static void arm_timer(void);

/* How often a SIMPLE service's ready_path is looked for, and how long
 * before it counts as up anyway so nothing waits forever. */
#define READY_POLL_MS 5
#define READY_LIMIT_MS 10000
/* A bus name is asked of the bus daemon, a process each time, so less often.
 * systemd's Type=dbus waits the same way before a start returns. */
#define READY_BUS_MS 20
#ifndef BIRD_DBUS_SEND
#define BIRD_DBUS_SEND "/usr/bin/dbus-send"
#endif

static void check_bus(int i)
{
    char dest[160];
    snprintf(dest, sizeof dest, "string:%s", SVC(i).ready_bus);
    pid_t pid = fork();
    if (pid) {
        run[i].check_pid = pid > 0 ? pid : 0;
        return;
    }
    sigset_t all;
    sigemptyset(&all);
    sigprocmask(SIG_SETMASK, &all, NULL);
    int null = open("/dev/null", O_RDWR);
    if (null < 0 || dup2(null, 0) < 0 || dup2(null, 1) < 0 || dup2(null, 2) < 0)
        _exit(126);
    char *env[64];
    build_env(&SVC(i), env, ARRAY(env));
    execve(BIRD_DBUS_SEND, (char *const[]){ "dbus-send", "--system", "--print-reply",
           "--dest=org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus.GetNameOwner",
           dest, NULL }, env);
    _exit(127);
}

static bool awaiting_ready(size_t i)
{
    return run[i].state == RUNNING && SVC(i).kind == SIMPLE && !run[i].ready;
}

/* A read of the card that never comes back can't be killed either. */
static bool awaiting_end(size_t i)
{
    return run[i].state == RUNNING && SVC(i).kind == ONESHOT && SVC(i).wait_ms && !run[i].ready;
}

static void start(int i)
{
    const struct service *s = &SVC(i);
    char mask[PATH_MAX];
    snprintf(mask, sizeof mask, "%s/run/bird/mask/%s", root, s->name);
    if (!access(mask, F_OK)) {
        run[i].state = SKIPPED;
        say("%s masked", s->name);
        return;
    }
    if (s->if_exists && access(path(s->if_exists), F_OK)) {
        run[i].state = SKIPPED;
        say("%s skipped: no %s", s->name, s->if_exists);
        return;
    }
    if (s->unless_exists && !access(path(s->unless_exists), F_OK)) {
        run[i].state = SKIPPED;
        say("%s skipped: %s exists", s->name, s->unless_exists);
        return;
    }
    /* A socket left by a crash must not make its successor look ready. */
    if (s->ready_path)
        unlink(path(s->ready_path));
    run[i].pid = spawn(i, s->argv);
    if (run[i].pid < 0) {
        run[i].state = FAILED;
        say("%s fork: %s", s->name, strerror(errno));
        return;
    }
    run[i].state = RUNNING;
    run[i].started = now();
    run[i].ready = 0;
    if (s->kind == SIMPLE && !s->ready_path && !s->ready_bus)
        run[i].ready = run[i].started;
    else if (s->kind == SIMPLE) {
        run[i].deadline = run[i].started + READY_POLL_MS * MS;
        arm_timer();
    } else if (s->wait_ms) {
        run[i].deadline = run[i].started + s->wait_ms * MS;
        arm_timer();
    }
    say("%s start pid %d", s->name, run[i].pid);
}

/* Start everything whose ordering is satisfied. Repeat until stable. */
static void schedule(void)
{
    if (shutting_down)
        return;
    for (bool again = true; again;) {
        again = false;
        for (size_t i = 0; i < N; i++) {
            if (run[i].state != WAITING || (SVC(i).on_demand && !run[i].requested) ||
                run[i].post_pid)  /* Its last run is still being cleaned up. */
                continue;
            pulled = false;
            each(SVC(i).requires, pull);
            again |= pulled;
            if (!each(SVC(i).after, settled) || !each(SVC(i).requires, settled))
                continue;
            if (!each(SVC(i).requires, not_failed)) {
                run[i].state = SKIPPED;
                say("%s skipped: a requirement failed", SVC(i).name);
            } else {
                start((int)i);
            }
            again = true;
        }
    }
}

/* A counter of the kernel's that wakes its poll() when it goes up. It is opened once what
 * the service comes after has run, and closed when it says more than 0 or its device is
 * gone: once is enough. */
static void counted(int i)
{
    int fd = run[i].counts_fd - 1;
    char first;
    lseek(fd, 0, SEEK_SET);
    ssize_t n = read(fd, &first, 1);
    if (n == 1 && first == '0')
        return;
    epoll_ctl(epfd, EPOLL_CTL_DEL, fd, NULL);
    close(fd);
    run[i].counts_fd = -1;
    if (n == 1) {
        say("%s: %s", SVC(i).name, SVC(i).counts);
        pull(i);
    }
}

static void watch_counts(void)
{
    for (size_t i = 0; i < TABLE_N; i++) {
        if (!SVC(i).counts || run[i].counts_fd || !each(SVC(i).after, settled))
            continue;
        int fd = open(path(SVC(i).counts), O_RDONLY | O_CLOEXEC | O_NONBLOCK);
        struct epoll_event e = { .events = EPOLLPRI, .data.fd = fd };
        run[i].counts_fd = fd < 0 ? -1 : fd + 1;
        if (fd < 0)
            continue;
        epoll_ctl(epfd, EPOLL_CTL_ADD, fd, &e);
        counted((int)i); /* after a read, it wakes for what comes later */
    }
}

static void kill_group(int i, int sig)
{
    char cg[PATH_MAX];
    if (SVC(i).leaves && !shutting_down) {
        if (run[i].pid > 0)
            kill(run[i].pid, sig);
        return;
    }
    cgroup_of(i, cg, sizeof cg);
    if (sig == SIGKILL) {
        strncat(cg, "/cgroup.kill", sizeof cg - strlen(cg) - 1);
        if (!write_file(cg, "1\n") && run[i].pid > 0)
            kill(run[i].pid, SIGKILL);
        return;
    }
    strncat(cg, "/cgroup.procs", sizeof cg - strlen(cg) - 1);
    FILE *f = fopen(cg, "re");
    if (!f) {
        if (run[i].pid > 0)
            kill(run[i].pid, sig);
        return;
    }
    int pid;
    while (fscanf(f, "%d", &pid) == 1)
        kill(pid, sig);
    fclose(f);
}

static bool group_empty(int i)
{
    char cg[PATH_MAX];
    cgroup_of(i, cg, sizeof cg);
    strncat(cg, "/cgroup.procs", sizeof cg - strlen(cg) - 1);
    FILE *f = fopen(cg, "re");
    if (!f)
        return true;
    int c = fgetc(f);
    fclose(f);
    return c == EOF;
}

static void stop(int i)
{
    if (run[i].state == RESTARTING) {
        run[i].state = STOPPED;
        return;
    }
    if (run[i].state != RUNNING)
        return;
    run[i].state = STOPPING;
    run[i].deadline = now() + (long long)(SVC(i).stop_ms ? SVC(i).stop_ms : 5000) * MS;
    kill_group(i, SIGTERM);
    say("%s stop", SVC(i).name);
    arm_timer();
}

#ifndef RESTART_SETTLED_MS
#define RESTART_SETTLED_MS 60000
#define RESTART_PAUSE_MAX_MS 30000
#endif

static void exited(int i, int status)
{
    const struct service *s = &SVC(i);
    bool ok = WIFEXITED(status) && (WEXITSTATUS(status) == 0 || s->ignore_failure);
    bool was_stopping = run[i].state == STOPPING;
    run[i].pid = 0;
    run[i].status = status;
    say("%s exit %s %d after %lld ms", s->name, WIFEXITED(status) ? "code" : "signal",
        WIFEXITED(status) ? WEXITSTATUS(status) : WTERMSIG(status), (now() - run[i].started) / MS);
    if (s->kind == SIMPLE || was_stopping) {
        if (!group_empty(i))
            kill_group(i, SIGKILL);
    }
    if (s->post)
        run[i].post_pid = spawn(i, s->post);
    if (was_stopping && run[i].start_after_stop && !shutting_down) {
        run[i].start_after_stop = false;
        run[i].state = WAITING;
        run[i].requested = true;
        schedule();
    } else if (was_stopping || shutting_down) {
        run[i].state = STOPPED;
    } else if (s->kind == ONESHOT && ok) {
        run[i].state = DONE;
        run[i].ready = now();
    } else if (s->restart == ALWAYS || (s->restart == ON_FAILURE && !ok)) {
        int pause = s->restart_ms;
        if (s->restart_backs_off) {
            if (run[i].pause_ms && now() - run[i].started < RESTART_SETTLED_MS * MS)
                pause = run[i].pause_ms;
            run[i].pause_ms = pause < RESTART_PAUSE_MAX_MS / 2 ? pause * 2 : RESTART_PAUSE_MAX_MS;
        }
        run[i].state = RESTARTING;
        run[i].deadline = now() + (long long)pause * MS;
        arm_timer();
    } else {
        run[i].state = ok ? STOPPED : FAILED;
    }
}

static void reap(void)
{
    for (;;) {
        int status;
        pid_t pid = waitpid(-1, &status, WNOHANG);
        if (pid <= 0)
            return;
        for (size_t i = 0; i < N; i++) {
            if (run[i].pid == pid) {
                exited((int)i, status);
                break;
            }
            if (run[i].post_pid == pid) {
                run[i].post_pid = 0;
                break;
            }
            if (run[i].check_pid == pid) {
                run[i].check_pid = 0;
                if (awaiting_ready(i) && WIFEXITED(status) && !WEXITSTATUS(status)) {
                    run[i].ready = now();
                    schedule();
                }
                break;
            }
        }
    }
}

static void arm_timer(void)
{
    long long next = 0;
    for (size_t i = 0; i < N; i++)
        if ((run[i].state == RESTARTING || run[i].state == STOPPING || awaiting_ready(i) ||
             awaiting_end(i)) &&
            (!next || run[i].deadline < next))
            next = run[i].deadline;
    if (shutting_down) {
        long long look = card_asked + 1000 * MS;
        if (shutdown_limit < look)
            look = shutdown_limit;
        if (!next || look < next)
            next = look;
    }
    struct itimerspec t = { 0 };
    if (next) {
        t.it_value.tv_sec = next / 1000000000LL;
        t.it_value.tv_nsec = next % 1000000000LL;
    }
    timerfd_settime(timerfd, TFD_TIMER_ABSTIME, &t, NULL);
}

static void timer(void)
{
    uint64_t n;
    if (read(timerfd, &n, sizeof n) < 0) { /* spurious wakeup */ }
    long long t = now();
    for (size_t i = 0; i < N; i++) {
        if (run[i].deadline > t)
            continue;
        if (run[i].state == RESTARTING && run[i].post_pid) {
            run[i].deadline = t + 100 * MS;  /* What cleans up after it still runs. */
        } else if (run[i].state == RESTARTING) {
            run[i].state = WAITING;
            start((int)i);
        } else if (awaiting_ready(i)) {
            const char *what = SVC(i).ready_bus ? SVC(i).ready_bus : SVC(i).ready_path;
            bool there = !SVC(i).ready_bus && !access(path(SVC(i).ready_path), F_OK);
            if (there || t - run[i].started > READY_LIMIT_MS * MS) {
                run[i].ready = t;
                if (!there)
                    say("%s: no %s after %d ms, counting it as up", SVC(i).name, what, READY_LIMIT_MS);
                schedule();
            } else if (SVC(i).ready_bus) {
                if (!run[i].check_pid)
                    check_bus((int)i);
                run[i].deadline = t + READY_BUS_MS * MS;
            } else {
                run[i].deadline = t + READY_POLL_MS * MS;
            }
        } else if (awaiting_end(i)) {
            run[i].ready = t;
            say("%s still runs after %d ms, the rest goes on", SVC(i).name, SVC(i).wait_ms);
            schedule();
        } else if (run[i].state == STOPPING) {
            say("%s did not stop, killing", SVC(i).name);
            kill_group((int)i, SIGKILL);
            run[i].deadline = t + 1000 * MS;
        }
    }
    arm_timer();
}

static bool anything_running(void)
{
    for (size_t i = 0; i < N; i++)
        if (run[i].state == STOPPING || run[i].pid || run[i].post_pid)
            return true;
    return false;
}

/* The boot's ending, for the next one (docs/CRASH_LOG.md). bird-crashlog
 * writes "running BOOT_ID BUILD" once storage is idle. An orderly ending
 * changes the state in place, one sector and no allocation. The note of
 * another boot still waits to be reported, so it stays. */
#define BIRD_LOG "/storage/bird-data/Bird/log"

static void note_clean(void)
{
    char id[64], want[80], got[80];
    int fd = open(path("/proc/sys/kernel/random/boot_id"), O_RDONLY | O_CLOEXEC);
    ssize_t n = fd < 0 ? -1 : read(fd, id, sizeof id - 1);
    if (fd >= 0)
        close(fd);
    if (n < 36)
        return;
    int len = snprintf(want, sizeof want, "running %.36s ", id);
    fd = open(path(BIRD_LOG "/session.txt"), O_RDWR | O_CLOEXEC);
    if (fd < 0)
        return;
    if (pread(fd, got, (size_t)len, 0) == len && !memcmp(got, want, (size_t)len) &&
        pwrite(fd, "clean  ", 7, 0) != 7)
        say("session note: %s", strerror(errno));
    close(fd);
}

/* A kernel oops leaves the system running, often badly. Its messages go to
 * the card before anything is stopped, since a stuck process can hold up
 * the rest. Without one this is a single read of a kernel flag. */
static void save_oops(void)
{
    char text[32] = "";
    int fd = open(path("/proc/sys/kernel/tainted"), O_RDONLY | O_CLOEXEC);
    if (fd < 0)
        return;
    ssize_t n = read(fd, text, sizeof text - 1);
    close(fd);
    if (n <= 0 || !(strtoul(text, NULL, 10) & (1UL << 7) /* TAINT_DIE */))
        return;
    size_t size = 64 << 10;
    char *log = malloc(size);
    int len = log ? klogctl(3 /* SYSLOG_ACTION_READ_ALL */, log, (int)size) : -1;
    if (len > 0 && (fd = open(path(BIRD_LOG "/kernel-oops.txt"),
                              O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644)) >= 0) {
        if (write(fd, log, (size_t)len) != len || fsync(fd))
            say("kernel-oops.txt: %s", strerror(errno));
        close(fd);
    }
    free(log);
}

/* Each step of the way out with the kernel's own time (docs/POWER_OFF.md).
 * Below the console's level, so it costs one write to memory. */
static void off_mark(const char *step)
{
    char line[96];
    snprintf(line, sizeof line, "<6>bird-init: off: %s\n", step);
    if (pid1)
        write_file("/dev/kmsg", line);
}

/* The light goes out at the press, while saves and settings are still being
 * written, so a person may pull the card before the end. What was mounted from it
 * only gives errors then, and the program that asks for the power off can't even
 * be started: the supervisor took that for a refusal and brought the menu back
 * from memory, over whatever card was put in next. Without the card nothing is
 * left to wait for, so the handheld goes off, or restarts, there and then. */
static bool first_card_there(void)
{
    static const char *const cards[] = { CARDS };
    char name[64];
    snprintf(name, sizeof name, "/sys/block/%s", cards[FIRST_CARD]);
    return !access(name, F_OK);
}

/* Is it what we run from? The guests of some tests have other disks. */
static bool runs_from_card(void)
{
    static const char *const cards[] = { CARDS };
    char line[1024], dev[32];
    bool found = false;
    snprintf(dev, sizeof dev, " /dev/%s", cards[FIRST_CARD]);
    FILE *f = fopen("/proc/self/mountinfo", "re");
    while (f && !found && fgets(line, sizeof line, f))
        found = strstr(line, dev);
    if (f)
        fclose(f);
    return found;
}

/* Its disk goes first and the rest of the card some milliseconds later. A power
 * off in between meets half a card and stops the kernel (mmc_sd_suspend, seen in
 * the emulator), which then restarts instead. */
#ifndef CARD_GONE_MS
#define CARD_GONE_MS 300
#endif
static void leave_without_card(int how)
{
    off_mark("the card was pulled, nothing left to write");
    usleep(CARD_GONE_MS * 1000);
    reboot(how);
}

/* A process of its own, since PID 1 must never wait for a card. All of its
 * code is in memory before it looks, as the card is where more would come from. */
#ifndef CARD_LAST_LOOK_MS
#define CARD_LAST_LOOK_MS 3000
#endif
static pid_t card_watcher;
static volatile sig_atomic_t refused;
static void on_refused(int sig) { (void)sig; refused = 1; }

static void watch_card(int how)
{
    if (!pid1 || !runs_from_card())
        return;
    if (card_watcher > 0)
        kill(card_watcher, SIGKILL);  /* From a request that was refused. */
    card_watcher = fork();
    if (card_watcher)
        return;
    sigset_t none;
    sigemptyset(&none);
    signal(SIGUSR1, on_refused);
    sigprocmask(SIG_SETMASK, &none, NULL);
    (void)mlockall(MCL_CURRENT);
    for (long long until = 0; !until || now() < until; usleep(50000)) {
        if (!first_card_there())
            leave_without_card(how);
        if (refused && !until)
            until = now() + CARD_LAST_LOOK_MS * MS;
    }
    /* Stays until the next request or the end, so its number is never another's. */
    signal(SIGUSR1, SIG_IGN);
    for (;;)
        pause();
}

/* The request was refused, and the menu goes on. A pulled card is such a refusal
 * too: reads fail at once, but Linux takes the card away only a moment later. */
static void unwatch_card(void)
{
    if (card_watcher > 0)
        kill(card_watcher, SIGUSR1);
}

/* Reverse table order: the menu stops before the services it uses. */
static void begin_shutdown(int how)
{
    if (shutting_down)
        return;
    shutting_down = true;
    shutdown_how = how;
    say("shutdown %s", how == RB_POWER_OFF ? "poweroff" : "reboot");
    watch_card(how);
    save_oops();
    card_asked = card_started = now();
    shutdown_limit = card_started + SHUTDOWN_LIMIT_MS * MS;
    for (size_t i = N; i-- > 0;)
        stop((int)i);
    arm_timer();
}

/* Why the wait for a card should end, or NULL. Each has its own clocks, so a
 * stuck second one doesn't end the wait for the first. Looks once a second at
 * most, so an ordinary power off never does. */
static const char *card_stuck(int which)
{
    static const char *const cards[] = { CARDS };
    static struct {
        unsigned long long done;
        long long moved;    /* finished something */
        long long waits;    /* requests wait and none has finished */
        bool seen, waiting;
        const char *why;
    } card[ARRAY(cards)];
    long long t = now();
    if (!card_started)
        card_asked = card_started = t;
    if (t - card_asked >= 1000 * MS) {
        card_asked = t;
        for (size_t k = 0; k < ARRAY(cards); k++) {
            unsigned long long v[17] = { 0 };
            char name[64];
            snprintf(name, sizeof name, "/sys/block/%s/stat", cards[k]);
            FILE *f = fopen(path(name), "re");
            for (int n = 0; f && n < 17 && fscanf(f, "%llu", &v[n]) == 1;)
                n++;
            if (f)
                fclose(f);
            unsigned long long done = v[0] + v[4] + v[11] + v[15];  /* reads, writes, discards, flushes */
            card[k].waiting = v[8];
            if (!card[k].seen)
                card[k].moved = card[k].waits = card_started;
            else if (done != card[k].done)
                card[k].moved = card[k].waits = t;
            else if (!card[k].waiting)
                card[k].waits = t;  /* A request that comes after a quiet minute has only begun to wait. */
            card[k].seen = true;
            card[k].done = done;
        }
    }
    if (!card[which].seen)
        return NULL;
    bool waiting = card[which].waiting;
    long long quiet = card_away > card[which].moved ? card_away : card[which].moved;
    long long since = waiting ? card[which].waits : quiet;
    const char *had = card[which].why;
    const char *why = waiting && t - since >= CARD_STUCK_MS * MS ? "requests wait and the card finishes none" :
                      !waiting && card_away && t - since >= CARD_IDLE_MS * MS ?
                      "nothing is asked of the card and still no end" : NULL;
    card[which].why = why;
    if (why && why != had) {
        const char *second = which ? "second " : "";
        char line[160];
        say("gave up on the %scard: %s for %lld s", second, why, (t - since) / (1000 * MS));
        snprintf(line, sizeof line, "<2>bird-init: gave up on the %scard: %s\n", second, why);
        if (pid1)
            write_file("/dev/kmsg", line);  /* The crash log keeps it over a restart. */
    }
    return why;
}

/* Reap until nobody is left, for at most ms. Every process descends from PID 1
 * and an orphan becomes its child, so no child left means no process left. The
 * last one to end is always a child, whose SIGCHLD ends the wait at once. */
static bool all_ended(int ms, bool after_term)
{
    long long start = now(), end = start + ms * MS, left;
    /* Fast shutdown skips stop(). Give only the Wi-Fi daemon its usual
     * deadline here. Its fixed one-second wait saves nothing, but a game
     * may still need the entire TERM interval to finish its save. */
    int i = after_term ? index_of("iwd", 3) : -1;
    pid_t iwd = 0;
    long long iwd_end = 0;
    if (i >= 0 && (size_t)i < TABLE_N && SVC(i).stop_ms > 0 && run[i].pid > 1 &&
        (run[i].state == RUNNING || run[i].state == STOPPING)) {
        iwd = run[i].pid;
        iwd_end = start + SVC(i).stop_ms * MS;
    }
    bool card = pid1 && runs_from_card();
    sigset_t child;
    sigemptyset(&child);
    sigaddset(&child, SIGCHLD);
    for (;;) {
        pid_t pid;
        if (card && !first_card_there())
            leave_without_card(shutdown_how);  /* The watcher got its TERM too. */
        while ((pid = waitpid(-1, NULL, WNOHANG | __WALL)) > 0)
            if (pid == iwd)
                iwd = 0;  /* The PID can be reused only after this reap. */
        if (pid < 0 && errno == ECHILD)
            return true;
        long long at = now();
        if ((left = end - at) <= 0 || card_stuck(FIRST_CARD))
            return false;
        if (iwd) {
            if (at >= iwd_end) {
                kill(iwd, SIGKILL);
                iwd = 0;
                continue;
            }
            if (left > iwd_end - at)
                left = iwd_end - at;
        }
        if (left > 100 * MS)
            left = 100 * MS;  /* look at the card again */
        struct timespec wait = { .tv_nsec = left };
        sigtimedwait(&child, NULL, &wait);
    }
}

/* An app's package, a port's runtime and a pack lie on the data partition and
 * stay mounted once used. Their loop devices keep it from going read-only. */
static bool unmount_packages(void)
{
    static char where[64][256];
    char dev[256], type[64];
    int n = 0;
    bool any = false;
    FILE *f = fopen("/proc/self/mounts", "re");
    while (f && n < 64 && fscanf(f, "%255s %255s %63s %*s %*d %*d", dev, where[n], type) == 3)
        /* A part (bird-part.h) stays: it is read-only, holds nothing back and
         * goes with the power. So a card with parts switches off as fast as
         * one with everything in SYSTEM. */
        if (!strcmp(type, "squashfs") && !strncmp(dev, "/dev/loop", 9) && strcmp(where[n], "/") &&
            strncmp(where[n], "/run/bird/packs/", 16))
            n++;
    if (f)
        fclose(f);
    while (n-- > 0)
        any |= !umount2(where[n], 0);
    return any;
}

/* Mounts of writable filesystems in mount order, without the kernel's own. A
 * read-only bind of a writable one counts: what was written elsewhere is there. */
struct mnt { char dev[64], where[256], type[32]; };

static int writable_mounts(struct mnt *m, int max, bool second)
{
    int n = 0;
    FILE *f = fopen("/proc/self/mountinfo", "re");
    char line[4096], where[256], dev[256], type[64], opts[8];
    while (f && n < max && fgets(line, sizeof line, f)) {
        const char *rest = strstr(line, " - ");
        if (!rest || sscanf(line, "%*s %*s %*s %*s %255s", where) != 1 ||
            sscanf(rest, " - %63s %255s %7s", type, dev, opts) != 3)
            continue;
        if (!strcmp(where, "/") || !strncmp(where, "/proc", 5) || !strncmp(where, "/sys", 4) ||
            !strncmp(where, "/dev", 4) || !strcmp(type, "squashfs") || !strcmp(type, "tmpfs") ||
            (!strncmp(opts, "ro", 2) && (!opts[2] || opts[2] == ',')) ||
            second != !strncmp(dev, SECOND_DEVICE, sizeof SECOND_DEVICE - 1))
            continue;
        snprintf(m[n].dev, sizeof m[n].dev, "%.63s", dev);
        snprintf(m[n].type, sizeof m[n].type, "%.31s", type);
        snprintf(m[n++].where, sizeof m[n].where, "%s", where);
    }
    if (f)
        fclose(f);
    return n;
}

/* Detach loop devices nothing has mounted any more (LOOP_CLR_FD), so the
 * files behind them close and their filesystem can go read-only. */
static bool detach_free_loops(void)
{
    char mounts[16384] = "";
    int fd = open("/proc/self/mounts", O_RDONLY | O_CLOEXEC);
    if (fd >= 0) {
        /* One read gives about a page, less than a card with parts lists. */
        size_t have = 0;
        ssize_t r;
        while (have < sizeof mounts - 1 && (r = read(fd, mounts + have, sizeof mounts - 1 - have)) > 0)
            have += r;
        mounts[have] = 0;
        close(fd);
    }
    bool any = false;
    /* Parts take loop devices too, so others can have high numbers. */
    for (int k = 0; k < 64; k++) {
        char path[64], name[24];
        snprintf(path, sizeof path, "/sys/block/loop%d/loop/backing_file", k);
        snprintf(name, sizeof name, "/dev/loop%d ", k);
        if (access(path, F_OK) || strstr(mounts, name))
            continue;
        snprintf(path, sizeof path, "/dev/loop%d", k);
        int loop = open(path, O_RDONLY | O_CLOEXEC);
        if (loop >= 0 && !ioctl(loop, 0x4C01 /* LOOP_CLR_FD */, 0))
            any = true;
        if (loop >= 0)
            close(loop);
    }
    return any;
}

/* Detach what lies below the second card's own folder, or the folders of its
 * games (docs/SECOND_CARD.md) and the folders shown under another name
 * (docs/LIBRARY_INDEX.md). Those lie below the first card's, so they keep that
 * one mounted. They are links in memory: detaching them asks nothing of the
 * second card. */
/* A space in a mounted folder's name is \040 in /proc/self/mounts. */
static void unspell(char *text)
{
    char *to = text;
    for (const char *at = text; *at;)
        if (*at == '\\' && at[1] >= '0' && at[1] <= '7' && at[2] >= '0' && at[2] <= '7' && at[3] >= '0' && at[3] <= '7') {
            *to++ = (char)((at[1] - '0') * 64 + (at[2] - '0') * 8 + at[3] - '0');
            at += 4;
        } else
            *to++ = *at++;
    *to = 0;
}

static bool detach_second_card(bool folders)
{
    bool any = false;
    /* The list shifts while it shrinks: read it until nothing is left. */
    for (bool again = true; again;) {
        again = false;
        FILE *f = fopen("/proc/self/mounts", "re");
        char dev[256], where[256];
        while (f && fscanf(f, "%255s %255s %*[^\n]", dev, where) == 2) {
            unspell(where);
            const char *name = strrchr(where, '/');
            if (folders ? (name && !strcmp(name, "/.sd2")) || strstr(where, "/.as/") : !strncmp(dev, SECOND_DEVICE, sizeof SECOND_DEVICE - 1))
                again |= !umount2(where, MNT_DETACH);
        }
        if (f)
            fclose(f);
        any |= again;
    }
    return any;
}

/* sync() waits for every card. This writes the given filesystems, the last
 * mounted first: /storage lies in a file on the data partition. */
static void sync_mounts(const struct mnt *m, int n)
{
    while (n-- > 0) {
        int fd = open(m[n].where, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
        if (fd >= 0) {
            syncfs(fd);
            close(fd);
        }
    }
}

/* What bird-scope gives a live save: 20 s, then one to leave. An ordinary end
 * waits only for the last process. */
#ifndef SHUTDOWN_TERM_MS
#define SHUTDOWN_TERM_MS 21000
#endif
#define SHUTDOWN_KILL_MS 5000

static void sync_device(const char *dev)
{
    int fd = open(dev, O_RDONLY | O_CLOEXEC);
    if (fd >= 0) {
        fsync(fd);
        close(fd);
    }
}

static char first_byte(const char *file)
{
    char c = 0;
    int fd = open(path(file), O_RDONLY | O_CLOEXEC);
    if (fd < 0)
        return 0;
    if (read(fd, &c, 1) != 1)
        c = 0;
    close(fd);
    return c;
}

/* Everything that waits for the first card, and nothing that waits for the second. */
static void put_card_away(void)
{
    static struct mnt m[64];
    /* Really off: the next start the cable makes is one again. A restart says
     * so in the mark, for the menu (docs/CHARGER_START.md). Off for an empty
     * battery with the cable in, from a start the cable made and nobody woke
     * (a weak cable may read 0 for a moment), or with the guard already there,
     * leaves the guard: no second dark start on a charger too weak. */
    bool off = shutdown_how == RB_POWER_OFF;
    bool guarded = first_byte(CHARGER_START_MARK) == CHARGER_START_GUARD;
    bool guard = off && charger_guards(!access(path(CHARGER_START_EMPTY), F_OK),
                                       first_byte(CHARGER_START_CABLE) == '1',
                                       !access(path(CHARGER_START_SLEEPER), F_OK), guarded);
    if (off && !guard)
        unlink(path(CHARGER_START_MARK));
    else if (guard || !guarded) {
        int fd = open(path(CHARGER_START_MARK),
                      O_WRONLY | O_TRUNC | O_CLOEXEC | O_NOFOLLOW | (guard ? O_CREAT : 0), 0600);
        if (fd >= 0) {
            const char word[] = { guard ? CHARGER_START_GUARD : 'r', '\n' };
            (void)!write(fd, word, sizeof(word));
            close(fd);
        }
    }
    sync_mounts(m, writable_mounts(m, 64, false));
    off_mark("saves on the card");
    /* Only now is every save on the card. What follows writes the note. */
    note_clean();
    /* Unmount writable mounts last-mounted first and detach loop devices
     * they freed, until nothing more comes free. The data partition holds
     * the root image, so it stays: remount it read-only, which marks it
     * clean. A refusal is written to its Bird/log for the next boot. */
    detach_second_card(true);
    for (int pass = 0; pass < 4; pass++) {
        bool progress = unmount_packages();
        int n = writable_mounts(m, 64, false);
        while (n-- > 0)
            if (!umount2(m[n].where, 0))
                progress = true;
        progress |= detach_free_loops();
        if (!progress)
            break;
    }
    int n = writable_mounts(m, 64, false);
    sync_mounts(m, n);
    for (int k = n - 1; k >= 0; k--) {
        if (!mount(NULL, m[k].where, NULL, MS_REMOUNT | MS_RDONLY, NULL))
            continue;
        /* Record why on the refusing filesystem itself, through a fresh
         * mount of it, for the next boot to find. */
        int err = errno;
        mkdir("/run/bird-shutdown", 0700);
        if (mount(m[k].dev, "/run/bird-shutdown", m[k].type, 0, NULL))
            continue;
        int fd = open("/run/bird-shutdown/Bird/log/bird-init-shutdown.log",
                      O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0644);
        if (fd >= 0) {
            dprintf(fd, "read-only remount of %s refused, errno %d. Mounts:\n", m[k].where, err);
            int in = open("/proc/self/mounts", O_RDONLY | O_CLOEXEC);
            char buf[4096];
            ssize_t r;
            while (in >= 0 && (r = read(in, buf, sizeof buf)) > 0)
                (void)!write(fd, buf, (size_t)r);
            if (in >= 0)
                close(in);
            for (int l = 0; l < 64; l++) {
                char path[64], back[300];
                snprintf(path, sizeof path, "/sys/block/loop%d/loop/backing_file", l);
                int b = open(path, O_RDONLY | O_CLOEXEC);
                ssize_t got = b >= 0 ? read(b, back, sizeof back - 1) : -1;
                if (b >= 0)
                    close(b);
                if (got > 0)
                    dprintf(fd, "loop%d %.*s", l, (int)got, back);
            }
            fsync(fd);
            close(fd);
        }
        umount2("/run/bird-shutdown", 0);
    }
    /* A read-only filesystem is no longer synced. Its device is, and the whole
     * card is flushed, also for what was unmounted. */
    while (n-- > 0)
        sync_device(m[n].dev);
    sync_device("/dev/mmcblk0");
}

/* Only the backup app writes this one. */
static void put_second_card_away(void)
{
    static struct mnt m[8];
    int n = writable_mounts(m, 8, true);
    sync_mounts(m, n);
    while (n-- > 0)
        if (umount2(m[n].where, 0))
            mount(NULL, m[n].where, NULL, MS_REMOUNT | MS_RDONLY, NULL);
    detach_second_card(false);
    sync_device(SECOND_DEVICE);  /* Its mark for cleanly closed, too. */
}

static bool second_card_mounted(void)
{
    bool there = false;
    char dev[256];
    FILE *f = fopen("/proc/self/mounts", "re");
    while (f && !there && fscanf(f, "%255s %*[^\n]", dev) == 1)
        there = !strncmp(dev, SECOND_DEVICE, sizeof SECOND_DEVICE - 1);
    if (f)
        fclose(f);
    return there;
}

/* In a process of its own, for as long as the card finishes anything. */
static bool wait_for_card(void (*work)(void), int which)
{
    card_away = now();
    pid_t card = fork();
    if (card <= 0) {
        work();
        if (!card)
            _exit(0);
        return true;  /* No process to be had. */
    }
    sigset_t child;
    sigemptyset(&child);
    sigaddset(&child, SIGCHLD);
    struct timespec second = { .tv_sec = 1 };
    bool done = false;
    while (!(done = waitpid(card, NULL, WNOHANG)) && !card_stuck(which))
        sigtimedwait(&child, NULL, &second);
    return done;
}

/* Off until /run/bird/panel-beside is there. Every program has ended, so the
 * panel goes dark, and the 120 ms its driver sleeps before the power goes
 * (ENTER_SLEEP, then reset and supply off) run beside the card, in a process of
 * its own, not after it in the kernel (docs/POWER_OFF.md). */
#ifndef PANEL_SLEEP
#define PANEL_SLEEP() write_file("/sys/class/graphics/fb0/blank", "4")
#endif
#define PANEL_LIMIT_MS 1000

static pid_t panel_sleep(void)
{
    if (access(path("/run/bird/panel-beside"), F_OK))
        return 0;
    pid_t panel = fork();
    if (!panel) {
        PANEL_SLEEP();
        _exit(0);
    }
    if (panel > 0)
        off_mark("panel told to sleep");
    return panel > 0 ? panel : 0;
}

/* Only here is it waited for, and not for ever. False: the driver is still at
 * it, and reboot() in PID 1 would probably wait behind it for ever. */
static bool panel_asleep(pid_t panel)
{
    long long end = now() + PANEL_LIMIT_MS * MS, left;
    sigset_t child;
    sigemptyset(&child);
    sigaddset(&child, SIGCHLD);
    pid_t ended;
    while (!(ended = waitpid(panel, NULL, WNOHANG)) && (left = end - now()) > 0) {
        struct timespec wait = { .tv_nsec = left < 100 * MS ? left : 100 * MS };
        sigtimedwait(&child, NULL, &wait);
    }
    off_mark(ended ? "panel asleep" : "panel not asleep");
    return ended;
}

/* A card that stopped answering holds whoever waits for it, KILL or not. That
 * must not be PID 1, or the handheld could only be switched off by force. */
static void finish_shutdown(void)
{
    say(anything_running() ? "services left behind" : "all services stopped");
    /* Somebody may switch off before bird-crashlog has said it: not a start that failed. */
    (void)clear_unfinished(root, 0);
    if (!pid1) {
        note_clean();
        exit(0);
    }
    /* As systemd-shutdown: TERM and CONT, then wait for every process to
     * exit (a game may be writing its save) before KILL. */
    off_mark("end everything");
    kill(-1, SIGTERM);
    kill(-1, SIGCONT);
    if (!all_ended(SHUTDOWN_TERM_MS, true))
        off_mark("not all ended, kill");
    kill(-1, SIGKILL);
    all_ended(SHUTDOWN_KILL_MS, false);
    off_mark("all ended");
    card_watcher = 0;
    bool card = runs_from_card();
    watch_card(shutdown_how);  /* Again for what follows. */
    pid_t panel = panel_sleep();

    /* The saves' card first: a stuck second one can't hold them up. */
    bool done = wait_for_card(put_card_away, FIRST_CARD);
    if (second_card_mounted())
        done &= wait_for_card(put_second_card_away, SECOND_CARD);
    off_mark("card put away, on to the kernel");
    if (panel)
        done &= panel_asleep(panel);
    if (card && !first_card_there())
        leave_without_card(shutdown_how);
    if (done)
        reboot(shutdown_how);  /* The usual end. */
    /* The kernel's own way out also stops the card first and may never return.
     * The other way restarts at once, whatever was asked for. */
    if (!fork()) {
        reboot(shutdown_how);
        _exit(1);
    }
    sleep(5);
    write_file("/proc/sysrq-trigger", "b");
    for (;;)
        pause();
}

/* Commands, one per datagram: start NAME, stop NAME, restart NAME,
 * state NAME, poweroff, reboot. Root only, by socket mode. */
/* "run" NUL NAME NUL RESTART_MS NUL ENV... NUL NUL ARGV..., from the
 * systemd-run shim. RESTART_MS below zero means no restart. A name in use
 * by a table service or a live transient is refused. */
static void run_transient(const char *msg, size_t len, char *reply, size_t n)
{
    const char *end = msg + len, *p = msg + 4;
    const char *name = p;
    p += strlen(p) + 1;
    if (p >= end) { snprintf(reply, n, "bad"); return; }
    int restart_ms = atoi(p);
    p += strlen(p) + 1;
    int i = index_of(name, strlen(name)), slot = -1;
    if (i >= 0 && ((size_t)i < TABLE_N || run[i].state == RUNNING || run[i].state == WAITING ||
                   run[i].state == RESTARTING || run[i].state == STOPPING)) {
        snprintf(reply, n, "exists");
        return;
    }
    if (i >= 0)
        slot = i - (int)TABLE_N;
    for (int k = 0; slot < 0 && k < TRANSIENTS; k++) {
        size_t j = TABLE_N + (size_t)k;
        if (!transient[k].name || (run[j].state != RUNNING && run[j].state != WAITING &&
                                   run[j].state != RESTARTING && run[j].state != STOPPING &&
                                   !run[j].pid && !run[j].post_pid && !run[j].check_pid))
            slot = k;
    }
    if (slot < 0 || len > sizeof transient_store[0].buf) {
        snprintf(reply, n, "full");
        return;
    }
    memcpy(transient_store[slot].buf, msg, len);
    const char *b = transient_store[slot].buf, *q = b + (p - msg);
    const char *e = b + len;
    size_t envs = 0, args = 0;
    while (q < e && *q && envs < ARRAY(transient_store[0].env) - 1) {
        transient_store[slot].env[envs++] = q;
        q += strlen(q) + 1;
    }
    transient_store[slot].env[envs] = NULL;
    for (q++; q < e && args < ARRAY(transient_store[0].argv) - 1; q += strlen(q) + 1)
        transient_store[slot].argv[args++] = q;
    transient_store[slot].argv[args] = NULL;
    if (!args || transient_store[slot].argv[0][0] != '/') {
        snprintf(reply, n, "bad");
        return;
    }
    transient[slot] = (struct service){
        .name = b + 4, .kind = SIMPLE, .on_demand = true,
        .argv = transient_store[slot].argv, .env = transient_store[slot].env,
        .restart = restart_ms < 0 ? NEVER : ON_FAILURE, .restart_ms = restart_ms < 0 ? 0 : restart_ms,
    };
    size_t j = TABLE_N + (size_t)slot;
    run[j] = (typeof(run[j])){ .state = WAITING, .requested = true };
    schedule();
    snprintf(reply, n, "ok");
}

static void control(void)
{
    static char buf[16384];
    char reply[160];
    struct sockaddr_un from;
    socklen_t len = sizeof from;
    ssize_t n = recvfrom(ctlfd, buf, sizeof buf - 1, 0, (struct sockaddr *)&from, &len);
    if (n <= 0)
        return;
    buf[n] = 0;
    if (n > 4 && !memcmp(buf, "run", 4)) {
        run_transient(buf, (size_t)n, reply, sizeof reply);
        if (len > sizeof(sa_family_t))
            sendto(ctlfd, reply, strlen(reply), MSG_DONTWAIT, (struct sockaddr *)&from, len);
        return;
    }
    buf[strcspn(buf, "\n")] = 0;
    char *arg = strchr(buf, ' ');
    if (arg)
        *arg++ = 0;
    int i = arg ? index_of(arg, strlen(arg)) : -1;
    static const char *names[] = { "waiting", "running", "done", "failed", "stopped",
                                   "skipped", "restarting", "stopping" };
    snprintf(reply, sizeof reply, "ok");
    if (!strcmp(buf, "poweroff") || !strcmp(buf, "reboot")) {
        int how = buf[0] == 'p' ? RB_POWER_OFF : RB_AUTOBOOT;
        /* systemctl --force: answer first, then skip the ordered stop, as
         * systemd does. The caller is often the menu, which a service stop
         * would end before it hears the answer. */
        if (arg && !strcmp(arg, "force") && pid1 && !shutting_down) {
            if (len > sizeof(sa_family_t))
                sendto(ctlfd, reply, strlen(reply), MSG_DONTWAIT, (struct sockaddr *)&from, len);
            shutting_down = true;
            shutdown_how = how;
            say("shutdown %s, forced", how == RB_POWER_OFF ? "poweroff" : "reboot");
            save_oops();
            finish_shutdown();
        }
        begin_shutdown(how);
    } else if (i < 0) {
        snprintf(reply, sizeof reply, "unknown");
    } else if (!strcmp(buf, "start")) {
        /* As systemd: a requested job still waits for what it is ordered
         * after. A boot service already waiting just keeps waiting. */
        if (run[i].state == STOPPING) {
            run[i].start_after_stop = true;
        } else if (run[i].state != RUNNING && run[i].state != DONE && run[i].state != RESTARTING) {
            run[i].state = WAITING;
            run[i].requested = true;
            schedule();
        }
    } else if (!strcmp(buf, "stop")) {
        run[i].start_after_stop = false;
        stop(i);
    } else if (!strcmp(buf, "restart")) {
        stop(i);
        if (run[i].state == STOPPING) {
            run[i].start_after_stop = true;
        } else {
            run[i].state = WAITING;
            run[i].requested = true;
            schedule();
        }
    } else if (!strcmp(buf, "state")) {
        /* A SIMPLE service not yet ready is "starting", as systemd's
         * activating: start waits through it and is-active is false. */
        snprintf(reply, sizeof reply, "%s %s %d", awaiting_ready(i) ? "starting" : names[run[i].state],
                 SVC(i).kind == SIMPLE ? "simple" : "oneshot", run[i].pid);
    } else {
        snprintf(reply, sizeof reply, "unknown");
    }
    if (len > sizeof(sa_family_t))
        sendto(ctlfd, reply, strlen(reply), MSG_DONTWAIT, (struct sockaddr *)&from, len);
}

/* Something is already mounted here: the early archive moved it in, or a
 * trial masked it. Never stack a second mount on top. */
static bool mounted(const char *where)
{
    char parent[PATH_MAX];
    struct stat a, b;
    snprintf(parent, sizeof parent, "%s/..", where);
    return !stat(where, &a) && !stat(parent, &b) && (a.st_dev != b.st_dev || a.st_ino == b.st_ino);
}

/* bird-mounts: mount(8) -a took 142 ms of the boot's critical path, mostly
 * starting util-linux cold. The same six calls from this binary, already
 * in memory as PID 1, need no loader or parser. */
static int mount_overlays(void)
{
    int failed = 0;
    for (size_t k = 0; k < ARRAY(overlays) && overlays[k].where; k++) {
        mkdir(overlays[k].where, 0755);
        if (!mounted(overlays[k].where) &&
            mount("none", overlays[k].where, "overlay", 0, overlays[k].options)) {
            fprintf(stderr, "mount %s: %s\n", overlays[k].where, strerror(errno));
            failed = 1;
        }
    }
    return failed;
}

/* As systemd's kmod static-nodes: opening one loads its module. */
static void static_nodes(void)
{
    mkdir("/dev/net", 0755);
    for (size_t k = 0; k < ARRAY(nodes); k++) {
        if (mknod(nodes[k].path, S_IFCHR | nodes[k].mode, makedev(nodes[k].major, nodes[k].minor)) &&
            errno != EEXIST)
            say("node %s: %s", nodes[k].path, strerror(errno));
        else
            chmod(nodes[k].path, nodes[k].mode);
    }
}

/* A program with its own SDL and no libudev looks for controllers only when
 * the change time of /dev/input is not 0, in seconds. The kernel makes our
 * buttons in the first second, so a clock that starts at 1970 (flat clock
 * battery) leaves it at 0 and that program finds no buttons. Any other time
 * will do. Seen in BaseOS (MIT, Prashant Vaibhav); docs/SUPERVISOR.md. */
#ifdef INPUT_SCAN_TIME
static void input_scan_time(const char *path)
{
    static const struct timespec one[2] = { { 1, 0 }, { 1, 0 } };
    if (utimensat(AT_FDCWD, path, one, 0))
        say("time of %s: %s", path, strerror(errno));
}
#endif

static void early_mounts(void)
{
    static const struct { const char *what, *where, *type, *opts; unsigned long flags; } m[] = {
        { "proc", "/proc", "proc", NULL, MS_NOSUID | MS_NODEV | MS_NOEXEC },
        { "sysfs", "/sys", "sysfs", NULL, MS_NOSUID | MS_NODEV | MS_NOEXEC },
        { "devtmpfs", "/dev", "devtmpfs", "mode=755", MS_NOSUID },
        { "tmpfs", "/run", "tmpfs", "mode=755", MS_NOSUID | MS_NODEV },
        { "cgroup2", "/sys/fs/cgroup", "cgroup2", "nsdelegate", MS_NOSUID | MS_NODEV | MS_NOEXEC },
        /* As systemd's mount setup: terminals for SSH, shared memory. */
        { "devpts", "/dev/pts", "devpts", "mode=620,gid=5,ptmxmode=666", MS_NOSUID | MS_NOEXEC },
        { "tmpfs", "/dev/shm", "tmpfs", "mode=1777", MS_NOSUID | MS_NODEV },
    };
    /* Process substitution and /dev/stdout users need these links. */
    static const char *const fd_links[][2] = {
        { "/proc/self/fd", "/dev/fd" }, { "/proc/self/fd/0", "/dev/stdin" },
        { "/proc/self/fd/1", "/dev/stdout" }, { "/proc/self/fd/2", "/dev/stderr" },
    };
    for (size_t k = 0; k < ARRAY(m); k++) {
        mkdir(m[k].where, 0755);
        if (!mounted(m[k].where) && mount(m[k].what, m[k].where, m[k].type, m[k].flags, m[k].opts))
            say("mount %s: %s", m[k].where, strerror(errno));
    }
    for (size_t k = 0; k < ARRAY(fd_links); k++)
        if (symlink(fd_links[k][0], fd_links[k][1]) && errno != EEXIST)
            say("link %s: %s", fd_links[k][1], strerror(errno));
    static_nodes();
#ifdef INPUT_SCAN_TIME
    input_scan_time("/dev/input");
#endif
    /* Loopback up, as systemd does; the kernel adds 127.0.0.1 and ::1.
     * RetroArch's command port and local sockets depend on it. */
    struct ifreq ifr = { .ifr_name = "lo" };
    int s = socket(AF_INET, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    if (s < 0 || ioctl(s, SIOCGIFFLAGS, &ifr) ||
        (ifr.ifr_flags |= IFF_UP, ioctl(s, SIOCSIFFLAGS, &ifr)))
        say("loopback: %s", strerror(errno));
    if (s >= 0)
        close(s);
    for (size_t k = 0; k < ARRAY(mounts) && mounts[k].where; k++) {
        mkdir(mounts[k].where, 0755);
        if (!mounted(mounts[k].where) && mount(mounts[k].what, mounts[k].where, mounts[k].type, mounts[k].flags, mounts[k].opts))
            say("mount %s: %s", mounts[k].where, strerror(errno));
    }
}

/* The kernel's random pool is not ready until 2.1 s on C, and PipeWire,
 * WirePlumber and pipewire-pulse each spin in getrandom() until then. As
 * systemd-random-seed does, a per-card seed from the last boot is mixed in
 * and credited. A child does it, so PID 1 never waits on storage: it
 * replaces the seed with fresh bytes and syncs before crediting the old
 * one, so an orderly start never credits a seed twice. The rename itself is
 * not synced: a power cut in the first seconds can bring the old file back,
 * and the next start then credits it again. Without a seed it only saves
 * one for the next boot.
 *
 * That sync commits /storage's journal while the start still needs the card.
 * With a kernel whose own generator has filled the pool (kernel.sh, trng)
 * nobody waits for the credit: the old seed is only mixed in, and the fresh
 * one is written once the start is over. */
#define SEED_BYTES 512
#define SEED_LATER_S 10
static void random_seed(void)
{
    if (fork())
        return;
    const char *file = path("/storage/.cache/random-seed");
    union { struct rand_pool_info info; unsigned char raw[sizeof(struct rand_pool_info) + SEED_BYTES]; } u;
    unsigned char *old = (unsigned char *)u.info.buf, fresh[SEED_BYTES];
    int fd = open(file, O_RDONLY | O_CLOEXEC);
    ssize_t n = fd < 0 ? 0 : read(fd, old, SEED_BYTES);
    if (fd >= 0)
        close(fd);
    int rnd = open("/dev/urandom", O_WRONLY | O_CLOEXEC);
    if (getrandom(fresh, 1, GRND_NONBLOCK) == 1) {
        if (n > 0 && rnd >= 0)
            (void)!write(rnd, old, n);
        n = 0;
        /* PID 1 may hold signals back. A shutdown must not wait for this. */
        sigset_t none;
        sigemptyset(&none);
        signal(SIGTERM, SIG_DFL);
        sigprocmask(SIG_SETMASK, &none, NULL);
        sleep(SEED_LATER_S);
        if (getrandom(fresh, sizeof fresh, 0) != sizeof fresh)
            _exit(1);
    } else if (n == SEED_BYTES && rnd >= 0 && write(rnd, old, SEED_BYTES) == SEED_BYTES) {
        if (getrandom(fresh, sizeof fresh, GRND_INSECURE) != sizeof fresh)
            _exit(1);
    } else {
        n = 0;
        if (getrandom(fresh, sizeof fresh, 0) != sizeof fresh)
            _exit(1);
    }
    char tmp[PATH_MAX];
    snprintf(tmp, sizeof tmp, "%s.new", file);
    fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
    if (fd < 0 || write(fd, fresh, sizeof fresh) != sizeof fresh || fsync(fd) || close(fd) ||
        rename(tmp, file))
        _exit(1);
    if (n == SEED_BYTES) {
        u.info.entropy_count = SEED_BYTES * 8;
        u.info.buf_size = SEED_BYTES;
        if (ioctl(rnd, RNDADDENTROPY, &u.info))
            _exit(1);
    }
    _exit(0);
}

/* /etc/machine-id links to this per-card file. Commit an ID once, on the
 * first boot, and never replace a valid one. */
static void machine_id(void)
{
    const char *file = path("/storage/.cache/systemd-machine-id");
    char id[40] = { 0 };
    int fd = open(file, O_RDONLY | O_CLOEXEC);
    ssize_t n = fd < 0 ? 0 : read(fd, id, sizeof id - 1);
    if (fd >= 0)
        close(fd);
    if (n == 33 && id[32] == '\n' && strspn(id, "0123456789abcdef") == 32)
        return;
    unsigned char raw[16];
    if (getentropy(raw, sizeof raw))
        return;
    raw[6] = (raw[6] & 0x0f) | 0x40;    /* version 4, as systemd */
    raw[8] = (raw[8] & 0x3f) | 0x80;
    for (int k = 0; k < 16; k++)
        snprintf(id + 2 * k, 3, "%02x", raw[k]);
    id[32] = '\n';
    fd = open(file, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0444);
    if (fd < 0 || write(fd, id, 33) != 33 || fsync(fd))
        say("machine-id: %s", strerror(errno));
    else
        say("machine-id committed");
    if (fd >= 0)
        close(fd);
}

static void prepare(void)
{
    if (pid1)
        early_mounts();
    boot_mark("early-mounts-done");
    for (size_t k = 0; k < ARRAY(directories); k++) {
        mkdir(path(directories[k].path), directories[k].mode);
        if (directories[k].uid && pid1 && chown(path(directories[k].path), directories[k].uid, directories[k].gid))
            say("owner of %s: %s", directories[k].path, strerror(errno));
    }
    boot_mark("directories-done");
    for (size_t k = 0; k < ARRAY(links); k++)
        if (symlink(links[k].target, path(links[k].path)) && errno != EEXIST)
            say("link %s: %s", links[k].path, strerror(errno));
    logfd = open(path("/run/bird/log/init"), O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0640);
    boot_mark("links-done");
    if (pid1) {
        for (size_t k = 0; k < ARRAY(sysctls) && sysctls[k].file; k++)
            write_file(sysctls[k].file, sysctls[k].value);
        /* SYSTEM is squashfs, which reads and unpacks whole 128 KiB blocks
         * itself; page-cache readahead on top only queued blocks nobody
         * asked for on a card that is busy all boot. Measured cold on C:
         * RetroArch starts in 0.50 s instead of 0.64 s, sequential reads
         * unchanged (docs/SUPERVISOR.md). */
        struct stat st;
        char ra[64];
        if (!stat("/", &st) && major(st.st_dev)) {
            snprintf(ra, sizeof ra, "/sys/dev/block/%u:%u/queue/read_ahead_kb", major(st.st_dev), minor(st.st_dev));
            write_file(ra, "0");
        }
        if (sethostname("birdOS", 6))
            say("hostname: %s", strerror(errno));
    }
    boot_mark("controls-done");
    mkdir(path("/sys/fs/cgroup/bird"), 0755);
    if (pid1)
        random_seed();
    boot_mark("seed-dispatched");
    machine_id();
    boot_mark("machine-id-done");
    /* A kernel with files_later (kernel.sh) makes the files nobody reads before the menu
     * after it. This read ends once all are there. */
    int later = pid1 ? open("/sys/kernel/files_later", O_RDONLY | O_CLOEXEC) : -1;
    char all;
    if (later >= 0 && read(later, &all, 1) != 1)
        say("files_later: %s", strerror(errno));
    if (later >= 0) {
        close(later);
        boot_mark("files-later-done");
    }
}

static int control_socket(void)
{
    int fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
    struct sockaddr_un a = { .sun_family = AF_UNIX };
    snprintf(a.sun_path, sizeof a.sun_path, "%s/run/bird/init.sock", root);
    unlink(a.sun_path);
    mode_t old = umask(077);
    if (fd < 0 || bind(fd, (struct sockaddr *)&a, sizeof a))
        say("control socket: %s", strerror(errno));
    umask(old);
    return fd;
}

static void watch(int fd)
{
    struct epoll_event e = { .events = EPOLLIN, .data.fd = fd };
    epoll_ctl(epfd, EPOLL_CTL_ADD, fd, &e);
}

/* Client side: the verbs of systemctl that birdOS scripts use, so they can
 * move one at a time. Unit names lose ".service". Anything else fails. */
static void socket_path(struct sockaddr_un *a)
{
    const char *r = getenv("BIRD_INIT_ROOT");
    size_t n = r ? strlen(r) : 0;
    a->sun_family = AF_UNIX;
    if (n > sizeof a->sun_path - sizeof "/run/bird/init.sock")
        n = 0;
    memcpy(a->sun_path, r ? r : "", n);
    memcpy(a->sun_path + n, "/run/bird/init.sock", sizeof "/run/bird/init.sock");
}

static int ask(int fd, const char *verb, const char *name, char *reply, size_t n)
{
    char msg[160];
    int len = snprintf(msg, sizeof msg, name ? "%s %s" : "%s", verb, name);
    struct sockaddr_un a = { 0 };
    socket_path(&a);
    if (sendto(fd, msg, len, 0, (struct sockaddr *)&a, sizeof a) < 0)
        return -1;
    ssize_t r = recv(fd, reply, n - 1, 0);
    if (r < 0)
        return -1;
    reply[r] = 0;
    return 0;
}

/* The systemctl queries the game and compositor cleanup make
 * (run-content.sh, bird-fixed-control-exit.sh): show, kill and list-units
 * for a table or transient service, or a scope, which is only the cgroup
 * bird-scope and systemd-run --scope make at systemd's path. */
struct unit_view {
    bool found, scope;
    char name[96], group[PATH_MAX], active[16], sub[16];
};

static void view_unit(int fd, const char *unit, struct unit_view *v)
{
    const char *r = getenv("BIRD_INIT_ROOT");
    memset(v, 0, sizeof *v);
    snprintf(v->name, sizeof v->name, "%s", unit);
    size_t n = strlen(v->name);
    v->scope = n > 6 && !strcmp(v->name + n - 6, ".scope");
    if (!v->scope && n > 8 && !strcmp(v->name + n - 8, ".service"))
        v->name[n - 8] = 0;
    snprintf(v->group, sizeof v->group, "%s/sys/fs/cgroup/%s/%s", r ? r : "",
             v->scope ? "system.slice" : "bird", v->name);
    if (v->scope) {
        char procs[PATH_MAX + 16], c = 0;
        snprintf(procs, sizeof procs, "%s/cgroup.procs", v->group);
        int p = open(procs, O_RDONLY | O_CLOEXEC);
        v->found = p >= 0;
        bool live = p >= 0 && read(p, &c, 1) == 1;
        if (p >= 0)
            close(p);
        snprintf(v->active, sizeof v->active, "%s", live ? "active" : "inactive");
        snprintf(v->sub, sizeof v->sub, "%s", live ? "running" : "dead");
        return;
    }
    char reply[160];
    if (ask(fd, "state", v->name, reply, sizeof reply) || !strncmp(reply, "unknown", 7))
        return;
    v->found = true;
    static const struct { const char *state, *active, *sub; } map[] = {
        { "running oneshot", "activating", "start" }, { "running", "active", "running" },
        { "starting", "activating", "start" }, { "done", "active", "exited" },
        { "failed", "failed", "failed" }, { "restarting", "activating", "auto-restart" },
        { "stopping", "deactivating", "stop-sigterm" },
    };
    snprintf(v->active, sizeof v->active, "inactive");
    snprintf(v->sub, sizeof v->sub, "dead");
    for (size_t k = 0; k < ARRAY(map); k++)
        if (!strncmp(reply, map[k].state, strlen(map[k].state))) {
            snprintf(v->active, sizeof v->active, "%s", map[k].active);
            snprintf(v->sub, sizeof v->sub, "%s", map[k].sub);
            break;
        }
}

static int signal_number(const char *v)
{
    static const struct { const char *name; int sig; } sigs[] = {
        { "KILL", SIGKILL }, { "TERM", SIGTERM }, { "INT", SIGINT }, { "HUP", SIGHUP },
        { "STOP", SIGSTOP }, { "CONT", SIGCONT }, { "USR1", SIGUSR1 }, { "USR2", SIGUSR2 },
        { "QUIT", SIGQUIT },
    };
    if (!strncmp(v, "SIG", 3))
        v += 3;
    for (size_t k = 0; k < ARRAY(sigs); k++)
        if (!strcmp(v, sigs[k].name))
            return sigs[k].sig;
    char *end;
    long n = strtol(v, &end, 10);
    return *v && !*end && n > 0 && n < 65 ? (int)n : -1;
}

static int inspect(int argc, char **argv)
{
    const char *verb = NULL, *props[16];
    const char *units[16];
    int nprops = 0, nunits = 0, sig = SIGTERM;
    bool value = false, failed = false;
    for (int k = 1; k < argc; k++) {
        const char *a = argv[k], *v = NULL;
        if (!strcmp(a, "--failed") || !strcmp(a, "--state=failed")) { failed = true; continue; }
        if (!strcmp(a, "--type=service")) continue;
        if (!strncmp(a, "--property=", 11)) v = a + 11;
        else if ((!strcmp(a, "--property") || !strcmp(a, "-p")) && k + 1 < argc) v = argv[++k];
        if (v) {
            for (const char *q = v; *q && nprops < (int)ARRAY(props); q += strcspn(q, ",") + (q[strcspn(q, ",")] == ',')) {
                static char copies[16][48];
                snprintf(copies[nprops], sizeof copies[0], "%.*s", (int)strcspn(q, ","), q);
                props[nprops] = copies[nprops];
                nprops++;
            }
            continue;
        }
        if (!strncmp(a, "--signal=", 9) || !strncmp(a, "-s", 2) || !strcmp(a, "--signal")) {
            const char *name = a[1] == 's' ? (a[2] ? a + 2 : k + 1 < argc ? argv[++k] : "")
                                           : a[8] == '=' ? a + 9 : k + 1 < argc ? argv[++k] : "";
            if ((sig = signal_number(name)) < 0) goto unsupported;
            continue;
        }
        if (!strcmp(a, "--value")) { value = true; continue; }
        if (!strcmp(a, "--kill-whom=all") || !strcmp(a, "--all") || !strcmp(a, "--full") ||
            !strcmp(a, "--plain") || !strcmp(a, "--no-legend") || !strcmp(a, "--no-pager") ||
            !strcmp(a, "-a") || !strcmp(a, "--quiet") || !strcmp(a, "-q"))
            continue;
        if (a[0] == '-') goto unsupported;
        if (!verb) verb = a;
        else if (nunits < (int)ARRAY(units)) units[nunits++] = a;
    }
    int fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    struct sockaddr_un self = { .sun_family = AF_UNIX };
    struct timeval tv = { .tv_sec = 2 };
    if (fd < 0 || bind(fd, (struct sockaddr *)&self, sizeof(sa_family_t)) ||
        setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv) ||
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof tv)) {
        perror("bird-init socket");
        return 1;
    }
    /* list-units with no names: the table's services. */
    if (!strcmp(verb, "list-units") && !nunits) {
        for (size_t i = 0; i < TABLE_N; i++) {
            struct unit_view v;
            view_unit(fd, services[i].name, &v);
            bool show_it = failed ? !strcmp(v.active, "failed") : strcmp(v.active, "inactive");
            if (v.found && show_it)
                printf("%s.service loaded %s %s %s\n", v.name, v.active, v.sub, v.name);
        }
        return 0;
    }
    int status = 0;
    for (int u = 0; u < nunits; u++) {
        struct unit_view v;
        view_unit(fd, units[u], &v);
        if (!strcmp(verb, "list-units")) {
            if (v.found && (v.scope ? strcmp(v.active, "inactive") : 1))
                printf("%s%s loaded %s %s %s\n", v.name, v.scope ? "" : ".service", v.active, v.sub, v.name);
            continue;
        }
        if (!strcmp(verb, "kill")) {
            char procs[PATH_MAX + 16], buf[4096];
            snprintf(procs, sizeof procs, "%s/cgroup.procs", v.group);
            int p = v.found ? open(procs, O_RDONLY | O_CLOEXEC) : -1;
            ssize_t n = p < 0 ? -1 : read(p, buf, sizeof buf - 1);
            if (p >= 0)
                close(p);
            if (n < 0) {
                fprintf(stderr, "Failed to kill unit %s: unit not loaded\n", units[u]);
                status = 1;
                continue;
            }
            buf[n] = 0;
            for (char *q = buf; *q; q += strcspn(q, "\n") + (q[strcspn(q, "\n")] == '\n'))
                kill((pid_t)atoi(q), sig);
            continue;
        }
        /* show */
        struct stat st = { 0 };
        bool there = v.found && !stat(v.group, &st);
        char invocation[40] = "";
        if (there)
            snprintf(invocation, sizeof invocation, "%016llx%016llx",
                     (unsigned long long)st.st_ino, (unsigned long long)st.st_ino);
        const char *all[] = { "Id", "LoadState", "ActiveState", "SubState", "InvocationID" };
        int count = nprops ? nprops : (int)ARRAY(all);
        for (int k = 0; k < count; k++) {
            const char *prop = nprops ? props[k] : all[k], *out;
            char id[112];
            snprintf(id, sizeof id, "%s%s", v.name, v.scope ? "" : ".service");
            if (!strcmp(prop, "Id")) out = id;
            else if (!strcmp(prop, "LoadState")) out = v.found ? "loaded" : "not-found";
            else if (!strcmp(prop, "ActiveState")) out = v.found ? v.active : "inactive";
            else if (!strcmp(prop, "SubState")) out = v.found ? v.sub : "dead";
            else if (!strcmp(prop, "InvocationID")) out = invocation;
            else goto unsupported;
            printf(value ? "%s\n" : "%s=%s\n", value ? out : prop, out);
        }
    }
    return status;
unsupported:
    fprintf(stderr, "bird-init: unsupported systemctl call\n");
    return 1;
}

static int client(int argc, char **argv)
{
    for (int k = 1; k < argc; k++) {
        if (!strcmp(argv[k], "-p") || !strcmp(argv[k], "--property") || !strcmp(argv[k], "-s") ||
            !strcmp(argv[k], "--signal")) {
            k++;
            continue;
        }
        if (argv[k][0] == '-')
            continue;
        if (!strcmp(argv[k], "show") || !strcmp(argv[k], "kill") || !strcmp(argv[k], "list-units"))
            return inspect(argc, argv);
        break;
    }
    bool block = true, quiet = false, force = false;
    const char *verb = NULL;
    int first = 0;
    for (int k = 1; k < argc; k++) {
        if (!strcmp(argv[k], "--no-block"))
            block = false;
        else if (!strcmp(argv[k], "--quiet") || !strcmp(argv[k], "-q"))
            quiet = true;
        else if (!strcmp(argv[k], "--force") || !strcmp(argv[k], "-f"))
            force = true;
        else if (!strcmp(argv[k], "--no-pager"))
            continue;
        else if (argv[k][0] == '-')
            goto unsupported;
        else if (!verb)
            verb = argv[k];
        else if (!first)
            first = k;
    }
    if (!verb)
        goto unsupported;
    int fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    struct sockaddr_un self = { .sun_family = AF_UNIX };
    struct timeval tv = { .tv_sec = 2 };
    if (fd < 0 || bind(fd, (struct sockaddr *)&self, sizeof(sa_family_t)) ||
        setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv) ||
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof tv)) {
        perror("bird-init socket");
        return 1;
    }
    char reply[160];
    if ((!strcmp(verb, "poweroff") || !strcmp(verb, "reboot")) && !first)
        return ask(fd, verb, force ? "force" : NULL, reply, sizeof reply) ? 1 : 0;
    /* As systemd: starting while a boot service is pending, degraded once
     * one failed, otherwise running. On-demand services never asked for
     * and masked or skipped ones are settled. */
    if (!strcmp(verb, "is-system-running") && !first) {
        const char *state = "running";
        for (size_t i = 0; i < TABLE_N; i++) {
            if (ask(fd, "state", services[i].name, reply, sizeof reply)) {
                state = "unknown";
                break;
            }
            if (!strncmp(reply, "failed", 6))
                state = "degraded";
            else if (!strcmp(state, "running") &&
                     ((!strncmp(reply, "waiting", 7) && !services[i].on_demand) ||
                      !strncmp(reply, "starting", 8) || !strncmp(reply, "running oneshot", 15)))
                state = "starting";
        }
        if (!quiet)
            puts(state);
        return strcmp(state, "running") ? 1 : 0;
    }
    bool is_active = !strcmp(verb, "is-active");
    if (!is_active && strcmp(verb, "start") && strcmp(verb, "stop") && strcmp(verb, "restart"))
        goto unsupported;
    int status = 0;
    for (int k = first; k && k < argc; k++) {
        if (argv[k][0] == '-')
            continue;
        char name[96];
        snprintf(name, sizeof name, "%s", argv[k]);
        char *dot = strstr(name, ".service");
        if (dot && !dot[8])
            *dot = 0;
        if (!strcmp(verb, "start") && (!strcmp(name, "poweroff.target") || !strcmp(name, "reboot.target"))) {
            *strchr(name, '.') = 0;
            status |= ask(fd, name, NULL, reply, sizeof reply) ? 1 : 0;
            continue;
        }
        if (ask(fd, is_active ? "state" : verb, name, reply, sizeof reply) || !strcmp(reply, "unknown")) {
            if (!quiet)
                fprintf(stderr, "bird-init: %s %s: %s\n", verb, name, reply);
            status = is_active ? 3 : 1;
            continue;
        }
        if (is_active) {
            bool up = !strncmp(reply, "running", 7) || !strncmp(reply, "done", 4);
            if (!quiet)
                puts(up ? "active" : "inactive");
            status = up ? status : 3;
            continue;
        }
        /* systemctl start waits for a oneshot to finish, and stop for the
         * service to end, as systemd's jobs do. */
        bool stopping = !strcmp(verb, "stop");
        for (int t = 0; block && t < 4500; t++) {
            if (ask(fd, "state", name, reply, sizeof reply))
                break;
            /* A restart ends the old one first. */
            if (strncmp(reply, "stopping", 8) && (stopping ||
                (strncmp(reply, "waiting", 7) && strncmp(reply, "restarting", 10) &&
                 strncmp(reply, "starting", 8) && strncmp(reply, "running oneshot", 15))))
                break;
            usleep(20000);
        }
        if (stopping)
            continue;
        if (block && (!strncmp(reply, "failed", 6) || !strncmp(reply, "skipped", 7)))
            status = 1;
    }
    return status;
unsupported:
    fprintf(stderr, "bird-init: unsupported systemctl call\n");
    return 1;
}

/* An absolute path for a command name, as systemd-run looks it up. */
static bool resolve(const char *name, char *out, size_t n)
{
    if (strchr(name, '/')) {
        snprintf(out, n, "%s", name);
        return access(out, X_OK) == 0;
    }
    const char *path = getenv("PATH");
    if (!path)
        path = "/usr/bin:/usr/sbin:/bin:/sbin";
    for (const char *p = path; *p;) {
        size_t len = strcspn(p, ":");
        snprintf(out, n, "%.*s/%s", (int)len, p, name);
        if (len && !access(out, X_OK))
            return true;
        p += len + (p[len] == ':');
    }
    return false;
}

static long duration_ms(const char *v)
{
    char *end;
    double x = strtod(v, &end);
    if (!strcmp(end, "ms")) return (long)x;
    if (!*end || !strcmp(end, "s")) return (long)(x * 1000);
    if (!strcmp(end, "min")) return (long)(x * 60000);
    return -1;
}

/* The systemd-run calls the console makes: a transient service under
 * bird-init, or a scope, which is just a cgroup the caller moves into.
 * --wait, --pipe and other properties are refused rather than ignored. */
static int client_run(int argc, char **argv)
{
    bool scope = false, block = true;
    const char *unit = NULL;
    const char *envs[40];
    int nenv = 0, restart_ms = -1, k = 1;
    for (; k < argc; k++) {
        const char *a = argv[k], *v = NULL;
        if (!strcmp(a, "--")) { k++; break; }
        if (a[0] != '-') break;
        if (!strcmp(a, "--quiet") || !strcmp(a, "-q") || !strcmp(a, "--collect") || !strcmp(a, "-G") ||
            !strcmp(a, "--expand-environment=no") || !strcmp(a, "--service-type=exec") ||
            !strcmp(a, "--service-type=simple") || !strncmp(a, "--description=", 14))
            continue;
        if (!strcmp(a, "--no-block")) { block = false; continue; }
        if (!strcmp(a, "--scope")) { scope = true; continue; }
        if (!strcmp(a, "--description") && k + 1 < argc) { k++; continue; }
        if (!strncmp(a, "--unit=", 7)) { unit = a + 7; continue; }
        if ((!strcmp(a, "--unit") || !strcmp(a, "-u")) && k + 1 < argc) { unit = argv[++k]; continue; }
        if (!strncmp(a, "--setenv=", 9)) v = a + 9;
        else if ((!strcmp(a, "--setenv") || !strcmp(a, "-E")) && k + 1 < argc) v = argv[++k];
        if (v) {
            if (!strchr(v, '=') || nenv == ARRAY(envs)) goto unsupported;
            envs[nenv++] = v;
            continue;
        }
        if (!strncmp(a, "--property=", 11)) v = a + 11;
        else if ((!strcmp(a, "--property") || !strcmp(a, "-p")) && k + 1 < argc) v = argv[++k];
        if (!v) goto unsupported;
        if (!strcmp(v, "Restart=on-failure")) {
            if (restart_ms < 0) restart_ms = 100;  /* systemd's RestartSec default */
        } else if (!strncmp(v, "RestartSec=", 11)) {
            restart_ms = (int)duration_ms(v + 11);
            if (restart_ms < 0) goto unsupported;
        } else if (strncmp(v, "StartLimitIntervalSec=", 22)) {
            goto unsupported;
        }
    }
    if (k >= argc)
        goto unsupported;
    char exe[PATH_MAX], name[96];
    if (!resolve(argv[k], exe, sizeof exe)) {
        fprintf(stderr, "bird-init: %s: command not found\n", argv[k]);
        return 1;
    }
    if (unit)
        snprintf(name, sizeof name, "%s", unit);
    else
        snprintf(name, sizeof name, "run-u%d", getpid());
    const char *suffix = scope ? ".scope" : ".service";
    char *dot = strstr(name, suffix);
    if (scope && !dot)
        strncat(name, suffix, sizeof name - strlen(name) - 1);
    else if (!scope && dot && !dot[strlen(suffix)])
        *dot = 0;

    if (scope) {
        /* The path systemd uses, so bird-scope finds it (bird-scope.c). */
        char cg[PATH_MAX], self[32];
        mkdir("/sys/fs/cgroup/system.slice", 0755);
        snprintf(cg, sizeof cg, "/sys/fs/cgroup/system.slice/%s", name);
        if (mkdir(cg, 0755)) {
            fprintf(stderr, "bird-init: scope %s: %s\n", name, strerror(errno));
            return 1;
        }
        strncat(cg, "/cgroup.procs", sizeof cg - strlen(cg) - 1);
        snprintf(self, sizeof self, "%d\n", getpid());
        if (!write_file(cg, self))
            return 1;
        for (int e = 0; e < nenv; e++)
            putenv((char *)envs[e]);
        execv(exe, argv + k);
        fprintf(stderr, "bird-init: %s: %s\n", exe, strerror(errno));
        return 1;
    }

    static char msg[16384];
    size_t len = 0;
    int w = snprintf(msg, sizeof msg, "run%c%s%c%d%c", 0, name, 0, restart_ms, 0);
    len = (size_t)w;
    for (int e = 0; e < nenv; e++) {
        size_t l = strlen(envs[e]) + 1;
        if (len + l >= sizeof msg) goto toolong;
        memcpy(msg + len, envs[e], l);
        len += l;
    }
    msg[len++] = 0;
    for (int a = k; a < argc; a++) {
        const char *arg = a == k ? exe : argv[a];
        size_t l = strlen(arg) + 1;
        if (len + l > sizeof msg) goto toolong;
        memcpy(msg + len, arg, l);
        len += l;
    }
    int fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    struct sockaddr_un self = { .sun_family = AF_UNIX }, a = { 0 };
    struct timeval tv = { .tv_sec = 2 };
    if (fd < 0 || bind(fd, (struct sockaddr *)&self, sizeof(sa_family_t)) ||
        setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv) ||
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof tv)) {
        perror("bird-init socket");
        return 1;
    }
    socket_path(&a);
    char reply[160];
    ssize_t r;
    if (sendto(fd, msg, len, 0, (struct sockaddr *)&a, sizeof a) < 0 ||
        (r = recv(fd, reply, sizeof reply - 1, 0)) < 0) {
        perror("bird-init");
        return 1;
    }
    reply[r] = 0;
    if (strcmp(reply, "ok")) {
        fprintf(stderr, "bird-init: run %s: %s\n", name, reply);
        return 1;
    }
    /* Like systemd-run without --no-block: return once it has started. */
    for (int t = 0; block && t < 500; t++) {
        if (ask(fd, "state", name, reply, sizeof reply) || strncmp(reply, "waiting", 7))
            break;
        usleep(10000);
    }
    return 0;
toolong:
    fprintf(stderr, "bird-init: systemd-run request too long\n");
    return 1;
unsupported:
    fprintf(stderr, "bird-init: unsupported systemd-run call\n");
    return 1;
}

int main(int argc, char **argv)
{
    const char *me = strrchr(argv[0], '/');
    if (!strcmp(me ? me + 1 : argv[0], "systemctl"))
        return client(argc, argv);
    /* /usr/sbin/reboot and poweroff link here. */
    if (argc <= 2 && (!strcmp(me ? me + 1 : argv[0], "reboot") || !strcmp(me ? me + 1 : argv[0], "poweroff"))) {
        char *as[] = { argv[0], me ? (char *)me + 1 : argv[0], argc == 2 ? argv[1] : NULL, NULL };
        return client(argc + 1, as);
    }
    if (!strcmp(me ? me + 1 : argv[0], "systemd-run"))
        return client_run(argc, argv);
    if (argc == 2 && !strcmp(argv[1], "--overlays"))
        return mount_overlays();
    boot_ns = now();
    pid1 = getpid() == 1;
    boot_mark("main-entry");
    if (!pid1) {
        root = getenv("BIRD_INIT_ROOT");
        if (!root)
            return 2;
        prctl(PR_SET_CHILD_SUBREAPER, 1);
    }
    umask(022);
    sigset_t mask;
    sigemptyset(&mask);
    sigaddset(&mask, SIGCHLD);
    sigaddset(&mask, SIGTERM);  /* reboot, as systemd */
    sigaddset(&mask, SIGINT);   /* ctrl-alt-del: reboot */
    sigaddset(&mask, SIGUSR1);  /* poweroff */
    sigaddset(&mask, SIGUSR2);  /* poweroff */
    sigaddset(&mask, SIGPWR);   /* poweroff */
    sigaddset(&mask, SIGHUP);
    for (int sig = LEAVING_OFF; sig <= STAYING; sig++)
        sigaddset(&mask, sig);
    sigprocmask(SIG_BLOCK, &mask, NULL);
    if (pid1)
        reboot(RB_DISABLE_CAD);

    for (size_t i = TABLE_N; i < N; i++)
        run[i].state = STOPPED;
    prepare();
    say("bird-init %s", pid1 ? "pid 1" : root);
    epfd = epoll_create1(EPOLL_CLOEXEC);
    sigfd = signalfd(-1, &mask, SFD_CLOEXEC | SFD_NONBLOCK);
    timerfd = timerfd_create(CLOCK_MONOTONIC, TFD_CLOEXEC | TFD_NONBLOCK);
    ctlfd = control_socket();
    boot_mark("control-setup-done");
    watch(sigfd);
    watch(timerfd);
    watch(ctlfd);
    schedule();
    boot_mark("initial-schedule-done");
    for (size_t i = 0; i < boot_mark_count; i++)
        say("boot-mark %s uptime_us=%lld", boot_marks[i].label, boot_marks[i].us);

    for (;;) {
        struct epoll_event ev[4];
        int n = epoll_wait(epfd, ev, ARRAY(ev), -1);
        for (int k = 0; k < n; k++) {
            int fd = ev[k].data.fd;
            if (fd == sigfd) {
                struct signalfd_siginfo si;
                while (read(sigfd, &si, sizeof si) == sizeof si) {
                    if (si.ssi_signo == SIGTERM || si.ssi_signo == SIGINT)
                        begin_shutdown(RB_AUTOBOOT);
                    else if (si.ssi_signo == SIGUSR1 || si.ssi_signo == SIGUSR2 || si.ssi_signo == SIGPWR)
                        begin_shutdown(RB_POWER_OFF);
                    else if (si.ssi_signo == LEAVING_OFF || si.ssi_signo == LEAVING_RESTART)
                        watch_card(si.ssi_signo == LEAVING_OFF ? RB_POWER_OFF : RB_AUTOBOOT);
                    else if (si.ssi_signo == STAYING && !shutting_down)
                        unwatch_card();
                }
                reap();
            } else if (fd == timerfd) {
                timer();
            } else if (fd == ctlfd) {
                control();
            } else {
                for (size_t i = 0; i < TABLE_N; i++)
                    if (run[i].counts_fd == fd + 1)
                        counted((int)i);
            }
        }
        watch_counts();
        schedule();
        if (shutting_down && (!anything_running() || now() >= shutdown_limit || card_stuck(FIRST_CARD)))
            finish_shutdown();
    }
}
