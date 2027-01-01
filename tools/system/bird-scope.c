/* Linux foreground scope operations. The manager's invocation object
 * expires with one run of a unit, even when the name is reused. */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <linux/magic.h>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/vfs.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/pidfd.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#ifdef BIRD_NO_SYSTEMD    /* the build that ships (console.sh) */
#include "bird-no-systemd.h"
#else
#include <systemd/sd-bus.h>
#include <systemd/sd-id128.h>
#endif

#define SERVICE "org.freedesktop.systemd1"
#define MANAGER SERVICE ".Manager"
#define UNIT SERVICE ".Unit"
#define NO_INVOCATION SERVICE ".NoUnitForInvocationID"
#define ROOT "/org/freedesktop/systemd1"
#define SECOND 1000000
#define SLICE "/system.slice/"

enum result { ACTIVE, GONE, UNKNOWN };

struct scope {
    sd_bus *bus;
    const char *name;
    char *path;
    sd_id128_t id;
    bool notified;
    const char *job;
    const char *subscription;
    bool started;
    bool any;
};

static bool scope_name(const char *s)
{
    const char prefix[] = "bird-content-";
    size_t n = sizeof(prefix) - 1;
    if (strncmp(s, prefix, n))
        return false;
    s += n;
    if (strspn(s, "0123456789abcdef") != 8 || s[8] != '-')
        return false;
    s += 9;
    n = strspn(s, "0123456789");
    if (!n || n > 10 || s[n] != '-')
        return false;
    s += n + 1;
    n = strspn(s, "0123456789");
    return n && n <= 12 && !strcmp(s + n, ".scope");
}

/* Under bird-init (docs/SUPERVISOR.md) there is no unit manager. A scope is
 * then a cgroup2 directory at the same path systemd would use, created and
 * killed here. Its invocation ID is the directory's kernfs inode, never
 * reused within a boot, repeated in both halves, so a reused name with a new
 * directory is a different invocation. */
#ifndef BIRD_INIT_SOCKET
#define BIRD_INIT_SOCKET "/run/bird/init.sock"
#endif
#ifndef CGROUP_SLICE
#define CGROUP_SLICE "/sys/fs/cgroup/system.slice/"
#endif
static bool native;

static bool native_detect(void)
{
    return !access(BIRD_INIT_SOCKET, F_OK);
}

static uint64_t native_inode(const struct scope *s)
{
    uint64_t v = 0;
    for (int i = 0; i < 8; i++)
        v = v << 8 | s->id.bytes[i];
    return v;
}

static void native_identity(struct scope *s, uint64_t inode)
{
    for (int i = 0; i < 8; i++)
        s->id.bytes[i] = s->id.bytes[8 + i] = (uint8_t)(inode >> (56 - 8 * i));
}

static bool native_path(const char *unit, const char *file, char *out, size_t n)
{
    int k = snprintf(out, n, CGROUP_SLICE "%s%s%s", unit, file ? "/" : "", file ? file : "");
    return k > 0 && (size_t)k < n;
}

/* One datagram to bird-init and its one-line reply. */
static bool native_ask(const char *verb, const char *unit, char *reply, size_t n)
{
    char msg[160], name[96];
    snprintf(name, sizeof(name), "%s", unit);
    char *dot = strstr(name, ".service");
    if (dot && !dot[8])
        *dot = 0;
    int len = snprintf(msg, sizeof(msg), "%s %s", verb, name);
    struct sockaddr_un to = { .sun_family = AF_UNIX }, self = { .sun_family = AF_UNIX };
    struct timeval tv = { .tv_sec = 1 };
    snprintf(to.sun_path, sizeof(to.sun_path), "%s", BIRD_INIT_SOCKET);
    int fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    bool ok = fd >= 0 && !bind(fd, (struct sockaddr *)&self, sizeof(sa_family_t)) &&
              !setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv)) &&
              sendto(fd, msg, len, 0, (struct sockaddr *)&to, sizeof(to)) == len;
    ssize_t r = ok ? recv(fd, reply, n - 1, 0) : -1;
    if (fd >= 0)
        close(fd);
    if (r <= 0)
        return false;
    reply[r] = 0;
    return strcmp(reply, "unknown") != 0;
}

#include "bird-ask.h"

static bool native_procs(const struct scope *s, char path[160])
{
    return native_path(s->name, "cgroup.procs", path, 160);
}

/* TERM goes to the game, or to every process when there are only scripts.
 * KILL ends every process, as systemd's Kill "all". */
static bool native_signal(const struct scope *s, int sig)
{
    char path[160];
    if (sig == SIGKILL) {
        int fd;
        if (!native_path(s->name, "cgroup.kill", path, sizeof(path)) ||
            (fd = open(path, O_WRONLY | O_CLOEXEC)) < 0)
            return false;
        bool ok = write(fd, "1", 1) == 1;
        close(fd);
        return ok;
    }
    int games = native_procs(s, path) ? ask_game(path, 0, ULLONG_MAX) : -1;
    return games > 0 || (!games && ask_everyone(path));
}

/* As systemd resolves an invocation to its unit: a live group with this
 * invocation under another name makes the request unknown, never gone. */
static bool native_elsewhere(const struct scope *s)
{
    DIR *d = opendir(CGROUP_SLICE);
    struct dirent *e;
    bool found = false;
    while (d && !found && (e = readdir(d)))
        found = e->d_type == DT_DIR && (uint64_t)e->d_ino == native_inode(s) &&
                strcmp(e->d_name, s->name);
    if (d)
        closedir(d);
    return found || !d;
}

/* GONE only when the path holds no group of this invocation and no other name
 * does either. ACTIVE stands for "it is still there". */
static int native_there(const struct scope *s, const char *path)
{
    struct stat st;
    if (stat(path, &st))
        return errno == ENOENT && !native_elsewhere(s) ? GONE : UNKNOWN;
    if ((uint64_t)st.st_ino != native_inode(s))
        return native_elsewhere(s) ? UNKNOWN : GONE;
    return ACTIVE;
}

/* ACTIVE while the exact directory holds a process. An emptied directory is
 * collected, as CollectMode=inactive-or-failed would. */
static int native_inspect(const struct scope *s)
{
    char path[160], events[160], text[64];
    if (!native_path(s->name, NULL, path, sizeof(path)) ||
        !native_path(s->name, "cgroup.events", events, sizeof(events)))
        return UNKNOWN;
    ssize_t n;
    /* The game's owner collects an emptied group and may do so right here.
     * Linux takes the files away before the folder, so the open or the read
     * fails while the path still stands. Look again, for 50 ms at most. */
    for (int tries = 0;; tries++) {
        int there = native_there(s, path);
        if (there != ACTIVE)
            return there;
        int fd = open(events, O_RDONLY | O_CLOEXEC);
        n = fd < 0 ? -1 : read(fd, text, sizeof(text) - 1);
        int why = n < 0 ? errno : 0;
        if (fd >= 0)
            close(fd);
        if (n > 0)
            break;
        if (tries == 50 || (why != ENOENT && why != ENODEV))
            return UNKNOWN;
        usleep(1000);
    }
    text[n] = 0;
    if (strstr(text, "populated 0")) {
        rmdir(path);
        return GONE;
    }
    return strstr(text, "populated 1") ? ACTIVE : UNKNOWN;
}

static pid_t pid_of(int pidfd)
{
    char path[64], line[128];
    snprintf(path, sizeof(path), "/proc/self/fdinfo/%d", pidfd);
    FILE *f = fopen(path, "re");
    pid_t pid = -1;
    while (f && fgets(line, sizeof(line), f))
        if (sscanf(line, "Pid: %d", &pid) == 1)
            break;
    if (f)
        fclose(f);
    return pid;
}

/* StartTransientUnit with mode "fail": an existing name refuses. */
static int native_enclose(struct scope *s, int pidfd, char hex[SD_ID128_STRING_MAX], char **group)
{
    char path[160], procs[160], text[16];
    struct stat st;
    pid_t pid = pid_of(pidfd);
    mkdir("/sys/fs/cgroup/system.slice", 0755);
    if (pid <= 0 || !native_path(s->name, NULL, path, sizeof(path)) ||
        !native_path(s->name, "cgroup.procs", procs, sizeof(procs)) || mkdir(path, 0755))
        return UNKNOWN;
    int fd = open(procs, O_WRONLY | O_CLOEXEC);
    int len = snprintf(text, sizeof(text), "%d", pid);
    bool joined = fd >= 0 && write(fd, text, len) == len;
    if (fd >= 0)
        close(fd);
    if (!joined || stat(path, &st)) {
        rmdir(path);
        return UNKNOWN;
    }
    native_identity(s, st.st_ino);
    sd_id128_to_string(s->id, hex);
    if (asprintf(group, SLICE "%s", s->name) < 0) {
        *group = NULL;
        return UNKNOWN;
    }
    return ACTIVE;
}

static int64_t now_us(void)
{
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t) < 0)
        return -1;
    return (int64_t)t.tv_sec * SECOND + t.tv_nsec / 1000;
}

static int notified(sd_bus_message *message, void *data, sd_bus_error *error)
{
    struct scope *s = data;
    const char *name;
    (void)error;
    if (s->any) {
        s->notified = true;
        return 0;
    }
    if (s->job) {
        const char *path, *outcome;
        uint32_t id;
        if (sd_bus_message_read(message, "uoss", &id, &path, &name, &outcome) == 1 &&
            !strcmp(path, s->job) && !strcmp(s->name, name)) {
            s->notified = true;
            s->started = !strcmp(outcome, "done");
        }
        return 0;
    }
    if (sd_bus_message_read(message, "s", &name) == 1 && !strcmp(s->name, name))
        s->notified = true;
    return 0;
}

static bool subscribe(struct scope *s, const char *event)
{
    /* An early launch already watches JobRemoved for audio. systemd
     * accepts Subscribe only once per connection. Keep the same match,
     * then let enclose filter the new job by both object and unit. */
    if (native)
        return true;
    if (s->subscription)
        return !strcmp(s->subscription, event);
    if (sd_bus_match_signal(s->bus, NULL, SERVICE, ROOT, MANAGER, event, notified, s) < 0 ||
        sd_bus_call_method(s->bus, SERVICE, ROOT, MANAGER, "Subscribe", NULL, NULL, "") < 0)
        return false;
    s->subscription = event;
    return true;
}

/* A signal is only a hint. Keep one deadline across unrelated wakes
 * and always query the manager again, including after lost signals. */
static bool wait_change(struct scope *s, int64_t until, int cancel)
{
    if (native) {
        /* Nothing to subscribe to: look again after a short sleep, or at
         * the deadline, or return early when cancelled. */
        int64_t now = now_us();
        if (now < 0)
            return false;
        int64_t end = until - now > 20000 ? now + 20000 : until;
        struct pollfd p = { .fd = cancel, .events = POLLIN };
        int r = poll(&p, cancel >= 0, end > now ? (int)((end - now + 999) / 1000) : 0);
        s->notified = false;
        return r >= 0 && !(cancel >= 0 && p.revents);
    }
    for (;;) {
        int64_t now = now_us();
        if (now < 0)
            return false;
        if (s->notified || now >= until) {
            s->notified = false;
            return true;
        }
        int r = sd_bus_process(s->bus, NULL);
        if (r < 0)
            return false;
        if (r)
            continue;
        if (cancel < 0) {
            if (sd_bus_wait(s->bus, until - now) < 0)
                return false;
            continue;
        }
        /* Blocked termination signals are delivered on the runner's
         * signalfd. Wait for it alongside the bus, leaving the signal
         * queued for the owner to collect. Both deadlines are monotonic. */
        int events = sd_bus_get_events(s->bus), fd = sd_bus_get_fd(s->bus);
        uint64_t due;
        if (events < 0 || fd < 0 || sd_bus_get_timeout(s->bus, &due) < 0)
            return false;
        int64_t end = due < (uint64_t)until ? (int64_t)due : until;
        struct pollfd p[] = { { .fd = fd, .events = events }, { .fd = cancel, .events = POLLIN } };
        if (poll(p, 2, end > now ? (end - now + 999) / 1000 : 0) < 0 || p[1].revents)
            return false;
    }
}

static bool thaw(const struct scope *exiting);

/* The Unit path ends in the 128-bit invocation, never a reusable
 * unit name. In the pinned manager the first property read already
 * resolves that ID, including NoUnitForInvocationID on disappearance.
 * A missing property, timeout or other error is not evidence of exit. */
static int inspect(struct scope *s, int sig)
{
    char *name = NULL, *load = NULL, *state = NULL;
    sd_bus_error error = SD_BUS_ERROR_NULL;
    int result = UNKNOWN;
    if (native) {
        result = native_inspect(s);
        if (result != ACTIVE || !sig)
            return result;
        if ((sig == SIGTERM && !thaw(s)) || !native_signal(s, sig))
            /* The game may have left, and its group been collected, just now. */
            return native_inspect(s) == GONE ? GONE : UNKNOWN;
        printf("content_scope=%s invocation=" SD_ID128_FORMAT_STR " action=%s\n",
               s->name, SD_ID128_FORMAT_VAL(s->id), sig == SIGTERM ? "term" : "kill");
        fflush(stdout);
        return ACTIVE;
    }
    if (sd_bus_get_property_string(s->bus, SERVICE, s->path, UNIT, "Id", &error, &name) < 0 ||
        strcmp(name, s->name) ||
        sd_bus_get_property_string(s->bus, SERVICE, s->path, UNIT, "LoadState", &error, &load) < 0 ||
        strcmp(load, "loaded") ||
        sd_bus_get_property_string(s->bus, SERVICE, s->path, UNIT, "ActiveState", &error, &state) < 0)
        goto out;
    if (!strcmp(state, "inactive")) {
        result = GONE;
        goto out;
    }
    if (strcmp(state, "active") && strcmp(state, "activating") &&
        strcmp(state, "deactivating") && strcmp(state, "reloading"))
        goto out;
    if (sig) {
        if (sig == SIGTERM && !thaw(s))
            goto out;
        if (sd_bus_call_method(s->bus, SERVICE, s->path, UNIT, "Kill", &error, NULL,
                               "si", "all", sig) < 0)
            goto out;
        printf("content_scope=%s invocation=" SD_ID128_FORMAT_STR " action=%s\n",
               s->name, SD_ID128_FORMAT_VAL(s->id), sig == SIGTERM ? "term" : "kill");
        fflush(stdout);
    }
    result = ACTIVE;
out:
    free(state);
    free(load);
    free(name);
    if (sd_bus_error_has_name(&error, NO_INVOCATION))
        result = GONE;
    sd_bus_error_free(&error);
    return result;
}

/* One foreground owner, including descendants that change session or
 * outlive the original process. The v2 freezer also works on the hybrid
 * kernel where the manager declines FreezeUnit. Never use a process
 * name, the leader PID, or SIGCONT (which cancels unrelated stops).
 *
 * Serialize standby with emergency exit. The runner holds the existing
 * session lock until the provider's final authorization is committed. */
#ifndef BIRD_RUN
#define BIRD_RUN "/run/bird"
#endif
#define LEASE BIRD_RUN "/standby.scope"
struct lease {
    char unit[64], invocation[33], token[34]; /* boot, pid and start of its owner */
    dev_t dev;
    ino_t ino;
};

static bool matches_group(const char *name, const char *group)
{
    return !strncmp(group, SLICE, sizeof(SLICE) - 1) && !strcmp(group + sizeof(SLICE) - 1, name);
}

static bool scope_group(struct scope *s, char **group)
{
    if (native)
        return asprintf(group, SLICE "%s", s->name) >= 0;
    return sd_bus_get_property_string(s->bus, SERVICE, s->path, SERVICE ".Scope",
                                      "ControlGroup", NULL, group) >= 0 &&
           matches_group(s->name, *group);
}

static int standby_lock(void)
{
    int fd = open(BIRD_RUN, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (fd >= 0 && !flock(fd, LOCK_EX))
        return fd;
    if (fd >= 0)
        close(fd);
    return -1;
}

static bool identity(struct scope *s, const char *unit, const char *id)
{
    s->name = unit;
    return scope_name(unit) && strlen(id) == 32 && strspn(id, "0123456789abcdef") == 32 &&
           sd_id128_from_string(id, &s->id) >= 0 && !sd_id128_is_null(s->id) &&
           sd_bus_path_encode(ROOT "/unit", id, &s->path) >= 0;
}

/* The published record is one atomic rename. Match all eight fields,
 * including the unit's boot prefix, runner and exact control group. */
static bool foreground(struct scope *s, struct lease *l)
{
    char text[512], boot[37], group[96], prefix[9], pid[11], tick[13], start[13];
    char expected[64];
    sd_id128_t current, recorded;
    int used = 0;
    int fd = open(BIRD_RUN "/content-session.pid", O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0)
        return false;
    ssize_t n = read(fd, text, sizeof(text) - 1);
    close(fd);
    if (n <= 0 || n == sizeof(text) - 1 || text[n - 1] != '\n')
        return false;
    text[n] = 0;
    if (sscanf(text, "version=2%*1[\n]boundary=systemd-scope%*1[\n]state=active%*1[\n]"
                     "session_token=%8[0-9a-f]-%10[0-9]-%12[0-9]%*1[\n]"
                     "boot_id=%36[0-9a-f-]%*1[\n]unit=%63[^\n]%*1[\n]"
                     "invocation_id=%32[0-9a-f]%*1[\n]control_group=%95[^\n]%*1[\n]%n",
               prefix, pid, start, boot, l->unit, l->invocation, group, &used) != 7 ||
        used != n || strlen(boot) != 36 || strncmp(boot, prefix, 8) ||
        sd_id128_from_string(boot, &recorded) < 0 || sd_id128_get_boot(&current) < 0 ||
        !sd_id128_equal(current, recorded) || !matches_group(l->unit, group))
        return false;
    if (sscanf(l->unit, "bird-content-%*8[0-9a-f]-%*10[0-9]-%12[0-9]", tick) != 1)
        return false;
    snprintf(l->token, sizeof(l->token), "%s-%s-%s", prefix, pid, start);
    snprintf(expected, sizeof(expected), "bird-content-%s-%s-%s.scope", prefix, pid, tick);
    return !strcmp(expected, l->unit) && identity(s, l->unit, l->invocation);
}

static int freezer(const char *unit, struct stat *st)
{
    const char *roots[] = { "/sys/fs/cgroup", "/sys/fs/cgroup/unified" };
    char path[128];
    struct statfs fs;
    for (size_t i = 0; i < sizeof(roots) / sizeof(*roots); i++) {
        snprintf(path, sizeof(path), "%s/system.slice/%s/cgroup.freeze", roots[i], unit);
        int fd = open(path, O_RDWR | O_NOFOLLOW | O_CLOEXEC);
        if (fd < 0) {
            if (errno == ENOENT)
                continue;
            return -1;
        }
        if (!fstat(fd, st) && !fstatfs(fd, &fs) && fs.f_type == CGROUP2_SUPER_MAGIC)
            return fd;
        close(fd);
        errno = EINVAL;
        return -1;
    }
    errno = ENOENT;
    return -1;
}

/* Recover even if the sleeping worker was killed or D-Bus is down.
 * A reused name never authorizes thawing a different kernfs object.
 * An exit request can only release its own exact invocation. */
static bool thaw(const struct scope *exiting)
{
    struct lease l;
    struct stat st;
    sd_id128_t id;
    int fd = open(LEASE, O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0)
        return errno == ENOENT;
    bool valid = !fstat(fd, &st) && S_ISREG(st.st_mode) && !st.st_uid &&
                 !(st.st_mode & 077) && st.st_size == sizeof(l) &&
                 read(fd, &l, sizeof(l)) == sizeof(l);
    close(fd);
    if (!valid || l.unit[sizeof(l.unit) - 1] || !scope_name(l.unit) ||
        l.invocation[32] || sd_id128_from_string(l.invocation, &id) < 0 || sd_id128_is_null(id))
        return false;
    if (exiting && (strcmp(l.unit, exiting->name) || !sd_id128_equal(exiting->id, id)))
        return true;
    fd = freezer(l.unit, &st);
    if (fd < 0 && errno != ENOENT)
        return false;
    if (fd >= 0) {
        bool ok = st.st_dev != l.dev || st.st_ino != l.ino || write(fd, "0", 1) == 1;
        close(fd);
        if (!ok)
            return false;
    }
    return !unlink(LEASE);
}

static int pause_foreground(struct scope *s)
{
    struct lease l = {0};
    struct stat st;
    char initial, *group = NULL;
    int result = UNKNOWN;
    /* This client is single use. Keep both locks until it exits. */
    int gate = open(BIRD_RUN "/content-session.lock", O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
    if (gate < 0 || flock(gate, LOCK_SH) || standby_lock() < 0)
        return UNKNOWN;
    if (!foreground(s, &l))
        return GONE;
    /* Pin first. If the unit disappears during validation the write
     * through the old fd will fail, never target its replacement. */
    int fd = freezer(s->name, &st);
    if (fd < 0)
        return UNKNOWN;
    if (inspect(s, 0) != ACTIVE || !scope_group(s, &group) ||
        pread(fd, &initial, 1, 0) != 1)
        goto out;
    if (initial == '1') {
        /* Already frozen by another owner. Do not claim a lease. */
        result = ACTIVE;
        goto out;
    }
    if (initial != '0' || !thaw(NULL))
        goto out;
    l.dev = st.st_dev;
    l.ino = st.st_ino;
    int tmp = open(LEASE ".new", O_WRONLY | O_TRUNC | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (tmp < 0)
        goto out;
    bool saved = write(tmp, &l, sizeof(l)) == sizeof(l);
    if (close(tmp) || !saved || rename(LEASE ".new", LEASE)) {
        unlink(LEASE ".new");
        goto out;
    }
    if (write(fd, "1", 1) == 1)
        result = ACTIVE;
    else
        unlink(LEASE);
out:
    close(fd);
    free(group);
    return result;
}

static int wait_scope(struct scope *s, int64_t duration)
{
    int64_t start = now_us();
    if (start < 0)
        return UNKNOWN;
    for (;;) {
        int64_t now = now_us(), until = start + duration;
        if (now < start)
            return UNKNOWN;
        if (now >= until)
            return inspect(s, 0);
        if (until - now > SECOND / 4)
            until = now + SECOND / 4;
        if (!wait_change(s, until, -1))
            return UNKNOWN;
        int result = inspect(s, 0);
        if (result != ACTIVE)
            return result;
    }
}

/* The frontend holds this file from the start of its exit save until every
 * writer has finished. The invocation ID keeps an old file from counting. */
static bool saving(const struct scope *s, char path[80])
{
    char hex[SD_ID128_STRING_MAX];
    snprintf(path, 80, BIRD_RUN "/saving-%s", sd_id128_to_string(s->id, hex));
    return !access(path, F_OK);
}

/* The menu may be back already (bird-behind.h). */
static bool behind_menu(void);
static int behind_look(struct scope *s, const char *procs);
static bool computes(const struct scope *s);
static bool menu_first_ask(const struct scope *s, const struct lease *l);
static bool menu_first(const struct lease *l, unsigned long long asked);

/* After TERM. A game gets four seconds, and 20 in all while it saves: it holds
 * the file above (compressing a Dreamcast state took 4.2 seconds on B) or has written
 * to the card within the last second. Never escalate an uncertain observation or a
 * failed clock. A script can start another game after the first, or the same one
 * again: each is asked once it is a second old. When the game has gone and the rest of
 * its group writes nothing for a second, the rest is asked as well.
 * looks: the quarter seconds that have passed since the request. */
static int leaving(struct scope *s, unsigned long long first, int looks)
{
    char path[80], procs[160];
    bool saved = false; /* its file was seen */
    bool group = native && native_procs(s, procs);
    unsigned long long before = group ? written(procs) : 0, now;
    unsigned long long asked[2] = { first, ticks_now() };
    int result = ACTIVE, quiet = 0, alone = 0;
    for (int i = looks; i < 80 && (i < 16 || quiet < 4); i++) {
        if ((result = behind_menu() ? behind_look(s, procs) : wait_scope(s, SECOND / 4)) != ACTIVE)
            break;
        now = group ? written(procs) : 0;
        bool held = saving(s, path);
        saved |= held;
        quiet = now == before && !held && !(behind_menu() && computes(s)) ? quiet + 1 : 0;
        before = now;
        if (!group || i % 4 != 3)
            continue;
        int games = ask_game(procs, asked[0], asked[1]);
        asked[0] = asked[1];
        asked[1] = ticks_now();
        alone = games ? 0 : alone + 1;
        if (alone >= 2 && quiet >= 4 && ask_everyone(procs))
            alone = 0;
    }
    /* It is gone, or will be killed now: its file would stay behind. */
    if (saved && (result == ACTIVE || result == GONE))
        unlink(path);
    return result;
}

/* It was asked. Wait for it, and end one that hangs. */
static int see_out(struct scope *s, unsigned long long first, int looks)
{
    int result = leaving(s, first, looks);
    if (result != ACTIVE)
        return result;
    result = inspect(s, SIGKILL);
    if (result != ACTIVE)
        return result;
    return wait_scope(s, SECOND);
}

/* chord: the record, when the exit chord asks. Then the menu may come first. */
static int complete(struct scope *s, bool stop, const struct lease *chord)
{
    /* Usually the root process was last and the unit is already gone.
     * Subscribe before signaling, or recheck after subscribing. */
    int result, gate = -1;
    if (!stop && (result = inspect(s, 0)) != ACTIVE)
        return result;
    if (!subscribe(s, "UnitRemoved"))
        return UNKNOWN;
    if (stop) {
        /* Serialize until the manager confirms exit, so a concurrent
         * lid close cannot freeze a game partway through its save. */
        if ((gate = standby_lock()) < 0)
            return UNKNOWN;
    }
    bool first_menu = menu_first_ask(s, chord);
    /* From before the first request, and a tick earlier as /proc counts in
     * those: a program that starts while the others are asked is asked later. */
    unsigned long long first = ticks_now() - 1;
    result = inspect(s, stop ? SIGTERM : 0);
    if (result != ACTIVE)
        return result;
    if (!stop)
        return wait_scope(s, SECOND);
    /* No game is in front any more, so standby has none to freeze. */
    if (first_menu && menu_first(chord, first))
        close(gate);
    return see_out(s, first, 0);
}

/* Ask the manager about the gated process itself. A scope name or a
 * queued job by itself is insufficient authority to exec. */
static int adopt(struct scope *s, int fd, char hex[SD_ID128_STRING_MAX], char **group)
{
    sd_bus_message *reply = NULL;
    const char *unit, *path;
    const void *bytes;
    size_t length;
    int result = UNKNOWN;
    if (sd_bus_call_method(s->bus, SERVICE, ROOT, MANAGER, "GetUnitByPIDFD",
                           NULL, &reply, "h", fd) < 0 ||
        sd_bus_message_read(reply, "os", &path, &unit) != 1)
        goto out;
    if (strcmp(unit, s->name) ||
        sd_bus_message_read_array(reply, 'y', &bytes, &length) <= 0 ||
        length != sizeof(s->id.bytes))
        goto out;
    memcpy(s->id.bytes, bytes, length);
    if (sd_id128_is_null(s->id) ||
        sd_bus_path_encode(ROOT "/unit", sd_id128_to_string(s->id, hex), &s->path) < 0 ||
        !scope_group(s, group))
        goto out;
    result = ACTIVE;
out:
    sd_bus_message_unref(reply);
    return result;
}

/* The runner holds both channels open. Its death before either
 * authorization cannot release a child, even before the guard starts. */
static bool permission(char expected)
{
    struct pollfd p = { .fd = 4, .events = POLLIN };
    char byte;
    return poll(&p, 1, 5000) == 1 && (p.revents & POLLIN) &&
           read(4, &byte, 1) == 1 && byte == expected;
}

static bool handshake(void)
{
    struct stat reply, gate;
    return !fstat(3, &reply) && S_ISFIFO(reply.st_mode) &&
           !fstat(4, &gate) && S_ISFIFO(gate.st_mode) &&
           reply.st_ino != gate.st_ino && write(3, "ready\n", 6) == 6 &&
           permission('G');
}

/* Put one waiting process into a new scope by pidfd. A queued job, an
 * ambiguous reply or a reused name must never authorize its exec. */
static int enclose(struct scope *s, int fd, char hex[SD_ID128_STRING_MAX], char **group)
{
    sd_bus_message *reply = NULL;
    int result = UNKNOWN;
    if (native)
        return native_enclose(s, fd, hex, group);
    if (!subscribe(s, "JobRemoved") ||
        sd_bus_call_method(s->bus, SERVICE, ROOT, MANAGER, "StartTransientUnit",
                           NULL, &reply, "ssa(sv)a(sa(sv))", s->name, "fail", 4,
                           "Description", "s", "birdOS foreground content",
                           "CollectMode", "s", "inactive-or-failed",
                           "AddRef", "b", 1, "PIDFDs", "ah", 1, fd, 0) < 0 ||
        sd_bus_message_read(reply, "o", &s->job) != 1)
        goto out;
    int64_t start = now_us();
    if (start >= 0 && wait_change(s, start + 3 * SECOND, -1) && s->started)
        result = adopt(s, fd, hex, group);
out:
    s->job = NULL;
    sd_bus_message_unref(reply);
    return result;
}

/* Only start after the runner has published its crash lease. Keep the
 * environment, cwd, log and direct PID. */
static int launch(struct scope *s)
{
    char hex[SD_ID128_STRING_MAX], *group = NULL;
    int fd = pidfd_open(getpid(), 0);
    if (fd < 0)
        return UNKNOWN;
    int result = enclose(s, fd, hex, &group);
    if (result == ACTIVE && (setenv("INVOCATION_ID", hex, 1) ||
                             dprintf(3, "%s %s\n", hex, group) <= 0))
        result = UNKNOWN;
    free(group);
    close(fd);
    return result;
}

#include "bird-run.h"
#include "bird-behind.h"
#include "bird-first.h"

/* The exit chord, started by bird-fixed-controls without a shell in between
 * (docs/RETURN_PATH.md). It ends the game that is on record, waits until it is
 * gone and answers like the script: 0 ended, 1 not, 2 unknown. The script
 * keeps every other case: a record still being published or in doubt, and one
 * whose owner died. The log lies on the card, so it comes last. */
#ifndef EXIT_SCRIPT
#define EXIT_SCRIPT "/flash/bird/bird-fixed-control-exit.sh"
#endif
#define EXIT_LOG LOGS "/content-exit-latest.log"
#define NOT_TRIED 3
/* menu: it comes next, so it may come first. A switch to another game needs this one's
 * owner to the end, which says how it ended (confirm_switch). */
static int end_foreground(struct scope *s, struct lease *l, const struct timespec *t, bool menu)
{
    int reply = memfd_create("exit", MFD_CLOEXEC);
    if (reply < 0 || dup2(reply, 1) < 0)
        return NOT_TRIED;
    int fd = open(GOVERNOR, O_WRONLY | O_CLOEXEC);
    if (fd >= 0) {
        (void)!write(fd, "performance\n", 12);
        close(fd);
    }
    printf("Bird foreground exit request uptime=%lld.%02ld\n", (long long)t->tv_sec, t->tv_nsec / 10000000);
    int result = complete(s, true, menu ? l : NULL);
    if (behind_menu()) {
        for (; result != GONE; result = see_out(s, ticks_now(), 0))
            usleep(250000); /* killed, and only the card holds it */
        behind_end();
    }
    printf("content_scope=%s invocation=%s state=%s\n", l->unit, l->invocation,
           result == GONE ? "empty" : result == ACTIVE ? "not-empty" : "query-unknown metadata=preserved");
    fflush(stdout);
    int log = open(EXIT_LOG, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    for (off_t at = 0; log >= 0 && sendfile(log, reply, &at, 1 << 16) > 0;)
        ;
    return result == GONE ? 0 : result == ACTIVE ? 1 : 2;
}

static int exit_chord(struct scope *s)
{
    struct lease l = {0}, now = {0};
    struct scope again = {0};
    struct timespec t = {0};
    clock_gettime(CLOCK_BOOTTIME, &t);
    if (present(CLOSING)) /* pressed again, in the menu */
        return 0;
    int result = native && foreground(s, &l) ? end_foreground(s, &l, &t, true) : NOT_TRIED;
    if (result == NOT_TRIED)
        goto script;
    if (result)
        return result;
    /* A live owner removes its own record on the way to the menu. */
    for (int i = 0; foreground(&again, &now) && !strcmp(now.unit, l.unit) &&
                    !strcmp(now.invocation, l.invocation); i++) {
        if (i == 5)
            goto script;
        usleep(20000);
    }
    return 0;
script:
    execl(EXIT_SCRIPT, EXIT_SCRIPT, (char *)NULL);
    perror(EXIT_SCRIPT);
    return 2;
}

int main(int argc, char **argv)
{
    struct scope s = {0};
    int result = UNKNOWN;
    bool run = argc >= 4 && !strcmp(argv[1], "launch");
    bool pause = argc == 2 && !strcmp(argv[1], "pause");
    if (argc == 2 && !strcmp(argv[1], "resume"))
        return hook_paused(false), standby_lock() >= 0 && thaw(NULL) ? ACTIVE : UNKNOWN;
    native = native_detect();
    if (argc == 2 && !strcmp(argv[1], "exit"))
        return exit_chord(&s);
    if (argc == 2 && !strcmp(argv[1], "switch"))
        return switch_game(&s);
    if (argc == 2 && !strcmp(argv[1], "switch-list"))
        return switch_list(&s);
    if (argc == 3 && !strcmp(argv[1], "switch-warm"))
        return switch_ahead(argv[2]);
    if (argc == 3 && !strcmp(argv[1], "run"))
        return run_game(argv[2]);
    if (argc == 2 && !strcmp(argv[1], "first"))
        return first_game();
    if (argc == 3 && !strcmp(argv[1], "app"))
        return run_app(argv[2]);
    if (argc == 3 && !strcmp(argv[1], "menu"))
        return menu_program(argv[2]);
    if (argc >= 3 && !strcmp(argv[1], "jobs"))
        return jobs_command(argc, argv);
    if ((argc == 3 || argc == 4) && !strcmp(argv[1], "hook"))
        return hook(argv[2], argc == 4 ? argv[3] : NULL);
    /* For the supervisor, before a script that uses a part's files. Ports say
     * on the screen what is missing; save import only returns to the menu. */
    if (argc == 3 && !strcmp(argv[1], "part"))
        return !strcmp(argv[2], "ports") ? !ports_ready() : part_ready(argv[2]) != PART_READY;
    /* For bird-init, once apps are ready. */
    if (argc == 2 && !strcmp(argv[1], "parts"))
        return attach_after_start();
    if (argc == 2 && !strcmp(argv[1], "ahead"))
        return get_ahead();
    if (argc == 2 && !strcmp(argv[1], "recover"))
        return recover();
    if (argc == 2 && !strcmp(argv[1], "closed"))
        return closed();
    if (argc == 2 && (!strcmp(argv[1], "save") || !strcmp(argv[1], "save-again")))
        return drain_saves(argv[1][4]);
    if (argc == 2 && !strcmp(argv[1], "adopt"))
        return adopt_all();
    if (argc == 4 && !strcmp(argv[1], "adopt")) {
        for (size_t i = 0; i < sizeof(tuples) / sizeof(*tuples); i++)
            if (*tuples[i].saves && !strcmp(tuples[i].core, argv[2]))
                return adopted(&tuples[i], argv[3]) || without_older(-1) ? 0 : TOLD;
        return 1;
    }
    /* For the script: the title a game's saves go by, and what to open. */
    if (argc == 3 && !strcmp(argv[1], "owner"))
        return print_owner(argv[2]);
    if (argc == 3 && !strcmp(argv[1], "claim"))
        return claim_title(argv[2]);
    /* For run-content.sh, around a game it starts itself. */
    if (argc > 4 && !strcmp(argv[1], "writable") && !strcmp(argv[3], "--")) {
        alias_write(argv[2]);
        execv(argv[4], argv + 4);
        perror(argv[4]);
        return 127;
    }
    /* For the script: what a port gets from the Vulkan add-on. */
    if (argc == 2 && !strcmp(argv[1], "port-libraries")) {
        char env[VULKAN_ENV][256];
        for (int i = 0, n = package_vulkan(env); i < n; i++)
            puts(env[i]);
        return 0;
    }
    if (argc == 5 && !strcmp(argv[1], "carry"))
        return carry_command(argv[2], argv[3], argv[4]);
    if (argc == 2 && !strcmp(argv[1], "environment")) {
        for (size_t i = 0; i < sizeof(profile) / sizeof(*profile); i++)
            puts(profile[i]);
        return 0;
    }
    if (!pause && ((!run && argc != 4) || !scope_name(argv[2])))
        return UNKNOWN;
    s.name = argv[2];
    if (run && !handshake())
        return 125;
    native = native_detect();
    if (!native && (sd_bus_open_system(&s.bus) < 0 || sd_bus_set_method_call_timeout(s.bus, SECOND) < 0))
        goto out;
    if (pause) {
        if ((result = pause_foreground(&s)) == ACTIVE)
            hook_paused(true);
    }
    else if (run)
        result = launch(&s);
    else if (identity(&s, argv[2], argv[3])) {
        if (!strcmp(argv[1], "active"))
            result = inspect(&s, 0);
        else if (!strcmp(argv[1], "wait"))
            result = complete(&s, false, NULL);
        else if (!strcmp(argv[1], "stop"))
            result = complete(&s, true, NULL);
    }
out:
    sd_bus_flush_close_unref(s.bus);
    free(s.path);
    if (run) {
        if (result != ACTIVE) {
            (void)!write(3, "failed\n", 7);
            return 125;
        }
        /* Releasing the control lock and executing the provider both
         * require the runner to have published the exact invocation. */
        if (close(3) < 0 || !permission('A') || close(4) < 0)
            return 125;
#ifdef BIRD_DEVICE_NO_STICKS
        dpad_script(argv + 3);
#endif
        execvp(argv[3], argv + 3);
        perror(argv[3]);
        return 1;
    }
    return result;
}
