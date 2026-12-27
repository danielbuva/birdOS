/* What stands between the menu and the first game: the settings files a game
 * reads, a few fixed controls, and the two contracts a launch waits for.
 *
 * On a card in its normal state nothing has to be repaired, so this compares
 * and writes in one process what bird-autostart does with a dozen shells.
 * It decides nothing itself: at the first difference, or when a setting asks
 * for something rare, it runs bird-autostart, which repairs as before.
 * The hardware is the same on every RG34XX-SP, so no control is looked for.
 *
 *   bird-ready warm      read what the others will compare, so it is in memory by then
 *   bird-ready storage   the games' and media folders are where fixed-storage.sh puts them
 *   bird-ready prepare   what bird-autostart --prepare leaves behind
 *   bird-ready finish    the rest, up to application-contract-ready
 *   bird-ready start     prepare and finish in one go, as every start does
 *   bird-ready picture   the rest of the release check: the menu's background
 *   bird-ready unpack    the files of any first game, in memory before one is chosen
 *   bird-ready last      the program and the file of the game played last, then the kiosk
 *
 * test-bird-ready.py runs the scripts and this on the same card and compares. */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/if_alg.h>
#include <signal.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/mount.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/syscall.h>
#include <sys/sysinfo.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include "bird-player.h"
#include "bird-unfinished.h"

#define FLASH "/flash/bird/"
#define CONFIG "/storage/.config/"
#define PROFILE CONFIG "profile.d/"
#define DATA "/storage/bird-data/"
#define SETTINGS CONFIG "system/configs/system.cfg"
#define DEV "/storage/bird-data/Bird/dev/"
#define PREPARED "/run/bird/profiles-prepared"
#define PROFILES_READY "/run/bird/profile-contract-ready"
#define APPS_READY "/run/bird/application-contract-ready"
#define VOLUME_PENDING "/run/bird/boot-volume-pending"
#define BOOTLOG "/var/log/boot.log"
#define FIRST_GAME "/usr/lib/bird/first-game"   /* first-game.txt and a line for each folder */
#define RECENT DATA "Bird/state/recent.txt"
#define PLAYER DATA "Bird/state/player"     /* only when it is not the first person (docs/PLAYERS.md) */
#define GAMES "/storage/roms/"
#define REVISION "bird-fixed-autostart-v2\n"
#define CPU "/sys/devices/system/cpu/"
#define GPU "/sys/devices/platform/soc/1800000.gpu/"
#define GOVERNOR CPU "cpufreq/policy0/scaling_governor"
#define PIECES "/sys/kernel/mm/transparent_hugepage/hugepages-64kB/enabled"

static const struct { const char *path, *text; } fixed[] = {
    { PROFILE "001-device_config",
      "DEVICE_TEMP_SENSOR=\"/sys/devices/virtual/thermal/thermal_zone2/temp\"\n"
      "DEVICE_GPU_OVERCLOCK=\"true\"\n" },
    { PROFILE "002-turbo-mode_config", "DEVICE_TURBO_MODE=\"true\"\n" },
    { PROFILE "010-governors",
      "CPU_FREQ=(\"/sys/devices/system/cpu/cpufreq/policy0\")\n"
      "GPU_FREQ=(\"/sys/devices/platform/soc/1800000.gpu/devfreq/1800000.gpu\")\n" },
    { PROFILE "010-led_control",
      "DEVICE_LED_CONTROL=\"true\"\nDEVICE_LED_BRIGHTNESS=\"false\"\nDEVICE_LED_CHARGING=\"false\"\n" },
    { PROFILE "020-fan_control", "DEVICE_HAS_FAN=\"false\"\n" },
    { PROFILE "050-modifiers",
      "DEVICE_FUNC_KEYA_MODIFIER=\"BTN_MODE\"\nDEVICE_FUNC_KEYB_MODIFIER=\"BTN_START\"\n" },
    { PROFILE "080-dual_screen_mode", "DEVICE_HAS_DUAL_SCREEN=false\n" },
    { PROFILE "090-ui_service", "UI_SERVICE=\"essway.service\"\n" },
    { PROFILE "091-ui_shader", "UI_SHADER=\"slangp\"\n" },
    { PROFILE "095-sway", "WLR_DRM_DEVICES=/dev/dri/card1\nWLR_BACKENDS=drm,libinput\nWLR_CON=DSI-1\n" },
    { CONFIG "sway/config",
      "seat * hide_cursor 1000\ndefault_border none\nexec_always mako\n"
      "output DSI-1 transform 0\noutput DSI-1 bg #000000 solid_color\n"
      "output DSI-1 allow_tearing yes\noutput DSI-1 max_render_time off\n" },
};
/* Compared with the release's own copy. */
static const struct { const char *path, *source; } copies[] = {
    { PROFILE "098-controller", FLASH "bird-controller-profile" },
    { CONFIG "sleep.conf.d/sleep.conf", FLASH "bird-sleep.conf" },
};
static const struct { const char *path, *target; } links[] = {
    { PROFILE "999-export", "/etc/profile.d/999-export" },
    { CONFIG "retroarch/logs", "/var/log/retroarch" },
    { "/storage/cache/.cores", "/tmp/cache" },
};
#define COUNT(a) (sizeof(a) / sizeof *(a))

#ifdef BIRD_READY_TEST
static const char *path(const char *p)
{
    static char text[4][1024];
    static unsigned n;
    char *out = text[n++ % 4];
    snprintf(out, sizeof text[0], "%s%s", getenv("BIRD_ROOT"), p);
    return out;
}
#else
#define path(p) (p)
#endif

static int bootlog = -1;
static bool prepare, whole;    /* the half that runs, and whether the other one follows */
static char settings[65536];

__attribute__((format(printf, 1, 2))) static void note(const char *format, ...)
{
    char line[512];
    va_list args;
    va_start(args, format);
    int n = vsnprintf(line, sizeof line, format, args);
    va_end(args);
    if (n > 0 && bootlog >= 0 && write(bootlog, line, n < (int)sizeof line ? n : (int)sizeof line - 1) < 0)
        return;
}

/* How far this is, for the boot log: a tmpfs, so it costs no card access. */
static void step(const char *name)
{
    struct timespec t;
    clock_gettime(CLOCK_BOOTTIME, &t);
    note("bird-ready %s %lld.%03ld\n", name, (long long)t.tv_sec, t.tv_nsec / 1000000);
}

static int run(const char *const *argv)
{
    int status;
    pid_t pid = fork();
    if (!pid) {
        execv(argv[0], (char *const *)argv);
        _exit(127);
    }
    while (pid > 0 && waitpid(pid, &status, 0) < 0)
        if (errno != EINTR)
            return -1;
    return pid > 0 && WIFEXITED(status) ? WEXITSTATUS(status) : -1;
}

/* The scripts do all of it again, from the start. */
__attribute__((noreturn)) static void scripts(const char *why)
{
    note("bird-ready %s: %s, running the scripts\n", prepare ? "prepare" : "finish", why);
    /* They skip their first half on this mark, and need what it stages. */
    unlink(path(PREPARED));
    const char *const first[] = { path(FLASH "bird-autostart"), "--prepare", NULL };
#ifdef BIRD_READY_TEST
    if (!prepare || !whole || access(first[0], X_OK))
        exit(42);
#endif
    if (prepare && whole) {
        /* The second half reads again what they leave, or hands over too. */
        run(first);
        execl("/proc/self/exe", "bird-ready", "finish", NULL);
    } else if (prepare)
        execv(first[0], (char *const *)first);
    else
        execl("/bin/bash", "/bin/bash", "-a", "-c",
              "source /etc/profile && exec " FLASH "bird-autostart", NULL);
    _exit(127);
}

/* The whole file, or -1 when it doesn't fit, is no file or can't be read. */
static ssize_t load(const char *name, char *text, size_t size)
{
    struct stat st;
    size_t used = 0;
    ssize_t n = -1;
    int fd = open(path(name), O_RDONLY | O_CLOEXEC | O_NONBLOCK | O_NOCTTY);
    if (fd < 0)
        return -1;
    if (!fstat(fd, &st) && S_ISREG(st.st_mode))
        while (used < size && (n = read(fd, text + used, size - used)) > 0)
            used += n;
    close(fd);
    return n == 0 && used < size ? (ssize_t)used : -1;
}

static void same(const char *name, const char *want, size_t size)
{
    char text[4096];
    if (load(name, text, sizeof text) != (ssize_t)size || memcmp(text, want, size))
        scripts(name);
}

static bool put(const char *name, const char *value)
{
    int fd = open(path(name), O_WRONLY | O_TRUNC | O_CLOEXEC);
    size_t size = strlen(value);
    bool done = fd >= 0 && write(fd, value, size) == (ssize_t)size;
    if (fd >= 0)
        close(fd);
    return done;
}

static void control(const char *name, const char *value)
{
    if (!put(name, value))
        scripts(name);
}

/* H700 speed grades 0, 2 and 4 have no 1512 MHz step. That is asked once: the
 * first start without an answer stores it here for good, on a new card and on
 * one updated from a build that never asked (docs/PROVISIONING.md). */
#define UNIT "/storage/bird-data/Bird/state/unit.txt"
static const char *const answers[] = { "bird-unit 1\nboost no\n", "bird-unit 1\nboost yes\n" };

static int stored_boost(void)
{
    char text[64];
    ssize_t size = load(UNIT, text, sizeof text);
    for (int i = 0; i < 2; i++)
        if (size == (ssize_t)strlen(answers[i]) && !memcmp(text, answers[i], size))
            return i;
    return -1;
}

/* Linux's list of boost steps is one empty line when there are none. -1 when
 * it can't tell. */
static int ask_boost(void)
{
    char steps[64];
    ssize_t size = load(CPU "cpufreq/policy0/scaling_boost_frequencies", steps, sizeof steps);
    return size < 1 || steps[size - 1] != '\n' ? -1 : size > 1;
}

/* Without the file the next start asks again, so a failure only gets a note. */
static void store_boost(int answer)
{
    int fd = -1;
    bool done = false;
    if (!mkdir(path("/storage/bird-data/Bird/state"), 0755) || errno == EEXIST)
        fd = open(path(UNIT ".new"), O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (fd >= 0) {
        size_t size = strlen(answers[answer]);
        done = write(fd, answers[answer], size) == (ssize_t)size && !fsync(fd);
        done = !close(fd) && done && !rename(path(UNIT ".new"), path(UNIT));
    }
    note("bird-ready boost step %s%s\n", answer ? "yes" : "no", done ? "" : ", not stored");
}

static void directory(const char *name, mode_t mode)
{
    if (mkdir(path(name), mode) && errno != EEXIST)
        scripts(name);
}

/* First value of a setting, or NULL. `times` counts its lines. */
static const char *setting(const char *key, char *value, size_t size, unsigned *times)
{
    size_t length = strlen(key);
    const char *found = NULL;
    *times = 0;
    for (const char *line = settings; *line; line = strchr(line, '\n') + 1) {
        if (strncmp(line, key, length) || line[length] != '=')
            continue;
        if (!(*times)++) {
            size_t n = strcspn(line + length + 1, "\n");
            if (n >= size)
                scripts(key);
            memcpy(value, line + length + 1, n);
            value[n] = 0;
            found = value;
        }
    }
    return found;
}

static bool is(const char *key, const char *want)
{
    char value[64];
    unsigned times;
    const char *found = setting(key, value, sizeof value, &times);
    return found && !strcmp(found, want);
}

/* Linux starts with the step off, so only the setting that wants it writes.
 * A refusal (EINVAL, as for a real fault) means the answer is missing or came
 * with the card from another handheld. */
static void turbo(void)
{
    if (!is("enable.turbo-mode", "1") || !stored_boost() || put(CPU "cpufreq/boost", "1\n"))
        return;
    if (ask_boost())
        scripts("cpufreq/boost");
    store_boost(0);
}

/* What `chksysconfig verify` and bird-fixed-setup.sh accept: text, sorted,
 * every line a setting. */
static void read_settings(void)
{
    ssize_t size = load(SETTINGS, settings, sizeof settings);
    if (size <= 0 || settings[size - 1] != '\n')
        scripts("system.cfg is empty, too long or cut off");
    settings[size] = 0;
    const char *before = NULL;
    size_t before_size = 0;
    for (char *line = settings; *line;) {
        size_t n = strcspn(line, "\n");
        for (size_t i = 0; i < n; i++)
            if ((unsigned char)line[i] >= 127 || ((unsigned char)line[i] < 32 && line[i] != '\t'))
                scripts("system.cfg is not plain text");
        if (line[n] != '\n' || !((*line >= 'a' && *line <= 'z') || (*line >= '0' && *line <= '9')))
            scripts("system.cfg has a line that is no setting");
        if (before) {
            int order = memcmp(before, line, before_size < n ? before_size : n);
            if (order > 0 || (!order && before_size > n))
                scripts("system.cfg is not sorted");
        }
        before = line;
        before_size = n;
        line += n + 1;
    }
    if (!strstr(settings, "system.hostname"))
        scripts("system.cfg has no host name");
    /* Fixed for this device, once each. bird-storage-policy.sh puts back the
     * suspend ones (bird-suspend-policy.generated.sh). */
    static const char *const only[][2] = {
        { "system.suspendmode", "off" }, { "system.suspend.enable", "1" },
        { "system.suspend.enable_timed_shutdown", "1" }, { "system.suspend.park_cores", "0" },
        { "clouddrive.mounted", "0" } };
    unsigned times;
    char value[64];
    const char *found;
    for (size_t i = 0; i < COUNT(only); i++) {
        found = setting(only[i][0], value, sizeof value, &times);
        if (!found || times != 1 || strcmp(found, only[i][1]))
            scripts(only[i][0]);
    }
    /* One saved level. None, or several that disagree, is for bird-volume.sh. */
    static const char *const keys[] = { "system.audio.volume", "audio.volume", "global.audio.volume" };
    unsigned levels = 0;
    for (size_t i = 0; i < COUNT(keys); i++) {
        found = setting(keys[i], value, sizeof value, &times);
        levels += times;
        if (found && (!*found || found[strspn(found, "0123456789")]))
            scripts(keys[i]);
    }
    if (levels != 1)
        scripts("audio.volume");
}

static void check_files(void)
{
    for (size_t i = 0; i < COUNT(fixed); i++)
        same(fixed[i].path, fixed[i].text, strlen(fixed[i].text));
    for (size_t i = 0; i < COUNT(copies); i++) {
        char text[4096];
        ssize_t size = load(copies[i].source, text, sizeof text);
        if (size <= 0)
            scripts(copies[i].source);
        same(copies[i].path, text, size);
    }
    for (size_t i = 0; i < COUNT(links); i++) {
        char target[256];
        ssize_t size = readlink(path(links[i].path), target, sizeof target);
        if (size != (ssize_t)strlen(links[i].target) || memcmp(target, links[i].target, size))
            scripts(links[i].path);
    }
    if (access(path("/etc/profile.d/999-export"), R_OK))
        scripts("999-export");
    /* A profile someone added can set anything, so let the shell read it. */
    DIR *dir = opendir(path(PROFILE));
    if (!dir)
        scripts(PROFILE);
    for (struct dirent *entry; (entry = readdir(dir));) {
        if (entry->d_name[0] == '.')
            continue;
        bool known = !strcmp(entry->d_name, "098-controller") || !strcmp(entry->d_name, "999-export");
        for (size_t i = 0; i < COUNT(fixed) && !known; i++)
            known = !strcmp(entry->d_name, strrchr(fixed[i].path, '/') + 1);
        if (!known)
            scripts("a profile of the owner's");
    }
    closedir(dir);
}

static void publish(const char *name, const char *text)
{
    char temp[256];
    size_t size = strlen(text);
    snprintf(temp, sizeof temp, "%s.tmp", name);
    int fd = open(path(temp), O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    bool done = fd >= 0 && write(fd, text, size) == (ssize_t)size;
    if (fd >= 0)
        close(fd);
    if (!done || rename(path(temp), path(name)))
        scripts(name);
}

static void contract(const char *name, const char *revision)
{
    char up[64], text[160];
    ssize_t size = load("/proc/uptime", up, sizeof up - 1);
    up[size > 0 ? size : 0] = 0;
    up[strspn(up, "0123456789.")] = 0;
    if (!*up)
        scripts("/proc/uptime");
    snprintf(text, sizeof text, "contract_revision=%s\npublished_uptime=%s\n", revision, up);
    publish(name, text);
    note("bird-ready %s uptime=%s\n", prepare ? "prepare" : "finish", up);
}

/* The cap can retune the PLL, and panfrost gates its clock while suspended:
 * hold the GPU awake through the write, unless someone else already does. */
static void gpu_cap(void)
{
    char policy[16];
    const char *cap = is("enable.gpu-overclock", "1") ? "648000000\n" : "600000000\n";
    ssize_t size = load(GPU "power/control", policy, sizeof policy);
    bool hold = size == 5 && !memcmp(policy, "auto\n", 5);
    if (hold)
        control(GPU "power/control", "on\n");
    int fd = open(path(GPU "devfreq/1800000.gpu/max_freq"), O_WRONLY | O_TRUNC | O_CLOEXEC);
    bool done = fd >= 0 && write(fd, cap, 10) == 10;
    if (fd >= 0)
        close(fd);
    if (hold)
        control(GPU "power/control", "auto\n");
    if (!done)
        scripts("GPU limit");
}

static void prepare_profiles(void)
{
    unlink(path(PREPARED));
    unlink(path(PROFILES_READY));
    read_settings();
    check_files();
    struct stat st;
    if (stat(path(CONFIG "retroarch/retroarch-core-options.cfg"), &st) || !st.st_size ||
        stat(path(CONFIG "retroarch/retroarch.cfg"), &st) || !st.st_size)
        scripts("RetroArch's settings");
    directory("/tmp/cache", 0755);
    directory("/var/log/retroarch", 0755);
    directory("/var/run/0-runtime-dir", 0700);
    if (chmod(path("/var/run/0-runtime-dir"), 0700))
        scripts("runtime folder");
    step("files");
    gpu_cap();
    step("gpu");
    if (!whole)
        publish(PREPARED, REVISION);
    contract(PROFILES_READY, "bird-profiles-v1");
}

static void online(void)
{
    static const char *const few[] = { "1", "2", "3" };
    for (size_t i = 0; i < COUNT(few); i++)
        if (is("system.threads", few[i]))
            scripts("system.threads");
    for (int cpu = 1; cpu <= 3; cpu++) {
        char name[64], state[8];
        snprintf(name, sizeof name, CPU "cpu%d/online", cpu);
        if (load(name, state, sizeof state) != 2 || state[0] != '1')
            control(name, "1\n");
    }
}

static const char *governor(const char *key, const char *const *known, const char *otherwise)
{
    static char value[64];
    unsigned times;
    const char *found = setting(key, value, sizeof value - 1, &times);
    for (; found && *known; known++)
        if (!strcmp(found, *known))
            return strcat(value, "\n");
    return otherwise;
}

static bool any(const char *folder, const char *prefix, const char *suffix)
{
    bool found = false;
    DIR *dir = opendir(path(folder));
    for (struct dirent *entry; dir && !found && (entry = readdir(dir));) {
        size_t size = strlen(entry->d_name), end = strlen(suffix);
        found = entry->d_name[0] != '.' && !strncmp(entry->d_name, prefix, strlen(prefix)) &&
                size >= end && !strcmp(entry->d_name + size - end, suffix);
    }
    if (dir)
        closedir(dir);
    return found;
}

/* The volume follows once the codec is there. A game that starts first waits
 * for this lock (bird-volume.sh), so it is held before anything is published. */
static void start_volume(void)
{
    int fd = open(path(VOLUME_PENDING), O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (fd < 0 || flock(fd, LOCK_EX | LOCK_NB))
        scripts("boot volume");
    pid_t pid = fork();
    if (pid < 0)
        scripts("boot volume");
    if (pid) {
        close(fd);
        return;
    }
    static const char *const worker[] = { "/usr/bin/timeout", "--kill-after=1s", "2s",
                                          FLASH "bird-volume.sh", "boot-route", NULL };
#ifdef BIRD_READY_TEST
    int status = 0;
    (void)worker, (void)run;
#else
    int status = run(worker);
#endif
    if (status)
        note("Bird autostart step failed: boot-volume status=%d\n", status);
    unlink(path(VOLUME_PENDING));
    _exit(0);
}

static void finish(void)
{
    static const char *const gpu[] = { "performance", "powersave", "userspace", NULL };
    static const char *const cpu[] = { "conservative", "ondemand", "userspace", "powersave",
                                       "performance", "schedutil", NULL };
    char mark[64];
    struct stat st;
    unlink(path(APPS_READY));
    if (!whole && (load(PREPARED, mark, sizeof mark) != (ssize_t)strlen(REVISION) ||
                   memcmp(mark, REVISION, strlen(REVISION)) || unlink(path(PREPARED))))
        scripts("profiles are not prepared");
    if (any(CONFIG "autostart", "", ""))
        scripts("a hook of the owner's");
    if (!access(path(DEV "prewarm-retroarch"), F_OK) ||
        (!stat(path("/storage/roms/pico-8"), &st) &&
         access(path("/storage/roms/pico-8/.disable_splore"), F_OK) &&
         access(path("/storage/roms/pico-8/Splore.png"), F_OK)))
        scripts("an optional step");
    /* Again: the first half can have been the scripts' or a while ago. */
    if (!whole) {
        read_settings();
        check_files();
    }
    step("speed");
    control(GOVERNOR, "performance\n");
    online();
    step("controls");
    control(GPU "devfreq/1800000.gpu/governor", governor("system.gpuperf", gpu, "simple_ondemand\n"));
    control("/sys/devices/platform/rocknix-singleadc-joypad/rumble_enable",
            is("rumble.enabled", "0") ? "0\n" : "1\n");
    turbo();
    start_volume();
    step("volume");
    contract(APPS_READY, "bird-application-v1");
#ifdef BIRD_LARGE_PIECES
    /* A game gets its memory in pieces of 64 KB instead of 4 (docs/CORTEX_A53.md). Only from
     * here on: the start's small programs use too little of one to pay for clearing it. */
    if (!put(PIECES, "always"))
        note("bird-ready: memory stays in small pieces\n");
#endif
    /* Past this point a game can run. It holds full speed, and the
     * supervisor settles the governor back at the menu. */
    if (!any("/run/bird", "content-runner-", ".state")) {
        const char *value = governor("system.cpugovernor", cpu, "ondemand\n");
        int fd = open(path(GOVERNOR), O_WRONLY | O_TRUNC | O_CLOEXEC);
        if (fd < 0 || write(fd, value, strlen(value)) < 0)
            note("Bird autostart step failed: cpu-governor status=1\n");
        if (fd >= 0)
            close(fd);
    }
#ifndef BIRD_READY_TEST
    static const char *const usb[] = { FLASH "bird-usb-link.sh", "start", NULL };
    if (!stat(DEV "authorized_keys", &st) && st.st_size) {
        int status = run(usb);
        if (status)
            note("Bird autostart step failed: usb-link status=%d\n", status);
    }
#endif
    if (access(path(UNIT), F_OK)) {
        int answer = ask_boost();
        if (answer >= 0)
            store_boost(answer);
    }
}

static bool same_place(const char *a, const char *b)
{
    struct stat x, y;
    return !stat(path(a), &x) && !stat(path(b), &y) && S_ISDIR(x.st_mode) &&
           x.st_dev == y.st_dev && x.st_ino == y.st_ino;
}

/* Whether a view, or what it shows, is read-only or takes no programs. statvfs says it too, but
 * also counts what is free, and for that Linux may first have to read the card's whole map of free
 * space (docs/SD_CARD.md). statmount is newer than the C library, so its answer is read by words. */
static bool restricted(const char *name)
{
    enum { STATMOUNT = 457, BASICS = 3 };
    unsigned long long which[3] = { 24, 0, BASICS }, answer[80];
    struct statvfs view;
    struct statx at;
    if (!statx(AT_FDCWD, name, 0, STATX_MNT_ID_UNIQUE, &at) && at.stx_mask & STATX_MNT_ID_UNIQUE) {
        which[1] = at.stx_mnt_id;
        if (!syscall(STATMOUNT, which, answer, sizeof answer, 0) && (answer[1] & BASICS) == BASICS)
            return answer[4] & ST_RDONLY || answer[8] & (ST_RDONLY | ST_NOEXEC);
    }
    return statvfs(name, &view) || view.f_flag & (ST_RDONLY | ST_NOEXEC);
}

/* The early start mounts both views. Linux reports each view's own read-only
 * and no-programs state here, as /proc/mounts does for the script. */
static void storage(void)
{
    struct stat st;
    if (!stat(path(DATA "Bird/log"), &st) && S_ISDIR(st.st_mode) &&
        !stat(path("/run/bird"), &st) && S_ISDIR(st.st_mode) &&
        same_place("/storage/roms", DATA "ROMS") && same_place("/storage/media", DATA "MEDIA") &&
        !restricted(path("/storage/roms"))) {
        step("storage");
        return;
    }
    note("bird-ready storage: not as the early start leaves it, running the script\n");
#ifdef BIRD_READY_TEST
    exit(42);
#endif
    execl(FLASH "fixed-storage.sh", FLASH "fixed-storage.sh", NULL);
    _exit(127);
}

/* About twenty small files all over /storage. PID 1 runs this beside the
 * mounts `start` waits for. It only reads and judges nothing. */
static void warm(void)
{
    static const char *const looked_at[] = {
        CONFIG "retroarch/retroarch-core-options.cfg", CONFIG "retroarch/retroarch.cfg",
        CONFIG "autostart", DEV "prewarm-retroarch", DEV "trace-autostart", DEV "authorized_keys",
        "/storage/roms/pico-8", "/etc/profile.d/999-export" };
    char text[4096];
    struct stat st;
    load(SETTINGS, settings, sizeof settings);
    for (size_t i = 0; i < COUNT(fixed); i++)
        load(fixed[i].path, text, sizeof text);
    for (size_t i = 0; i < COUNT(copies); i++) {
        load(copies[i].source, text, sizeof text);
        load(copies[i].path, text, sizeof text);
    }
    for (size_t i = 0; i < COUNT(links); i++)
        if (readlink(path(links[i].path), text, sizeof text) < 0)
            continue;
    for (size_t i = 0; i < COUNT(looked_at); i++)
        if (stat(path(looked_at[i]), &st))
            continue;
    load(UNIT, text, sizeof text);
}

/* SHA-256 from the kernel, as the release check uses it. */
static bool digest(const char *name, char hex[65])
{
    struct sockaddr_alg sha = { .salg_family = AF_ALG, .salg_type = "hash", .salg_name = "sha256" };
    static unsigned char block[65536];
    unsigned char sum[32];
    ssize_t n = -1;
    int file = open(path(name), O_RDONLY | O_CLOEXEC);
    int sock = socket(AF_ALG, SOCK_SEQPACKET | SOCK_CLOEXEC, 0);
    int hash = sock < 0 || bind(sock, (struct sockaddr *)&sha, sizeof sha) ? -1 : accept4(sock, NULL, NULL, SOCK_CLOEXEC);
    while (file >= 0 && hash >= 0 && (n = read(file, block, sizeof block)) > 0)
        if (send(hash, block, n, MSG_MORE) != n)
            break;
    bool done = !n && read(hash, sum, sizeof sum) == sizeof sum;
    for (size_t i = 0; i < sizeof sum && done; i++)
        sprintf(hex + 2 * i, "%02x", sum[i]);
    if (hash >= 0)
        close(hash);
    if (sock >= 0)
        close(sock);
    if (file >= 0)
        close(file);
    return done;
}

/* post-flash.sh leaves this file's digest to us: it is half of what it would
 * have to read before storage is ready, and nothing runs from it. Reading it
 * now also has it in memory for the first way back to the menu. One that is
 * damaged, can't be read or can't be checked is hidden, and the menu then
 * draws its plain background. */
#define PICTURE FLASH "launcher-base.xrgb"
static const char *picture_fault(void)
{
    static char manifest[512 * 1024];
    char text[4096], name[256], have[65] = "";
    ssize_t size = load("/proc/cmdline", text, sizeof text - 1);
    text[size > 0 ? size : 0] = 0;
    char *release = strstr(text, "bird_release=");
    if (!release)
        return "no release named";
    release += strlen("bird_release=");
    release[strcspn(release, " \n")] = 0;
    snprintf(name, sizeof name, "/flash/bird-releases/%s/deploy-manifest.tsv", release);
    size = load(name, manifest, sizeof manifest - 1);
    manifest[size > 0 ? size : 0] = 0;
    char *row = strstr(manifest, "\nfile\tbird/launcher-base.xrgb\t");
    if (!row)    /* Beside bird.sqfs, bound to the same place (docs/BIRD_PACK.md). */
        row = strstr(manifest, "\nfile\tlauncher-base.xrgb\t");
    char *end = row ? strchr(row + 1, '\n') : NULL;
    if (!end || end - row < 65 || end[-65] != '\t')
        return "not in the manifest";
    if (!digest(PICTURE, have))
        return "not readable";
    return memcmp(end - 64, have, 64) ? "damaged" : NULL;
}

static int picture(void)
{
    const char *fault = picture_fault();
    if (!fault)
        return 0;
    note("bird-ready picture: %s, not used\n", fault);
#ifndef BIRD_READY_TEST
    if (mount("/dev/null", PICTURE, NULL, MS_BIND, NULL))
        note("bird-ready picture: %s\n", strerror(errno));
#endif
    return 1;
}

/* SYSTEM is packed in blocks of 128 KiB. A program that starts from it stops at every
 * block it touches first, about 200 times for RetroArch, and waits for the card and the
 * unpacking (docs/SD_CARD.md). One byte of a block brings all of it into memory. That is
 * page cache, so whatever needs the memory takes it back. "last" stops at a game. */
static bool ahead;    /* for a game that somebody may choose: also FBNeo and ScummVM, which gain most */

/* The menu takes this file away when anything is chosen (launcher/bird-ahead.h).
 * Reading only into memory that is free pushes nothing out of it. */
#define AHEAD "/run/bird/ahead"
#define AHEAD_ON "/run/bird/ahead-on"
#ifndef KEEP_FREE
#define KEEP_FREE (64ull << 20)
#endif
static bool short_of_memory(void)
{
    struct sysinfo now;
    return sysinfo(&now) || (unsigned long long)now.freeram * now.mem_unit < KEEP_FREE;
}
static bool give_way(void)
{
    return ahead && (access(path(AHEAD), F_OK) || short_of_memory());
}

/* A core reads a disc as it goes, but all of an arcade set and of an N64 game before its
 * first picture: a CPS3 game then shows 2.4 s sooner from memory (C, build 20). */
#define DISC (32 << 20)
#define WHOLE (192 << 20)
static off_t largest_game(const char *folder, size_t length)
{
    char name[16];
    snprintf(name, sizeof name, " %.*s ", length < 8 ? (int)length : 0, folder);
    return strstr(" CPS1 CPS2 CPS3 FBNEO HBMAME MAME NEOGEO N64 ", name) && length ? WHOLE : DISC;
}
static off_t most = DISC;    /* of one file, for "last" */
/* More than DISC at every start is more card and battery than "last" may spend unasked:
 * only with the setting "Read ahead". */
static bool wished;

/* The game played last, NULL without one. "now": only if nothing else was opened since, such as
 * a film. The menu adds a line before it hands over, so while a game runs that line is its own. */
static const char *played(bool now)
{
    static char recent[8193];    /* newest last, the menu's own limit */
    char id[PLAYER_ID + 1] = "", theirs[96], *rest = recent;
    const char *game = NULL;
    snprintf(theirs, sizeof theirs, DATA "Bird/players/%s/recent.txt", player_read(path(PLAYER), id) ? id : (*id = 0, ""));
    int file = open(path(*id ? theirs : RECENT), O_RDONLY | O_CLOEXEC | O_NONBLOCK | O_NOCTTY);
    ssize_t size = 0;
    if (file >= 0) {
        if (lseek(file, 1 - (off_t)sizeof recent, SEEK_END) < 0)
            lseek(file, 0, SEEK_SET);
        size = read(file, recent, sizeof recent - 1);
        close(file);
    }
    recent[size > 0 ? size : 0] = 0;
    for (char *line; (line = strsep(&rest, "\n"));)
        if (!strncmp(line, GAMES, strlen(GAMES)))
            game = line;
        else if (now && *line)
            game = NULL;
    return game;
}

/* A game that starts needs the card for itself, unless it is the one these files belong to.
 * A large file is in its way even then: its core reads that one from end to end by itself. */
static const char *playing;
static bool begun;    /* that game starts or runs */
static bool in_the_way(bool large)
{
    if ((begun && !large) || !any("/run/bird", "content-runner-", ".state"))
        return false;
    if (large || !playing)
        return true;
    const char *game = played(true);
    begun = game && !strcmp(game, playing);
    return !begun;
}

/* A block is read, then unpacked, and only then is the next one asked for. With two
 * processes at the same list the card brings a block while another is unpacked: 0.67
 * instead of 0.78 s for "unpack" (A, build 24, docs/SD_CARD.md). Each takes the next step
 * that nobody has taken. A step is a block of SYSTEM, or a whole file of the card, which
 * comes soonest when one reads it from its beginning to its end. */
#ifndef BIRD_READERS
#define BIRD_READERS 1
#endif
/* The list itself, a chosen game's own files between two of its lines, and those after it. The
 * processes may come to the second one at different places of the first: each list has its count. */
enum { LIST, OWN, AFTER, LISTS };
static struct {
    unsigned at, mine;
    bool taken;    /* the step it took still lies ahead */
} walk[LISTS];
static int walking = LIST;    /* LISTS: a walk that only this process makes */
static _Atomic unsigned *steps;    /* how many of each list are taken. NULL: this process is alone */
static bool my_step(void)
{
    if (!steps || walking == LISTS)
        return true;
    if (!walk[walking].taken)
        walk[walking].mine = steps[walking]++;
    walk[walking].taken = walk[walking].at++ != walk[walking].mine;
    return !walk[walking].taken;
}

static void in_memory(const char *name, size_t each, bool last, const char *parts)
{
    static char block[128 << 10];
    struct stat st;
    if (give_way()) return;
    int file = open(path(name), O_RDONLY | O_CLOEXEC | O_NONBLOCK | O_NOCTTY);
    if (file < 0)
        return;
    bool packed = each == 1;
    if (!fstat(file, &st) && S_ISREG(st.st_mode) && (!last || ahead || st.st_size <= most) && (packed || my_step())) {
        long from = 0, to = st.st_size >> 17;
        do {
            if (parts) {
                char *end;
                from = to = strtol(parts, &end, 10);
                if (*end == '-')
                    to = strtol(end + 1, &end, 10);
                parts = *end == ' ' && end > parts ? end + 1 : NULL;
            }
            bool over = false, look = true;
            for (off_t at = (off_t)from << 17; at < st.st_size && at >> 17 <= to; at += sizeof block) {
                look |= at % (1 << 20) == 0;
                if ((packed && !my_step()) || over)
                    continue;    /* over: counted all the same, so that both keep the same count */
                /* A large file is asked about at every block, so that a game gets the card sooner. */
                over = give_way() || (last && (st.st_size > DISC || look) && in_the_way(st.st_size > DISC)) ||
                       (st.st_size > DISC && look && short_of_memory()) || pread(file, block, each, at) <= 0;
                look = false;
            }
        } while (parts);
    }
    close(file);
}

/* From here on two processes do the same work. Without a second one this one does all of it. */
static pid_t second_reader(void)
{
    pid_t self = getpid(), other = -1;
    steps = mmap(NULL, LISTS * sizeof *steps, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    if (steps == MAP_FAILED || (other = fork()) < 0)
        steps = NULL;
    /* It only reads, and ends with the first one. */
    if (!other && (prctl(PR_SET_PDEATHSIG, SIGKILL) || getppid() != self))
        _exit(0);
    return other;
}

/* The files on the lines that begin with this name, "GB /usr/lib/...". They only help some
 * games, so they give way when one starts. False while the first of them is not there. */
static bool group(const char *list, const char *name, size_t length)
{
    bool there = true, first = true;
    for (size_t n; *list; list += n + !!list[n]) {
        char line[512], *parts = line;
        n = strcspn(list, "\n");
        if (n > length + 1 && n - length <= sizeof line && !strncmp(list, name, length) && list[length] == ' ') {
            snprintf(line, sizeof line, "%.*s", (int)(n - length - 1), list + length + 1);
            /* One byte brings a whole block of SYSTEM, but from the card only the
             * pages around it: a file there is read in full. */
            const char *file = strsep(&parts, " ");
            there = first ? !access(path(file), F_OK) : there;
            first = false;
            in_memory(file, strncmp(file, "/storage/", 9) ? 1 : 128 << 10, true, parts);
        }
    }
    return there;
}

/* RetroArch draws by itself. Every other program shows its picture with the kiosk. */
static bool with_kiosk(const char *list, const char *folder, size_t length)
{
    char core[64];
    snprintf(core, sizeof core, "\n%.*s /usr/lib/libretro/", length < 32 ? (int)length : 32, folder);
    return !strstr(list, core);
}

/* A game can be chosen before any of this is read: the start goes straight into one
 * (docs/RECENT_GAMES.md), or somebody was quick. The menu's request is there until the game
 * starts. NULL without one, and while the menu has not written all of it. */
#define REQUEST "/run/bird/bird-launch-request"
static const char *chosen(void)
{
    static char text[8192];
    ssize_t size = load(REQUEST, text, sizeof text - 1);
    if (size < 0)
        return any("/run/bird", "content-runner-", ".state") ? played(true) : NULL;
    text[size] = 0;
    char *game = strstr(text, "\n" GAMES), *end = game ? strchr(++game, '\n') : NULL;
    if (end)
        *end = 0;
    return end ? game : NULL;
}

/* What one game needs on top: the program of its folder, the kiosk if it needs one, and the
 * game itself. One above 32 MB is a disc, which a core reads as it goes. */
static bool own_files(const char *list, const char *game, size_t folder, bool kiosk)
{
    playing = game;
    bool there = group(list, game + strlen(GAMES), folder);
    if (kiosk)
        group(list, "kiosk", 5);
    most = wished ? largest_game(game + strlen(GAMES), folder) : DISC;
    in_memory(game, 128 << 10, true, NULL);
    most = DISC;
    return there;
}

/* The files of any first game: the lines of the list that begin with a path. The blocks a
 * start needs may follow, "/usr/bin/retroarch 0-11 60" (start-blocks.py). RetroArch needs
 * them, so a chosen game of another program has its own files first. That program may lie in
 * a part of the build that is only being attached: then it is looked for between these files.
 * RetroArch's core and game come after what all of them share. */
static void unpack(const char *list)
{
    static char game[4096];
    size_t folder = 0;
    bool kiosk = false, there = true;
    const char *now;
    for (const char *at = list; *at; ) {
        char line[1024], *parts = line;
        size_t n = strcspn(at, "\n");
        snprintf(line, sizeof line, "%.*s", (int)n, at);
        if (*at == '/' && n < sizeof line) {
            if (!there) {
                walking = LISTS;
                there = group(list, game + strlen(GAMES), folder);
            } else if (!ahead && !folder && (now = chosen()) && strlen(now) < sizeof game) {
                strcpy(game, now);
                folder = strcspn(game + strlen(GAMES), "/");
                kiosk = folder && with_kiosk(list, game + strlen(GAMES), folder);
                begun = folder;
                walking = OWN;
                if (kiosk)
                    there = own_files(list, game, folder, kiosk);
            }
            walking = LIST;
            const char *file = strsep(&parts, " ");
            in_memory(file, 1, ahead, parts);
        }
        at += n + !!at[n];
    }
    walking = AFTER;
    if (folder && (!kiosk || !there))
        own_files(list, game, folder, kiosk);
}

/* What the game played last needs. Then what is needed later in such a game ("PSP+"), and
 * the kiosk for all the others. */
static void last_game(const char *list)
{
    static char game[4096];
    const char *last = played(false);
    size_t folder = last && strlen(last) < sizeof game ? strcspn(strcpy(game, last) + strlen(GAMES), "/") : 0;
    bool kiosk = folder && with_kiosk(list, game + strlen(GAMES), folder);
    if (folder) {
        char later[32];
        own_files(list, game, folder, kiosk);
        playing = NULL;    /* from here on nothing that it needs */
        begun = false;
        if ((size_t)snprintf(later, sizeof later, "%.*s+", (int)folder, game + strlen(GAMES)) < sizeof later)
            group(list, later, folder + 1);
    }
    if (!kiosk)
        group(list, "kiosk", 5);
}

int main(int argc, char **argv)
{
    static const char *const ways[] = { "storage", "prepare", "finish", "start" };
    unsigned way = 0;
    if (argc >= 3 && argc <= 5 && !strcmp(argv[1], "ahead")) {
        static char list[16384];
        sigset_t none;
        ahead = true;
        sigemptyset(&none);
        sigprocmask(SIG_SETMASK, &none, NULL);    /* bird-scope held TERM back */
        ssize_t size = load(FIRST_GAME, list, sizeof list - 1);
        list[size > 0 ? size : 0] = 0;
        if (argc >= 4 && strcmp(argv[3], "-"))    /* another emulator than the usual one was chosen, a core */
            in_memory(argv[3], 1, true, NULL);
        else {
            group(list, argv[2], strlen(argv[2]));
            if (with_kiosk(list, argv[2], strlen(argv[2])))
                group(list, "kiosk", 5);
        }
        /* The start read what all games share. A long game may have pushed it out since,
         * and while it is still there this costs microseconds. */
        unpack(list);
        /* The game somebody rests on, last: the core reads it at once after a press.
         * A bigger file than that console's largest is left to the core. */
        struct stat game;
        if (argc == 5 && !stat(path(argv[4]), &game) && game.st_size <= largest_game(argv[2], strlen(argv[2])))
            in_memory(argv[4], 128 << 10, true, NULL);
        return 0;
    }
    if (argc == 2 && !strcmp(argv[1], "warm")) {
        warm();
        return 0;
    }
    if (argc == 2 && (!strcmp(argv[1], "unpack") || !strcmp(argv[1], "last"))) {
        static char list[16384];
        ssize_t size = load(FIRST_GAME, list, sizeof list - 1);
        list[size > 0 ? size : 0] = 0;
        if (*argv[1] == 'u' && !access(path(DEV "small-player"), F_OK))
            group(list, "small", 5);    /* apps/player starts first then, and needs little */
        /* The setting "Read ahead" is on the card (the menu writes "on"). Looked at once
         * and here, so that neither PID 1 nor the menu ever waits for the card to learn
         * that it is off. */
        char wish[4];
        wished = *argv[1] == 'l' && load(DATA "Bird/state/read-ahead", wish, sizeof wish) >= 2 && !strncmp(wish, "on", 2);
        if (wished)
            close(open(path(AHEAD_ON), O_WRONLY | O_CREAT | O_CLOEXEC, 0600));
        pid_t other = BIRD_READERS > 1 ? second_reader() : 0;
        (*argv[1] == 'u' ? unpack : last_game)(list);
        if (other > 0)
            waitpid(other, NULL, 0);
        return 0;
    }
    while (argc == 2 && way < COUNT(ways) && strcmp(argv[1], ways[way]))
        way++;
    if (argc != 2 || (way == COUNT(ways) && strcmp(argv[1], "picture")))
        return 2;
    whole = way == 3;
    prepare = way == 1 || whole;
    umask(022);
    bootlog = open(path(BOOTLOG), O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0644);
#ifndef BIRD_READY_TEST
    int null = open("/dev/null", O_RDONLY);
    if (null >= 0)
        dup2(null, 0);
    if (bootlog >= 0) {
        dup2(bootlog, 1);
        dup2(bootlog, 2);
    }
#endif
    if (argc == 2 && !strcmp(argv[1], "picture"))
        return picture();
    if (!way) {
        storage();
        return 0;
    }
    /* The scripts can time each of their steps. */
    if (!access(path(DEV "trace-autostart"), F_OK))
        scripts("their steps are being timed");
    if (prepare)
        prepare_profiles();
    prepare = false;
    if (way != 1) {
        finish();
        /* Only now, so nobody waits for it. The next start need not go through U-Boot. */
        (void)clear_unfinished(path(""));
    }
    return 0;
}
