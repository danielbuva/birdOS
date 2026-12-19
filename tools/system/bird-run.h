/* One RetroArch game on the panel, from the launch request to the menu.
 *
 * run-content.sh starts every kind of content. A RetroArch game needs little
 * of it: no compositor, network, port or extraction, and settings that are
 * already in place on almost every launch. This owner does that one job in
 * one process. It declines whatever it does not recognize before it changes
 * anything the script reads, and the script then handles the launch.
 *
 * The script needs a second service to clean up after its own crash. Here
 * the supervisor does that. The game cannot exec until its scope is on
 * record, so a crashed owner leaves either nothing or one exact scope. */
#include <ctype.h>
#include <dirent.h>
#include <sys/inotify.h>
#include <sys/sendfile.h>
#include <sys/signalfd.h>
#include <sys/wait.h>

#define DECLINED 75
#define DATA "/storage/bird-data"
#define STATE_DIR DATA "/Bird/state"
#define LOGS DATA "/Bird/log"
#define RECORD BIRD_RUN "/content-session.pid"
#define OSD BIRD_RUN "/osd-target"
#define SAVE_PROFILE STATE_DIR "/save-profile"
#define PROFILES "/storage/.config/profile.d"
#define RA_CONFIG "/storage/.config/retroarch/retroarch.cfg"
#define ROMS "/storage/roms/"
#define PROVIDERS "/usr/lib/libretro/"
#define EXEC_LOG "/var/log/exec.log"

static const struct tuple { const char *folder, *platform, *core, *program; } tuples[] = {
#include "content-tuples.h"
};

/* What /etc/profile exports on this device, without the emulated-PC and
 * build labels that a native frontend never reads. check-run.py compares. */
static const char *const profile[] = {
    "HOME=/storage", "PATH=/usr/bin:/usr/sbin", "XDG_RUNTIME_DIR=/var/run/0-runtime-dir",
    "TERM=linux", "LANG=C.UTF-8", "USER=root",
    "WAYLAND_DISPLAY=wayland-1", "SWAYSOCK=/var/run/0-runtime-dir/sway-ipc.0.sock",
    "SDL_VIDEODRIVER=wayland", "SDL_AUDIODRIVER=pulseaudio",
    "SDL_GAMECONTROLLERCONFIG_FILE=/storage/.config/SDL-GameControllerDB/gamecontrollerdb.txt",
    "XKB_CONFIG_ROOT=/usr/share/X11/xkb",
    "WLR_DRM_DEVICES=/dev/dri/card1", "WLR_BACKENDS=drm,libinput", "WLR_CON=DSI-1",
    "QUIRK_DEVICE=Anbernic RG34XX-SP", "HW_DEVICE=H700", "UI_SERVICE=essway.service",
    "DEVICE_TURBO_MODE=true", "DEVICE_HAS_FAN=false", "DEVICE_HAS_DUAL_SCREEN=false",
    "DEVICE_LED_CONTROL=true", "DEVICE_LED_BRIGHTNESS=false", "DEVICE_LED_CHARGING=false",
    "DEVICE_GPU_OVERCLOCK=true", "DEVICE_FUNC_KEYA_MODIFIER=BTN_MODE",
    "DEVICE_FUNC_KEYB_MODIFIER=BTN_START",
    "DEVICE_TEMP_SENSOR=/sys/devices/virtual/thermal/thermal_zone2/temp",
};
/* The files behind it. Any other file is the owner's own addition. */
static const char *const profile_files[] = {
    "001-device_config", "002-turbo-mode_config", "010-governors", "010-led_control",
    "020-fan_control", "050-modifiers", "080-dual_screen_mode", "090-ui_service",
    "091-ui_shader", "095-sway", "098-controller", "999-export",
};

struct game {
    const struct tuple *tuple;
    char name[512], path[4096], provider[130];
    char saves[4096], states[4096];
    char boot[37], token[40], unit[64], lease[96], log[128];
    int kind, signals;
};

static void stage(const char *name)
{
    struct timespec t = {0};
    clock_gettime(CLOCK_BOOTTIME, &t);
    printf("Bird content stage=%s uptime=%lld.%02ld\n", name, (long long)t.tv_sec,
           t.tv_nsec / 10000000);
    fflush(stdout);
}

/* A whole small file as text. Refuse a larger one or an embedded NUL. */
static ssize_t load(const char *path, char *text, size_t size)
{
    size_t used = 0;
    ssize_t n = -1;
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0)
        return -1;
    while (used < size && (n = read(fd, text + used, size - used)) > 0)
        used += n;
    close(fd);
    if (n || used == size || memchr(text, 0, used))
        return -1;
    text[used] = 0;
    return used;
}

static bool store(const char *path, const char *text)
{
    char tmp[160];
    size_t n = strlen(text);
    snprintf(tmp, sizeof(tmp), "%s.tmp.%d", path, getpid());
    int fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (fd < 0)
        return false;
    bool ok = write(fd, text, n) == (ssize_t)n;
    if (!close(fd) && ok && !rename(tmp, path))
        return true;
    unlink(tmp);
    return false;
}

static bool present(const char *path)
{
    struct stat st;
    return !lstat(path, &st);
}

static bool filled(const char *path)
{
    struct stat st;
    return !stat(path, &st) && S_ISREG(st.st_mode) && st.st_size;
}

static bool start_ticks(int pid, char *state, unsigned long long *start)
{
    char path[32], text[1024], *tail;
    snprintf(path, sizeof(path), "/proc/%d/stat", pid);
    return load(path, text, sizeof(text)) > 0 && (tail = strrchr(text, ')')) &&
           sscanf(tail, ") %c %*d %*d %*d %*d %*d %*u %*u %*u %*u %*u %*u %*u %*d %*d "
                        "%*d %*d %*d %*d %llu", state, start) == 2;
}

/* Same record and limits as load_launch_request. */
static bool requested(struct game *g, const char *request)
{
    char text[8192], *line[5], *p = text;
    if (load(request, text, sizeof(text)) <= 0)
        return false;
    for (int i = 0; i < 4; i++) {
        line[i] = p;
        if (!(p = strchr(p, '\n')))
            return false;
        *p++ = 0;
    }
    if (*p || strlen(line[0]) != 1 || !strchr("1245", *line[0]) ||
        strlen(line[2]) >= sizeof(g->name) || strlen(line[3]) >= sizeof(g->path))
        return false;
    g->kind = *line[0] - '0';
    strcpy(g->name, line[2]);
    strcpy(g->path, line[3]);
    const char *title = g->path + sizeof(ROMS) - 1;
    if (strncmp(g->path, ROMS, sizeof(ROMS) - 1) || strpbrk(title, "\"\\"))
        return false;
    for (const char *c = title; *c; c++)
        if ((unsigned char)*c < 32 || *c == 127)
            return false;
    /* No empty, "." or ".." component. */
    for (const char *c = title; ; c = strchr(c, '/') + 1) {
        size_t n = strcspn(c, "/");
        if (!n || (n == 1 && *c == '.') || (n == 2 && !strncmp(c, "..", 2)))
            return false;
        if (!c[n])
            break;
    }
    size_t n = strcspn(title, "/"), length = strlen(title);
    if (!title[n] || (length > 3 && !strcmp(title + length - 3, ".sh")))
        return false;
    for (size_t i = 0; i < sizeof(tuples) / sizeof(*tuples); i++)
        if (strlen(tuples[i].folder) == n && !strncmp(tuples[i].folder, title, n))
            g->tuple = &tuples[i];
    return g->tuple;
}

/* Only a managed save profile with a reviewed core identity comes here. */
static bool provider(struct game *g)
{
    char path[256], text[256];
    const char *core = g->tuple->core, *title = g->path + sizeof(ROMS) - 1;
    const char *const states[] = { "/var/run/0-runtime-dir/sway-ipc.0.sock",
        BIRD_RUN "/kiosk-ready", BIRD_RUN "/sway-owner", "/storage/roms/bezels",
        DATA "/Bird/dev/retroarch-sway" };
    for (size_t i = 0; i < sizeof(states) / sizeof(*states); i++)
        if (present(states[i]))
            return false;
    /* fMSX copies its BIOS set first. */
    if (!strcmp(core, "fmsx") ||
        (!strcmp(core, "gambatte") && !filled("/storage/.config/retroarch/config/Gambatte/Gambatte.opt")))
        return false;
    if (load(SAVE_PROFILE, text, sizeof(text)) < 0 || strcmp(text, "bird-saves-v1\n"))
        return false;
    snprintf(path, sizeof(path), PROVIDERS "%s_libretro.so", core);
    if (!filled(path))
        return false;
    snprintf(path, sizeof(path), PROVIDERS "%s_libretro.info", core);
    if (!filled(path))
        return false;
    snprintf(path, sizeof(path), "/usr/lib/bird/core-id/%s", core);
    if (load(path, text, sizeof(text)) != 130 || text[129] != '\n')
        return false;
    memcpy(g->provider, text, 129);
    if (strspn(g->provider, "0123456789abcdef") != 64 ||
        g->provider[64] != '_' || strspn(g->provider + 65, "0123456789abcdef") != 64)
        return false;
    return (size_t)snprintf(g->saves, sizeof(g->saves), DATA "/Saves/%s_p1_%s/%s",
                            core, g->provider, title) < 1024 &&
           (size_t)snprintf(g->states, sizeof(g->states), DATA "/States/%s_p1_%s/%s",
                            core, g->provider, title) < 1024;
}

static bool contract(const char *name, const char *revision)
{
    char text[128], expected[80], *p;
    if (load(name, text, sizeof(text)) < 0)
        return false;
    int n = snprintf(expected, sizeof(expected), "contract_revision=%s\npublished_uptime=", revision);
    if (strncmp(text, expected, n))
        return false;
    p = text + n;
    n = strspn(p, "0123456789");
    if (!n || p[n] != '.')
        return false;
    p += n + 1;
    n = strspn(p, "0123456789");
    return n && !strcmp(p + n, "\n");
}

static bool contracts(void)
{
    return contract(BIRD_RUN "/profile-contract-ready", "bird-profiles-v1") ||
           contract(BIRD_RUN "/application-contract-ready", "bird-application-v1");
}

static int interrupted(const struct game *g, int timeout)
{
    struct signalfd_siginfo info;
    struct pollfd p = { .fd = g->signals, .events = POLLIN };
    if (poll(&p, 1, timeout) == 1 && read(g->signals, &info, sizeof(info)) == sizeof(info))
        return 128 + info.ssi_signo;
    return 0;
}

/* A game chosen in the early menu arrives before the profile writers finish.
 * Ask for that job and sleep until a contract file is renamed into place. */
static int wait_contract(struct game *g, struct scope *s)
{
    char event[4096];
    int result = 0;
    if (contracts())
        return 0;
    int fd = inotify_init1(IN_CLOEXEC | IN_NONBLOCK);
    if (fd < 0 || inotify_add_watch(fd, BIRD_RUN, IN_MOVED_TO | IN_CLOSE_WRITE) < 0 ||
        sd_bus_call_method(s->bus, SERVICE, ROOT, MANAGER, "StartUnit", NULL, NULL, "ss",
                           "rocknix-autostart.service", "replace") < 0)
        result = DECLINED;
    int64_t end = now_us() + 30 * SECOND, now;
    while (!result && !contracts()) {
        struct pollfd p[] = { { .fd = fd, .events = POLLIN }, { .fd = g->signals, .events = POLLIN } };
        if ((now = now_us()) < 0 || now >= end)
            result = 1;
        else if (poll(p, 2, (end - now) / 1000 + 1) < 0)
            result = DECLINED;
        else if (p[1].revents)
            result = interrupted(g, 0);
        else
            while (read(fd, event, sizeof(event)) > 0)
                ;
    }
    if (fd >= 0)
        close(fd);
    return result;
}

/* The script repairs these four keys and copies the settings for a player's
 * own binds, layered files or save-on-exit. Leave both to it. */
static bool settings_ready(void)
{
    static char text[1 << 20];
    static const char *const exact[] = {
        "video_fullscreen_x = \"0\"", "video_fullscreen_y = \"0\"",
        "network_cmd_enable = \"true\"", "network_cmd_port = \"55355\"",
        "config_save_on_exit = \"false\"",
    };
    unsigned seen = 0;
    if (load(RA_CONFIG, text, sizeof(text)) < 0 || strstr(text, "#include") ||
        strstr(text, "#reference"))
        return false;
    for (char *line = strtok(text, "\n"); line; line = strtok(NULL, "\n")) {
        const char *key = line + strspn(line, " \t");
        for (unsigned i = 0; i < 5; i++)
            if (!strcmp(line, exact[i])) {
                if (i == 4 && seen & 16)
                    return false;
                seen |= 1 << i;
                key = "";
            }
        if (!strncmp(key, "config_save_on_exit", 19) ||
            (!strncmp(key, "input_player", 12) && isdigit((unsigned char)key[12])))
            return false;
    }
    if (seen != 31)
        return false;
    DIR *dir = opendir(PROFILES);
    struct dirent *e;
    bool known = dir;
    while (known && (e = readdir(dir))) {
        known = *e->d_name == '.';  /* the shell's glob skips these */
        for (size_t i = 0; !known && i < sizeof(profile_files) / sizeof(*profile_files); i++)
            known = !strcmp(e->d_name, profile_files[i]);
    }
    if (dir)
        closedir(dir);
    return known;
}

/* Being on the bus proves D-Bus. Start whichever audio service is missing
 * and let each finished job prompt another look at the real state. */
static bool audio_ready(struct scope *s)
{
    static const char *const units[] = { "pipewire.service", "wireplumber.service",
                                         "pipewire-pulse.service" };
    int64_t end = now_us() + 3 * SECOND;
    bool asked = false;
    for (;;) {
        bool ready = true;
        for (int i = 0; i < 3; i++) {
            char *path = NULL, *state = NULL;
            bool known = sd_bus_path_encode(ROOT "/unit", units[i], &path) >= 0 &&
                         sd_bus_get_property_string(s->bus, SERVICE, path, UNIT, "ActiveState",
                                                    NULL, &state) >= 0;
            bool active = known && (!strcmp(state, "active") || !strcmp(state, "reloading"));
            bool failed = !known || (asked && !strcmp(state, "failed"));
            free(state);
            free(path);
            if (failed)
                return false;
            ready &= active;
        }
        if (ready)
            return true;
        if (!asked) {
            s->any = asked = true;
            if (!subscribe(s, "JobRemoved"))
                return false;
            for (int i = 0; i < 3; i++)
                if (sd_bus_call_method(s->bus, SERVICE, ROOT, MANAGER, "StartUnit", NULL, NULL,
                                       "ss", units[i], "replace") < 0)
                    return false;
            continue;
        }
        if (now_us() >= end || !wait_change(s, end))
            return false;
    }
}

/* No link may lead a managed save into another provider's folder. */
static bool folders(char *path)
{
    struct stat st;
    for (char *p = path + sizeof(DATA); ; p++) {
        char end = *p;
        if (end && end != '/')
            continue;
        *p = 0;
        bool ok = (!mkdir(path, 0755) || errno == EEXIST) && !lstat(path, &st) && S_ISDIR(st.st_mode);
        *p = end;
        if (!ok || !end)
            return ok;
    }
}

static int session_lock(void)
{
    int fd = open(BIRD_RUN "/content-session.lock", O_RDWR | O_CREAT | O_CLOEXEC, 0644);
    if (fd >= 0 && !flock(fd, LOCK_EX))
        return fd;
    if (fd >= 0)
        close(fd);
    return -1;
}

static void session_unlock(int fd)
{
    /* The gated child still holds a copy of this description. */
    flock(fd, LOCK_UN);
    close(fd);
}

static pid_t spawn(char *const args[])
{
    fflush(stdout);
    pid_t pid = fork();
    if (!pid) {
        sigset_t none;
        sigemptyset(&none);
        sigprocmask(SIG_SETMASK, &none, NULL);
        execv(args[0], args);
        _exit(127);
    }
    return pid;
}

/* Use the same client as the exit control, with its save grace, its
 * standby lock and its proof of absence. Uncertainty is never an exit. */
static void stop_scope(const char *unit, const char *id)
{
    char *const args[] = { "/proc/self/exe", "stop", (char *)unit, (char *)id, NULL };
    for (;;) {
        int status = 0;
        pid_t pid = spawn(args);
        if (pid > 0 && waitpid(pid, &status, 0) == pid && WIFEXITED(status) &&
            WEXITSTATUS(status) == GONE)
            return;
        usleep(250000);
    }
}

static void forget(const char *unit)
{
    char text[512], line[80];
    int lock;
    while ((lock = session_lock()) < 0)
        usleep(250000);
    snprintf(line, sizeof(line), "\nunit=%s\n", unit);
    if (load(RECORD, text, sizeof(text)) > 0 && strstr(text, line))
        while (unlink(RECORD) && errno != ENOENT)
            usleep(250000);
    session_unlock(lock);
}

/* The kernel knows when the last process has left, including one that
 * outlived RetroArch. The open file stays bound to this exact group. */
static int wait_empty(const struct game *g, int events)
{
    char text[128];
    for (;;) {
        ssize_t n = pread(events, text, sizeof(text) - 1, 0);
        if (n < 0 && errno == ENODEV)
            return 0;
        if (n > 0) {
            text[n] = 0;
            if (strstr(text, "populated 0"))
                return 0;
        }
        struct pollfd p[] = { { .fd = events, .events = POLLPRI }, { .fd = g->signals, .events = POLLIN } };
        if (n <= 0)
            p[0].fd = -1;
        poll(p, 2, 250);
        if (p[1].revents)
            return interrupted(g, 0);
    }
}

static int group_events(const char *unit)
{
    struct stat st;
    char link[32], path[128];
    int fd = freezer(unit, &st);
    if (fd < 0)
        return -1;
    snprintf(link, sizeof(link), "/proc/self/fd/%d", fd);
    ssize_t n = readlink(link, path, sizeof(path) - 1);
    close(fd);
    if (n <= 0)
        return -1;
    path[n] = 0;
    char *name = strrchr(path, '/');
    if (!name || name + sizeof("/cgroup.events") > path + sizeof(path))
        return -1;
    strcpy(name, "/cgroup.events");
    return open(path, O_RDONLY | O_CLOEXEC);
}

static void child(struct game *g, int gate)
{
    const size_t fixed = sizeof(profile) / sizeof(*profile);
    const char *env[sizeof(profile) / sizeof(*profile) + 9];
    char id[33], program[64], extra[7][4200];
    size_t used = 0;
    for (ssize_t n; used < sizeof(id); used += n)
        if ((n = read(gate, id + used, sizeof(id) - used)) <= 0)
            _exit(125);
    if (id[32] != 'A')
        _exit(125);
    id[32] = 0;
    snprintf(extra[0], sizeof(*extra), "INVOCATION_ID=%s", id);
    snprintf(extra[1], sizeof(*extra), "BIRD_PROVIDER_ID=%s", g->provider);
    snprintf(extra[2], sizeof(*extra), "BIRD_PROVIDER_DIR=/usr/lib/libretro");
    snprintf(extra[3], sizeof(*extra), "BIRD_PROVIDER_CORE=%s", g->tuple->core);
    snprintf(extra[4], sizeof(*extra), "BIRD_PROVIDER_SAVES=%s", g->saves);
    snprintf(extra[5], sizeof(*extra), "BIRD_PROVIDER_STATES=%s", g->states);
    snprintf(extra[6], sizeof(*extra), "LIBRETRO_DIRECTORY=/usr/lib/libretro");
    memcpy(env, profile, sizeof(profile));
    for (int i = 0; i < 7; i++)
        env[fixed + i] = extra[i];
    /* Mesa parses 64 KB of per-application workarounds several times while
     * a context starts. None of them names this frontend. */
    env[fixed + 7] = "DRIRC_CONFIGDIR=/dev/null";
    env[fixed + 8] = NULL;
    snprintf(program, sizeof(program), "/usr/bin/%s", g->tuple->program);
    char *const args[] = { program, "--bird-session", (char *)g->tuple->platform,
        (char *)g->tuple->core, g->path, g->saves, g->states, NULL };
    sigset_t none;
    sigemptyset(&none);
    sigprocmask(SIG_SETMASK, &none, NULL);
    execve(program, args, (char **)env);
    perror(program);
    _exit(127);
}

static void append_log(void)
{
    struct stat st;
    int fd = open(EXEC_LOG, O_RDONLY | O_CLOEXEC);
    if (fd < 0)
        return;
    if (!fstat(fd, &st) && st.st_size) {
        off_t at = st.st_size > 262144 ? st.st_size - 262144 : 0;
        puts("--- ROCKNIX application log (private raw, last 256 KiB) ---");
        fflush(stdout);
        while (at < st.st_size && sendfile(1, fd, &at, st.st_size - at) > 0)
            ;
        puts("--- end ROCKNIX application log ---");
    }
    close(fd);
}

static int play(struct game *g, struct scope *s)
{
    char hex[SD_ID128_STRING_MAX], *group = NULL, text[512];
    int gate[2], status, result = 1, events = -1, pid_fd = -1;
    int lock = session_lock();
    if (lock < 0)
        return 1;
    if (pipe2(gate, O_CLOEXEC)) {
        session_unlock(lock);
        return 1;
    }
    fflush(stdout);
    pid_t pid = fork();
    if (!pid) {
        close(gate[1]);
        child(g, gate[0]);
    }
    close(gate[0]);
    s->name = g->unit;
    s->any = s->notified = false;
    bool ready = pid > 0 && (pid_fd = pidfd_open(pid, 0)) >= 0 &&
                 enclose(s, pid_fd, hex, &group) == ACTIVE &&
                 (events = group_events(g->unit)) >= 0;
    if (ready) {
        snprintf(text, sizeof(text), "version=2\nboundary=systemd-scope\nstate=active\n"
                 "session_token=%s\nboot_id=%s\nunit=%s\ninvocation_id=%s\ncontrol_group=%s\n",
                 g->token, g->boot, g->unit, hex, group);
        ready = store(RECORD, text);
    }
    session_unlock(lock);
    /* The manager would otherwise queue its signals here all game long. */
    s->bus = sd_bus_flush_close_unref(s->bus);
    if (ready) {
        memcpy(text, hex, 32);
        text[32] = 'A';
        ready = write(gate[1], text, 33) == 33;
    }
    close(gate[1]);
    if (!ready) {
        printf("Bird content boundary unavailable unit=%s\n", g->unit);
        if (pid > 0)
            waitpid(pid, &status, 0);
        goto out;
    }
    printf("Bird managed application scope=%s invocation=%s\n", g->unit, hex);
    /* Clear a persisted mute and reapply the saved volume. RetroArch opens
     * audio later than this takes, and a failure never refuses a game. */
    spawn((char *const[]){ "/usr/bin/timeout", "--signal=TERM", "--kill-after=1s", "3s",
                           "/flash/bird/bird-volume.sh", "restore", NULL });
    struct pollfd p[] = { { .fd = pid_fd, .events = POLLIN }, { .fd = g->signals, .events = POLLIN } };
    while (poll(p, 2, -1) < 0 && errno == EINTR)
        ;
    int stopped = p[1].revents ? interrupted(g, 0) : 0;
    if (stopped)
        stop_scope(g->unit, hex);
    result = waitpid(pid, &status, 0) != pid ? 1 :
             WIFSIGNALED(status) ? 128 + WTERMSIG(status) : WEXITSTATUS(status);
    if (result > 128 && result <= 192) {
        snprintf(text, sizeof(text), result == 143 ? "sigterm" : result == 137 ? "sigkill" :
                 "signal-%d", result - 128);
    } else {
        snprintf(text, sizeof(text), result ? "exit-%d" : "success", result);
    }
    struct timespec t = {0};
    clock_gettime(CLOCK_BOOTTIME, &t);
    printf("Bird managed scope return status=%d class=%s uptime=%lld.%02ld\n", result, text,
           (long long)t.tv_sec, t.tv_nsec / 10000000);
    if (!stopped && (stopped = wait_empty(g, events)))
        stop_scope(g->unit, hex);
    if (stopped)
        result = stopped;
    forget(g->unit);
out:
    if (events >= 0)
        close(events);
    if (pid_fd >= 0)
        close(pid_fd);
    free(group);
    return result;
}

static int session(struct game *g, struct scope *s, const char *request)
{
    int result;
    if (sd_bus_open_system(&s->bus) < 0 || sd_bus_set_method_call_timeout(s->bus, SECOND) < 0)
        return DECLINED;
    if ((result = wait_contract(g, s)))
        return result;
    stage("contract-ready");
    if (!settings_ready())
        return DECLINED;
    unlink(request);
    puts("display_path=kms");
    stage("kms-direct");
    if (!store(OSD, "retroarch\n"))
        puts("Bird RetroArch OSD commands unavailable");
    stage("services-start");
    if (!audio_ready(s))
        return 1;
    stage("services-ready");
    int fd = open(EXEC_LOG, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (fd >= 0)
        close(fd);
    stage("provider-start");
    result = folders(g->saves) && folders(g->states) ? play(g, s) : 1;
    stage("provider-returned");
    append_log();
    /* The game is over. Its own status must not start it again. */
    return result == DECLINED ? 1 : result;
}

static int run_game(const char *request)
{
    static struct game g;
    struct scope s = {0};
    char text[256], state;
    unsigned long long start;
    struct timespec t;
    sigset_t set;
    if (!requested(&g, request) || !provider(&g) ||
        load("/proc/sys/kernel/random/boot_id", text, sizeof(text)) != 37 ||
        !start_ticks(getpid(), &state, &start) || clock_gettime(CLOCK_BOOTTIME, &t))
        return DECLINED;
    snprintf(g.boot, sizeof(g.boot), "%.36s", text);
    unsigned long long tick = t.tv_sec * 100ULL + t.tv_nsec / 10000000;
    snprintf(g.token, sizeof(g.token), "%.8s-%d-%llu", g.boot, getpid(), start);
    snprintf(g.unit, sizeof(g.unit), "bird-content-%.8s-%d-%llu.scope", g.boot, getpid(), tick);
    snprintf(g.lease, sizeof(g.lease), BIRD_RUN "/content-runner-%s.state", g.token);
    snprintf(g.log, sizeof(g.log), LOGS "/stock-root-content-%.8s-%llu-kind%d.log",
             g.boot, tick, g.kind);

    sigemptyset(&set);
    sigaddset(&set, SIGTERM);
    sigaddset(&set, SIGINT);
    sigaddset(&set, SIGHUP);
    if (sigprocmask(SIG_BLOCK, &set, NULL) ||
        (g.signals = signalfd(-1, &set, SFD_CLOEXEC | SFD_NONBLOCK)) < 0)
        return DECLINED;
    /* Boot work and the library scan yield to this file, and the supervisor
     * keeps the panel away from the menu until it is gone. */
    snprintf(text, sizeof(text), "version=3\nsession_token=%s\n", g.token);
    if (!store(g.lease, text))
        return DECLINED;
    int in = open("/dev/null", O_RDONLY | O_CLOEXEC);
    int log = open(g.log, O_RDWR | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (in < 0 || log < 0 || dup2(in, 0) < 0 || dup2(log, 1) < 0 || dup2(log, 2) < 0) {
        unlink(g.lease);
        return DECLINED;
    }
    printf("Bird session log shareability=private-raw path=%s\n", g.log);
    stage("session-start");
    stage("guard-ready");
    printf("session_mode=content\nkind=%d core=%s name=%s host=%s content=%s\n",
           g.kind, g.tuple->core, g.name, g.path, g.path);
    int result = session(&g, &s, request);
    sd_bus_flush_close_unref(s.bus);
    if (result == DECLINED) {
        unlink(g.log);
        unlink(g.lease);
        return DECLINED;
    }
    stage("cleanup-start");
    unlink(OSD);
    stage("cleanup-complete");
    clock_gettime(CLOCK_BOOTTIME, &t);
    printf("Bird ROCKNIX session result=%d uptime=%lld.%02ld\n", result, (long long)t.tv_sec,
           t.tv_nsec / 10000000);
    fflush(stdout);
    int latest = open(LOGS "/stock-root-content-latest.log", O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (latest >= 0) {
        off_t at = 0;
        while (sendfile(latest, log, &at, 1 << 20) > 0)
            ;
        close(latest);
    }
    while (unlink(g.lease) && errno != ENOENT)
        usleep(250000);
    return result;
}

/* Finish for an owner that died. The supervisor calls this before it lets
 * the menu back, and its unit does when it stops. */
static int recover(void)
{
    DIR *dir = opendir(BIRD_RUN);
    struct dirent *e;
    while (dir && (e = readdir(dir))) {
        char path[320], text[256], boot[9], state, prefix[64], id[33];
        unsigned long long start, current;
        int pid, used = 0;
        struct scope s = {0};
        struct lease l = {0};
        if (strncmp(e->d_name, "content-runner-", 15))
            continue;
        snprintf(path, sizeof(path), BIRD_RUN "/%s", e->d_name);
        ssize_t n = load(path, text, sizeof(text));
        if (n <= 0 || sscanf(text, "version=3 session_token=%8[0-9a-f]-%d-%llu%*1[\n]%n",
                             boot, &pid, &start, &used) != 3 || used != n)
            continue;
        if (start_ticks(pid, &state, &current) && current == start && state != 'Z')
            continue;
        int lock = session_lock();
        if (lock < 0)
            return UNKNOWN;
        snprintf(prefix, sizeof(prefix), "bird-content-%s-%d-", boot, pid);
        bool running = foreground(&s, &l) && !strncmp(l.unit, prefix, strlen(prefix));
        session_unlock(lock);
        free(s.path);
        if (running) {
            snprintf(id, sizeof(id), "%s", l.invocation);
            stop_scope(l.unit, id);
            forget(l.unit);
        } else {
            /* The owner may have died between asking for the scope and
             * recording it. If the gated child exits as it is attached,
             * the group is never populated, the manager gets no empty
             * event and the unit stays active. No game can be in it. */
            char unit[80];
            char *const args[] = { "/usr/bin/systemctl", "--no-block", "--quiet", "stop", unit, NULL };
            snprintf(unit, sizeof(unit), "%s*.scope", prefix);
            pid_t child = spawn(args);
            if (child > 0)
                waitpid(child, NULL, 0);
        }
        unlink(OSD);
        unlink(path);
        printf("Bird content owner recovered pid=%d scope=%s\n", pid, running ? l.unit : "none");
    }
    if (dir)
        closedir(dir);
    return ACTIVE;
}
