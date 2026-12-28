// SPDX-License-Identifier: GPL-2.0-or-later
/* Long jobs behind the menu: an update download, an app's own work
 * (docs/BACKGROUND_JOBS.md). Part of bird-scope. No daemon: it runs only while
 * a job can run.
 *
 *   bird-scope jobs run RELEASE [SECONDS]   do the jobs, after SECONDS
 *   bird-scope jobs stop                    end it, and wait until it has
 *   bird-scope jobs rest, again             the same for a page of the menu that takes
 *                                           the radio, and go on once it is left
 *
 * A game doesn't wait: the supervisor writes cgroup.kill and goes on. So
 * nothing here needs a goodbye. What is held is held through the kernel: the
 * Wi-Fi and stay-awake locks go when their processes do, and bird-phone's
 * keeper, outside our group, then turns the radio off. */

#define JOBS_DIR STORAGE "/.config/bird-jobs"
#define JOBS_STATUS BIRD_RUN "/jobs"
#define JOBS_AWAKE BIRD_RUN "/stay-awake-jobs" /* bird-standby.c */
#define JOBS_WIFI BIRD_RUN "/wifi-jobs"        /* bird-phone's folder */
#define JOBS_MAY BIRD_RUN "/jobs-may"          /* empty: stopped (supervisor.sh) */
#define JOBS_REST BIRD_RUN "/jobs-rest"        /* what stood in JOBS_MAY, while a page of the menu has the radio */
#define JOBS_WAITS BIRD_RUN "/update-waits"    /* wireless.py; Updates clears it */
#define JOBS_KEEPER "/sys/fs/cgroup/system.slice/bird-wifi.scope"
#ifndef JOBS_BATTERY
#define JOBS_BATTERY "/sys/class/power_supply/battery"
#endif
#ifndef JOBS_STALL
#define JOBS_STALL 60  /* seconds without a word: try later */
#endif
#define JOBS_MOST 16
#define JOBS_FAILS 3   /* in a row */
#define JOBS_STALLS 10 /* runs that brought nothing */
#define JOBS_LOW 15    /* percent of battery, unless charging */
#define BIRD_NOTICE_FILE BIRD_RUN "/menu-notice"
#if __has_include("bird-notice.h") /* the build adds the folder */
#include "bird-notice.h"
#else
#include "../../launcher/bird-notice.h"
#endif

struct job {
    char name[APP_ID + 8], arg[128];
    int fails, stalls;
    bool paused, tried;
    const char *state;
    int percent;
};

static struct job jobs[JOBS_MOST];
static int job_count;

static bool job_name(const char *name)
{
    if (!strcmp(name, "update"))
        return true;
    return !strncmp(name, "app-", 4) && app_id_ok(name + 4);
}

/* "ARG\nFAILS STALLS PAUSED\n". An app or a screen writes the first line only. */
static bool job_read(struct job *j)
{
    char path[200], text[256];
    snprintf(path, sizeof(path), JOBS_DIR "/%s", j->name);
    if (load(path, text, sizeof(text)) < 0)
        return false;
    char *end = strchr(text, '\n');
    int paused = 0;
    j->fails = j->stalls = 0;
    if (end) {
        *end++ = 0;
        if (sscanf(end, "%d %d %d", &j->fails, &j->stalls, &paused) < 1)
            j->fails = 0;
    }
    j->paused = paused != 0;
    snprintf(j->arg, sizeof(j->arg), "%.*s", (int)sizeof(j->arg) - 1, text);
    return true;
}

/* Never brings back a job that was cancelled meanwhile. */
static bool job_write(const struct job *j)
{
    char path[200], text[256];
    snprintf(path, sizeof(path), JOBS_DIR "/%s", j->name);
    if (access(path, F_OK))
        return false;
    snprintf(text, sizeof(text), "%s\n%d %d %d\n", j->arg, j->fails, j->stalls, j->paused);
    return store(path, text);
}

static void job_drop(const struct job *j)
{
    char path[200];
    snprintf(path, sizeof(path), JOBS_DIR "/%s", j->name);
    unlink(path);
}

/* New names join the list, the old ones keep what this run knows about them. */
static void jobs_scan(void)
{
    DIR *dir = opendir(JOBS_DIR);
    struct dirent *e;
    while (dir && job_count < JOBS_MOST && (e = readdir(dir))) {
        bool known = !job_name(e->d_name);
        for (int i = 0; !known && i < job_count; i++)
            known = !strcmp(jobs[i].name, e->d_name);
        if (known)
            continue;
        struct job *j = &jobs[job_count];
        memset(j, 0, sizeof(*j));
        snprintf(j->name, sizeof(j->name), "%.*s", (int)sizeof(j->name) - 1, e->d_name);
        if (!job_read(j))
            continue;
        j->state = j->paused ? "paused" : j->fails >= JOBS_FAILS ? "failed" : j->stalls >= JOBS_STALLS ? "stuck" : "queued";
        job_count++;
    }
    if (dir)
        closedir(dir);
}

static int64_t jobs_now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000LL + t.tv_nsec / 1000000;
}

/* The list, for the screen and the menu's mark. The menu already listens for
 * the battery's events, so one of those tells it to look. At most one every
 * five seconds while only a number moves. */
static void jobs_say(bool now)
{
    static int64_t said;
    char text[JOBS_MOST * 64] = "";
    size_t used = 0;
    if (!now && said && jobs_now() - said < 5000)
        return;
    said = jobs_now();
    for (int i = 0; i < job_count; i++)
        if (jobs[i].state)
            used += snprintf(text + used, sizeof(text) - used, "%s\t%s\t%d\n", jobs[i].name, jobs[i].state, jobs[i].percent);
    if (!store(JOBS_STATUS, text))
        return;
    int fd = open(JOBS_BATTERY "/uevent", O_WRONLY | O_CLOEXEC);
    if (fd >= 0) {
        (void)!write(fd, "change", 6);
        close(fd);
    }
}

static bool jobs_battery(void)
{
    char text[32];
    if (load(JOBS_BATTERY "/capacity", text, sizeof(text)) <= 0 || atoi(text) >= JOBS_LOW)
        return true;
    return load(JOBS_BATTERY "/status", text, sizeof(text)) > 0 && !strncmp(text, "Charging", 8);
}

/* Wi-Fi for as long as we live: bird-phone holds it while its input is open,
 * and that is our end of a pipe. Returns false if there is no connection. */
static bool jobs_online(void)
{
    static int hold = -1, out = -1;
    int to[2], from[2];
    char said[256];
    size_t used = 0;
    if (hold >= 0)
        return true;
    if (pipe2(to, O_CLOEXEC) || pipe2(from, O_CLOEXEC))
        return false;
    pid_t pid = fork();
    if (!pid) {
        /* The keeper it may start has to outlive us, to turn Wi-Fi off. */
        setenv("BIRD_PHONE_CGROUP", JOBS_KEEPER, 1);
        dup2(to[0], 0);
        dup2(from[1], 1);
        execl(APP_PHONE, APP_PHONE, "online", (char *)NULL);
        _exit(127);
    }
    close(to[0]);
    close(from[1]);
    struct pollfd wait = { .fd = from[0], .events = POLLIN };
    int64_t end = jobs_now() + 120000;
    while (pid > 0 && used < sizeof(said) - 1 && poll(&wait, 1, (int)(end - jobs_now() > 0 ? end - jobs_now() : 0)) > 0) {
        ssize_t n = read(from[0], said + used, sizeof(said) - 1 - used);
        if (n <= 0)
            break;
        said[used += n] = 0;
        if (strstr(said, "ready ")) {
            hold = to[1];
            out = from[0];
            fcntl(out, F_SETFL, O_NONBLOCK);
            /* Whoever follows, such as the same app opened again, finds it on. */
            int linger = open(JOBS_WIFI "/linger", O_WRONLY | O_CREAT | O_CLOEXEC, 0600);
            if (linger >= 0)
                close(linger);
            return true;
        }
    }
    close(to[1]);
    close(from[0]);
    return false;
}

/* A closed lid only darkens the screen while we run. Its own file, so that an
 * app's lock on stay-awake still works beside ours. */
static void jobs_awake(void)
{
    static int fd = -1;
    if (fd < 0 && (fd = open(JOBS_AWAKE, O_RDWR | O_CREAT | O_CLOEXEC, 0600)) >= 0)
        flock(fd, LOCK_EX | LOCK_NB);
}

/* The job's program, its standard output to us. */
static _Noreturn void job_exec(const struct job *j, const char *release, int out)
{
    static char list[APP_LIST_TEXT + 1];
    static struct package p;
    char line[600], script[300], *f[APP_FIELDS];
    const char *at = list;
    setpgid(0, 0);
    if (dup2(out, 1) < 0)
        _exit(1);
    if (!strcmp(j->name, "update")) {
        snprintf(script, sizeof(script), "%s/update/handheld.py", release);
        execl("/usr/bin/python3", "/usr/bin/python3", "-B", script, "fetch", j->arg, (char *)NULL);
        _exit(1);
    }
    /* Mounts of its own, gone with the job, so a game finds nothing left. */
    if (!app_list(list) || unshare(CLONE_NEWNS) || mount(NULL, "/", NULL, MS_REC | MS_PRIVATE, NULL))
        _exit(1);
    while (app_line(&at, "on", line, sizeof(line), f))
        if (f[4] && !strcmp(f[1], j->name + 4) && !strcmp(f[2], "job") && app_path_ok(f[4]) &&
            package_open(&p, f[1], NULL) == PACKAGE_READY && package_folders(&p))
            package_exec(&p, f[4], j->arg, NULL);
    _exit(66); /* the app is gone */
}

/* The percent in the last "progress DONE TOTAL" of what came. */
static void job_heard(struct job *j, char *text)
{
    for (char *line = strtok(text, "\n"); line; line = strtok(NULL, "\n")) {
        unsigned long long done, total;
        if (sscanf(line, "progress %llu %llu", &done, &total) == 2 && total && done <= total)
            j->percent = (int)(done * 100 / total);
    }
}

static void job_run(struct job *j, const char *release)
{
    int ends[2], status = 0;
    j->tried = true;
    /* Also the proof that the count can be kept: a full disk must not mean
     * the same job for ever. */
    if (!job_write(j) || pipe2(ends, O_CLOEXEC)) {
        j->state = "failed";
        return;
    }
    int before = j->percent;
    j->state = "running";
    jobs_say(true);
    pid_t pid = fork();
    if (!pid)
        job_exec(j, release, ends[1]);
    close(ends[1]);
    bool moved = false, stalled = false, low = false;
    int64_t checked = jobs_now();
    while (pid > 0) {
        struct pollfd wait = { .fd = ends[0], .events = POLLIN };
        int ready = poll(&wait, 1, JOBS_STALL * 1000);
        if (ready < 0 && errno == EINTR)
            continue;
        char text[512];
        ssize_t n = ready > 0 ? read(ends[0], text, sizeof(text) - 1) : 0;
        if (ready > 0 && n <= 0)
            break;
        if (!ready) {
            stalled = true;
            break;
        }
        text[n] = 0;
        int was = j->percent;
        job_heard(j, text);
        moved |= j->percent != was;
        if (j->percent != was)
            jobs_say(false);
        if (jobs_now() - checked >= 30000) {
            checked = jobs_now();
            if ((low = !jobs_battery()))
                break;
        }
    }
    close(ends[0]);
    if (pid > 0) {
        if (stalled || low)
            kill(-pid, SIGKILL);
        waitpid(pid, &status, 0);
        kill(-pid, SIGKILL);
    }
    int code = pid > 0 && WIFEXITED(status) ? WEXITSTATUS(status) : -1;
    if (low) {
        j->state = "battery";
        return;
    }
    char path[200];
    snprintf(path, sizeof(path), JOBS_DIR "/%s", j->name);
    if (access(path, F_OK)) { /* cancelled */
        j->state = NULL;
        return;
    }
    /* Said once until the handheld is switched off, and only for bytes that
     * came: the menu decides when, and whether (docs/MENU.md, Notifications). */
    if (!code && moved && !strcmp(j->name, "update"))
        bird_notice("notice", 3000, "download-finished");
    if (!code || code == 66) {
        job_drop(j);
        j->state = !code && !strcmp(j->name, "update") ? "ready" : NULL;
        j->percent = 100;
        return;
    }
    if (code == 65) { /* not now, and nothing is wrong: an update to finish first */
        j->state = "waiting";
        return;
    }
    if (stalled || code == 75) {
        j->stalls = moved || j->percent != before ? 0 : j->stalls + 1;
        j->state = j->stalls >= JOBS_STALLS ? "stuck" : "waiting";
    } else {
        j->fails++;
        j->state = j->fails >= JOBS_FAILS ? "failed" : "queued";
    }
    job_write(j);
}

/* One after the other. A job that didn't finish is not tried again until the
 * next run, so it never keeps the others waiting, and Wi-Fi goes off with us. */
static _Noreturn void jobs_work(const char *release)
{
    for (;;) {
        jobs_scan();
        struct job *next = NULL;
        for (int i = 0; !next && i < job_count; i++)
            if (!jobs[i].tried && jobs[i].state && !strcmp(jobs[i].state, "queued") && job_read(&jobs[i]) && !jobs[i].paused)
                next = &jobs[i];
        if (!next)
            break;
        /* Asked before Wi-Fi comes on: nothing for it to do. */
        if (!strcmp(next->name, "update") && !access(JOBS_WAITS, F_OK)) {
            next->state = "waiting";
            next->tried = true;
            continue;
        }
        if (!jobs_battery() || !jobs_online()) {
            const char *why = jobs_battery() ? "waiting" : "battery";
            for (int i = 0; i < job_count; i++)
                if (!jobs[i].tried && jobs[i].state && !strcmp(jobs[i].state, "queued"))
                    jobs[i].state = why;
            break;
        }
        job_run(next, release);
        jobs_say(true);
    }
    jobs_say(true);
    _exit(0);
}

static bool job_of(const char *id)
{
    char path[200];
    snprintf(path, sizeof(path), JOBS_DIR "/app-%s", id);
    return !access(path, F_OK);
}

/* The Wi-Fi and Multiplayer pages of the menu take the radio while the menu stays
 * (docs/MENU.md, Pages with a program behind them). The same as the supervisor's
 * jobs_stop before a screen, and its jobs_start behind the menu after it. */
#define JOBS_DELAY "5"
static int jobs_rest(void)
{
    char release[256];
    int fd;
    unlink(JOBS_REST);
    if (load(JOBS_MAY, release, sizeof(release)) <= 0)
        return 0;
    if ((fd = open(JOBS_REST, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600)) >= 0) {
        if (write(fd, release, strlen(release)) != (ssize_t)strlen(release))
            unlink(JOBS_REST);
        close(fd);
    }
    if ((fd = open(JOBS_MAY, O_WRONLY | O_TRUNC | O_CLOEXEC)) >= 0)
        close(fd);
    hook_stop("jobs");
    return 0;
}

/* The menu listens for as long as it is up (launcher/bird-level.h). */
static bool jobs_menu(void)
{
    static const char name[] = "\0bird-menu-level";
    struct sockaddr_un to = { .sun_family = AF_UNIX };
    int fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    memcpy(to.sun_path, name, sizeof(name) - 1);
    bool there = fd >= 0 && !connect(fd, (struct sockaddr *)&to,
                                     (socklen_t)(offsetof(struct sockaddr_un, sun_path) + sizeof(name) - 1));
    if (fd >= 0)
        close(fd);
    return there;
}

/* Nothing without a menu. A game's jobs_stop can come between the two files of
 * jobs_rest, and then the release still stands in JOBS_REST. */
static bool jobs_again(char *release, size_t size)
{
    release[0] = 0;
    bool rested = jobs_menu() && load(JOBS_REST, release, size) > 0;
    if (rested)
        rename(JOBS_REST, JOBS_MAY);
    release[strcspn(release, "\n")] = 0;
    return rested && *release;
}

static int jobs_command(int argc, char **argv)
{
    char release[256];
    char *again[] = { "bird-scope", "jobs", "run", release, JOBS_DELAY, NULL };
    if (argc == 3 && !strcmp(argv[2], "stop")) {
        hook_stop("jobs");
        return 0;
    }
    if (argc == 3 && !strcmp(argv[2], "rest"))
        return jobs_rest();
    if (argc == 3 && !strcmp(argv[2], "again")) {
        if (!jobs_again(release, sizeof(release)))
            return 0;
        argc = 5;
        argv = again;
    }
    if (argc < 4 || argc > 5 || strcmp(argv[2], "run"))
        return 2;
    jobs_scan();
    bool any = false;
    for (int i = 0; i < job_count; i++)
        any |= !strcmp(jobs[i].state, "queued");
    if (!any) {
        if (job_count || !access(JOBS_STATUS, F_OK)) /* also that a job was cancelled */
            jobs_say(true);
        return 0;
    }
    if (!hook_group("jobs"))
        return 0; /* it runs, and will see the new one */
    fflush(stdout);
    pid_t pid = fork();
    if (!pid) {
        hook_child("jobs", true);
        /* Whoever stops us says so first and then kills the group: from here
         * on one of the two reaches us. */
        struct stat may;
        if (argc == 5 && !stat(JOBS_MAY, &may) && !may.st_size)
            _exit(0);
        /* From here on: whoever starts a download shuts the lid at once. */
        jobs_awake();
        jobs_say(true); /* the menu's row and mark, before any wait */
        /* Behind a menu that has just come up. */
        sleep(argc == 5 ? (unsigned)atoi(argv[4]) : 0);
        jobs_work(argv[3]);
    }
    if (pid > 0)
        waitpid(pid, NULL, 0);
    hook_write("jobs", "cgroup.kill", "1");
    hook_remove("jobs");
    return 0;
}
