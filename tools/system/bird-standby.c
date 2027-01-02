/* Fixed H700 software standby. Started by the existing control action,
 * with one process only while asleep. No PID lists, boot service, shell
 * settings transactions or per-input readers. The kernel releases all
 * our input grabs even if the worker is killed. */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <glob.h>
#include <limits.h>
#include <linux/input.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/inotify.h>
#include <sys/ioctl.h>
#include <sys/pidfd.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include "bird-music.h"
#include <sound/asound.h>
#include "bird-charger-start.h"
#ifdef BIRD_CONTRACT_HEADER
#include BIRD_CONTRACT_HEADER
#else
#include "bird-device-contract.h"
#endif
#include "bird-menu-dim.h"
#include "bird-player.h"
#include "bird-playlog.h"
#include "bird-straight-word.h"
#include "bird-wifi-rest.h"
#if __has_include("bird-notice.h") /* console.sh: -I/kit/launcher */
#include "bird-notice.h"
#else
#include "../../launcher/bird-notice.h"
#endif

#define RUN "/run/bird"
#define LID "/run/lid-closed.flag"
#define BUTTON "/run/power-fake-suspend-active.flag"
#define READY RUN "/bird-suspend-resume-ready"
#define WAKE RUN "/standby.wake"
#define STATE RUN "/standby.state"
#define STAY_ON RUN "/stay-on"
#define SESSION RUN "/content-session.pid"
/* A port that closes behind the menu (bird-behind.h). It isn't the game in front, so
 * nothing freezes it. */
#define CLOSING RUN "/content-runner-closing.state"
#define PERF_RECORD RUN "/perf.state" /* a game's power mode, while it has changed something (bird-perf.h) */
#define AWAKE RUN "/stay-awake"
#define AWAKE_JOBS RUN "/stay-awake-jobs" /* a download (bird-jobs.h) */
#define PLAYER_SOUND "/run/bird-player.sound" /* locked while the small player has the sound chip */
#define SCOPE "/usr/bin/bird-scope"
#define GAIN "/usr/bin/bird-gain"
#define SYSTEMCTL "/usr/bin/systemctl"
#define SWAY "/usr/bin/swaymsg"
#define SWAY_SOCKET "/run/0-runtime-dir/sway-ipc.0.sock"
#define LOG "/storage/bird-data/Bird/log/suspend-latest.log"
#define CHOICES "/storage/bird-data/Bird/state"
#define RESUME CHOICES "/resume"
#define OSD RUN "/osd-target"
#define CONFIG "/storage/.config/system/configs/system.cfg"
#define POWER "/sys/class/power_supply"
#define PANEL "/sys/class/backlight/backlight"
#define CPU "/sys/devices/system/cpu"
#define CPU_GOV CPU "/cpufreq/policy0/scaling_governor"
#define GPU_GOV "/sys/devices/platform/soc/1800000.gpu/devfreq/1800000.gpu/governor"
#define GREEN "/sys/class/leds/green:power/brightness"
#define RED "/sys/class/leds/red:status/brightness"
#define INPUT "/dev/input"
#define SUPERVISOR "/flash/bird/supervisor.sh"
#ifndef LID_GRACE_MS /* a pause or a skip must not put it to sleep */
#define LID_GRACE_MS 30000
#endif
#define ASKED RUN "/empty-asked" /* bird-powerstate, before it says "power empty" */
#define GOING RUN "/standby.going" /* an empty battery's switch-off was asked for */
#define EMPTY_LOG "/storage/bird-data/Bird/log/empty-battery.log"
#define STAY_ON_AGAIN 300000    /* ms until it is asked again */
#define VERSION 0x424c5304

enum policy { STOCK, GUARD, NATIVE };
struct settings {
    bool enabled, timed, park, dpms, deep, resume;
    int delay, running;
};
struct snapshot {
    uint32_t version;
    enum policy policy;
    int brightness, maximum, green, red;
    unsigned parked;
    unsigned event;
    int interval;
    dev_t dev;
    ino_t ino;
    bool sway;
    char sink[544];
    char cpu[32], gpu[32];
    char gpu_after[32]; /* what the running game's end puts back, or empty */
};
static const char *online[] = { CPU "/cpu1/online", CPU "/cpu2/online", CPU "/cpu3/online" };
static volatile sig_atomic_t wake = -1;
static int events = -1, inputs = -1, sessions = -1;
static int grabs[64], pad_index = -1;
static bool paused, pad_only, sound_busy;
static bool off; /* the power button is held, or the battery is empty: switch off now */
/* "power empty" (docs/LOW_BATTERY.md): what the pipe said so far. Once the
 * switch-off for an empty battery is under way nothing on it cancels. */
static bool empty, saving, told_other, told_hold, told_empty;
/* "power charger" (docs/CHARGER_START.md): a start the cable made. */
#define CABLE_GONE 10000 /* ms without it, then off */
/* Such a start not yet woken by hand: whoever sleeps, the cable's end switches off. */
#define CHARGER CHARGER_START_SLEEPER
static bool charger;
static volatile sig_atomic_t interrupted;
static struct snapshot saved;

static int64_t now(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_BOOTTIME, &ts);
    return (int64_t)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

static int remaining(int64_t end)
{
    int64_t left = end - now();
    return left <= 0 ? 0 : left < INT_MAX ? (int)left : INT_MAX;
}

static bool exists(const char *path)
{
    return access(path, F_OK) == 0;
}

static bool get(const char *path, char *buf, size_t size)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0)
        return false;
    ssize_t n = read(fd, buf, size);
    close(fd);
    if (n <= 0 || (size_t)n >= size)
        return false;
    if (buf[n - 1] == '\n')
        n--;
    buf[n] = 0;
    return n > 0;
}

static int number(const char *s, int fallback)
{
    char *end;
    long n = strtol(s, &end, 10);
    return *s && !*end && n >= 0 && n <= INT_MAX ? (int)n : fallback;
}

static int value(const char *path)
{
    char buf[32];
    return get(path, buf, sizeof(buf)) ? number(buf, -1) : -1;
}

static bool put(const char *path, const char *s)
{
    int fd = open(path, O_WRONLY | O_TRUNC | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0)
        return false;
    ssize_t n = write(fd, s, strlen(s));
    close(fd);
    return n == (ssize_t)strlen(s);
}

static bool set_level(const char *path, int level)
{
    if (level < 0)
        return false;
    char buf[16];
    snprintf(buf, sizeof(buf), "%d\n", level);
    return put(path, buf);
}

static bool touch(const char *path)
{
    int fd = open(path, O_CREAT | O_WRONLY | O_CLOEXEC | O_NOFOLLOW, 0600);
    return fd >= 0 && !close(fd);
}

static int lock(const char *path, int flags)
{
    int fd = open(path, O_CREAT | O_RDWR | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (fd >= 0 && flock(fd, LOCK_EX | flags)) {
        close(fd);
        fd = -1;
    }
    return fd;
}

/* Only the two user delays vary normally. Honor explicit provider
 * settings, including when storage has just been recovered. */
static struct settings settings(void)
{
    struct settings s = { true, true, true, true, true, true, 900, 900 };
    FILE *file = fopen(CONFIG, "re");
    char *line = NULL;
    size_t cap = 0;
    if (!file)
        return s;
    while (getline(&line, &cap, file) > 0) {
        char *v = strchr(line, '=');
        if (!v)
            continue;
        *v++ = 0;
        v[strcspn(v, "\r\n")] = 0;
        if (!*v)
            continue;
        if (!strcmp(line, "system.suspendmode"))
            s.enabled &= !strcmp(v, "off");
        else if (!strcmp(line, "system.suspend.enable"))
            s.enabled &= !strcmp(v, "1");
        else if (!strcmp(line, "system.suspend.enable_timed_shutdown"))
            s.timed = !strcmp(v, "1");
        else if (!strcmp(line, "system.suspend.park_cores"))
            s.park = !strcmp(v, "1");
        else if (!strcmp(line, "system.suspend.dpms"))
            s.dpms = !strcmp(v, "1");
        else if (!strcmp(line, "system.suspend.deep"))
            s.deep = strcmp(v, "0");
        else if (!strcmp(line, "system.shutdown_delay"))
            s.delay = number(v, 900);
        else if (!strcmp(line, "system.shutdown_delay_running_game"))
            s.running = number(v, 900);
    }
    free(line);
    fclose(file);
    return s;
}

/* What the menu's own rows say (docs/MENU.md), read once for each sleep. */
static void choices(struct settings *s)
{
    char text[8];
    int minutes = get(CHOICES "/off-after", text, sizeof(text)) ? number(text, 0) : 0;
    if (minutes > 0 && minutes <= 24 * 60)
        s->delay = s->running = minutes * 60;
    s->resume = !get(CHOICES "/resume-game", text, sizeof(text)) || strcmp(text, "off");
}

/* Whether a TV shows the picture (docs/HDMI.md). A card without the TV part has
 * no such file. It changes while we run, so read it. */
static bool hdmi(void)
{
    char status[32];
    return get("/sys/module/bird_tv/parameters/picture", status, sizeof(status)) &&
           !strcmp(status, "connected");
}

/* A private RAM record precedes any hardware change. A killed worker
 * therefore cannot strand the panel, governors or a scope on next open. */
static bool remember(void)
{
    int fd = open(STATE ".new", O_CREAT | O_TRUNC | O_WRONLY | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (fd < 0)
        return false;
    bool ok = write(fd, &saved, sizeof(saved)) == sizeof(saved);
    return !close(fd) && ok && !rename(STATE ".new", STATE);
}

static bool recall(void)
{
    int fd = open(STATE, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0)
        return false;
    struct stat st;
    bool ok = !fstat(fd, &st) && S_ISREG(st.st_mode) && !st.st_uid &&
              !(st.st_mode & 077) && st.st_size == sizeof(saved) &&
              read(fd, &saved, sizeof(saved)) == sizeof(saved);
    close(fd);
    return ok && saved.version == VERSION && saved.policy <= NATIVE &&
           saved.interval >= 0 && saved.interval <= 10 && saved.event < 64 &&
           saved.maximum > 0 && saved.maximum <= 65535 &&
           saved.brightness > 0 && saved.brightness <= saved.maximum &&
           !saved.sink[sizeof(saved.sink) - 1] &&
           !saved.cpu[sizeof(saved.cpu) - 1] && !saved.gpu[sizeof(saved.gpu) - 1] &&
           !saved.gpu_after[sizeof(saved.gpu_after) - 1];
}

/* The gpu= of a power mode's record: the governor from before the game. */
static void governor_before(char *gpu, size_t size)
{
    char record[192];
    const char *g = get(PERF_RECORD, record, sizeof(record)) ? strstr(record, "gpu=") : NULL;
    size_t n = g ? strspn(g + 4, "abcdefghijklmnopqrstuvwxyz_") : 0;
    if (n && n < size)
        snprintf(gpu, size, "%.*s", (int)n, g + 4);
}

/* The governor to go back to. A game's own holds only as long as its record: one
 * that ended meanwhile has put the old one back, and it must stay. */
static const char *gpu_awake(void)
{
    return *saved.gpu_after && !exists(PERF_RECORD) ? saved.gpu_after : saved.gpu;
}

static bool capture(struct settings s, enum policy policy)
{
    saved = (struct snapshot){ .version = VERSION, .policy = policy,
        .brightness = value(PANEL "/brightness"), .maximum = value(PANEL "/max_brightness"),
        .green = value(GREEN), .red = value(RED), .sway = s.dpms && exists(SWAY_SOCKET) };
    /* A dimmed menu keeps the level to come back to in its own record. */
    int lit = value(MENU_DIM_RECORD);
    if (lit > 0)
        saved.brightness = lit;
    if (saved.maximum < 1 || saved.maximum > 65535 || saved.brightness < 0)
        return false;
    if (!saved.brightness) {
        saved.brightness = (saved.maximum + 50) / 100;
        if (!saved.brightness)
            saved.brightness = 1;
    }
    if (saved.brightness > saved.maximum)
        saved.brightness = saved.maximum;
    if (!get(CPU_GOV, saved.cpu, sizeof(saved.cpu)))
        saved.cpu[0] = 0;
    /* The record first: a game ending now restores before it removes it. */
    governor_before(saved.gpu_after, sizeof(saved.gpu_after));
    if (!get(GPU_GOV, saved.gpu, sizeof(saved.gpu)))
        saved.gpu[0] = 0;
    for (unsigned i = 0; s.park && i < 3; i++)
        if (value(online[i]) == 1)
            saved.parked |= 1u << i;
    return remember();
}

static void interrupt(int sig)
{
    (void)sig;
    interrupted = 1;
    if (wake >= 0)
        (void)!write(wake, "x", 1);
}

/* Words are read as they come and remembered until held() has judged them. */
static void hear(void)
{
    char said[16];
    ssize_t n;
    while (wake >= 0 && (n = read(wake, said, sizeof(said))) > 0)
        for (ssize_t i = 0; i < n; i++) {
            if (said[i] == 'e')
                empty = told_empty = true;
            else if (said[i] == 'o')
                told_hold = true;
            else
                told_other = true;
        }
}

static bool waking(void)
{
    hear();
    return interrupted || (!(empty && saving) && (told_other || told_hold || told_empty));
}

/* What woke us, once it was only the held button or an empty battery. A wake
 * beside the button wins. */
static bool held(void)
{
    if (interrupted)
        return false;
    hear();
    bool yes = empty || (told_hold && !told_other);
    told_other = told_hold = told_empty = false;
    return yes;
}

/* Only fixed executables and arguments. Bound a late audio service,
 * manager or registration, and let a lid open cancel setup immediately.
 * Never signal a PID read from a file or reaped through another path. */
static int command(int ms, bool cancel, char *out, char *const args[])
{
    int fds[2] = { -1, -1 }, status, result = -1;
    if ((cancel && waking()) || (out && pipe2(fds, O_CLOEXEC | O_NONBLOCK) < 0))
        return -1;
    pid_t pid = fork();
    if (!pid) {
        if (!strcmp(args[0], GAIN)) {
            int fd = open(STATE, O_RDONLY | O_NOFOLLOW);
            if (fd < 0 || dup2(fd, STDIN_FILENO) < 0)
                _exit(126);
            if (fd != STDIN_FILENO)
                close(fd);
        }
        if (out && dup2(fds[1], STDOUT_FILENO) < 0)
            _exit(126);
        execv(args[0], args);
        _exit(127);
    }
    if (out)
        close(fds[1]);
    if (pid > 0) {
        int fd = pidfd_open(pid, 0);
        struct pollfd wait[] = { { fd, POLLIN, 0 }, { cancel ? wake : -1, POLLIN, 0 } };
        int64_t until = now() + ms;
        for (;;) {
            if (fd >= 0 && poll(wait, 2, remaining(until)) > 0) {
                if (wait[0].revents & POLLIN)
                    break;
                /* A word that cancels nothing is read, and the child goes on. */
                if (wait[1].revents == POLLIN && !waking())
                    continue;
            }
            kill(pid, SIGKILL);
            break;
        }
        if (fd >= 0)
            close(fd);
        int rc;
        do {
            rc = waitpid(pid, &status, 0);
        } while (rc == -1 && errno == EINTR);
        if (rc == pid && WIFEXITED(status))
            result = WEXITSTATUS(status);
    }
    if (out) {
        char buf[sizeof(saved.sink)];
        ssize_t n = read(fds[0], buf, sizeof(buf));
        close(fds[0]);
        if (n <= 0 || n >= (ssize_t)sizeof(buf))
            return -1;
        memcpy(out, buf, n);
        out[n] = 0;
    }
    return result;
}

#define run(ms, cancel, ...) command(ms, cancel, NULL, (char *const[]){ __VA_ARGS__, NULL })

/* A player frozen with the sound chip open can silence an alarm. Keep its
 * lock through the freeze, even if its sound thread has yet to start. */
static int sound_away(void)
{
    struct sockaddr_in to = { .sin_family = AF_INET, .sin_port = htons(55355), .sin_addr.s_addr = htonl(INADDR_LOOPBACK) };
    int held = open(PLAYER_SOUND, O_RDONLY | O_CREAT | O_CLOEXEC, 0600);
    if (held < 0)
        return -1;
    if (!flock(held, LOCK_SH | LOCK_NB))
        return held;
    /* Only a conflicting lock means we have to wait. The player can't
     * open the chip without one, even when /run is full. */
    if (errno != EWOULDBLOCK) {
        close(held);
        return -1;
    }
    int fd = socket(AF_INET, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    if (fd >= 0) {
        sendto(fd, "BIRD_SOUND_AWAY", 15, MSG_DONTWAIT, (struct sockaddr *)&to, sizeof(to));
        close(fd);
        int64_t end = now() + 500;
        while (remaining(end) && !waking()) {
            if (!flock(held, LOCK_SH | LOCK_NB))
                return held;
            usleep(5000);
        }
    }
    close(held);
    sound_busy = true;
    return -1;
}

static void pause_app(void)
{
    sound_busy = false;
    if (exists(SESSION) && !waking()) {
        int held = sound_away();
        if (sound_busy)
            return;
        int result = run(2000, true, SCOPE, "pause");
        if (held >= 0)
            close(held);
        paused = result == 0;
        if (result == 2)
            fputs("bird-standby: foreground identity or freezer unavailable\n", stderr);
    }
}

static bool resume_app(void)
{
    paused = false;
    return !exists(RUN "/standby.scope") || !run(2000, false, SCOPE, "resume");
}

/* It saves faster on four cores, and a cut would hurt it. The light is off already. It
 * gets the time that it would get behind the menu, unless somebody opens the lid. */
static bool closed_first(void)
{
    return !exists(CLOSING) || !run(28000, true, SCOPE, "closed");
}

static void mute(void)
{
    char reply[sizeof(saved.sink)];
    if (command(1500, true, reply, (char *const[]){ GAIN, "audible", NULL }) || waking())
        return;
    strcpy(saved.sink, reply);
    /* Record the exact route before submission for crash recovery. */
    if (!remember() || run(1500, true, GAIN, "mute", saved.sink) > 0) {
        saved.sink[0] = 0;
        remember();
    }
}

static bool unmute(void)
{
    return *saved.sink && !run(1500, false, GAIN, "wake", saved.sink);
}

static void drop_grabs(void)
{
    for (unsigned i = 0; i < sizeof(grabs) / sizeof(*grabs); i++) {
        if (grabs[i])
            close(grabs[i] - 1);
        grabs[i] = 0;
    }
}

/* The H700 pad's GPIO buttons remain IRQ-driven. Inhibiting or
 * closing the input device would recalibrate the sticks on wake.
 * Pause only a poller we can both identify and exclusively grab. */
static bool internal_pad(int fd)
{
    struct input_id id;
    char phys[96] = {0};
    return !ioctl(fd, EVIOCGID, &id) &&
           id.bustype == BIRD_DEVICE_INPUT_BUS && id.vendor == BIRD_DEVICE_INPUT_VENDOR &&
           id.product == BIRD_DEVICE_INPUT_PRODUCT && id.version == BIRD_DEVICE_INPUT_VERSION &&
           ioctl(fd, EVIOCGPHYS(sizeof(phys) - 1), phys) > 0 &&
           !strcmp(phys, BIRD_DEVICE_INPUT_MODULE "/input0");
}

static int poll_value(int fd)
{
    char buf[16];
    ssize_t n = pread(fd, buf, sizeof(buf) - 1, 0);
    if (n <= 0)
        return -1;
    buf[n] = 0;
    buf[strcspn(buf, "\n")] = 0;
    return number(buf, -1);
}

static bool sticks(bool resume)
{
    if (resume ? !saved.interval : (pad_index < 0 || !grabs[pad_index]))
        return true;
    unsigned event = saved.interval ? saved.event : (unsigned)pad_index;
    char path[96];
    snprintf(path, sizeof(path), "/sys/class/input/event%u/device/poll", event);
    int fd = open(path, O_RDWR | O_NOFOLLOW | O_CLOEXEC);
    if (fd < 0)
        return errno == ENOENT || errno == ENODEV;
    struct stat st;
    bool ok = false;
    if (fstat(fd, &st))
        goto out;
    if (saved.interval) {
        /* Never restore over a replacement device or a later nonzero
         * user choice. A disconnected device has no worker to restart. */
        if (st.st_dev != saved.dev || st.st_ino != saved.ino) {
            ok = true;
            goto out;
        }
    } else {
        /* A replacement may have reused the index after the grab. */
        if (!internal_pad(grabs[event] - 1))
            goto out;
        int interval = poll_value(fd);
        if (interval <= 0 || interval > 10) {
            ok = interval == 0;
            goto out;
        }
        saved.event = event;
        saved.interval = interval;
        saved.dev = st.st_dev;
        saved.ino = st.st_ino;
        if (!remember()) {
            saved.interval = 0;
            goto out;
        }
    }
    int target = resume ? saved.interval : 0;
    char text[16];
    int len = snprintf(text, sizeof(text), "%d\n", target);
    /* The reference callback can race the store and put 10 back.
     * The source driver leaves interval ownership with input-core. */
    for (unsigned tries = 0; tries < 3; tries++) {
        int current = poll_value(fd);
        if (current == target || (resume && current > 0)) {
            ok = true;
            goto out;
        }
        if (current != (resume ? 0 : saved.interval) ||
            pwrite(fd, text, len, 0) != len)
            break;
    }
    ok = poll_value(fd) == target;
out:
    close(fd);
    return ok;
}

static void pause_sticks(void)
{
    if (!waking() && !sticks(false))
        fputs("bird-standby: analog poll unchanged\n", stderr);
}

static bool wake_input(const char *name)
{
    return !strcmp(name, "axp20x-pek") || !strcmp(name, "gpio-keys-lid");
}

/* Other readers hear nothing once we have the pad, also not that a button comes
 * up behind the closed lid: a game would go on running to the right after the
 * wake, and Menu would count as held (bird-fixed-controls). So they hear it now.
 * On our own pad also the left stick, which the D-pad can be (docs/DPAD_STICK.md). */
static bool was_held; /* something was down when we took the inputs */
static void let_up(int fd, bool pad)
{
    unsigned char keys[KEY_CNT / 8] = {0};
    if (ioctl(fd, EVIOCGKEY(sizeof(keys)), keys) < 0)
        return;
    struct input_event up[35] = {0};
    size_t count = 0;
    for (unsigned code = 0; code < KEY_CNT && count < 32; code++)
        if (keys[code / 8] >> code % 8 & 1)
            up[count++] = (struct input_event){ .type = EV_KEY, .code = code };
    was_held |= count > 0;
    for (unsigned code = ABS_X; pad && code <= ABS_Y; code++) {
        struct input_absinfo axis;
        if (!ioctl(fd, EVIOCGABS(code), &axis) && axis.value)
            up[count++] = (struct input_event){ .type = EV_ABS, .code = code };
    }
    if (!count)
        return;
    count++; /* a SYN_REPORT is all zeros */
    (void)!write(fd, up, count * sizeof(*up));
}

static void grab_inputs(void)
{
    DIR *dir = opendir(INPUT);
    if (!dir)
        return;
    struct dirent *entry;
    while ((entry = readdir(dir))) {
        if (strncmp(entry->d_name, "event", 5))
            continue;
        unsigned index = number(entry->d_name + 5, -1);
        if (index >= sizeof(grabs) / sizeof(*grabs))
            continue;
        if (grabs[index]) {
            struct stat old, current;
            if (!fstat(grabs[index] - 1, &old) &&
                !fstatat(dirfd(dir), entry->d_name, &current, AT_SYMLINK_NOFOLLOW) &&
                old.st_ino == current.st_ino && old.st_dev == current.st_dev)
                continue;
            close(grabs[index] - 1);
            grabs[index] = 0;
            if ((int)index == pad_index)
                pad_index = -1;
        }
        /* Opening and immediately closing a wake input also
         * waits for readers. Avoid that open, still check the actual
         * name from the descriptor before taking an exclusive grab. */
        char sys[96], reported[256];
        snprintf(sys, sizeof(sys), "/sys/class/input/event%u/device/name", index);
        if (get(sys, reported, sizeof(reported)) && wake_input(reported))
            continue;
        int fd = openat(dirfd(dir), entry->d_name, O_RDWR | O_CLOEXEC | O_NONBLOCK | O_NOFOLLOW);
        if (fd < 0)
            continue;
        char name[256] = {0};
        bool ours = ioctl(fd, EVIOCGNAME(sizeof(name) - 1), name) > 0 &&
                    !wake_input(name) && (!pad_only || !strcmp(name, BIRD_DEVICE_INPUT_NAME));
        if (ours)
            let_up(fd, !strcmp(name, BIRD_DEVICE_INPUT_NAME));
        if (ours && !ioctl(fd, EVIOCGRAB, 1)) {
            grabs[index] = fd + 1;
            if (!strcmp(name, BIRD_DEVICE_INPUT_NAME) && internal_pad(fd))
                pad_index = index;
        } else
            close(fd);
    }
    closedir(dir);
}

/* Watch before the first read. A pending selection can publish its
 * active scope while the lid is closed. Existing jobs remain stopped
 * across input hotplug. Never poll the general service or process list. */
static void watch(bool pause)
{
    events = inotify_init1(IN_CLOEXEC | IN_NONBLOCK);
    if (events >= 0) {
        inputs = inotify_add_watch(events, INPUT, IN_CREATE | IN_MOVED_TO | IN_ATTRIB);
        sessions = inotify_add_watch(events, RUN, IN_MOVED_TO | IN_DELETE | IN_CREATE);
    }
    if (pause) {
        grab_inputs();
        pause_app();
    }
}

static void changes(void)
{
    char data[4096] __attribute__((aligned(__alignof__(struct inotify_event))));
    ssize_t n = read(events, data, sizeof(data));
    bool input = false, session = false;
    for (ssize_t i = 0; i < n;) {
        struct inotify_event *e = (struct inotify_event *)(data + i);
        input |= e->wd == inputs || (e->mask & IN_Q_OVERFLOW);
        session |= (e->mask & IN_Q_OVERFLOW) || (e->wd == sessions && e->len &&
                   !strcmp(e->name, "content-session.pid"));
        i += sizeof(*e) + e->len;
    }
    if (input) {
        grab_inputs();
        pause_sticks();
    }
    if (session)
        pause_app();
}

/* Sound behind a dark screen ends here: nobody is looking, and nothing else
 * would stop it before the battery is empty. */
static bool battery_low(void)
{
    char status[32];
    int percent = value(POWER "/battery/capacity");
    return percent >= 0 && percent <= 10 &&
           !(get(POWER "/battery/status", status, sizeof(status)) && !strcmp(status, "Charging"));
}

static bool locked_by_another(const char *path)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0)
        return false;
    bool held = flock(fd, LOCK_SH | LOCK_NB) && errno == EWOULDBLOCK;
    close(fd);
    return held;
}

/* An app holds this lock while its sound should go on (docs/APPS.md,
 * "Stay awake"). Without such an app the file never exists. */
static bool stay_awake(void)
{
    return locked_by_another(AWAKE) && !battery_low();
}

/* A download behind the menu (bird-jobs.h). It has nothing to do with sound. */
static bool job_awake(void)
{
    return locked_by_another(AWAKE_JOBS) && !battery_low();
}

/* Music that goes on after its app (docs/MUSIC.md): the sound, not the app. */
static bool music_awake(void)
{
    return locked_by_another(BIRD_MUSIC_AWAKE) && !battery_low();
}

/* 1 with headphones in the socket, 0 without, -1 when nothing says. */
static int headphones(void)
{
#ifdef JACK_FILE
    return value(JACK_FILE);
#else
    struct snd_ctl_elem_value v = { .id = { .iface = SNDRV_CTL_ELEM_IFACE_CARD, .name = "Headphone Jack" } };
    int fd = open("/dev/snd/controlC0", O_RDONLY | O_CLOEXEC);
    if (fd < 0)
        return -1;
    int failed = ioctl(fd, SNDRV_CTL_IOCTL_ELEM_READ, &v);
    close(fd);
    return failed ? -1 : !!v.value.integer.value[0];
#endif
}

/* Screen off and the sound goes on. An app that sounds keeps running at its
 * clock speeds. For music that plays on its own the open game or film is
 * stopped and the clocks go to their lowest. The volume keys keep working.
 * For a download only that goes on: music without a lock of its own rests, and
 * the clocks stay. Ends on a wake, when the download is over, or a while after
 * the last sound's lock is let go. */
static void play_on(bool for_music)
{
    /* A dying app says nothing, so also listen for its file closing. */
    if (events >= 0)
        sessions = inotify_add_watch(events, RUN, IN_MOVED_TO | IN_DELETE | IN_CREATE | IN_CLOSE_WRITE);
    pad_only = true;
    grab_inputs();
    pause_sticks();
    unlink(BIRD_MUSIC_LOST);
    bool stopped = false, slow = false, sound = for_music, silenced = false;
    int plugged = headphones();
    int64_t silent = 0;
    char lid[8];
    /* With LID AUDIO off an app that is still awake here, such as the scraper,
     * doesn't sound, and the kept music would go on beside it. */
    if (get(BIRD_MUSIC_LID_SETTING, lid, sizeof(lid)) && !strcmp(lid, "off"))
        bird_music_tell("rest");
    while (!waking()) {
        bool app = !silenced && stay_awake(), music = music_awake(), job = job_awake();
        sound |= app || music;
        /* for_music: its lock may be let go before the first look, between two songs. */
        if (!app && (music || for_music || job) && !stopped) {
            stopped = true;
            bird_music_tell(music || for_music ? "alone" : "rest");
        }
        /* Back up again for a download that starts beside the music. A port that still
         * closes saves first. */
        if (slow != (!app && !job && stopped && !exists(CLOSING))) {
            slow = !slow;
            if (*saved.cpu)
                put(CPU_GOV, slow ? "powersave\n" : saved.cpu);
            if (*saved.gpu)
                put(GPU_GOV, slow ? "powersave\n" : gpu_awake());
        }
        /* Every round: a game may open after the lid closed, and a freeze may fail. */
        if (!app && stopped && !paused)
            pause_app();
        /* Headphones gone, so the sound ends here, also an app's own: it would
         * go on from the speaker. */
        int jack = headphones();
        if ((plugged == 1 && jack == 0) || exists(BIRD_MUSIC_LOST)) {
            if (app || music || !job)
                bird_music_tell("unplugged");
            if (!job)
                break;
            /* The download goes on, in silence. An app that sounds stands still
             * for it, and its lock says nothing any more. */
            silenced = true;
            unlink(BIRD_MUSIC_LOST);
            plugged = jack;
            continue;
        }
        plugged = jack;
        if (app || music || job) {
            silent = 0;
        } else {
            if (!sound || battery_low() || (silent && now() - silent >= LID_GRACE_MS))
                break;
            if (!silent)
                silent = now();
        }
        struct pollfd p[] = { { wake, POLLIN, 0 }, { events, POLLIN, 0 } };
        int wait = plugged == 1 ? 1000 : 5000; /* an app may also unlock, which says nothing */
        if (silent && silent + LID_GRACE_MS - now() < wait)
            wait = remaining(silent + LID_GRACE_MS);
        if (poll(p, 2, wait) < 0 || p[0].revents)
            break;
        if (p[1].revents & POLLIN) {
            char data[4096];
            (void)!read(events, data, sizeof(data));
            grab_inputs();
            pause_sticks();
        }
    }
    pad_only = false;
    if (events >= 0)
        sessions = inotify_add_watch(events, RUN, IN_MOVED_TO | IN_DELETE | IN_CREATE);
}

/* On early close keep the kernel randomness wait concurrent with
 * blanking. The application-ready and volume markers also wake us. */
static void boot_audio(void)
{
    if (exists(RUN "/application-contract-ready") && !exists(RUN "/boot-volume-pending"))
        return;
    int64_t end = now() + 5000;
    int random = open("/dev/random", O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    while (remaining(end) && !waking()) {
        struct pollfd p[] = { { wake, POLLIN, 0 }, { events, POLLIN, 0 }, { random, POLLIN, 0 } };
        if (random < 0 && exists(RUN "/application-contract-ready") && !exists(RUN "/boot-volume-pending"))
            break;
        if (poll(p, 3, remaining(end)) <= 0 || p[0].revents)
            break;
        if (p[1].revents & POLLIN)
            changes();
        if (p[2].revents) {
            char byte;
            (void)!read(random, &byte, 1);
            close(random);
            random = -1;
        }
    }
    if (random >= 0)
        close(random);
}

/* Keep the existing diagnostic format. Store observations in RAM until
 * the operation has finished, including dim-panel settle and readiness. */
struct sample {
    const char *stage;
    int raw, power;
    int64_t time;
};
static void deep_report(FILE *f);
static struct sample samples[5];
static unsigned count;

static void record(const char *stage)
{
    if (count < sizeof(samples) / sizeof(*samples))
        samples[count++] = (struct sample){ stage, value(PANEL "/brightness"),
                                            value(PANEL "/bl_power"), now() };
}

static void report(void)
{
    FILE *f = fopen(LOG, "we");
    if (!f)
        return;
    for (unsigned i = 0; i < count; i++) {
        struct sample *s = &samples[i];
        fprintf(f, "bird-suspend stage=%s raw=%d bl_power=%d boottime_s=%lld.%03lld\n",
                s->stage, s->raw, s->power, (long long)s->time / 1000, (long long)s->time % 1000);
    }
    deep_report(f);
    fclose(f);
}

#include "bird-amp.h"

/* A handheld that sleeps is no hang (docs/HANG_GUARD.md). */
#define HANG_ASLEEP "/sys/kernel/bird_hang/asleep"

static void park(void)
{
    put(HANG_ASLEEP, "1\n");
    if (*saved.cpu)
        put(CPU_GOV, "powersave\n");
    if (*saved.gpu)
        put(GPU_GOV, "powersave\n");
    for (unsigned i = 0; i < 3 && !waking(); i++)
        if (saved.parked & (1u << i))
            set_level(online[i], 0);
    if (!waking())
        amp_off();
}

static void unpark(void)
{
    if (*saved.cpu)
        put(CPU_GOV, saved.cpu);
    if (*saved.gpu)
        put(GPU_GOV, gpu_awake());
    for (unsigned i = 0; i < 3; i++)
        if ((saved.parked & (1u << i)) && value(online[i]) == 0)
            set_level(online[i], 1);
    put(HANG_ASLEEP, "0\n");
}

#define WIFI_SWITCH "/storage/bird-data/Bird/state/wifi-on"
#define NETPLAY RUN "/netplay"

static void wifi_rest(bool sleeping)
{
    if (exists(WIFI_SWITCH) && !exists(NETPLAY))
        wifi_radio_wanted(sleeping);
}

static bool restore(void)
{
    bird_music_tell("wake");
    record("resume-request");
    /* Complete evdev reader waits on the retained CPU before bringing
     * back the others. Keep the foreground frozen until input is ready. */
    drop_grabs();
    unpark();
    bool ok = sticks(true);
    ok &= resume_app();
    wifi_rest(false);
    if (saved.sway)
        run(1000, false, SWAY, "-s", SWAY_SOCKET, "output * power on");
    record("provider-return");
    int strike = (saved.maximum * 10 + 50) / 100;
    /* Existing H700 physical gate. Raw zero is never a lit level.
     * Dim levels need a 10% strike for 50 ms after panel blanking. */
    bool panel = set_level(PANEL "/bl_power", 0);
    if (saved.brightness < strike) {
        set_level(PANEL "/brightness", strike);
        record("wake-strike");
        struct timespec left = { 0, 50000000 };
        while (nanosleep(&left, &left) && errno == EINTR) {}
    }
    unlink(MENU_DIM_RECORD);
    panel &= set_level(PANEL "/brightness", saved.brightness);
    record("restored");
    set_level(GREEN, saved.green);
    set_level(RED, saved.red);
    amp_back();
    unmute();
    if (!panel || !ok)
        return false;
    unlink(STATE);
    /* What came for the menu while the screen was dark. */
    if (exists(BIRD_NOTICE_FILE))
        bird_notice_look();
    return true;
}

/* A powered session can outlast its timer at the 70% cap. Preserve the
 * installed service and native readiness contracts separately. Unknown
 * power information is not permission to initiate a shutdown. */
static bool protected(enum policy policy)
{
    char status[32];
    int usb = value(POWER "/axp20x-usb/online");
    if ((usb != 0 && usb != 1) || !get(POWER "/battery/status", status, sizeof(status)) ||
        (strcmp(status, "Discharging") && strcmp(status, "Not charging") && strcmp(status, "Full")))
        return true;
    if (usb && policy == NATIVE)
        return exists("/run/bird-powerstate/charge-ready");
    if (usb && policy == GUARD)
        return run(1500, true, SYSTEMCTL, "is-active", "--quiet", "bird-charge-limit.service") != 3;
    return false;
}

/* A scope can be empty after a failed save or a killed writer. Its
 * invocation stays unresolved across wake and later timer attempts. */
static bool saves_complete(void)
{
    DIR *dir = opendir(RUN);
    if (!dir)
        return false;
    errno = 0;
    struct dirent *e;
    while ((e = readdir(dir)))
        if (!strncmp(e->d_name, "unsaved-", 8))
            break;
    bool ok = !e && !errno;
    return !closedir(dir) && ok;
}

/* The game that is running, for the next start: the last line of the log the
 * menu keeps (docs/RECENT_GAMES.md). RetroArch and PPSSPP open a game where
 * it was left, but RetroArch can't do that for DOS. */
static bool last_game(char *line, size_t size)
{
    char osd[16], log[192];
    if (!exists(SESSION) || !get(OSD, osd, sizeof(osd)))
        return false;
    int fd = open(player_file(log, sizeof(log), "recent.txt"), O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0)
        return false;
    off_t end = lseek(fd, 0, SEEK_END);
    off_t at = end < (off_t)size ? 0 : end - (off_t)size + 1;
    ssize_t n = end <= 0 ? -1 : pread(fd, line, (size_t)(end - at), at);
    close(fd);
    /* Only the last line can name the running game. If the tail was
     * lost, a line from an earlier session must not take its place. */
    if (n <= 0 || n != end - at)
        return false;
    while (n > 0 && (line[n - 1] == '\n' || line[n - 1] == '\r'))
        n--;
    ssize_t start = n;
    while (start && line[start - 1] != '\n')
        if ((unsigned char)line[--start] < 32 || line[start] == 127)
            return false;
    if (start == n || (!start && at))
        return false;
    memmove(line, line + start, (size_t)(n - start));
    line[n - start] = 0;
    if (strcmp(osd, "retroarch"))
        return !strncmp(line, "/storage/roms/PSP/", 18);
    return !strncmp(line, "/storage/roms/", 14) && strncmp(line, "/storage/roms/DOS/", 18);
}

/* The menu opens that game at the next start and removes this first. A power
 * cut before the shutdown has synced it only means that the menu comes up. */
static void leave_note(const char *line)
{
    int fd = open(RESUME, O_CREAT | O_TRUNC | O_WRONLY | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (fd < 0)
        return;
    bool ok = dprintf(fd, "%s\n", line) > 0;
    if (close(fd) || !ok)
        unlink(RESUME);
}

static bool start_word(uint32_t word)
{
    char path[] = BIRD_CLOCK_FILE;
    int fd = -1;
    for (int i = 0; fd < 0 && i < 8; i++) {
        path[BIRD_CLOCK_DIGIT] = (char)('0' + i);
        fd = open(path, O_WRONLY | O_CLOEXEC);
    }
    if (fd < 0)
        return false;
    bool ok = pwrite(fd, &word, sizeof(word), BIRD_STRAIGHT_AT) == (ssize_t)sizeof(word);
    if (!ok)
        perror("bird-standby: the start's word");
    close(fd);
    return ok;
}

/* With Bird/dev/resume-picture, the next start is told before its card is
 * ready that it goes into a game, so that it shows no menu first. Only the menu
 * program built with -DBIRD_STRAIGHT reads the word (docs/RECENT_GAMES.md). */
static bool go_straight_next(bool note)
{
    char text[2048], choice[16];
    if (access("/storage/bird-data/Bird/dev/resume-picture", F_OK) ||
        !access(CHOICES "/player", F_OK) || !access(CHOICES "/lock", F_OK) ||
        (!note && (!get(CHOICES "/resume-game", choice, sizeof(choice)) || strncmp(choice, "always", 6))) ||
        !get("/proc/cmdline", text, sizeof(text)))
        return false;
    uint32_t word = bird_straight_word(text);
    return word && start_word(word);
}

/* An app that must ring holds a shared lock while its time is near (docs/APPS.md). The
 * kernel drops it with the app. Below 10% a clean switch-off is worth more than an alarm. */
static bool stay_on(void)
{
    int fd = open(STAY_ON, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0)
        return false;
    bool held = flock(fd, LOCK_EX | LOCK_NB) && errno == EWOULDBLOCK;
    close(fd);
    return held && value(POWER "/battery/capacity") > 10;
}

#include "bird-deep.h"

/* Only a battery that really charges cancels: a cable too weak for that
 * would cancel again and again until the battery ends. */
static bool charging(void)
{
    char status[32];
    return get(POWER "/battery/status", status, sizeof(status)) && !strcmp(status, "Charging");
}

/* Cancelled by a cable. bird-powerstate says it again if the cable goes. */
static bool forget_asked(void)
{
    unlink(ASKED);
    return false;
}

/* However an empty battery's run ends, if it did not switch off the file goes,
 * so bird-powerstate says it again. */
static void unsaid(void)
{
    if (empty && !exists(GOING))
        unlink(ASKED);
}

/* What Quit > Shutdown copies to Bird/unsaved (claim_settled in supervisor.sh),
 * without its refusals. A copy that fails leaves a line behind. */
static void keep_saves(void)
{
    if (!run(70000, false, SUPERVISOR, "--keep-saves"))
        return;
    FILE *f = fopen(EMPTY_LOG, "ae");
    if (f) {
        fprintf(f, "switched off with an empty battery: a save could not be kept, boottime_s=%lld\n",
                (long long)now() / 1000);
        fclose(f);
    }
}

/* Asked for with the button, it goes ahead on a cable and with a TV, as
 * Quit > Shutdown does. Saves are waited for either way. */
static bool poweroff(enum policy policy, struct settings s)
{
    char game[4600];
    hear();
    /* An empty battery goes on with a TV. Charging cancels it, until the game
     * is told to leave. */
    if (empty ? charging() || interrupted : (!off && (hdmi() || protected(policy))) || waking())
        return empty ? forget_asked() : false;
    saving = true;
    bool note = s.resume && last_game(game, sizeof(game));
    /* Give the normal foreground exit its full save grace before the
     * ordered shutdown. Never force power off on an ambiguous exit. */
    unpark();
    bool ok = sticks(true);
    ok &= resume_app();
    /* The last moment a cable can cancel: the game is not told to leave yet. */
    if (empty && charging()) {
        saving = false;
        return forget_asked();
    }
    ok &= closed_first();
    bool left = false;
    if ((ok || empty) && exists(SESSION) && !waking())
        left = true,
        /* Longer than the 21 seconds bird-scope allows a live save. */
        ok = !run(26000, false, "/flash/bird/bird-fixed-control-exit.sh") && !exists(SESSION);
    /* The game leaves its state to a writer. Waking cancels only the wait.
     * A game not yet told to leave gets that first, below. */
    if ((ok || empty) && !waking() && (!exists(SESSION) || (empty && left)))
        run(100000, true, SCOPE, "save");
    hear();
    /* "Empty" may have come behind a press that had already stopped the exit. */
    if (empty && !left && exists(SESSION)) {
        run(26000, false, "/flash/bird/bird-fixed-control-exit.sh");
        run(100000, true, SCOPE, "save");
    }
    /* Said during the save: a TV that came meanwhile does not hold it up. */
    off = off || empty;
    /* Staying on with an empty battery would lose what is only in RAM, and
     * cut the card off hard: keep what can be kept and go. */
    if (empty && !saves_complete())
        keep_saves();
    if (empty || (ok && !waking() && !exists(SESSION) && saves_complete())) {
        bool released = unmute();
        /* A game whose newest save may lie in Bird/unsaved doesn't open by itself. */
        note = note && !exists(SESSION) && saves_complete();
        if (note)
            leave_note(game);
        if ((off || (!hdmi() && !protected(policy))) && !waking()) {
            /* Before the request: once it is made we may be gone. */
            bool straight = go_straight_next(note);
            /* bird-init may end us before systemctl has answered: a SIGTERM
             * here is the switch-off itself, so nothing is taken back. */
            if (!run(2000, true, SYSTEMCTL, "--no-block", "start", "poweroff.target") || interrupted) {
                if (empty)
                    touch(GOING);
                return true;
            }
            if (straight)
                start_word(0);
        }
        if (note)
            unlink(RESUME);
        if (released)
            run(1500, true, GAIN, "mute", saved.sink);
    }
    saving = false;
    if (!off && !waking()) {
        pause_app();
        park();
        pause_sticks();
    }
    return false;
}

#include <linux/fb.h>
#include <sys/mman.h>
#include "bird-charge-picture.h"
#define PICTURE_MS 5000

/* Reads what the grabbed inputs have. True for a button going down, or, with
 * held, one that already was. */
static bool pressed(bool held_too)
{
    bool any = held_too && was_held;
    for (unsigned i = 0; i < sizeof(grabs) / sizeof(*grabs); i++) {
        if (!grabs[i])
            continue;
        struct input_event e;
        while (read(grabs[i] - 1, &e, sizeof(e)) == sizeof(e))
            any |= e.type == EV_KEY && e.value == 1;
    }
    return any;
}

/* The battery, for a few seconds. The menu's picture goes back once the panel
 * is dark. False when a button or a wake ended it: then it is an ordinary
 * start and nothing was changed. */
static bool show_battery(void)
{
    struct fb_var_screeninfo var;
    struct fb_fix_screeninfo fix;
    uint32_t *map = MAP_FAILED, *kept = NULL;
    size_t page = PICTURE_WIDTH * PICTURE_HEIGHT * 4, length = page;
    unsigned stride = PICTURE_WIDTH, top = 0;
    int fd = open("/dev/fb0", O_RDWR | O_CLOEXEC);
    /* The panel is fixed; only the page shown and its stride are asked. */
    if (fd >= 0 && !ioctl(fd, FBIOGET_VSCREENINFO, &var) && !ioctl(fd, FBIOGET_FSCREENINFO, &fix)) {
        if (var.bits_per_pixel == 32 && var.xres == PICTURE_WIDTH && var.yres == PICTURE_HEIGHT) {
            stride = fix.line_length / 4;
            top = var.yoffset;
            length = (size_t)fix.line_length * (top + PICTURE_HEIGHT);
        } else {
            close(fd);
            fd = -1;
        }
    }
    if (fd >= 0)
        map = mmap(NULL, length, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (map != MAP_FAILED)
        kept = malloc((size_t)stride * PICTURE_HEIGHT * 4);
    grab_inputs();
    bool go = !pressed(true);
    bool drawn = go && kept;
    if (drawn) {
        memcpy(kept, map + (size_t)top * stride, (size_t)stride * PICTURE_HEIGHT * 4);
        charge_picture(map + (size_t)top * stride, stride, value(POWER "/battery/capacity"));
    }
    int64_t end = now() + PICTURE_MS;
    while (go && remaining(end)) {
        struct pollfd p[65] = { { wake, POLLIN, 0 } };
        unsigned n = 1;
        for (unsigned i = 0; i < sizeof(grabs) / sizeof(*grabs); i++)
            if (grabs[i])
                p[n++] = (struct pollfd){ grabs[i] - 1, POLLIN, 0 };
        if (poll(p, n, remaining(end)) <= 0)
            break;
        if (p[0].revents)
            hear(); /* "empty" is remembered */
        go = !p[0].revents && !waking() && !pressed(false);
        for (unsigned i = 1; i < n; i++)
            if (p[i].revents & (POLLERR | POLLHUP))
                end = now();
    }
    /* A game may have come meanwhile: it is never covered. */
    go = go && !exists(SESSION);
    if (go)
        set_level(PANEL "/bl_power", 4);
    /* Not pressed at the start: nothing was drawn, and kept holds nothing. */
    if (drawn)
        memcpy(map + (size_t)top * stride, kept, (size_t)stride * PICTURE_HEIGHT * 4);
    if (!go)
        drop_grabs();
    free(kept);
    if (map != MAP_FAILED)
        munmap(map, length);
    if (fd >= 0)
        close(fd);
    return go;
}

static bool standby(enum policy policy, struct settings s)
{
    record("saved");
    set_level(PANEL "/bl_power", 4);
    set_level(GREEN, 0);
    set_level(RED, 0);
    /* An app's work after a game doesn't run while asleep. */
    if (exists("/sys/fs/cgroup/system.slice/bird-hook-after-game.scope"))
        run(2500, false, SCOPE, "hook", "stop", "after-game");
    bool app = !off && stay_awake();
    bool music = !app && !off && music_awake();
    bool awake = app || music || (!off && job_awake());
    watch(!awake);
    if (saved.sway)
        run(1000, true, SWAY, "-s", SWAY_SOCKET, "output * power off");
    if (!off) {
        bird_playlog('s', 1); /* the screen is off, with or without sound */
        /* bird-powerstate doesn't count a sleep towards the battery's rate. */
        int slept = open("/run/bird/slept", O_WRONLY | O_CREAT | O_CLOEXEC, 0600);
        if (slept >= 0)
            close(slept);
    }
    if (awake) {
        play_on(music);
        /* Woken, or the button is now held, before the app let go. */
        if (waking() || empty) {
            off = held();
            return off && poweroff(policy, s);
        }
        grab_inputs();
        if (!paused)
            pause_app();
    }
    if (!off)
        bird_music_tell("rest"); /* it would play on unheard */
    if (!off && battery_low())
        bird_music_tell("stop"); /* and its place in the file is saved (docs/MUSIC.md) */
    if (!off) {
        boot_audio();
        mute();
        closed_first();
        if (!waking())
            park();
        pause_sticks();
        /* Last, and after whatever played on with the screen off has ended. */
        wifi_rest(true);
    }
    int64_t end = now() + 1000LL * (paused || exists(SESSION) ? s.running : s.delay);
    int64_t limit = 0, unplugged = 0;
    unsigned refused = 0;
    while (!off && !waking()) {
        /* Started by the cable, so without it there is nothing to stay on for. The
         * lid's sleeper hears of it from the file; making it wakes our poll. */
        bool by_cable = charger || exists(CHARGER);
        if (by_cable) {
            if (value(POWER "/axp20x-usb/online") != 0)
                unplugged = 0;
            else if (!unplugged)
                unplugged = now();
            else if (now() - unplugged >= CABLE_GONE) {
                off = true;
                break;
            }
        }
        bool due = s.timed && !remaining(end) && !unplugged;
        if (due && stay_on())
            end = now() + STAY_ON_AGAIN;
        else if (due) {
            /* Sleep deeply instead of powering off, for a while. A cable
             * starts that while over. */
            if (!limit || value(POWER "/axp20x-usb/online") == 1)
                limit = now() + 1000LL * DEEP_LIMIT;
            int left = remaining(limit) / 1000;
            bool again = false;
            if (s.deep && left > 60 && deep_allowed(policy)) {
                /* A wake event can refuse a sleep. Try again a few times. */
                refused = deep_sleep(policy, left) ? 0 : refused + 1;
                again = refused < 5;
            }
            if (!again && poweroff(policy, s))
                return true;
            end = now() + (again ? DEEP_SETTLE : 30000);
        }
        struct pollfd p[] = { { wake, POLLIN, 0 }, { events, POLLIN, 0 } };
        int wait = s.timed ? remaining(end) : -1;
        if (sound_busy && (wait < 0 || wait > 1000))
            wait = 1000;
        if (by_cable && (unplugged || wait < 0 || wait > CABLE_GONE / 2))
            wait = CABLE_GONE / 2;
        if (poll(p, 2, wait) < 0 || p[0].revents)
            break;
        if (sound_busy && !p[1].revents)
            pause_app();
        if (p[1].revents & POLLIN)
            changes();
    }
    /* A save that failed lights the screen again instead. */
    off = off || held();
    return off && poweroff(policy, s);
}

static void clear_flags(void)
{
    unlink(LID);
    unlink(BUTTON);
    unlink(WAKE);
    unlink(CHARGER);
}

/* A dispatch that ends with nothing asleep leaves no note of the cable behind: the
 * next sleep, hours later, would switch off with it. */
static int nothing_sleeps(int owner)
{
    if (owner >= 0)
        unlink(CHARGER);
    return 0;
}

/* Dispatchers serialize only the short transition. The sleeper holds
 * the owner lock, never the dispatch lock, and waits on a private FIFO.
 * A wake opens no other process's files and never relies on a PID. */
static void tell(const char *what)
{
    int fd = open(WAKE, O_WRONLY | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC);
    if (fd >= 0) {
        (void)!write(fd, what, 1);
        close(fd);
    }
}

static int resume(int owner)
{
    unlink(READY);
    if (owner < 0) {
        tell("w");
        owner = lock(RUN "/standby.owner", 0);
        if (owner < 0)
            return 1;
        /* It switched off for an empty battery: the screen stays dark. */
        if (exists(GOING))
            return 0;
    }
    /* Missing worker or incomplete restore. This includes a crash
     * after a successful freeze but before parking the last core. */
    bool recovered = exists(STATE);
    if (recovered && (!recall() || !restore()))
        return 1;
    clear_flags();
    if (!touch(READY))
        return 1;
    if (recovered) {
        bird_playlog('w', 0);
        report();
    }
    return 0;
}

int main(int argc, char **argv)
{
    enum policy policy;
    if (argc < 3 || getuid() != 0)
        return 2;
    if (!strcmp(argv[1], "stock"))
        policy = STOCK;
    else if (!strcmp(argv[1], "guard"))
        policy = GUARD;
    else if (!strcmp(argv[1], "native"))
        policy = NATIVE;
    else
        return 2;
    bool button = argc == 3 && !strcmp(argv[2], "power");
    bool lid = argc == 4 && !strcmp(argv[2], "lid");
    bool still = lid && !strcmp(argv[3], "still"); /* our own, see the end, and bird-dev's when a TV lets go */
    empty = argc == 4 && !strcmp(argv[2], "power") && !strcmp(argv[3], "empty");
    off = empty || (argc == 4 && !strcmp(argv[2], "power") && !strcmp(argv[3], "hold"));
    charger = argc == 4 && !strcmp(argv[2], "power") && !strcmp(argv[3], "charger");
    if (!button && !off && !charger && !(lid && (still || !strcmp(argv[3], "close") || !strcmp(argv[3], "open"))))
        return 2;

    umask(077);
    signal(SIGPIPE, SIG_IGN);
    signal(SIGCHLD, SIG_DFL);
    setenv("LC_ALL", "C", 1);
    setenv("PULSE_SERVER", "unix:/run/0-runtime-dir/pulse/native", 1);
    if (mkdir(RUN, 0700) && errno != EEXIST)
        return 1;
    atexit(unsaid);
    int dispatch = lock(RUN "/standby.lock", 0);
    if (dispatch < 0)
        return 1;
    /* With a TV or in a game a charger start is nothing. */
    if (exists(GOING) || (charger && (exists(SESSION) || hdmi())))
        return 0;
    if (((button || off || charger) && !empty && exists(LID)) || (still && !exists(LID))) {
        /* The lid's sleeper, if one is there, learns of the cable from the note. */
        if (charger && lock(RUN "/standby.owner", LOCK_NB) < 0 && errno == EWOULDBLOCK)
            (void)touch(CHARGER);
        return 0;
    }
    int owner = lock(RUN "/standby.owner", LOCK_NB);
    if (owner < 0 && errno != EWOULDBLOCK)
        return 1;
    /* The press already put it to sleep, unless that is switched off. */
    if (off && owner < 0) {
        tell(empty ? "e" : "o");
        if (!empty)
            return 0;
        /* It may be on its way back from a wake and never read that: wait
         * for it to end, and do it ourselves unless it switched off. */
        owner = lock(RUN "/standby.owner", 0);
        if (owner < 0)
            return 1;
        /* Switched off by the other one, or cancelled by a cable there. */
        if (exists(GOING) || !exists(ASKED))
            return 0;
    }
    /* Something else already sleeps: it learns of the cable. Or a sleep was left unfinished. */
    if (charger && (owner < 0 || exists(STATE))) {
        if (owner < 0)
            (void)touch(CHARGER);
        return nothing_sleeps(owner);
    }
    if ((button && exists(BUTTON)) || (lid && !strcmp(argv[3], "open")))
        return resume(owner);
    struct settings s = settings();
    choices(&s);
    if (!s.enabled && !off && !charger)
        return nothing_sleeps(owner);
    if (lid && !touch(LID))
        return 1;
    if (owner < 0 || (hdmi() && !off))
        return nothing_sleeps(owner);
    if (((button || off || charger) && !touch(BUTTON)) || (charger && !touch(CHARGER)))
        return 1;
    unlink(READY);
    unlink(WAKE);
    if (mkfifo(WAKE, 0600) || (wake = open(WAKE, O_RDWR | O_CLOEXEC | O_NONBLOCK)) < 0 ||
        (exists(STATE) ? !recall() : !capture(s, policy))) {
        clear_flags();
        return 1;
    }
    signal(SIGTERM, interrupt);
    signal(SIGHUP, interrupt);
    signal(SIGINT, interrupt);
    close(dispatch);
    bool dark = !charger || show_battery();
    /* An empty battery said during the picture switches off, whatever ended it. */
    if (charger && empty)
        off = true;
    else if (!dark) {
        unlink(STATE);
        unlink(BUTTON);
        unlink(WAKE);
        close(owner);
        if (exists(SESSION))
            unlink(CHARGER);
        /* The lid may have been shut during the picture, and nothing would say so again. */
        if (exists(LID))
            execl("/usr/bin/bird-standby", argv[0], argv[1], "lid", "still", NULL);
        unlink(CHARGER);
        return 0;
    }
    if (standby(saved.policy, s))
        return 0;
    /* Nobody woke it: switching off failed. */
    bool failed = off && (!waking() || held());
    if (!restore())
        return 1;
    if (!off)
        bird_playlog('w', 0);
    if (failed) {
        unlink(BUTTON);
        unlink(WAKE);
    } else
        clear_flags();
    close(owner);
    report();
    /* The lid may have been shut meanwhile, and nothing would say so again. */
    if (failed && exists(LID))
        unsaid(),
        execl("/usr/bin/bird-standby", argv[0], argv[1], "lid", "still", NULL);
    return 0;
}
