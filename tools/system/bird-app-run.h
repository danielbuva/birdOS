/* Starting installed apps and their hooks (docs/APPS.md). Part of bird-scope.
 *
 * An app runs like a game: one owner, one exact scope, the kiosk if it asked for
 * it, and the same exit chord, standby and crash recovery. The package is
 * mounted at its first start and stays until power-off or an update. As with
 * SYSTEM and the parts, its bytes were checked when it was added. */
#include "bird-app.h"
#if __has_include("../../launcher/bird-layout.h")
#include "../../launcher/bird-layout.h"
#else
#include "bird-layout.h" /* the build's copy of launcher/, -I/kit/launcher */
#endif
#include <sched.h>
#include <sys/resource.h>
#include <sys/syscall.h>

#define APP_CHANGED BIRD_RUN "/library-changed"
#define APP_OPEN BIRD_RUN "/app-open"
#ifndef APP_PHONE
#define APP_PHONE "/usr/bin/bird-phone"
#endif

struct package {
    struct app_package file;
    char id[APP_ID + 1], word[APP_ADDRESS + 1], name[20], dir[160], home[160], program[220];
    bool window, sound, wifi;
};

enum { PACKAGE_READY, PACKAGE_ABSENT, PACKAGE_DAMAGED, PACKAGE_PART, PACKAGE_UNFINISHED };

/* The row must exist; the caller still checks start, requirements and mount.
 * An existence query need not copy or split the rest of the package's rows. */
static bool package_row(const char *at, const char *word, char *line, size_t size, char *f[APP_FIELDS])
{
    int n;
    while ((n = app_line(&at, "row", line, size, f)))
        if (!strcmp(n == 4 ? f[3] : "", word))
            return true;
    return false;
}

/* Mount one installed app. word is NULL for a hook or a file, without a row. */
static int package_open(struct package *p, const char *id, const char *word)
{
    static char list[APP_LIST_TEXT + 1];
    char path[256], line[1200], *f[APP_FIELDS];
    unsigned long number = 0;
    uint64_t bytes = 0;
    const char *at;
    int n;
    snprintf(p->id, sizeof(p->id), "%s", id);
    snprintf(p->word, sizeof(p->word), "%s", word ? word : "");
    for (n = 0; id[n] && n < (int)sizeof(p->name) - 1; n++)
        p->name[n] = (char)toupper((unsigned char)id[n]);
    p->name[n] = 0;
    if (!app_id_ok(id) || !app_list(list) || !app_find(list, id, &number, &bytes))
        return PACKAGE_ABSENT;
    app_file(path, sizeof(path), id, number);
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0)
        return errno == ENOENT ? PACKAGE_ABSENT : PACKAGE_DAMAGED;
    int result = PACKAGE_DAMAGED;
    if (!app_read(fd, &p->file) || p->file.file_bytes != bytes ||
        !app_value(p->file.text, "id", line, sizeof(line)) || strcmp(line, id) ||
        !app_value(p->file.text, "number", line, sizeof(line)) || app_number(line) != number)
        goto out;
    if (app_value(p->file.text, "name", p->name, sizeof(p->name)))
        for (char *c = p->name; *c; c++)
            *c = (char)toupper((unsigned char)*c);
    if (word && !package_row(p->file.text, word, line, sizeof(line), f)) {
        result = PACKAGE_ABSENT;
        goto out;
    }
    at = p->file.text;
    if (app_line(&at, "start", line, sizeof(line), f) != 3 || !app_path_ok(f[2]))
        goto out;
    p->window = !strcmp(f[1], "window");
    snprintf(p->program, sizeof(p->program), "%s", f[2]);
    p->sound = p->wifi = false;
    for (at = p->file.text; (n = app_line(&at, "needs", line, sizeof(line), f)); ) {
        p->sound |= !strcmp(f[1], "sound");
        p->wifi |= !strcmp(f[1], "wifi");
        /* An app that uses the player when the card has it: the radio, the
         * decks, the scraper's film clips. It starts either way, and a build
         * without parts ignores the line. */
        if (!strcmp(f[1], "player"))
            part_ready("mpv");
        if (n == 3 && !strcmp(f[1], "part") && part_ready(f[2]) != PART_READY) {
            result = PACKAGE_PART;
            goto out;
        }
    }
    snprintf(p->home, sizeof(p->home), APP_HOMES "/%s", id);
    snprintf(p->dir, sizeof(p->dir), APP_MOUNTS "/%s-%lu", id, number);
    snprintf(path, sizeof(path), "%s/app.tsv", p->dir);
    if ((mkdir(APP_MOUNTS, 0755) && errno != EEXIST))
        goto out;
    /* A hook and a press can come together. */
    int lock = open(APP_MOUNTS "/.lock", O_RDWR | O_CREAT | O_CLOEXEC, 0600);
    if (lock >= 0 && !flock(lock, LOCK_EX) &&
        (!access(path, F_OK) || ((!mkdir(p->dir, 0755) || errno == EEXIST) && PART_MOUNT(fd, p->dir) &&
                                 !access(path, F_OK))))
        result = PACKAGE_READY;
    if (lock >= 0)
        close(lock);
out:
    close(fd);
    return result;
}

/* bird-scope menu ID: a theme's menu for after the start (docs/FRONTENDS.md).
 * Mounts the package and prints the program. Any other app is refused. Its look, if
 * it has one, goes where birdOS's own screens find it (apps/kit/bird-look.h). */
#ifndef BIRD_LOOK
#define BIRD_LOOK "/run/bird/look"
#endif
static bool package_menu(const struct package *p)
{
    char contract[8];
    return app_value(p->file.text, "menu", contract, sizeof(contract));
}

static int menu_program(const char *id)
{
    static struct package p;
    char look[sizeof(p.dir) + 8];
    unlink(BIRD_LOOK);
    if (package_open(&p, id, NULL) != PACKAGE_READY || !package_menu(&p))
        return 1;
    snprintf(look, sizeof(look), "%s/look", p.dir);
    if (!access(look, R_OK) && symlink(look, BIRD_LOOK))
        perror(BIRD_LOOK);
    return printf("%s/%s\n", p.dir, p.program) < 0 || fflush(stdout);
}

/* A file in Listen, Watch or Read that an installed app opens. Without such an
 * app this is one missing file or a short read. */
static char package_opener[APP_ID + 1];
static bool package_opens(const char *title)
{
    static char list[APP_LIST_TEXT + 1];
    char line[600], *f[APP_FIELDS];
    const char *at = list;
    if (!app_list(list))
        return false;
    while (app_line(&at, "opens", line, sizeof(line), f)) {
        size_t n = f[2] ? strlen(f[2]) : 0;
        if (n && app_id_ok(f[1]) && !strncmp(title, f[2], n) && title[n] == '/') {
            snprintf(package_opener, sizeof(package_opener), "%s", f[1]);
            return true;
        }
    }
    return false;
}

/* Its private folder, and those of the person it named. */
static bool package_folders(const struct package *p)
{
    char path[512], line[600], *f[APP_FIELDS];
    const char *at = p->file.text;
    if ((mkdir(APP_HOMES, 0700) && errno != EEXIST) || (mkdir(p->home, 0700) && errno != EEXIST))
        return false;
    snprintf(path, sizeof(path), APP_FILES "/%s", p->id);
    if (!folders(path))
        return false;
    while (app_line(&at, "folder", line, sizeof(line), f) == 2) {
        snprintf(path, sizeof(path), DATA "/%s%s", strncmp(f[1], "ROMS/", 5) ? "MEDIA/" : "", f[1]);
        if (!app_path_ok(f[1]) || !folders(path))
            return false;
    }
    return true;
}

/* The Vulkan add-on (apps/vulkan), when it says "use vulkan": ports find its driver,
 * loader and SDL before the system's, also after PortMaster's get_controls, which
 * goes by VK_DRIVER_FILES (portmaster-control.txt). No other app may do this to every
 * port. Without it this is one missing file or a short read. Shaders take seconds to
 * compile, so they are kept, in a folder that OpenGL ports don't use. */
#define VULKAN_ENV 3
static int package_vulkan(char env[VULKAN_ENV][256])
{
    static char list[APP_LIST_TEXT + 1];
    static struct package p;
    char line[600], *f[APP_FIELDS];
    const char *at = list;
    if (!app_list(list))
        return 0;
    while (app_line(&at, "use", line, sizeof(line), f))
        if (f[2] && !strcmp(f[1], "vulkan") && !strcmp(f[2], "vulkan")) {
            if (package_open(&p, "vulkan", NULL) != PACKAGE_READY || !package_folders(&p))
                return 0;
            snprintf(env[0], sizeof(*env), "LD_LIBRARY_PATH=%s/lib", p.dir);
            snprintf(env[1], sizeof(*env), "VK_DRIVER_FILES=%s/lib/driver.json", p.dir);
            snprintf(env[2], sizeof(*env), "PANVK_CACHE_DIR=%s/shaders", p.home);
            return VULKAN_ENV;
        }
    return 0;
}

/* Every group of big downloads needs one of its files. */
static bool package_whole(const struct package *p)
{
    char line[1200], other[1200], path[512], *f[APP_FIELDS], *g[APP_FIELDS];
    const char *at = p->file.text, *next;
    struct stat st;
    while (app_line(&at, "get", line, sizeof(line), f) == 7) {
        bool there = false;
        for (next = p->file.text; !there && app_line(&next, "get", other, sizeof(other), g) == 7; ) {
            snprintf(path, sizeof(path), APP_FILES "/%s/%s", p->id, g[3]);
            there = !strcmp(f[1], g[1]) && !stat(path, &st) && st.st_size == atoll(g[4]);
        }
        if (!there)
            return false;
    }
    return true;
}

static void package_say(const struct package *p, const char *title, const char *text)
{
    char line[64];
    snprintf(line, sizeof(line), title, p->name);
    printf("Bird app id=%s says=%s\n", p->id, line);
    fflush(stdout);
    pid_t pid = spawn((char *const[]){ PART_SCREEN, "--notice", line, (char *)text, NULL });
    if (pid > 0)
        waitpid(pid, NULL, 0);
}

/* The pad as SDL is to see it: A is the button that says yes in the person's layout
 * (bird-layout.h). b0 is printed B, b1 A, b2 Y, b3 X. */
static void pad_mapping(char *out, size_t size)
{
    static const int number[AT_COUNT] = { 1, 0, 3, 2 };     /* right, bottom, top, left */
    char record[LAYOUT_RECORD_BYTES];
    int fd = open(LAYOUT_CONTROLS_SETTING, O_RDONLY | O_CLOEXEC);
    ssize_t n = fd < 0 ? 0 : read(fd, record, sizeof(record));
    if (fd >= 0) close(fd);
    unsigned layout = layout_controls(record, n);
    if (!layout) {
        /* Legacy style never changed the SDL mapping. */
        char text[16];
        fd = open(LAYOUT_SETTING, O_RDONLY | O_CLOEXEC);
        n = fd < 0 ? 0 : read(fd, text, sizeof(text));
        if (fd >= 0) close(fd);
        layout = layout_named(text, n, "", 0);
    }
    snprintf(out, size,
             "SDL_GAMECONTROLLERCONFIG=190000004b480000df14000000010000,H700 Gamepad,platform:Linux,"
             "a:b%d,b:b%d,x:b%d,y:b%d,back:b8,start:b9,guide:b10,leftshoulder:b4,rightshoulder:b5,"
             "lefttrigger:b6,righttrigger:b7,leftstick:b11,rightstick:b12,dpup:b13,dpdown:b14,"
             "dpleft:b15,dpright:b16,leftx:a0,lefty:a1,rightx:a2,righty:a3,",
             number[layout_at(layout, DOES_A)], number[layout_at(layout, DOES_B)],
             number[layout_at(layout, DOES_X)], number[layout_at(layout, DOES_Y)]);
}

/* Replace this process with one program of the package. */
static _Noreturn void package_exec(const struct package *p, const char *program, const char *argument,
                                   const char *invocation)
{
    static const char *const own[] = { "HOME=", "PATH=" };
    static const char *const display[] = { "WAYLAND_DISPLAY=", "SDL_VIDEODRIVER=", "SWAYSOCK=" };
    const char *env[sizeof(profile) / sizeof(*profile) + 13];
    char extra[10][400], path[380];
    size_t n = 0, m = 0;
    for (size_t i = 0; i < sizeof(profile) / sizeof(*profile); i++) {
        bool skip = false;
        for (size_t j = 0; j < sizeof(own) / sizeof(*own); j++)
            skip |= !strncmp(profile[i], own[j], strlen(own[j]));
        for (size_t j = 0; !p->window && j < sizeof(display) / sizeof(*display); j++)
            skip |= !strncmp(profile[i], display[j], strlen(display[j]));
        if (!skip)
            env[n++] = profile[i];
    }
#define SET(...) (snprintf(extra[m], sizeof(*extra), __VA_ARGS__), env[n++] = extra[m++])
    SET("HOME=%s", p->home);
    SET("BIRD_HOME=%s", p->home);
    SET("BIRD_APP=%s", p->dir);
    SET("BIRD_FILES=" APP_FILES "/%s", p->id);
    SET("PATH=%s/bin:/usr/bin:/usr/sbin", p->dir);
    if (invocation)
        SET("INVOCATION_ID=%s", invocation);
    snprintf(path, sizeof(path), "%s/lib", p->dir);
    if (!access(path, F_OK))
        SET("LD_LIBRARY_PATH=%s", path);
#undef SET
    env[n++] = "BIRD_MEDIA=" DATA "/MEDIA";
    env[n++] = "BIRD_ROMS=" DATA "/ROMS";
    env[n++] = "BIRD_CHANGED=" APP_CHANGED;
    /* The pad by the person's layout, also when SDL finds no list of pads: its own guess
     * for this one swaps A with B and X with Y. Only for apps: a port may bring its own
     * list, which this would override. */
    char pad[400];
    pad_mapping(pad, sizeof(pad));
    env[n++] = pad;
    env[n] = NULL;
    snprintf(path, sizeof(path), "%s/%s", p->dir, program);
    umask(022);
    if (chdir(p->dir))
        _exit(125);
    execve(path, (char *const[]){ path, argument && *argument ? (char *)argument : NULL, NULL }, (char **)env);
    perror(path);
    _exit(127);
}

/* ---- hooks: what an installed app may do while nobody looks at it ---- */

/* A group of our own beside the content scopes. Everything a hook starts is in
 * it, so ending the group ends the hook. */
static void hook_path(char *path, size_t size, const char *name, const char *file)
{
    snprintf(path, size, CGROUP_SLICE "bird-hook-%s.scope%s%s", name, file ? "/" : "", file ? file : "");
}

static bool hook_write(const char *name, const char *file, const char *text)
{
    char path[200];
    hook_path(path, sizeof(path), name, file);
    int fd = open(path, O_WRONLY | O_CLOEXEC);
    bool ok = fd >= 0 && write(fd, text, strlen(text)) == (ssize_t)strlen(text);
    if (fd >= 0)
        close(fd);
    return ok;
}

static bool hook_running(const char *name)
{
    char path[200], text[128];
    hook_path(path, sizeof(path), name, "cgroup.events");
    return load(path, text, sizeof(text)) > 0 && strstr(text, "populated 1");
}

/* True for the one caller that may run it now. */
static bool hook_group(const char *name)
{
    char path[200];
    hook_path(path, sizeof(path), name, NULL);
    mkdir("/sys/fs/cgroup/system.slice", 0755);
    if (hook_running(name))
        return false;
    rmdir(path);
    return !mkdir(path, 0755);
}

static void hook_remove(const char *name)
{
    char path[200];
    hook_path(path, sizeof(path), name, NULL);
    for (int i = 0; i < 200 && rmdir(path) && errno == EBUSY; i++)
        usleep(5000);
}

/* SIGTERM, then SIGKILL after a second, two for a connection's program, which
 * may have to say goodbye. Returns when it is gone. */
static void hook_stop(const char *name)
{
    char path[200];
    int pid;
    if (hook_running(name)) {
        hook_path(path, sizeof(path), name, "cgroup.procs");
        FILE *f = fopen(path, "re");
        while (f && fscanf(f, "%d", &pid) == 1)
            kill(pid, SIGTERM);
        if (f)
            fclose(f);
        /* Often a press waits for this. */
        for (int i = 0; i < (strncmp(name, "wifi-", 5) ? 1000 : 2000) && hook_running(name); i++)
            usleep(1000);
        if (hook_running(name))
            hook_write(name, "cgroup.kill", "1");
        for (int i = 0; i < 200 && hook_running(name); i++)
            usleep(5000);
    }
    hook_remove(name);
}

static void hook_child(const char *name, bool idle)
{
    char pid[16];
    sigset_t none;
    snprintf(pid, sizeof(pid), "%d", getpid());
    if (!hook_write(name, "cgroup.procs", pid))
        _exit(125);
    sigemptyset(&none);
    sigprocmask(SIG_SETMASK, &none, NULL);
    int null = open("/dev/null", O_RDWR | O_CLOEXEC);
    if (null >= 0 && (dup2(null, 0) < 0 || dup2(null, 1) < 0 || dup2(null, 2) < 0))
        _exit(125);
    if (!idle)
        return;
    setpriority(PRIO_PROCESS, 0, 19);
    syscall(SYS_ioprio_set, 1, 0, 3 << 13); /* idle */
    sched_setscheduler(0, SCHED_IDLE, &(struct sched_param){ 0 });
}

/* Programs that stay. Each has a group of its own, and nobody waits for them.
 *   on ID waiting FILE PROGRAM   while HOME/FILE exists and the app itself
 *                                can't run. It sleeps on a kernel timer
 *   on ID wifi FILE PROGRAM      while HOME/FILE exists and Wi-Fi is on. What
 *                                the foreground sends goes through it, so it
 *                                isn't kept to idle time */
static void hook_stay(const char *event, const char *only)
{
    struct stat ours, first;
    /* Asked for by a program above, which has mounts of its own: this one outlives it. */
    if (!stat("/proc/self/ns/mnt", &ours) && !stat("/proc/1/ns/mnt", &first) && ours.st_ino != first.st_ino) {
        int fd = open("/proc/1/ns/mnt", O_RDONLY | O_CLOEXEC);
        if (fd < 0 || setns(fd, CLONE_NEWNS))
            return;
        close(fd);
    }
    char open_app[APP_ID + 2] = "";
    static char list[APP_LIST_TEXT + 1];
    static struct package p;
    char line[600], path[300], name[64], *f[APP_FIELDS];
    const char *at = list;
    if (!app_list(list))
        return;
    bool waiting = !strcmp(event, "waiting");
    if (!only && waiting)
        load(APP_OPEN, open_app, sizeof(open_app));
    while (app_line(&at, "on", line, sizeof(line), f)) {
        if (!f[4] || strcmp(f[2], event) || (only && strcmp(f[1], only)))
            continue;
        /* Open right now, so it needs no stand-in until standby says so. */
        if (!only && !strcmp(f[1], open_app))
            continue;
        snprintf(path, sizeof(path), APP_HOMES "/%s/%s", f[1], f[3]);
        snprintf(name, sizeof(name), "%s-%s", event, f[1]);
        if (!app_path_ok(f[3]) || access(path, F_OK) || !app_path_ok(f[4]) ||
            package_open(&p, f[1], NULL) != PACKAGE_READY || !package_folders(&p) || !hook_group(name))
            continue;
        fflush(stdout);
        pid_t pid = fork();
        if (!pid) {
            setsid();
            hook_child(name, waiting);
            package_exec(&p, f[4], NULL, NULL);
        }
        if (pid < 0)
            hook_remove(name);
    }
}

static void hook_waiting(const char *only)
{
    hook_stay("waiting", only);
}

/* Ends every group whose name begins like this. */
static void hook_stop_all(const char *prefix)
{
    DIR *dir = opendir(CGROUP_SLICE);
    struct dirent *e;
    char name[64];
    int length;
    while (dir && (e = readdir(dir)))
        if (!strncmp(e->d_name, "bird-hook-", 10) && !strncmp(e->d_name + 10, prefix, strlen(prefix)) &&
            (length = (int)strlen(e->d_name) - 16) > 0 && length < (int)sizeof(name)) {
            snprintf(name, sizeof(name), "%.*s", length, e->d_name + 10);
            hook_stop(name);
        }
    if (dir)
        closedir(dir);
}

static void hook_quiet(const char *id)
{
    char name[64];
    snprintf(name, sizeof(name), "waiting-%s", id);
    hook_stop(name);
}

/* The two events that may run without a file, with the flag "-": neither comes
 * from playing or starting, and the program looks for itself. */
static bool hook_unflagged(const char *event, const char *flag)
{
    return !strcmp(flag, "-") && (!strcmp(event, "fetch") || !strcmp(event, "ask"));
}

/* on ID EVENT FLAG PROGRAM, while the app keeps the file HOME/FLAG. Without it
 * the app isn't set up, and nothing of it is opened or mounted. Nor is an older
 * package's line without a flag. */
static bool hook_marked(char *const *f, const char *event)
{
    char path[300];
    if (strcmp(f[2], event) || !f[4] || !app_id_ok(f[1]) || !app_path_ok(f[3]) || !app_path_ok(f[4]))
        return false;
    snprintf(path, sizeof(path), APP_HOMES "/%s/%s", f[1], f[3]);
    return hook_unflagged(event, f[3]) || !access(path, F_OK);
}

/* One program after the other, each with its own limit. In the group, and with
 * mounts of its own: what it mounts goes with its last process, so the next game
 * and the menu after it find nothing left. Private: what others unmount meanwhile
 * stays here until this ends, a minute for each program at most. */
static _Noreturn void hook_programs(const char *event, const char *argument, int seconds)
{
    static char list[APP_LIST_TEXT + 1];
    static struct package p;
    char line[600], *f[APP_FIELDS];
    const char *at = list;
    if (!app_list(list) || unshare(CLONE_NEWNS) || mount(NULL, "/", NULL, MS_REC | MS_PRIVATE, NULL))
        _exit(0);
    while (app_line(&at, "on", line, sizeof(line), f)) {
        if (!hook_marked(f, event) || package_open(&p, f[1], NULL) != PACKAGE_READY || !package_folders(&p))
            continue;
        pid_t pid = fork();
        if (!pid) {
            setpgid(0, 0);
            package_exec(&p, f[4], argument, NULL);
        }
        int fd = pid > 0 ? pidfd_open(pid, 0) : -1;
        struct pollfd wait = { .fd = fd, .events = POLLIN };
        if (fd >= 0 && poll(&wait, 1, seconds * 1000) == 0) {
            kill(-pid, SIGTERM);
            if (poll(&wait, 1, 1000) == 0)
                kill(-pid, SIGKILL);
        }
        if (pid > 0) {
            waitpid(pid, NULL, 0);
            kill(-pid, SIGKILL);
        }
        if (fd >= 0)
            close(fd);
    }
    _exit(0);
}

/* bird-scope hook start|online|after-game [ADDRESS]|ask|waiting|wifi, or hook stop EVENT, where
 * the store says app-ID for the programs of one app that stay.
 * Without an installed app this opens one missing file, and without one that is
 * set up for the event it only looks for their flags. */
static int hook_done(pid_t beside, int result)
{
    if (beside > 0)
        waitpid(beside, NULL, 0);
    return result;
}

static int hook(const char *event, const char *argument)
{
    static char list[APP_LIST_TEXT + 1];
    static const struct { const char *name; int seconds; } known[] = {
        { "start", 10 }, { "online", 60 }, { "after-game", 60 }, { "ask", 90 }, { "fetch", 75 },
    };
    char line[600], *f[APP_FIELDS];
    const char *at = list;
    bool wanted = false;
    int seconds = 0;
    if (!strcmp(event, "stop")) {
        for (size_t i = 0; argument && i < sizeof(known) / sizeof(*known); i++)
            if (!strcmp(argument, known[i].name)) {
                hook_stop(argument);
                return 0;
            }
        if (argument && !strcmp(argument, "wifi")) {
            hook_stop_all("wifi-");
            return 0;
        }
        if (argument && !strncmp(argument, "app-", 4) && app_id_ok(argument + 4)) {
            char name[64];
            hook_quiet(argument + 4);
            snprintf(name, sizeof(name), "wifi-%s", argument + 4);
            hook_stop(name);
            return 0;
        }
        return 2;
    }
    if (!strcmp(event, "waiting") || !strcmp(event, "wifi")) {
        hook_stay(event, argument);
        return 0;
    }
    for (size_t i = 0; i < sizeof(known) / sizeof(*known); i++)
        if (!strcmp(event, known[i].name))
            seconds = known[i].seconds;
    if (!seconds)
        return 2;
    /* What fetches for itself on a new connection runs beside the online programs
     * in a group of its own, so that a game can end it and nothing else
     * (supervisor.sh art_stop). The connection waits for both. */
    pid_t beside = 0;
    if (!strcmp(event, "online")) {
        fflush(stdout);
        beside = fork();
        if (!beside)
            _exit(hook("fetch", NULL));
    }
    if (!app_list(list))
        return hook_done(beside, 0);
    if (!strcmp(event, "start"))
        hook_waiting(NULL);
    while (app_line(&at, "on", line, sizeof(line), f))
        wanted |= hook_marked(f, event);
    if (!wanted || !hook_group(event))
        return hook_done(beside, 0);
    fflush(stdout);
    pid_t pid = fork();
    if (!pid) {
        /* A question is on the screen while somebody waits for it. */
        hook_child(event, strcmp(event, "ask") != 0);
        hook_programs(event, argument, seconds);
    }
    int status = 0;
    if (pid > 0)
        waitpid(pid, &status, 0);
    hook_write(event, "cgroup.kill", "1");
    hook_remove(event);
    /* Ended from outside before all had their turn. */
    return hook_done(beside, WIFSIGNALED(status) ? 75 : 0);
}

/* Standby froze or is about to release the foreground. If that is an app with
 * a waiting program, the program runs exactly while the app can't. For a
 * game this is one failed open. */
static void hook_paused(bool paused)
{
    char id[APP_ID + 2];
    if (load(APP_OPEN, id, sizeof(id)) <= 0 || !app_id_ok(id))
        return;
    if (paused)
        hook_waiting(id);
    else
        hook_quiet(id);
}

#include "bird-jobs.h"
