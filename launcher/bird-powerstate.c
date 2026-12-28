/*
 * Fixed RG34XX-SP power policy and power light.
 *
 * Freestanding AArch64 Linux: no libc, shell, configuration parser or
 * two-second status polling.  The process sleeps in ppoll(2) until the kernel reports a power-supply event.  The
 * reference driver has no capacity-change event. Keep its 40-second
 * discharging check for the power light. The source
 * driver also notifies on gauge changes. Reconcile the charger on those
 * events and retain the powered ten-second fallback in the same loop.
 *
 * ROCKNIX's H700 profile disables charging LED changes, and both its charger
 * branch and default battery branch resolve to simple_ondemand.  Therefore
 * nothing here writes CPU or GPU policy: bird-ready sets it once at start and
 * a launch owns its own changes.
 */

#include "bird-battery-empty.h"
#include "bird-battery-policy.h"
#ifndef BIRD_RELEASE_BUILD
#define BIRD_RELEASE_BUILD 0 /* payload.py's release builds give 1 */
#endif
#include "bird-charger-start.h"
#include "bird-timeleft.h"

typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long u64;
typedef signed long s64;

#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_WRONLY 1
#define O_CREAT 0100
#define O_TRUNC 01000
#define O_NONBLOCK 04000
#define O_EXCL 0200
#define O_NOFOLLOW 0100000
#define O_PATH 010000000

#define POLLIN 0x0001
#define POLLERR 0x0008
#define POLLHUP 0x0010
#define AF_NETLINK 16
#define SOCK_DGRAM 2
#define NETLINK_KOBJECT_UEVENT 15
#define CLOCK_BOOTTIME 7

/* The power light is green, and red at or below this charge. The menu's POWER
 * LIGHT row turns off the green and BATTERY LIGHT the red. A message says
 * the battery is low either way, once until the cable comes. */
#define LOW_PERCENT 35
#define CAPACITY_SECONDS 40

#define CPU_GOVERNOR \
    "/sys/devices/system/cpu/cpufreq/policy0/scaling_governor"
#define CPU_MIN "/sys/devices/system/cpu/cpufreq/policy0/scaling_min_freq"
#define CPU_MAX "/sys/devices/system/cpu/cpufreq/policy0/scaling_max_freq"
#define GPU_ROOT "/sys/devices/platform/soc/1800000.gpu/devfreq/1800000.gpu"
#define GPU_GOVERNOR GPU_ROOT "/governor"
#define GPU_MIN GPU_ROOT "/min_freq"
#define GPU_MAX GPU_ROOT "/max_freq"
#define BATTERY_STATUS "/sys/class/power_supply/battery/status"
#define BATTERY_CAPACITY "/sys/class/power_supply/battery/capacity"
#define GREEN_LED "/sys/class/leds/green:power/brightness"
#define RED_LED "/sys/class/leds/red:status/brightness"
/* Present from before the standby worker blanks until after it has put
 * its own LED and panel snapshot back. */
#define STANDBY_STATE "/run/bird/standby.state"
#define LOW_LIGHT_NAME "low-light"
#define LOW_LIGHT_PATH BATTERY_STATE "/" LOW_LIGHT_NAME
#define POWER_LIGHT_NAME "power-light"
#define POWER_LIGHT_PATH BATTERY_STATE "/" POWER_LIGHT_NAME
/* The estimate the menus read, the rate kept over a restart, and the mark
 * bird-standby leaves when the screen went off. */
#define LEFT_PATH "/run/bird/battery-left"
#define LEFT_NEW "/run/bird/battery-left.new"
#define RATE_PATH BATTERY_STATE "/battery-rate"
#define RATE_NEW BATTERY_STATE "/battery-rate.new"
#define SLEPT_PATH "/run/bird/slept"
/* Who shows the game, and the menu's waiting notice. */
#define OSD_TARGET "/run/bird/osd-target"
#define NOTICE_PATH "/run/bird/menu-notice"
#define NOTICE_NEW "/run/bird/menu-notice.battery"

struct timespec {
    s64 sec;
    s64 nsec;
};

struct itimerspec {
    struct timespec interval;
    struct timespec value;
};

struct pollfd {
    int fd;
    short events;
    short revents;
};

struct sockaddr_nl {
    u16 family;
    u16 padding;
    u32 pid;
    u32 groups;
};

static int event_fd = -1;
static int timer_fd = -1;
static int discharging = -1;
static int capacity = -1;
static int low_state;
static int green_off, red_off;
static int low_said;

static long syscall6(long number, long a0, long a1, long a2,
                     long a3, long a4, long a5) {
    register long x0 __asm__("x0") = a0;
    register long x1 __asm__("x1") = a1;
    register long x2 __asm__("x2") = a2;
    register long x3 __asm__("x3") = a3;
    register long x4 __asm__("x4") = a4;
    register long x5 __asm__("x5") = a5;
    register long x8 __asm__("x8") = number;
    __asm__ volatile("svc 0" : "+r"(x0)
                     : "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x5),
                       "r"(x8)
                     : "memory", "cc");
    return x0;
}

static long sys_open(const char *path, int flags, int mode) {
    return syscall6(56, AT_FDCWD, (long)path, flags, mode, 0, 0);
}

static long sys_close(int fd) {
    return syscall6(57, fd, 0, 0, 0, 0, 0);
}

static long sys_read(int fd, void *buffer, u64 length) {
    return syscall6(63, fd, (long)buffer, (long)length, 0, 0, 0);
}

static long sys_write(int fd, const void *buffer, u64 length) {
    return syscall6(64, fd, (long)buffer, (long)length, 0, 0, 0);
}

static long sys_ppoll(struct pollfd *fds, u64 count) {
    return syscall6(73, (long)fds, (long)count, 0, 0, 0, 0);
}

static long sys_timerfd_create(int clock, int flags) {
    return syscall6(85, clock, flags, 0, 0, 0, 0);
}

static long sys_timerfd_settime(int fd, const struct itimerspec *value) {
    return syscall6(86, fd, 0, (long)value, 0, 0, 0);
}

static long sys_socket(int domain, int type, int protocol) {
    return syscall6(198, domain, type, protocol, 0, 0, 0);
}

static long sys_bind(int fd, const struct sockaddr_nl *address, u32 length) {
    return syscall6(200, fd, (long)address, length, 0, 0, 0);
}

static void sys_exit(int status) __attribute__((noreturn));

/* The playtime journal (docs/PLAYTIME.md). */
#define PL_OPEN(path, flags) ((int)sys_open(path, flags, 0644))
#define PL_READ(fd, buf, n) sys_read(fd, buf, n)
#define PL_WRITE(fd, buf, n) sys_write(fd, buf, n)
#define PL_CLOSE(fd) sys_close(fd)
#define PL_SYNC(fd) ((void)(fd))
#define PL_APPEND (O_WRONLY | 02000 /* O_APPEND */ | O_CREAT)
static void pl_now(long long *uptime, long long *epoch) {
    struct timespec up = {0, 0}, wall = {0, 0};
    syscall6(113, CLOCK_BOOTTIME, (long)&up, 0, 0, 0, 0);
    syscall6(113, 0 /* CLOCK_REALTIME */, (long)&wall, 0, 0, 0, 0);
    *uptime = up.sec;
    *epoch = wall.sec;
}
#define PL_NOW(up, epoch) pl_now(up, epoch)
#include "bird-playlog.h"

static void sys_exit(int status) {
    syscall6(93, status, 0, 0, 0, 0, 0);
    for (;;) {}
}

static u64 string_length(const char *text) {
    u64 length = 0;
    while (text[length]) length++;
    return length;
}

static int string_starts_with(const char *text, const char *prefix) {
    while (*prefix) {
        if (*text++ != *prefix++) return 0;
    }
    return 1;
}

static int string_equal_bounded(const char *left, u64 left_length,
                                const char *right) {
    u64 index = 0;
    while (index < left_length && right[index]) {
        if (left[index] != right[index]) return 0;
        index++;
    }
    return index == left_length && right[index] == 0;
}

static void write_all(int fd, const char *buffer, u64 length) {
    while (length) {
        long written = sys_write(fd, buffer, length);
        if (written <= 0) return;
        buffer += written;
        length -= (u64)written;
    }
}

/* bird-init keeps these lines in memory, as /run/bird/log/powerstate. A copy on the card
 * would be the start's first write there, before applications are ready, and wake the card
 * in the menu at each percent. */
static void log_text(const char *text) {
    write_all(1, text, string_length(text));
}

static void log_number(u64 value) {
    char buffer[24];
    int position = 23;
    buffer[position--] = 0;
    if (!value) buffer[position--] = '0';
    while (value) {
        buffer[position--] = (char)('0' + value % 10U);
        value /= 10U;
    }
    buffer[23] = 0;
    log_text(&buffer[position + 1]);
}

static long read_text(const char *path, char *buffer, u64 size) {
    long fd = sys_open(path, O_RDONLY | O_NONBLOCK, 0);
    long count;
    if (fd < 0 || size < 2U) return -1;
    count = sys_read((int)fd, buffer, size - 1U);
    sys_close((int)fd);
    if (count <= 0) return -1;
    while (count > 0 &&
           (buffer[count - 1] == '\n' || buffer[count - 1] == '\r'))
        count--;
    buffer[count] = 0;
    return count;
}

static int write_text(const char *path, const char *value) {
    long fd = sys_open(path, O_WRONLY | O_NONBLOCK | O_TRUNC, 0);
    u64 length = string_length(value);
    long written;
    if (fd < 0) return -1;
    written = sys_write((int)fd, value, length);
    sys_close((int)fd);
    return written == (long)length ? 0 : -1;
}

static int path_exists(const char *path) {
    long fd = sys_open(path, O_RDONLY | O_NONBLOCK, 0);
    if (fd < 0) return 0;
    sys_close((int)fd);
    return 1;
}

static int read_integer(const char *path) {
    char value[32];
    long count = read_text(path, value, sizeof(value));
    long offset = 0;
    int result = 0;
    int digits = 0;
    if (count <= 0) return -1;
    while (offset < count && (value[offset] == ' ' || value[offset] == '\t'))
        offset++;
    while (offset < count && value[offset] >= '0' && value[offset] <= '9') {
        if (result > (2147483647 - (value[offset] - '0')) / 10) return -1;
        result = result * 10 + (value[offset] - '0');
        offset++;
        digits++;
    }
    return digits && offset == count && count < (long)sizeof(value) - 1 ? result : -1;
}

static void log_file_value(const char *name, const char *path) {
    char value[64];
    log_text(name);
    if (read_text(path, value, sizeof(value)) > 0)
        log_text(value);
    else
        log_text("unavailable");
}

/* bird-ready, or the start-up scripts when it hands over, sets the CPU and GPU
 * policy, and a launch sets its own. This started beside them and once wrote a
 * default over either. Without anyone's write Linux keeps its own defaults,
 * full speed for the CPU and simple_ondemand for the GPU. */
static void log_policy(void) {
    log_file_value("policy cpu_governor=", CPU_GOVERNOR);
    log_text(" ");
    log_file_value("cpu_min_khz=", CPU_MIN);
    log_text(" ");
    log_file_value("cpu_max_khz=", CPU_MAX);
    log_text(" ");
    log_file_value("gpu_governor=", GPU_GOVERNOR);
    log_text(" ");
    log_file_value("gpu_min_hz=", GPU_MIN);
    log_text(" ");
    log_file_value("gpu_max_hz=", GPU_MAX);
    log_text("\n");
}

static int read_discharging(void) {
    char status[32];
    if (read_text(BATTERY_STATUS, status, sizeof(status)) <= 0) return -1;
    return string_starts_with(status, "Discharging") ? 1 : 0;
}

static void arm_timer(s64 seconds, s64 nanoseconds) {
    struct itimerspec value;
    value.interval.sec = 0;
    value.interval.nsec = 0;
    value.value.sec = seconds;
    value.value.nsec = nanoseconds;
    sys_timerfd_settime(timer_fd, &value);
}

static void disarm_timer(void) {
    arm_timer(0, 0);
}

/* The menu's LOW BATTERY LIGHT row: one percent, or no file. */
static int low_percent(void) {
    int value = read_integer(LOW_LIGHT_PATH);
    return value >= 1 && value <= 99 ? value : LOW_PERCENT;
}

/* A light's row: the word off turns it off. */
static int light_turned_off(const char *path) {
    char value[8];
    long count = read_text(path, value, sizeof(value));
    return count > 0 && string_equal_bounded(value, (u64)count, "off");
}

static void write_led(const char *path, int value) {
    int now = read_integer(path);
    if (now >= 0 && !now != !value) write_text(path, value ? "1\n" : "0\n");
}

/* Standby owns the lights while asleep and puts back what it found. The
 * next check after the wake corrects them. */
static void show_light(void) {
    if (path_exists(STANDBY_STATE)) return;
    int red = low_state && !red_off;
    write_led(GREEN_LED, !green_off && !red);
    write_led(RED_LED, red);
}


static void log_power_state(const char *reason) {
    log_text(reason);
    log_text(" status=");
    if (discharging < 0)
        log_text("unavailable");
    else
        log_text(discharging ? "discharging" : "external-power");
    log_text(" capacity=");
    if (capacity < 0)
        log_text("unavailable");
    else
        log_number((u64)capacity);
    log_text(" low=");
    log_text(low_state ? "yes" : "no");
    log_text("\n");
}

static struct bird_left left = {.percent = -1};
static int left_shown = -2;

static void replace_file(const char *temp, const char *path, const char *text) {
    long fd = sys_open(temp, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd < 0) return;
    u64 length = string_length(text);
    long written = sys_write((int)fd, text, length);
    sys_close((int)fd);
    if (written == (long)length)
        syscall6(38 /* renameat */, AT_FDCWD, (long)temp, AT_FDCWD, (long)path, 0, 0);
}

/* RetroArch shows the words over its game, as for the screen limits. */
static void say_in_retroarch(void) {
    static const char words[] = "SHOW_MSG Battery low. Plug in.\n";
    static const struct { u16 family; unsigned char port[2], address[4], zero[8]; } to =
        {2 /* AF_INET */, {55355 >> 8, 55355 & 255}, {127, 0, 0, 1}, {0}};
    long fd = sys_socket(2, SOCK_DGRAM, 0);
    if (fd < 0) return;
    syscall6(206 /* sendto */, fd, (long)words, sizeof(words) - 1, 0, (long)&to, sizeof(to));
    sys_close((int)fd);
}

/* One datagram to an abstract name: a zero, then its bytes without an end.
 * 0 when nobody has that name. */
static int say_to(const char *name, const char *words) {
    struct { u16 family; char path[24]; } to = {1 /* AF_UNIX */, {0}};
    u64 length = string_length(name);
    for (u64 i = 0; i < length; i++) to.path[i + 1] = name[i];
    long fd = sys_socket(1, SOCK_DGRAM | O_NONBLOCK, 0);
    if (fd < 0) return 0;
    long sent = syscall6(206 /* sendto */, fd, (long)words, (long)string_length(words), 0,
                         (long)&to, (long)(sizeof(to.family) + 1 + length));
    sys_close((int)fd);
    return sent > 0;
}

/* To whoever has the screen, as for the volume bar (bird-fixed-controls):
 * RetroArch, the kiosk that shows DS, PSP and ports, or else the menu. The
 * menu's toast waits in its file if the menu isn't on the screen
 * (bird-notice.h; "warning" is not pushed out by a notice). Another warning
 * that waits there is about saves and stays: 0, to be said at a later look. */
static int say_low(void) {
    static const char notice[] = "warning 5000 battery-low";
    char target[12];
    long n = read_text(OSD_TARGET, target, sizeof(target));
    if (n > 0 && string_equal_bounded(target, (u64)n, "retroarch")) {
        say_in_retroarch();
        return 1;
    }
    if (n > 0 && string_equal_bounded(target, (u64)n, "kiosk") &&
        say_to("bird-kiosk-osd", "WARN BATTERY LOW. PLUG IN.\n"))
        return 1;
    char waits[64];
    long w = read_text(NOTICE_PATH, waits, sizeof(waits));
    if (w > 0 && waits[0] == 'w' && !string_equal_bounded(waits, (u64)w, notice)) return 0;
    replace_file(NOTICE_NEW, NOTICE_PATH, "warning 5000 battery-low\n");
    say_to("bird-menu-level", "Notice");
    return 1;
}

/* Not while asleep: it is said at the first look after the wake. */
static void tell_low(void) {
    if (!discharging) low_said = 0;
    if (discharging != 1 || !low_state || low_said || path_exists(STANDBY_STATE)) return;
    low_said = say_low();
}

static char *put_number(char *end, unsigned value) {
    do *--end = (char)('0' + value % 10U);
    while (value /= 10U);
    return end;
}

/* "seconds steps", as write_rate leaves it. Anything else starts again. */
static void read_rate(void) {
    char text[32];
    long n = read_text(RATE_PATH, text, sizeof(text));
    unsigned value[2] = {0, 0};
    int field = 0;
    for (long i = 0; i < n; i++) {
        if (text[i] == ' ' && !field) field = 1;
        else if (text[i] >= '0' && text[i] <= '9' && value[field] < 100000U)
            value[field] = value[field] * 10U + (unsigned)(text[i] - '0');
        else return;
    }
    if (value[0] >= LEFT_FASTEST && value[0] <= LEFT_SLOWEST && value[1] <= 1000U) {
        left.seconds = value[0];
        left.steps = value[1];
    }
}

static void write_rate(void) {
    char text[32], *p = text + sizeof(text);
    *--p = 0;
    *--p = '\n';
    p = put_number(p, left.steps);
    *--p = ' ';
    p = put_number(p, left.seconds);
    replace_file(RATE_NEW, RATE_PATH, p);
}

/* Whole minutes in one line, and no file while there is no honest number. */
static void refresh_time_left(void) {
    struct timespec awake = {0, 0};
    syscall6(113, 1 /* CLOCK_MONOTONIC */, (long)&awake, 0, 0, 0, 0);
    int asleep = path_exists(STANDBY_STATE);
    if (path_exists(SLEPT_PATH)) {
        syscall6(35, AT_FDCWD, (long)SLEPT_PATH, 0, 0, 0, 0);
        bird_left_forget(&left);
    }
    /* A percent that goes by with the screen off says nothing about use. */
    if (asleep) {
        bird_left_forget(&left);
        return;
    }
    if (bird_left_look(&left, capacity, discharging, awake.sec)) write_rate();
    int minutes = discharging == 1 ? bird_left_minutes(&left, capacity) : -1;
    if (minutes == left_shown) return;
    left_shown = minutes;
    if (minutes < 0) {
        syscall6(35, AT_FDCWD, (long)LEFT_PATH, 0, 0, 0, 0);
        return;
    }
    char text[16], *p = text + sizeof(text);
    *--p = 0;
    *--p = '\n';
    replace_file(LEFT_NEW, LEFT_PATH, put_number(p, (unsigned)minutes));
}

/* In a child of ours: bird-standby, outside our group. bird-init ends all of
 * the group should we fail, and it may be saving a game, or holding the screen
 * dark. Returns only when the program can't be started. */
static void run_outside(const char *const *argv, const char *const *envp) {
    u64 none = 0; /* SIGTERM is blocked here and must reach bird-standby. */
    syscall6(135, 2 /* SIG_SETMASK */, (long)&none, 0, sizeof(none), 0, 0);
    long group = sys_open("/sys/fs/cgroup/cgroup.procs", O_WRONLY, 0);
    if (group >= 0) {
        sys_write((int)group, "0", 1);
        sys_close((int)group);
    }
    syscall6(221 /* execve */, (long)argv[0], (long)argv, (long)envp, 0, 0, 0);
}

/* A start the cable made goes dark and only charges (docs/CHARGER_START.md).
 * Asked once, after the menu. The mark is on the card before anything goes
 * dark, so a start that fails there is followed by an ordinary one. */
static void charger_start(void) {
    static const char *const argv[] = {"/flash/bird/bird-suspend.sh", "power", "charger", 0};
    static const char *const envp[] = {"PATH=/usr/bin:/bin", 0};
    char text[48];
    long n = read_text(CHARGER_START_REASON, text, sizeof(text));
    if (!charger_reason(text, n)) return;
    /* The mark is made with the row on too: turning it off later in this run,
     * then a restart of this service or of the handheld, must not go dark. */
    long fd = sys_open(CHARGER_START_MARK, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW, 0600);
    if (fd < 0) return; /* A restart, or no card to write. */
    n = read_text(CHARGER_START_SETTING, text, sizeof(text));
    long kept = charger_stays_dark(text, n, CHARGER_DARK_BY_DEFAULT)
                    ? syscall6(267 /* syncfs */, fd, 0, 0, 0, 0, 0) : -1;
    sys_close((int)fd);
    if (kept < 0 || read_integer(CHARGER_START_CABLE) != 1) return;
    log_text("start=charger\n");
    if (syscall6(220 /* clone */, 17 /* SIGCHLD */, 0, 0, 0, 0, 0) == 0) {
        run_outside(argv, envp);
        sys_exit(127);
    }
}

#if BIRD_BATTERY_EMPTY
/* The battery is as good as empty: warn, then have bird-standby save and
 * switch off (docs/LOW_BATTERY.md). */
#define EMPTY_ASKED "/run/bird/empty-asked"
/* Present while a reading says empty: no game starts (supervisor.sh,
 * bird-first.h). */
#define EMPTY_MARK "/run/bird/battery-empty"
static int empty_marked = -1;

static void mark_empty(int empty) {
    if (empty == empty_marked) return;
    if (empty) {
        long fd = sys_open(EMPTY_MARK, O_WRONLY | O_CREAT | O_NOFOLLOW, 0600);
        if (fd < 0) return;
        sys_close((int)fd);
    } else {
        syscall6(35 /* unlinkat */, AT_FDCWD, (long)EMPTY_MARK, 0, 0, 0, 0);
    }
    empty_marked = empty;
}
static struct battery_empty battery_empty;
static const char *const empty_argv[] = {"/flash/bird/bird-suspend.sh", "power", "empty", 0};
static const char *const empty_envp[] = {"PATH=/usr/bin:/bin", 0};

static void say_empty(void) {
    /* The file first: bird-standby removes it when it does not switch off. */
    long fd = sys_open(EMPTY_ASKED, O_WRONLY | O_CREAT | O_NOFOLLOW, 0600);
    if (fd >= 0) sys_close((int)fd);
    log_text("battery=empty\n");
    if (syscall6(220 /* clone */, 17 /* SIGCHLD */, 0, 0, 0, 0, 0) == 0) {
        run_outside(empty_argv, empty_envp);
        /* Nobody heard it: it is said again. */
        syscall6(35 /* unlinkat */, AT_FDCWD, (long)EMPTY_ASKED, 0, 0, 0, 0);
        sys_exit(127);
    }
}

/* Charged past empty: the guard against a second dark start has done its work
 * (docs/CHARGER_START.md). Looked at once, after the menu. */
static void end_guard(void) {
    static int looked;
    if (looked || empty_marked || capacity <= CHARGER_START_CHARGED) return;
    looked = 1;
    char text[4];
    if (read_text(CHARGER_START_MARK, text, sizeof(text)) <= 0 || text[0] != CHARGER_START_GUARD) return;
    long fd = sys_open(CHARGER_START_MARK, O_WRONLY | O_NOFOLLOW, 0);
    if (fd < 0) return;
    sys_write((int)fd, "c\n", 2); /* as long as what was there */
    sys_close((int)fd);
}

static void look_for_empty(void) {
    struct timespec now = {0, 0};
    int millivolts = -1;
    syscall6(113, CLOCK_BOOTTIME, (long)&now, 0, 0, 0, 0);
    if (battery_empty.sent && !path_exists(EMPTY_ASKED)) empty_cancelled(&battery_empty);
    if (capacity >= 0 && capacity <= EMPTY_VOLTAGE_FROM) {
        int microvolts = read_integer("/sys/class/power_supply/battery/voltage_now");
        if (microvolts > 0) millivolts = microvolts / 1000;
    }
    int cable = read_integer("/sys/class/power_supply/axp20x-usb/online");
    mark_empty(empty_reading(discharging, cable, capacity, millivolts));
    end_guard();
    switch (empty_look(&battery_empty, discharging, cable, capacity, millivolts, now.sec)) {
    case EMPTY_WARN:
        if (!path_exists(STANDBY_STATE)) say_in_retroarch();
        break;
    case EMPTY_NOW: say_empty(); break;
    default: break;
    }
}
#define SOON() empty_soon(&battery_empty)
#else
#define look_for_empty() ((void)0)
#define SOON() 0
#endif

static void refresh_power_state(int log_mode) {
    int old_discharging = discharging;
    int old_capacity = capacity;
    int limit = low_percent();

    discharging = read_discharging();
    capacity = read_integer(BATTERY_CAPACITY);
    /* By the charge alone, on the cable or off it. One percent of slack, so
     * a gauge that wavers at the limit doesn't switch the light. An
     * unreadable gauge leaves it as it was. */
    if (capacity >= 0) low_state = capacity <= limit + low_state;
    green_off = light_turned_off(POWER_LIGHT_PATH);
    red_off = light_turned_off(LOW_LIGHT_PATH); /* the level is then the default */
    show_light();
    tell_low();
    refresh_time_left();
    look_for_empty();

    /* One mark per percent, so an empty battery costs at most that much of
     * the playtime record, and one when the cable comes or goes. */
    if (old_capacity >= 0 &&
        (capacity != old_capacity || (discharging >= 0 && discharging != old_discharging)))
        bird_playlog('a', 0);

    if (log_mode == 2 ||
        (log_mode == 1 && (discharging != old_discharging ||
                           capacity != old_capacity)))
        log_power_state(log_mode == 2 ? "initial" : "event");
}

/* The independent image enables this owner explicitly. Existing images
 * and cards with a local charge-limit unit keep their original provider. */
#define USB "/sys/class/power_supply/axp20x-usb/"
#define BATTERY "/sys/class/power_supply/battery/"
#define GADGET "/sys/kernel/config/usb_gadget/birdlink/"
#define UDC_ROOT "/sys/class/udc/"
#define INPUT_LIMIT USB "input_current_limit"
#define CHARGE_BEHAVIOUR BATTERY "charge_behaviour"
#define CHARGE_FAULTS BATTERY "charge_faults"
#define CHARGE_VOLTAGE BATTERY "voltage_max"
#define CELL_VOLTAGE BATTERY "voltage_now"
#define FULL_CHARGE_UV 4200000 /* the board tree's, as the driver sets it */
#define MIN_INPUT 100000
#define LINK_INPUT 500000
#define POWERED_SECONDS 10
#define CHARGE_UNIT "/bird-charge-limit.service"

struct charger {
    struct battery_settings settings;
    int online;
    int enabled;
    int last_capacity;
    int saved_input;
    int check_initial;
    int behaviour;
    int faults;
    s64 configured_ns;
    s64 cable_ns;
    int armed, ready; /* the tick, and the ready marker */
};

static struct charger charge = {
    .settings = {80, 0}, .enabled = -1, .last_capacity = -1,
    .check_initial = 1, .configured_ns = -1, .cable_ns = -1
};

static int path_absent(const char *path) {
    long fd = sys_open(path, O_PATH | O_NOFOLLOW, 0);
    if (fd >= 0) sys_close((int)fd);
    return fd == -2; /* ENOENT only. */
}

static int local_policy_absent(void) {
    /* A masked, disabled or unknown unit wins. */
    return path_absent("/storage/.config/system.d" CHARGE_UNIT) &&
           path_absent("/etc/systemd/system" CHARGE_UNIT) &&
           path_absent("/run/systemd/system" CHARGE_UNIT) &&
           path_absent("/usr/lib/systemd/system" CHARGE_UNIT) &&
           path_absent(BATTERY_POLICY_READY);
}

static int reload_settings(void) {
    unsigned char record[5];
    long fd = sys_open(BATTERY_POLICY_PATH, O_RDONLY | O_NONBLOCK | O_NOFOLLOW, 0);
    long n;
    if (fd == -2) {
        charge.settings = (struct battery_settings){80, 0};
        return 1;
    }
    if (fd < 0) return 0;
    n = sys_read((int)fd, record, sizeof(record));
    sys_close((int)fd);
    return decode_battery_settings(&charge.settings, record, n);
}

static int value_is(const char *path, const char *expected) {
    char value[64];
    long n = read_text(path, value, sizeof(value));
    return n > 0 && string_equal_bounded(value, (u64)n, expected);
}

static int healthy_supplies(void) {
    return value_is(BATTERY "present", "1") && value_is(BATTERY "health", "Good") &&
           value_is(USB "health", "Good");
}

/* The USB PHY doesn't program the AXP717 input limit. A configured
 * birdlink has a known budget even if the PMIC calls it a DCP. Never
 * raise the input on a suspended, enumerating or unreadable link. */
/* POWERED: VBUS seen, and no host has reset the bus. A charger stays there. */
enum link_state { LINK_UNKNOWN, LINK_POWERED, LINK_ABSENT, LINK_CONFIGURED };

static enum link_state data_link(void) {
    char name[64], path[sizeof(UDC_ROOT) + sizeof(name) + 12];
    long n = read_text(GADGET "UDC", name, sizeof(name));
    if (n < 0) return path_absent(GADGET) ? LINK_ABSENT : LINK_UNKNOWN;
    if (!n) return LINK_ABSENT;
    if (n == sizeof(name) - 1 || name[0] == '.') return LINK_UNKNOWN;
    char *p = path;
    for (const char *q = UDC_ROOT; *q; q++) *p++ = *q;
    for (int i = 0; i < n; i++) {
        if (!name[i] || name[i] == '/') return LINK_UNKNOWN;
        *p++ = name[i];
    }
    __builtin_memcpy(p, "/function", sizeof("/function"));
    if (!value_is(path, "birdlink")) return LINK_UNKNOWN;
    __builtin_memcpy(p, "/state", sizeof("/state"));
    n = read_text(path, name, sizeof(name));
    if (n > 0 && string_equal_bounded(name, n, "not attached")) return LINK_ABSENT;
    if (n > 0 && string_equal_bounded(name, n, "powered")) return LINK_POWERED;
    if (n > 0 && string_equal_bounded(name, n, "configured") &&
        value_is(GADGET "configs/c.1/MaxPower", "500")) return LINK_CONFIGURED;
    return LINK_UNKNOWN;
}

static int healthy_input(void) {
    int voltage = read_integer(USB "voltage_now");
    return voltage >= 4750000 && voltage <= 5250000 && healthy_supplies();
}

/* The chip's own detection says a charger: DCP or CDP, which give 500 mA
 * and more before any host speaks. An ordinary port (SDP) does not. */
static int charger_detected(void) {
    char type[64];
    long n = read_text(USB "usb_type", type, sizeof(type));
    for (long i = 0; i + 4 < n; i++)
        if (type[i] == '[' && (type[i + 1] == 'D' || type[i + 1] == 'C') &&
            type[i + 2] == (type[i + 1] == 'D' ? 'C' : 'D') && type[i + 3] == 'P')
            return 1;
    return 0;
}

static void disconnected(void) {
    charge.online = 0;
    charge.last_capacity = -1;
    charge.saved_input = 0;
    charge.check_initial = 1;
    charge.configured_ns = -1;
}

static s64 monotonic_ns(void) {
    struct timespec now;
    if (syscall6(113, 1, (long)&now, 0, 0, 0, 0) < 0) return -1;
    return now.sec * 1000000000L + now.nsec;
}

/* A quick replug can coalesce into one event that still says online.
 * Charger detection can also finish after that event. Both can leave a
 * new attachment at the minimum, so look at its limit afresh. */
static void cable_changed(void) {
    charge.check_initial = 1;
    charge.configured_ns = -1;
    charge.cable_ns = monotonic_ns();
}

static int write_number(const char *path, int target) {
    char value[12];
    int i = sizeof(value) - 1;
    if (target <= 0) return 0;
    value[i--] = 0;
    value[i] = '\n';
    while (target > 0) {
        value[--i] = (char)('0' + target % 10);
        target /= 10;
    }
    return write_text(path, value + i) == 0;
}

/* Restore only this attachment's observed budget. A boot or service
 * restart can leave the PMIC at its minimum with no saved value, after
 * a crash or a forced off too. In that case wait for two healthy
 * observations ten seconds apart, with a configured host, or with none
 * and the chip detecting a charger, and set 500 mA. A replug
 * lets the chip's detection choose again. Respect later reductions. Check the upper bound independently
 * on the powered tick, even if the battery or charger can't be read. */
enum input_mode { LIMIT_ONLY, NORMAL_INPUT, PREFER_BATTERY };

static int apply_input(enum input_mode mode) {
    int target, saved = 0;
    int current = read_integer(INPUT_LIMIT);
    if (current < MIN_INPUT || current > 3250000 || current % 50000) {
        charge.configured_ns = -1;
        return 0;
    }
    if (current != MIN_INPUT) {
        s64 now = charge.check_initial && charge.cable_ns >= 0 ? monotonic_ns() : -1;
        charge.saved_input = 0;
        if (now < 0 || now - charge.cable_ns >= POWERED_SECONDS * 1000000000L)
            charge.check_initial = 0;
    }
    enum link_state link = LINK_UNKNOWN;
    if (current > LINK_INPUT || charge.saved_input > LINK_INPUT ||
        (mode == NORMAL_INPUT && (charge.saved_input || charge.check_initial)))
        link = data_link();
    if (link == LINK_CONFIGURED && charge.saved_input > LINK_INPUT)
        charge.saved_input = LINK_INPUT;
    int over = current > LINK_INPUT && link == LINK_CONFIGURED;
    if (mode == PREFER_BATTERY) {
        charge.configured_ns = -1;
        if (current == MIN_INPUT) return 0;
        saved = over ? LINK_INPUT : current;
        target = MIN_INPUT;
    } else if (over) {
        target = LINK_INPUT;
    } else if (mode == LIMIT_ONLY) {
        charge.configured_ns = -1;
        return 0;
    } else if (charge.saved_input) {
        if (link == LINK_UNKNOWN || (link == LINK_POWERED && !charger_detected()) ||
            !healthy_input()) return 0;
        target = charge.saved_input;
    } else if (charge.check_initial) {
        s64 ns = -1;
        if (link == LINK_UNKNOWN || (link != LINK_CONFIGURED && !charger_detected()) ||
            !healthy_input() || (ns = monotonic_ns()) < 0) {
            charge.configured_ns = -1;
            return 0;
        }
        if (charge.configured_ns < 0) charge.configured_ns = ns;
        if (ns - charge.configured_ns < POWERED_SECONDS * 1000000000L)
            return 0;
        target = LINK_INPUT;
    } else {
        return 0;
    }
    if (!value_is(USB "online", "1") || read_integer(INPUT_LIMIT) != current ||
        !write_number(INPUT_LIMIT, target)) return 0;
    charge.saved_input = saved;
    charge.check_initial = 0;
    int actual = read_integer(INPUT_LIMIT);
    log_text("usb_input_ua=");
    if (actual > 0) log_number((u64)actual);
    else log_text("unavailable");
    log_text("\n");
    return 1;
}

/* STATUS reports current direction. Only the independent driver's
 * CHARGE_BEHAVIOUR reflects the live charger enable bit. A standby
 * battery can have that bit set. Never cycle it to treat a heavy load. */
static int charger_control(void) {
    char value[64];
    long n = read_text(CHARGE_BEHAVIOUR, value, sizeof(value));
    if (n > 0 && string_equal_bounded(value, (u64)n, "[auto] inhibit-charge")) return 1;
    if (n > 0 && string_equal_bounded(value, (u64)n, "auto [inhibit-charge]")) return 0;
    return -1;
}

/* capacity comes from the same sample as the power light.
 * A charger status string describes mode, never measured net charge. */
static int update_charger(int gauge_event) {
    int online = read_integer(USB "online");
    if (online != 1) {
        /* An unreadable connection may conceal a detach. Discard its
         * saved input limit and keep retrying until the state is known. */
        if (online < 0 && charge.saved_input) log_text("usb_input=forgotten\n");
        disconnected();
        return online == 0;
    }
    if (capacity < 0 || capacity > 100) {
        apply_input(LIMIT_ONLY);
        return 0;
    }
    if (!charge.behaviour) charge.behaviour = path_absent(CHARGE_BEHAVIOUR) ? -1 : 1;
    int observed = charge.behaviour > 0 ? charger_control() : -1;
    int prior = charge.enabled >= 0 ? charge.enabled : observed;
    int enabled = charge_enabled(charge.settings, capacity, prior);
    /* Never gate a cutoff on telemetry. When charging is requested,
     * check the driver's latch even on a timer tick with no event. */
    int faults = charge.behaviour > 0 && enabled > 0 ? read_integer(CHARGE_FAULTS) : 0;
    if (faults) {
        enabled = 0;
        if (faults != charge.faults) {
            log_text("charge_faults=");
            if (faults > 0) log_number((u64)faults);
            else log_text("unavailable");
            log_text("\n");
        }
    }
    charge.faults = faults;
    int changed = !gauge_event && charge.last_capacity >= 0 && charge.last_capacity != capacity;
    int apply = charge.behaviour > 0 ? enabled != observed :
        (!charge.online || enabled != charge.enabled ||
         (!enabled && value_is(BATTERY_STATUS, "Charging")));
    if (enabled >= 0 && apply) {
        /* A failed control read may never authorize enabling. Still
         * attempt the independent cutoff on an invalid observation. */
        /* The independent gate rechecks presence, VBUS and both health
         * fields under its lock. Only STATUS needs three separate reads. */
        if (enabled && (charge.behaviour > 0 ? observed < 0 : !healthy_supplies())) {
            apply_input(LIMIT_ONLY);
            return 0;
        }
        const char *path = charge.behaviour > 0 ? CHARGE_BEHAVIOUR : BATTERY_STATUS;
        const char *mode = charge.behaviour > 0 ?
            (enabled ? "auto\n" : "inhibit-charge\n") :
            (enabled ? "Charging\n" : "Not charging\n");
        if (write_text(path, mode) < 0) {
            apply_input(LIMIT_ONLY);
            return 0;
        }
        changed = 1;
        log_text(enabled ? "charger=enabled\n" : "charger=paused\n");
    }
    charge.enabled = enabled;
    charge.online = 1;
    charge.last_capacity = capacity;
    /* Only submit the exact observation after seeing a live inhibit.
     * The driver decides whether to acknowledge it. Even success needs
     * another sample before we can enable or raise input. */
    if (faults > 0 && observed == 0) write_number(CHARGE_FAULTS, faults);
    changed |= apply_input(faults ? LIMIT_ONLY :
                           !charge.settings.passthrough && capacity > charge.settings.limit ?
                           PREFER_BATTERY : NORMAL_INPUT);
    if (changed) write_text(BATTERY "uevent", "change\n");
    return 1;
}

struct watch_record {
    int wd;
    u32 mask;
    u32 cookie;
    u32 length;
    char name[];
};

static int watch_settings(int fd) {
    /* Require a directory. Watch CLOSE_WRITE, MOVED_FROM/TO, DELETE,
     * DELETE_SELF and MOVE_SELF. A fresh data partition can lack state. */
    const u32 mask = 0x03000ec8; /* IN_ONLYDIR | IN_DONT_FOLLOW | events */
    long result = syscall6(27, fd, (long)BATTERY_STATE, mask, 0, 0, 0);
    if (result == -2) {
        syscall6(34, AT_FDCWD, (long)BATTERY_STATE, 0700, 0, 0, 0);
        result = syscall6(27, fd, (long)BATTERY_STATE, mask, 0, 0, 0);
    }
    return result >= 0;
}

enum { POLICY_EDIT = 1, LIGHT_EDIT = 2 };

static int file_named(const struct watch_record *event, const char *name, u64 size) {
    return event->length >= size && string_equal_bounded(event->name, size - 1, name) &&
           !event->name[size - 1];
}

static int settings_changed(int fd) {
    union { u32 align; char bytes[1024]; } data;
    long count = sys_read(fd, data.bytes, sizeof(data.bytes));
    int changed = 0;
    if (count < 0) return count == -11 ? 0 : -1;
    for (u64 i = 0; i + sizeof(struct watch_record) <= (u64)count;) {
        const struct watch_record *event = (const void *)(data.bytes + i);
        i += sizeof(*event);
        if (event->length > (u64)count - i || (event->mask & 0x8c00)) return -1;
        if (event->mask & 0x4000) changed = POLICY_EDIT | LIGHT_EDIT;
        if (file_named(event, BATTERY_POLICY_NAME, sizeof(BATTERY_POLICY_NAME)))
            changed |= POLICY_EDIT;
        if (file_named(event, LOW_LIGHT_NAME, sizeof(LOW_LIGHT_NAME)) ||
            file_named(event, POWER_LIGHT_NAME, sizeof(POWER_LIGHT_NAME)))
            changed |= LIGHT_EDIT;
        i += event->length;
    }
    return changed;
}

/* The charger enable bit resets at power off, so the cap holds while off only
 * through the charge voltage, which the chip keeps. It only ever goes down
 * here. A cell above 104 percent of it would be reported as over-voltage. */
static void lower_charge_voltage(void) {
    int target = off_charge_uv(charge.settings);
    int now = read_integer(CHARGE_VOLTAGE), cell = read_integer(CELL_VOLTAGE);
    if (now <= 0 || cell <= 0) return;
    while (target < now && cell > target + 120000) target += 100000;
    if (target < now) write_number(CHARGE_VOLTAGE, target);
}

/* Every start's driver probe puts it back. This covers a restart of this
 * service alone, and a probe whose write failed. Until it reads back full,
 * every charger tick tries again. */
static int restore_owed = 1;
static void restore_charge_voltage(void) {
    int now = read_integer(CHARGE_VOLTAGE);
    if (now >= FULL_CHARGE_UV) restore_owed = 0;
    else if (now > 0) write_number(CHARGE_VOLTAGE, FULL_CHARGE_UV);
}

static void charge_stop(int status) __attribute__((noreturn));
static void charge_stop(int status) {
    syscall6(35, AT_FDCWD, (long)BATTERY_NATIVE_READY, 0, 0, 0, 0);
    if (charge.saved_input && value_is(USB "online", "1"))
        apply_input(NORMAL_INPUT);
    if (!status) lower_charge_voltage(); /* SIGTERM: a shutdown */
    sys_exit(status);
}

static void charge_tick(int fd, int gauge_event) {
    if (restore_owed) restore_charge_voltage();
    int ok = update_charger(gauge_event);
    int monitor = !ok || charge.online;
    if (monitor != charge.armed) {
        int seconds = monitor ? POWERED_SECONDS : 0;
        struct itimerspec timer = {{seconds, 0}, {seconds, 0}};
        if (sys_timerfd_settime(fd, &timer) < 0) charge_stop(5);
        charge.armed = monitor;
    }
    if (ok && !charge.ready) {
        long marker = sys_open(BATTERY_NATIVE_READY, O_WRONLY | O_CREAT | O_NOFOLLOW, 0600);
        if (marker < 0) charge_stop(5);
        sys_close((int)marker);
        charge.ready = 1;
    }
}

enum { SUPPLY = 1, USB_EVENT = 2, REMOVAL = 4, BATTERY_EVENT = 8, HEALTH_ALERT = 16 };

static int power_event(const char *event, u64 length) {
    u64 offset = 0;
    int flags = 0;
    while (offset < length) {
        u64 field_length = 0;
        const char *field = event + offset;
        while (offset + field_length < length && field[field_length])
            field_length++;
        if (string_equal_bounded(field, field_length, "SUBSYSTEM=power_supply"))
            flags |= SUPPLY;
        else if (string_equal_bounded(field, field_length, "POWER_SUPPLY_NAME=axp20x-usb"))
            flags |= USB_EVENT;
        else if (string_equal_bounded(field, field_length, "POWER_SUPPLY_NAME=battery"))
            flags |= BATTERY_EVENT;
        else if (string_equal_bounded(field, field_length, "POWER_SUPPLY_ONLINE=0"))
            flags |= REMOVAL;
        else if (field_length >= sizeof("POWER_SUPPLY_HEALTH=") - 1 &&
                 string_equal_bounded(field, sizeof("POWER_SUPPLY_HEALTH=") - 1,
                                      "POWER_SUPPLY_HEALTH=") &&
                 !string_equal_bounded(field, field_length, "POWER_SUPPLY_HEALTH=Good"))
            flags |= HEALTH_ALERT;
        offset += field_length + 1U;
    }
    if (!(flags & SUPPLY)) return 0;
    if (flags & USB_EVENT) return flags;
    return flags & BATTERY_EVENT ? flags & ~REMOVAL : SUPPLY;
}

/* Reuse the light's sample. Our own status notification has the same
 * percentage and must not start another charge cycle. */
static int gauge_changed(int changes, int sample, int previous) {
    return (changes & BATTERY_EVENT) && sample >= 0 && sample <= 100 &&
           (sample != previous || (changes & HEALTH_ALERT));
}

static int receive_events(void) {
    char event[2048];
    struct sockaddr_nl sender;
    int flags = 0;
    for (;;) {
        u32 len = sizeof(sender);
        long n = syscall6(207, event_fd, (long)event, sizeof(event), 0,
                          (long)&sender, (long)&len);
        if (n == -4) continue;
        if (n == -105) return SUPPLY | USB_EVENT | REMOVAL; /* ENOBUFS */
        if (n <= 0) return flags;
        if (len == sizeof(sender) && sender.family == AF_NETLINK && !sender.pid)
            flags |= power_event(event, (u64)n);
    }
}

static int open_power_events(void) {
    struct sockaddr_nl address;
    long fd = sys_socket(AF_NETLINK, SOCK_DGRAM | O_NONBLOCK,
                         NETLINK_KOBJECT_UEVENT);
    if (fd < 0) return -1;
    address.family = AF_NETLINK;
    address.padding = 0;
    address.pid = 0;
    address.groups = 1;
    if (sys_bind((int)fd, &address, sizeof(address)) < 0) {
        sys_close((int)fd);
        return -1;
    }
    return (int)fd;
}

static void run(u64 *stack) __attribute__((used, noinline, noreturn));
static void run(u64 *stack) {
    enum { UEVENT, TIMER, SETTINGS, CHARGE, STOP, COUNT };
    struct pollfd events[COUNT];
    int native = stack[0] == 2 &&
        string_equal_bounded((const char *)stack[2], string_length((const char *)stack[2]),
                             "--charge-policy") && local_policy_absent();
    int nfds = native ? COUNT : SETTINGS;

    log_text("Bird fixed powerstate start capacity_check_s=40\n");

    event_fd = (int)open_power_events();
    timer_fd = (int)sys_timerfd_create(CLOCK_BOOTTIME, O_NONBLOCK);
    if (event_fd < 0 || timer_fd < 0) {
        log_text("fatal power-event or timerfd unavailable\n");
        sys_exit(2);
    }
    events[UEVENT].fd = event_fd;
    events[TIMER].fd = timer_fd;
    if (native) {
        u64 stop = 1UL << (15 - 1); /* SIGTERM */
        int watch = (int)syscall6(26, O_NONBLOCK, 0, 0, 0, 0, 0);
        events[SETTINGS].fd = watch;
        events[CHARGE].fd = (int)sys_timerfd_create(CLOCK_BOOTTIME, O_NONBLOCK);
        events[STOP].fd = (int)syscall6(74, -1, (long)&stop, sizeof(stop), O_NONBLOCK, 0, 0);
        if (watch < 0 || !watch_settings(watch) ||
            events[CHARGE].fd < 0 || events[STOP].fd < 0 ||
            syscall6(135, 0, (long)&stop, 0, sizeof(stop), 0, 0) < 0)
            sys_exit(5);
        /* Subscribe first. An invalid boot record must not silently raise a
         * saved ceiling. Leave the charger paused until a valid edit. */
        if (!reload_settings()) charge.settings.passthrough = 1;
        log_text("charge policy=native\n");
    }

    log_policy();
    read_rate();
    refresh_power_state(2);
    int soon = SOON();
    if (discharging == 1) arm_timer(soon ? EMPTY_APART : CAPACITY_SECONDS, 0);
    if (native) charge_tick(events[CHARGE].fd, 0);
    if (native) charger_start(); /* only with the limit in our hands */
    for (int i = 0; i < nfds; i++) events[i].events = POLLIN;

    for (;;) {
        u64 expirations;
        long result;
        int changes = 0, tick = 0, check = 0;
        do {
            result = sys_ppoll(events, nfds);
        } while (result == -4);
        if (result < 0) charge_stop(3);
        if (native && events[STOP].revents & POLLIN) charge_stop(0);
        for (int i = 0; i < nfds; i++) {
            int error = events[i].revents & (POLLERR | POLLHUP | 0x20);
            if (error && !(i == UEVENT && error == POLLERR)) charge_stop(4);
        }
        if (events[UEVENT].revents) changes = receive_events();
        if (native) {
            if (changes & REMOVAL) disconnected();
            tick = changes & USB_EVENT;
            if (tick) cable_changed();
            if (events[SETTINGS].revents) {
                int changed = settings_changed(events[SETTINGS].fd);
                if (changed < 0) charge_stop(5);
                if (changed & POLICY_EDIT && reload_settings()) tick = 1;
                if (changed & LIGHT_EDIT) check = 1;
            }
            if (events[CHARGE].revents &&
                sys_read(events[CHARGE].fd, &expirations, sizeof(expirations)) > 0)
                tick = 1;
        }
        int due = events[TIMER].revents &&
            sys_read(timer_fd, &expirations, sizeof(expirations)) > 0;
        if (changes || check || due || tick) {
            int was_discharging = discharging;
            refresh_power_state(changes != 0);
            if (native) {
                int gauge = charge.online && gauge_changed(changes, capacity, charge.last_capacity);
                if (tick || gauge) charge_tick(events[CHARGE].fd, gauge);
            }
            int was_soon = soon;
            soon = SOON();
            if (discharging != 1) {
                if (was_discharging == 1) disarm_timer();
            } else if (due || was_discharging != 1 || soon != was_soon) {
                arm_timer(soon ? EMPTY_APART : CAPACITY_SECONDS, 0);
            }
        }
    }
}

__attribute__((naked, noreturn)) void _start(void) {
    __asm__ volatile("mov x0, sp\nb run\n");
}
