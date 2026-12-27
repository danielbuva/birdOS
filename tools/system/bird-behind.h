/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The menu first: a port, a PSP or a DS game that was left closes behind the menu
 * (docs/RETURN_PATH.md). Part of bird-scope. "Port" below means all, and RetroArch too.
 *
 * `bird-scope exit` asks the port, as always, and stays the only one who waits for it,
 * ends one that hangs and cleans up. Only the order changes. In the same moment the
 * compositor puts the menu's picture back, and the game's owner (bird-run.h) is let go, so
 * the supervisor starts the menu. RetroArch has no compositor: the panel is taken from it.
 *
 * From then on CLOSING stands for the port. What has to wait until no game is open looks
 * for content-runner-*.state and so waits for this one too: backups, the scraper, the
 * library scan, updates. Only the supervisor lets the menu come beside it, and the menu
 * waits with what would leave it (launcher/bird-closing.h).
 *
 * The owner holds a lock on the file for as long as it works. A free lock means that it
 * died: whoever needs the port gone takes over (`bird-scope closed`) and counts on from the
 * same request. The game's owner makes the file MENU_FIRST for a port, a PSP or DS game and one in
 * RetroArch (bird-run.h). Without it all of this is one name that isn't there. */
#include <linux/fb.h>
#include <linux/input.h>
#include <sys/ioctl.h>
#include <sys/syscall.h>

#define CLOSING BIRD_RUN "/content-runner-closing.state"
#ifndef GAIN_PROGRAM
#define GAIN_PROGRAM "/usr/bin/bird-gain"
#endif
#ifndef KIOSK_COMMANDS
#define KIOSK_COMMANDS "bird-kiosk-osd"
#endif
#ifndef PANEL
#define PANEL "/dev/fb0"
#endif
#define PANEL_KIND "panel\n" /* what MENU_FIRST says before the game's path, for RetroArch */
#define DRM_SET_MASTER _IO('d', 0x1e)
#define DRM_DROP_MASTER _IO('d', 0x1f)
enum { LEAVE_MS = 100, LET_GO_MS = 200, CLOSED_SECONDS = 27 };

/* What holds from the moment the menu may come. closing: the locked file. display:
 * RetroArch's own, as it has it open. path: its game. */
static struct {
    int closing, runner, log, kiosk, display;
    char id[33], path[4200];
    unsigned frames;
    unsigned long long worked;
} behind = { .closing = -1, .runner = -1, .log = -1, .kiosk = -1, .display = -1 };

static bool behind_menu(void)
{
    return behind.closing >= 0;
}

/* Asks the compositor to give the panel back, or how often the port drew since. */
static int kiosk_ask(void)
{
    struct sockaddr_un to = { .sun_family = AF_UNIX }, self = { .sun_family = AF_UNIX };
    memcpy(to.sun_path + 1, KIOSK_COMMANDS, sizeof(KIOSK_COMMANDS) - 1);
    socklen_t length = offsetof(struct sockaddr_un, sun_path) + sizeof(KIOSK_COMMANDS);
    int fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
    if (fd >= 0 && !bind(fd, (struct sockaddr *)&self, sizeof(sa_family_t)) &&
        sendto(fd, "LEAVE\n", 6, 0, (struct sockaddr *)&to, length) == 6)
        return fd;
    if (fd >= 0)
        close(fd);
    return -1;
}

/* "left PID PICTURES PATH". It closes fd. The path is the port's. */
static bool kiosk_answer(int fd, int ms, int *pid, unsigned *frames, char *path, size_t size)
{
    char text[4200];
    struct pollfd p = { .fd = fd, .events = POLLIN };
    int at = 0;
    if (fd < 0)
        return false;
    ssize_t n = poll(&p, 1, ms) == 1 ? recv(fd, text, sizeof(text) - 1, 0) : -1;
    close(fd);
    if (n <= 0 || text[n - 1] != '\n')
        return false;
    text[n - 1] = 0;
    if (sscanf(text, "left %d %u%n", pid, frames, &at) != 2 || text[at] != ' ')
        return false;
    return !path || snprintf(path, size, "%s", text + at + 1) < (int)size;
}

/* From here on the port hears no button. The kernel is told so for the files that it
 * has open itself, so it sees no error, and a pad it kept for itself is let go for
 * the menu. False with the old kind of controller file open: that one can't be made silent.
 * display: also where to put the display, if one of them has it open. */
static bool buttons_end(const char *procs, int *display)
{
    int pids[MEMBERS], n = members(procs, pids);
    bool quiet = n > 0;
    for (int i = 0; i < n; i++) {
        char path[64], link[64];
        snprintf(path, sizeof(path), "/proc/%d/fd", pids[i]);
        int process = pidfd_open(pids[i], 0);
        DIR *dir = opendir(path);
        struct dirent *e;
        while (dir && process >= 0 && (e = readdir(dir))) {
            ssize_t k = readlinkat(dirfd(dir), e->d_name, link, sizeof(link) - 1);
            if (k <= 0)
                continue;
            link[k] = 0;
            if (display && *display < 0 && !strcmp(link, DISPLAY_CARD))
                *display = (int)syscall(SYS_pidfd_getfd, process, atoi(e->d_name), 0);
            if (!strncmp(link, "/dev/input/js", 13))
                quiet = false;
            if (strncmp(link, "/dev/input/event", 16))
                continue;
            int copy = (int)syscall(SYS_pidfd_getfd, process, atoi(e->d_name), 0);
            /* No kind of event at all. The kernel takes whole longs only. */
            const uint64_t none = 0;
            struct input_mask mask = { .type = EV_SYN, .codes_size = sizeof(none),
                                       .codes_ptr = (uintptr_t)&none };
            if (copy < 0 || ioctl(copy, EVIOCSMASK, &mask))
                quiet = false;
            if (copy >= 0) {
                (void)ioctl(copy, EVIOCGRAB, 0); /* refused unless it had it */
                close(copy);
            }
        }
        if (dir)
            closedir(dir);
        if (process >= 0)
            close(process);
    }
    return quiet;
}

/* The owner in the record: alive, and this same program, which knows the signal. Any
 * other owner would be killed by it. */
static int runner_open(const char *token)
{
    unsigned long long start, now;
    char path[40], state;
    struct stat a, b;
    int pid;
    if (sscanf(token, "%*8[0-9a-f]-%d-%llu", &pid, &start) != 2)
        return -1;
    snprintf(path, sizeof(path), "/proc/%d/exe", pid);
    int fd = pidfd_open(pid, 0);
    if (fd >= 0 && start_ticks(pid, &state, &now) && now == start && state != 'Z' &&
        !stat(path, &a) && !stat("/proc/self/exe", &b) && a.st_dev == b.st_dev && a.st_ino == b.st_ino) {
        snprintf(path, sizeof(path), "/proc/%d/fd/1", pid);
        behind.log = open(path, O_RDWR | O_CLOEXEC | O_NOCTTY);
        return fd;
    }
    if (fd >= 0)
        close(fd);
    return -1;
}

/* Away from the menu's and the button program's groups: a restart of either must not
 * take this with it. */
static void own_group(int pid)
{
    char path[160], text[16];
    mkdir(CGROUP_SLICE, 0755);
    if (native_path("bird-closing.scope", NULL, path, sizeof(path)))
        mkdir(path, 0755);
    int fd = native_path("bird-closing.scope", "cgroup.procs", path, sizeof(path)) ?
             open(path, O_WRONLY | O_CLOEXEC) : -1;
    int n = snprintf(text, sizeof(text), "%d", pid);
    if (fd < 0 || write(fd, text, n) != n)
        puts("Bird closing game has no group");
    if (fd >= 0)
        close(fd);
}

/* One rename, never over another one's: at most one game closes. */
static int closing_publish(const struct lease *l, const char *path, unsigned long long asked)
{
    static const char fresh[] = CLOSING ".new";
    int fd = open(fresh, O_RDWR | O_CREAT | O_TRUNC | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (fd < 0)
        return -1;
    if (!flock(fd, LOCK_EX | LOCK_NB) &&
        dprintf(fd, "version=4\nstate=closing\nunit=%s\ninvocation_id=%s\nasked=%llu\npath=%s\n",
                l->unit, l->invocation, asked, path) > 0 &&
        !syscall(SYS_renameat2, AT_FDCWD, fresh, AT_FDCWD, CLOSING, 1 /* RENAME_NOREPLACE */))
        return fd;
    unlink(fresh);
    close(fd);
    return -1;
}

/* A copy of a game's own file of the display keeps the display open with it. */
static void display_close(void)
{
    if (behind.display >= 0)
        close(behind.display);
    behind.display = -1;
}

/* Before the request, for the exit chord only: what may still refuse. False: the menu
 * waits for the port. The buttons' program can't see an emulator that was mounted after it
 * started. What it leaves is written from here, so without everybody's view of the mounts
 * nothing comes first. */
static bool menu_first_ask(const struct scope *s, const struct lease *l)
{
    char procs[160];
    if (!l || load(MENU_FIRST, behind.path, sizeof(behind.path)) < 0 || present(CLOSING) || !native_procs(s, procs))
        return false;
    size_t kind = sizeof(PANEL_KIND) - 1, length = strlen(behind.path);
    bool panel = length > kind && !strncmp(behind.path, PANEL_KIND, kind);
    if (panel) {
        memmove(behind.path, behind.path + kind, length - kind + 1);
        behind.path[strcspn(behind.path, "\n")] = 0;
    }
    if (!common_view() || !buttons_end(procs, panel ? &behind.display : NULL) ||
        (behind.runner = runner_open(l->token)) < 0 || (panel ? behind.display : (behind.kiosk = kiosk_ask())) < 0) {
        display_close();
        return false;
    }
    if (!setenv("PULSE_SERVER", "unix:/run/0-runtime-dir/pulse/native", 0))
        spawn((char *const[]){ GAIN_PROGRAM, "silence", procs, NULL });
    return true;
}

/* The kernel's own picture is the menu's. It comes back in one step, with its own refresh rate
 * and without the layers that a game had over its picture. This waits for the panel, two
 * refreshes at most, and the menu starts meanwhile. */
static void panel_show(void)
{
    struct fb_var_screeninfo var;
    int fd = open(PANEL, O_RDWR | O_CLOEXEC), result = -1;
    if (fd >= 0 && !ioctl(fd, FBIOGET_VSCREENINFO, &var))
        /* Whoever opens the display for a look owns it until it says that it doesn't want to. */
        for (int i = 0; i < 20 && (result = ioctl(fd, FBIOPAN_DISPLAY, &var)) && errno == EBUSY; i++)
            usleep(500);
    if (result) {
        perror("Bird menu's picture");
        ioctl(behind.display, DRM_SET_MASTER); /* then the game puts it back as it ends */
    }
    if (fd >= 0)
        close(fd);
}

/* After it. True: the port is ours alone now, and the menu is on its way. */
static bool menu_first(const struct lease *l, unsigned long long asked)
{
    struct scope again = {0};
    struct lease now = {0};
    int kiosk = -1;
    bool panel = behind.display >= 0;
    /* RetroArch isn't asked for the panel: from here on the kernel refuses its pictures.
     * It goes on saving. */
    if (panel ? ioctl(behind.display, DRM_DROP_MASTER) != 0 :
                !kiosk_answer(behind.kiosk, LEAVE_MS, &kiosk, &behind.frames, behind.path, sizeof(behind.path))) {
        display_close();
        return false;
    }
    int lock = session_lock();
    bool ours = lock >= 0 && foreground(&again, &now) && !strcmp(now.unit, l->unit) &&
                !strcmp(now.invocation, l->invocation) &&
                (behind.closing = closing_publish(l, behind.path, asked)) >= 0;
    free(again.path);
    if (ours) {
        snprintf(behind.id, sizeof(behind.id), "%s", l->invocation);
        own_group(getpid());
        if (!panel)
            own_group(kiosk);
        unlink(RECORD);
    }
    if (lock >= 0)
        session_unlock(lock);
    if (ours && pidfd_send_signal(behind.runner, SIGUSR1, NULL, 0))
        puts("Bird owner of the game is gone");
    if (panel && ours) {
        panel_show();
    } else if (panel) {
        ioctl(behind.display, DRM_SET_MASTER);
        display_close();
    }
    return ours;
}

/* Since the last look: it used the processor for a twentieth of the time or more and
 * drew nothing. A port that packs its save looks like this, one that didn't hear the
 * request goes on with its pictures. */
static bool computes(const struct scope *s)
{
    char path[160], text[1024];
    unsigned long long used = 0;
    unsigned frames = behind.frames;
    int pid;
    if (behind.display >= 0) /* it says itself when it saves: saving() */
        return false;
    if (!native_path(s->name, "cpu.stat", path, sizeof(path)) || load(path, text, sizeof(text)) <= 0 ||
        sscanf(text, "usage_usec %llu", &used) != 1)
        return false;
    kiosk_answer(kiosk_ask(), 20, &pid, &frames, NULL, 0);
    bool busy = behind.worked && used - behind.worked >= SECOND / 80 && frames == behind.frames;
    behind.worked = used;
    behind.frames = frames;
    return busy;
}

/* A look at a port that closes behind the menu, a quarter second long. */
static int behind_look(struct scope *s, const char *procs)
{
    int fd = open(procs, O_RDONLY | O_CLOEXEC), result = ACTIVE;
    for (int i = 0; i < 12 && result == ACTIVE; i++) {
        int other = fd >= 0 ? drop_mapper(fd) : -1;
        if (other >= 0)
            close(other);
        result = wait_scope(s, SECOND / 48);
    }
    if (fd >= 0)
        close(fd);
    if (result == ACTIVE)
        buttons_end(procs, NULL); /* what a script started since */
    return result;
}

/* The compositor says who it is. Killed, it can't remove its files. */
static void kiosk_end(void)
{
    unsigned frames;
    int pid, lock;
    if (kiosk_answer(kiosk_ask(), 500, &pid, &frames, NULL, 0)) {
        struct pollfd p = { .fd = pidfd_open(pid, 0), .events = POLLIN };
        kill(pid, SIGTERM);
        if (p.fd < 0 || poll(&p, 1, 2000) != 1)
            kill(pid, SIGKILL);
        if (p.fd >= 0)
            close(p.fd);
    }
    /* The next one starts only once this is free. */
    if ((lock = open(KIOSK_LOCK, O_RDWR | O_CLOEXEC)) >= 0) {
        if (!flock(lock, LOCK_EX)) {
            unlink(KIOSK_READY);
            unlink(DISPLAY_SOCKET);
        }
        close(lock);
    }
}

/* What the owner of a game does after it, once the port has gone. */
static void behind_end(void)
{
    struct timespec t = {0};
    char claim[48];
    int out = dup(1);
    if (*behind.id) {
        if (behind.display < 0)
            kiosk_end();
        drop_claim(behind.id);
        /* The menu has been up all along, and the supervisor looks only after the next game. */
        snprintf(claim, sizeof(claim), "unsaved-%s", behind.id);
        if (refused_claim(claim))
            bird_notice("warning", 8000, "save-not-on-card");
    }
    if (behind.runner >= 0) {
        struct pollfd p = { .fd = behind.runner, .events = POLLIN };
        poll(&p, 1, 2000); /* it writes the same log */
    }
    /* sendfile() refuses a file that is open for appending. */
    if (behind.log >= 0 && lseek(behind.log, 0, SEEK_END) >= 0 && dup2(behind.log, 1) == 1) {
        clock_gettime(CLOCK_BOOTTIME, &t);
        printf("Bird game closed behind the menu uptime=%lld.%02ld\n", (long long)t.tv_sec, t.tv_nsec / 10000000);
        append_log();
        fflush(stdout);
        keep_latest(behind.log);
    }
    if (out >= 0) {
        dup2(out, 1);
        close(out);
    }
    unlink(CLOSING);
    /* The last one to let go of the display waits for a refresh. The next game doesn't. */
    display_close();
    start_saves(true);
}

/* Its owner died. The request was made, and its limits go on from then. */
static void take_over(int fd)
{
    static char text[4600];
    char unit[64], id[33];
    unsigned long long asked;
    struct scope s = {0};
    ssize_t n = pread(fd, text, sizeof(text) - 1, 0);
    text[n > 0 ? n : 0] = 0;
    behind.closing = fd;
    if (sscanf(text, "version=4 state=closing unit=%63s invocation_id=%32[0-9a-f] asked=%llu", unit, id, &asked) == 3 &&
        identity(&s, unit, id)) {
        printf("Bird closing game taken over scope=%s\n", unit);
        fflush(stdout);
        snprintf(behind.id, sizeof(behind.id), "%s", id);
        own_group(getpid());
        while (see_out(&s, asked, (int)((ticks_now() - asked) * 4 / sysconf(_SC_CLK_TCK))) == ACTIVE)
            asked = ticks_now(); /* killed, and only the card holds it */
        free(s.path);
    }
    behind_end();
}

/* 0 once no game closes behind the menu. Only "no such file" says so. 1: it is still
 * there after the time that a game may take. */
static int closed(void)
{
    int64_t end = now_us() + CLOSED_SECONDS * SECOND;
    for (;;) {
        struct stat st;
        int fd = open(CLOSING, O_RDWR | O_CLOEXEC | O_NOFOLLOW);
        if (fd < 0 && errno == ENOENT)
            return 0;
        /* The one before may have finished between the two. */
        if (fd >= 0 && !flock(fd, LOCK_EX | LOCK_NB) && !fstat(fd, &st) && st.st_nlink)
            take_over(fd);
        if (fd >= 0)
            close(fd);
        if (now_us() >= end)
            return 1;
        usleep(10000);
    }
}

/* A dead owner's game that somebody else already closes. */
static bool closes_behind(const char *prefix)
{
    char text[4600], line[80];
    snprintf(line, sizeof(line), "\nunit=%s", prefix);
    return load(CLOSING, text, sizeof(text)) > 0 && strstr(text, line);
}
