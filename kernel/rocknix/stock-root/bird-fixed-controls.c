/*
 * Bird's fixed RG34XX-SP global-controls process for ROCKNIX 20260701.
 *
 * The stock input_sense service expands into Bash, grep, four evtest workers,
 * and several coordinating shells.  This freestanding AArch64 process opens
 * only the four immutable internal input devices and preserves the subset of
 * global policy used by Bird:
 *
 *   - dedicated volume keys, including 300 ms / 100 ms hold repeat;
 *   - Menu + volume for direct fixed-panel brightness steps, including stable
 *     three-percent and one-percent low-end levels;
 *   - power and lid events through ROCKNIX's proven fake-suspend helper; and
 *   - Select + Start through Bird's foreground-session exit contract;
 *   - Menu held + a tap on Select to go to another recent game, while the
 *     trial file is there (docs/GAME_SWITCH.md);
 *   - a tap on Menu alone for the in-game menu, and Menu + Y for the game's
 *     guide (docs/GAME_MENU.md);
 *   - Menu + B to keep the last 30 seconds, while they are being recorded;
 *   - Menu + X to make the D-pad the left stick and back, in a game
 *     (docs/DPAD_STICK.md); and
 *   - Menu + Select + Start through an on-demand logged UI recovery contract.
 *
 * It never grabs the H700 gamepad, so Bird and selected applications continue
 * to receive their normal controls.  The kernel numbers the internal devices
 * before /init runs, so each is opened by its fixed node and never searched
 * for (docs/KERNEL_SPECIALIZATION.md, "Kernel entry to /init").
 */

typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long u64;
typedef signed int s32;
typedef signed long s64;

#ifdef BIRD_CONTRACT_HEADER
#include BIRD_CONTRACT_HEADER
#else
#include "bird-device-contract.h"
#endif
#include "bird-menu-dim.h"

#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_WRONLY 1
#define O_CREAT 0100
#define O_TRUNC 01000
#define O_APPEND 02000
#define O_NONBLOCK 04000
#define O_DSYNC 010000
#define O_CLOEXEC 02000000
#define SIGCHLD 17
#define POLLIN 0x0001
#define POLLERR 0x0008
#define POLLHUP 0x0010
#define POLLNVAL 0x0020
#define IN_CLOSE_WRITE 0x00000008U
#define IN_MOVED_TO 0x00000080U
#define IN_DELETE 0x00000200U
#define IN_Q_OVERFLOW 0x00004000U
#define IN_IGNORED 0x00008000U
#define IN_CREATE 0x00000100U
#define WNOHANG 1
#define EAGAIN 11
#define EINTR 4
#define CLOCK_BOOTTIME 7
#define AF_UNIX 1
#define AF_INET 2
#define SOCK_DGRAM 2
#define MSG_DONTWAIT 0x40

#define SPAWN_INTERNAL_FAILED 0
#define SPAWN_DISPATCHED 1
#define SPAWN_EXEC_FAILED (-1)

#define THEN_NOTHING 0
#define THEN_RESUME 1
#define THEN_SHOW_VOLUME 2

#define EV_SYN 0x00
#define EV_KEY 0x01
#define EV_SW 0x05
#define SYN_DROPPED 3
#define SW_LID 0
#define EVIOCGSW_8 0x8008451bUL /* the switches' present state */
/* The lid switch only reports changes, so a start with the lid already shut
 * (a cable or a press from outside) would stay awake. Look once, after the
 * start is over. */
#define BOOT_LID_WAIT_NS 10000000000UL
#define KEY_VOLUMEDOWN 114
#define KEY_VOLUMEUP 115
#define KEY_POWER 116
#define BTN_A 305
#define BTN_B 304
#define BTN_X 308 /* the printed X, as in apps/kit */
#define BTN_Y 307
#define BTN_THUMBL 317
#define BTN_THUMBR 318
#define BTN_DPAD_UP 544
#define BTN_DPAD_DOWN 545
#define BTN_DPAD_LEFT 546
#define BTN_SELECT 314
#define BTN_START 315
#define BTN_MODE 316
#define BTN_DPAD_RIGHT 547

#define EVIOCSMASK 0x40104593UL
#define EVIOCGKEY_768 0x80604518UL /* which keys are down */

/* tools/system/dev-table.txt */
#define GAMEPAD_NODE BIRD_DEVICE_INPUT_NODE
#define VOLUME_NODE "/dev/input/event2" /* gpio-keys-volume */
#define POWER_NODE "/dev/input/event0"  /* axp20x-pek */
#define LID_NODE "/dev/input/event3"    /* gpio-keys-lid */

#define VOLUME_PROGRAM "/flash/bird/bird-volume.sh"
#define OSD_PROGRAM "/flash/bird/bird-control-osd.sh" /* Sway sessions only */
#define SWAY_SOCKET "/var/run/0-runtime-dir/sway-ipc.0.sock"
#define PIP_WINDOW "/run/bird/pip"
#define OSD_TARGET "/run/bird/osd-target"
#define VOLUME_UNSAVED "/run/bird/volume-unsaved" /* the level after a failed change */
#define KIOSK_SOCKET "bird-kiosk-osd"
#define MENU_SOCKET "bird-menu-level" /* launcher/bird-level.h */
#define MENU_NOW_SOCKET "bird-menu-now" /* tools/system/bird-menu.h */
#define ASK_SOCKET "bird-controls-volume" /* the menu's Volume row asks here (launcher/bird-quick.h) */
#define RETROARCH_COMMAND_PORT 55355
#define SETTINGS "/storage/.config/system/configs/system.cfg"
#define BRIGHTNESS_CURRENT BIRD_DEVICE_BACKLIGHT_DIRECTORY "/brightness"
#define BRIGHTNESS_MAX BIRD_DEVICE_BACKLIGHT_DIRECTORY "/max_brightness"
#define BRIGHTNESS_POWER BIRD_DEVICE_BACKLIGHT_DIRECTORY "/bl_power"
#define SUSPEND_PROGRAM "/flash/bird/bird-suspend.sh"
#define STANDBY_PROGRAM "/usr/bin/bird-standby"
#define STANDBY_STATE "/run/bird/standby.state"
#define SUSPEND_RESUME_READY "/run/bird/bird-suspend-resume-ready"
#define POWER_SUSPEND_ACTIVE "/run/power-fake-suspend-active.flag"
#define BOOT_ID_PATH "/proc/sys/kernel/random/boot_id"
#ifndef EXIT_PROGRAM
#define EXIT_PROGRAM "/usr/bin/bird-scope"
#endif
#define DPAD_STICK "/sys/devices/platform/rocknix-singleadc-joypad/dpad_stick"
#define SWITCH_ENABLED "/run/bird/game-switch"
#define MENU_TAP_US 500000 /* held longer it was meant as something else */
/* A second tap this soon after the first asks for the switcher (docs/GAME_SWITCH.md).
 * The in-game menu keeps the buttons once it is up and sees that tap itself. This
 * process hears it only before that, and leaves the menu a word. */
#define MENU_TWICE_US 350000
#define MENU_TWICE "/run/bird/menu-twice"
#define CLIP_ENABLED "/run/bird/clip/ring"
#ifndef CLIP_PROGRAM
#define CLIP_PROGRAM "/usr/bin/bird-clip-save"
#endif
#define EXIT_HELPER "/flash/bird/bird-fixed-control-exit.sh"
#define EMERGENCY_HELPER "/flash/bird/bird-emergency-recover.sh"
#define KMSG_DEVICE "/dev/kmsg"
#define SUSPEND_TRACE "/storage/bird-data/Bird/log/suspend-events.tsv"

#define SOURCE_GAMEPAD 0
#define SOURCE_VOLUME 1
#define SOURCE_POWER 2
#define SOURCE_LID 3
#define SOURCE_COUNT 4

#define VOLUME_REPEAT_DELAY_NS 300000000L
#define VOLUME_REPEAT_INTERVAL_NS 100000000L
#define DISCOVERY_RETRY_NS 250000000L
#define RESUME_READY_RETRY_NS 25000000L
#define POWER_HOLD_NS 1000000000UL
#define RESUME_READY_TIMEOUT_NS 10000000000UL

#define PENDING_SUSPEND_NONE 0
#define PENDING_SUSPEND_POWER 1
#define PENDING_SUSPEND_LID_CLOSE 2

#define POLL_RESULT_READY 0
#define POLL_RESULT_INTERRUPTED 1
#define POLL_RESULT_FAILED 2

struct timespec {
    s64 sec;
    s64 nsec;
};

struct pollfd {
    int fd;
    short events;
    short revents;
};

struct input_event {
    s64 seconds;
    s64 microseconds;
    u16 type;
    u16 code;
    s32 value;
};

struct input_source {
    int fd;
    const char *node;
};

struct control_state {
    int menu_held;
    int select_held;
    int start_held;
    int exit_latched;
    int emergency_latched;
    int switch_latched; /* one switch for each hold of Menu */
    int menu_alone;     /* nothing else was pressed since Menu went down */
    s64 menu_at_us;     /* when that was */
    int menu_ready;     /* the game's program was told, and draws the menu */
    s64 twice_until_us; /* a press before this is a second tap */
    int clip_wanted;    /* the last seconds are there to be kept */
    int all_buttons;    /* the pad should report every button */
    int all_reported;   /* it does */
    int volume_up_held;
    int volume_down_held;
    int repeat_direction;
    u64 repeat_at_ns;
};

struct suspend_state {
    int resume_in_flight;
    int pending_suspend;
    u64 resume_deadline_ns;
    u64 power_off_at_ns; /* while the press that began a sleep is held */
    u64 boot_lid_at_ns;
};

#define SUSPEND_TRACE_BOOT_ID_BYTES 48
#define SUSPEND_TRACE_BL_POWER_BYTES 32
#define SUSPEND_TRACE_RECORD_BYTES 512

struct suspend_trace_snapshot {
    u64 boottime_ns;
    s64 raw_seconds;
    s64 raw_microseconds;
    u16 raw_type;
    u16 raw_code;
    s32 raw_value;
    int has_edge;
    int provider_active;
    char boot_id[SUSPEND_TRACE_BOOT_ID_BYTES];
    char bl_power[SUSPEND_TRACE_BL_POWER_BYTES];
};

struct trace_buffer {
    char *start;
    char *cursor;
    char *limit;
    int overflow;
};

static char *const fixed_env[] = {
    "HOME=/storage",
    "LANG=C",
    "LC_ALL=C",
    "PATH=/usr/bin:/usr/local/bin:/storage/bin:/bin:/sbin:/usr/sbin",
    "XDG_RUNTIME_DIR=/var/run/0-runtime-dir",
    "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/dbus/system_bus_socket",
    0,
};

static int kmsg_fd = -1;
static u64 suspend_trace_sequence;

#ifdef BIRD_HOST_TEST
extern long bird_test_syscall6(long number, long a0, long a1, long a2,
                               long a3, long a4, long a5);
#endif

static long syscall6(long number, long a0, long a1, long a2, long a3, long a4,
                     long a5) {
#ifdef BIRD_HOST_TEST
    return bird_test_syscall6(number, a0, a1, a2, a3, a4, a5);
#else
    register long x0 __asm__("x0") = a0;
    register long x1 __asm__("x1") = a1;
    register long x2 __asm__("x2") = a2;
    register long x3 __asm__("x3") = a3;
    register long x4 __asm__("x4") = a4;
    register long x5 __asm__("x5") = a5;
    register long x8 __asm__("x8") = number;
    __asm__ volatile("svc 0"
                     : "+r"(x0)
                     : "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x5),
                       "r"(x8)
                     : "memory", "cc");
    return x0;
#endif
}

static long sys_open(const char *path, int flags) {
    return syscall6(56, AT_FDCWD, (long)path, flags, 0, 0, 0);
}

static long sys_open_mode(const char *path, int flags, int mode) {
    return syscall6(56, AT_FDCWD, (long)path, flags, mode, 0, 0);
}

static long sys_close(int fd) {
    return syscall6(57, fd, 0, 0, 0, 0, 0);
}

static long sys_unlink(const char *path) {
    return syscall6(35, AT_FDCWD, (long)path, 0, 0, 0, 0);
}

static long sys_pipe2(int pipes[2], int flags) {
    return syscall6(59, (long)pipes, flags, 0, 0, 0, 0);
}

static long sys_read(int fd, void *buffer, u64 size) {
    return syscall6(63, fd, (long)buffer, (long)size, 0, 0, 0);
}

static long sys_write(int fd, const void *buffer, u64 size) {
    return syscall6(64, fd, (long)buffer, (long)size, 0, 0, 0);
}

static long sys_ioctl(int fd, u64 request, void *argument) {
    return syscall6(29, fd, (long)request, (long)argument, 0, 0, 0);
}

static long sys_ppoll(struct pollfd *fds, u64 count,
                      const struct timespec *timeout) {
    return syscall6(73, (long)fds, (long)count, (long)timeout, 0, 0, 0);
}

static long sys_inotify_init1(int flags) {
    return syscall6(26, flags, 0, 0, 0, 0, 0);
}

static long sys_inotify_add_watch(int fd, const char *path, u32 mask) {
    return syscall6(27, fd, (long)path, mask, 0, 0, 0);
}

static long sys_clock_gettime(int clock, struct timespec *value) {
    return syscall6(113, clock, (long)value, 0, 0, 0, 0);
}

static long sys_clone(void) {
    return syscall6(220, SIGCHLD, 0, 0, 0, 0, 0);
}

static long sys_execve(const char *path, char *const argv[]) {
    return syscall6(221, (long)path, (long)argv, (long)fixed_env, 0, 0, 0);
}

static long sys_wait4(long pid, int *status, int options) {
    return syscall6(260, pid, (long)status, options, 0, 0, 0);
}

__attribute__((noreturn)) static void sys_exit(int status) {
    syscall6(93, status, 0, 0, 0, 0, 0);
    __builtin_unreachable();
}

static long sys_faccessat(const char *path) {
    return syscall6(48, AT_FDCWD, (long)path, 0, 0, 0, 0);
}

static long sys_socket(int family, int type) {
    return syscall6(198, family, type, 0, 0, 0, 0);
}

static long sys_sendto(int fd, const void *data, u64 size,
                       const void *address, u64 address_size) {
    return syscall6(206, fd, (long)data, (long)size, MSG_DONTWAIT,
                    (long)address, (long)address_size);
}

static u64 string_length(const char *text) {
    u64 length = 0;
    while (text[length]) length++;
    return length;
}

static int strings_equal(const char *left, const char *right) {
    while (*left && *left == *right) {
        left++;
        right++;
    }
    return *left == *right;
}

static void write_all(int fd, const char *text, u64 length) {
    while (length) {
        long written = sys_write(fd, text, length);
        if (written <= 0) return;
        text += written;
        length -= (u64)written;
    }
}

static int read_number(const char *path, u64 *value) {
    char buffer[32];
    long fd = sys_open(path, O_RDONLY | O_CLOEXEC);
    long count;
    u64 parsed = 0;
    int digits = 0;
    int index;
    if (fd < 0) return 0;
    count = sys_read((int)fd, buffer, sizeof(buffer));
    sys_close((int)fd);
    if (count <= 0) return 0;
    for (index = 0; index < count; index++) {
        char c = buffer[index];
        if (c < '0' || c > '9') break;
        parsed = parsed * 10U + (u64)(c - '0');
        digits++;
    }
    if (!digits) return 0;
    *value = parsed;
    return 1;
}

static int write_number(const char *path, u64 value) {
    char buffer[32];
    int position = 31;
    long fd;
    long length;
    long written;
    buffer[--position] = '\n';
    do {
        buffer[--position] = (char)('0' + value % 10U);
        value /= 10U;
    } while (value);
    fd = sys_open(path, O_WRONLY | O_CLOEXEC);
    if (fd < 0) return 0;
    length = 31 - position;
    written = sys_write((int)fd, buffer + position, (u64)length);
    sys_close((int)fd);
    return written == length;
}

static int path_exists(const char *path) {
    long fd = sys_open(path, O_RDONLY | O_CLOEXEC);

    if (fd < 0) return 0;
    sys_close((int)fd);
    return 1;
}

static void log_text(const char *text) {
    u64 length = string_length(text);
    write_all(1, text, length);
    if (kmsg_fd >= 0) write_all(kmsg_fd, text, length);
}

static u64 now_ns(void) {
    struct timespec value;
    if (sys_clock_gettime(CLOCK_BOOTTIME, &value) < 0) return 0;
    return (u64)value.sec * 1000000000UL + (u64)value.nsec;
}

static void ns_to_timespec(u64 nanoseconds, struct timespec *value) {
    value->sec = (s64)(nanoseconds / 1000000000UL);
    value->nsec = (s64)(nanoseconds % 1000000000UL);
}

static void append_trace_char(struct trace_buffer *output, char value) {
    if (output->cursor == output->limit) {
        output->overflow = 1;
        return;
    }
    *output->cursor++ = value;
}

static void append_trace_text(struct trace_buffer *output, const char *text) {
    while (*text) append_trace_char(output, *text++);
}

static void append_trace_u64(struct trace_buffer *output, u64 value) {
    char digits[20];
    int count = 0;

    do {
        digits[count++] = (char)('0' + value % 10U);
        value /= 10U;
    } while (value);
    while (count) append_trace_char(output, digits[--count]);
}

static void append_trace_s64(struct trace_buffer *output, s64 value) {
    u64 magnitude;

    if (value < 0) {
        append_trace_char(output, '-');
        magnitude = (u64)(-(value + 1)) + 1U;
    } else {
        magnitude = (u64)value;
    }
    append_trace_u64(output, magnitude);
}

static int read_trace_token(const char *path, char *buffer, u64 capacity) {
    long fd;
    long count;
    u64 length = 0;

    if (capacity < 2U) return 0;
    fd = sys_open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return 0;
    do {
        count = sys_read((int)fd, buffer, capacity - 1U);
    } while (count == -EINTR);
    sys_close((int)fd);
    if (count <= 0) return 0;
    while (length < (u64)count && buffer[length] != '\n' &&
           buffer[length] != '\r' && buffer[length] != ' ' &&
           buffer[length] != '\t') {
        if (buffer[length] < '!' || buffer[length] > '~') return 0;
        length++;
    }
    if (!length) return 0;
    buffer[length] = 0;
    return 1;
}

static void capture_suspend_trace(struct suspend_trace_snapshot *snapshot,
                                  const struct input_event *edge,
                                  int provider_active) {
    snapshot->boottime_ns = now_ns();
    snapshot->has_edge = edge != 0;
    snapshot->provider_active = provider_active;
    if (edge) {
        snapshot->raw_seconds = edge->seconds;
        snapshot->raw_microseconds = edge->microseconds;
        snapshot->raw_type = edge->type;
        snapshot->raw_code = edge->code;
        snapshot->raw_value = edge->value;
    } else {
        snapshot->raw_seconds = 0;
        snapshot->raw_microseconds = 0;
        snapshot->raw_type = 0;
        snapshot->raw_code = 0;
        snapshot->raw_value = 0;
    }
    if (!read_trace_token(BOOT_ID_PATH, snapshot->boot_id,
                          sizeof(snapshot->boot_id)))
        snapshot->boot_id[0] = 0;
    if (!read_trace_token(BRIGHTNESS_POWER, snapshot->bl_power,
                          sizeof(snapshot->bl_power)))
        snapshot->bl_power[0] = 0;
}

static u64 serialize_suspend_trace(
    char *record, u64 capacity, u64 sequence, const char *source,
    const char *action, const char *phase, const char *decision,
    const struct suspend_trace_snapshot *snapshot) {
    struct trace_buffer output = {record, record, record + capacity, 0};

    append_trace_text(&output, "boottime_ns\t");
    append_trace_u64(&output, snapshot->boottime_ns);
    append_trace_text(&output, "\tsequence\t");
    append_trace_u64(&output, sequence);
    append_trace_text(&output, "\tsource\t");
    append_trace_text(&output, source);
    append_trace_text(&output, "\taction\t");
    append_trace_text(&output, action ? action : "toggle");
    append_trace_text(&output, "\tphase\t");
    append_trace_text(&output, phase);
    append_trace_text(&output, "\tboot_id\t");
    append_trace_text(&output, snapshot->boot_id[0]
                                   ? snapshot->boot_id
                                   : "unavailable");
    append_trace_text(&output, "\traw_clock\t");
    append_trace_text(&output,
                      snapshot->has_edge ? "input-event-default" : "none");
    append_trace_text(&output, "\traw_seconds\t");
    if (snapshot->has_edge)
        append_trace_s64(&output, snapshot->raw_seconds);
    else
        append_trace_text(&output, "none");
    append_trace_text(&output, "\traw_microseconds\t");
    if (snapshot->has_edge)
        append_trace_s64(&output, snapshot->raw_microseconds);
    else
        append_trace_text(&output, "none");
    append_trace_text(&output, "\traw_type\t");
    if (snapshot->has_edge)
        append_trace_u64(&output, snapshot->raw_type);
    else
        append_trace_text(&output, "none");
    append_trace_text(&output, "\traw_code\t");
    if (snapshot->has_edge)
        append_trace_u64(&output, snapshot->raw_code);
    else
        append_trace_text(&output, "none");
    append_trace_text(&output, "\traw_value\t");
    if (snapshot->has_edge)
        append_trace_s64(&output, snapshot->raw_value);
    else
        append_trace_text(&output, "none");
    append_trace_text(&output, "\tdecision\t");
    append_trace_text(&output, decision);
    append_trace_text(&output, "\tprovider_active\t");
    append_trace_u64(&output, snapshot->provider_active ? 1U : 0U);
    append_trace_text(&output, "\tbl_power\t");
    append_trace_text(&output, snapshot->bl_power[0]
                                   ? snapshot->bl_power
                                   : "unavailable");
    append_trace_char(&output, '\n');
    return output.overflow ? 0 : (u64)(output.cursor - output.start);
}

/*
 * The original rare-event trace was intentionally generic: it proved that a
 * suspend helper reached exec without adding work to the blocking input loop.
 * That cannot attribute an intermittent late wake to the input edge, policy
 * decision, provider state or panel state.  Snapshot ingress time and state
 * before dispatch, then serialize that immutable snapshot after exec.  The
 * two state reads are bounded and nonblocking, so ordinary idle remains one
 * indefinite ppoll.
 */
static void trace_suspend(const char *source, const char *action,
                          const char *phase, const char *decision,
                          const struct suspend_trace_snapshot *snapshot) {
    char record[SUSPEND_TRACE_RECORD_BYTES];
    u64 length;
    long fd;

    length = serialize_suspend_trace(record, sizeof(record),
                                     ++suspend_trace_sequence, source, action,
                                     phase, decision, snapshot);
    if (!length) return;
    fd = sys_open_mode(SUSPEND_TRACE,
                       O_WRONLY | O_CREAT | O_APPEND | O_DSYNC | O_CLOEXEC,
                       0600);
    if (fd < 0) return;
    write_all((int)fd, record, length);
    sys_close((int)fd);
}

/* The saved volume as bird-volume.sh reads it: the last system.audio.volume,
 * else audio.volume, else global.audio.volume, and 50 for anything else. */
static int settings_read; /* the file has been opened at least once */
static u64 saved_volume(void) {
    static const char *const keys[] = {
        "system.audio.volume", "audio.volume", "global.audio.volume"};
    char values[3][4] = {{0}};
    char buffer[512];
    char line[32];
    u64 length = 0;
    long count;
    int key;
    long fd = sys_open(SETTINGS, O_RDONLY | O_CLOEXEC);

    if (fd < 0) return 50;
    settings_read = 1;
    do {
        long index;
        count = sys_read((int)fd, buffer, sizeof(buffer));
        for (index = 0; index <= count; index++) {
            char c = index < count ? buffer[index] : '\n';
            u64 at;
            if (index == count && count) break;
            if (c != '\n') {
                if (length < sizeof(line)) line[length] = c;
                length++;
                continue;
            }
            /* Only a short line can hold a level. */
            for (key = 0; key < 3 && length < sizeof(line); key++) {
                u64 name = string_length(keys[key]);
                for (at = 0; at < name && line[at] == keys[key][at]; at++) {}
                if (length <= name || at < name || line[name] != '=') continue;
                for (at = 0; at < 3; at++)
                    values[key][at] =
                        name + 1 + at < length ? line[name + 1 + at] : 0;
                if (length - name - 1 > 3) values[key][0] = '?';
            }
            length = 0;
        }
    } while (count > 0);
    sys_close((int)fd);
    for (key = 0; key < 3; key++) {
        u64 level = 0;
        const char *c = values[key];
        if (!*c) continue;
        for (; *c >= '0' && *c <= '9'; c++) level = level * 10U + (u64)(*c - '0');
        return *c || level > 100U ? 50 : level;
    }
    return 50;
}

static char *append(char *to, const char *text) {
    while (*text) *to++ = *text++;
    return to;
}

/* Tell the program that draws the screen, which the session names in
 * OSD_TARGET. One datagram: it is lost if nobody listens yet. */
#define PLAYER_ADDRESS_SIZE (2 + 1 + sizeof(KIOSK_SOCKET))
_Static_assert(sizeof(MENU_SOCKET) <= sizeof(KIOSK_SOCKET) + 1 && sizeof(MENU_NOW_SOCKET) <= sizeof(KIOSK_SOCKET) + 1,
               "the address holds each");
struct player {
    char address[PLAYER_ADDRESS_SIZE];
    u64 address_size;
    int family;
};

/* Who shows the game: RetroArch, listening on its command port, or the kiosk. */
static int find_player(struct player *player) {
    static const char commands[] = "retroarch\n", kiosk[] = "kiosk\n";
    char target[12] = {0};
    u64 index;
    long fd = sys_open(OSD_TARGET, O_RDONLY | O_CLOEXEC);

    if (fd < 0) return 0;
    if (sys_read((int)fd, target, sizeof(target) - 1) < 0) target[0] = 0;
    sys_close((int)fd);
    for (index = 0; index < PLAYER_ADDRESS_SIZE; index++)
        player->address[index] = 0;
    if (strings_equal(target, commands)) {
        player->family = AF_INET;
        player->address[2] = (char)(RETROARCH_COMMAND_PORT >> 8);
        player->address[3] = (char)(RETROARCH_COMMAND_PORT & 255);
        player->address[4] = 127;
        player->address[7] = 1;
        player->address_size = 16;
    } else if (strings_equal(target, kiosk)) {
        player->family = AF_UNIX;
        /* An abstract name: a zero, then its bytes without an end. */
        append(player->address + 3, KIOSK_SOCKET);
        player->address_size = 2 + 1 + sizeof(KIOSK_SOCKET) - 1;
    } else
        return 0;
    player->address[0] = (char)player->family;
    return 1;
}

static void tell_player(const struct player *player, const char *text,
                        const char *end) {
    long fd = sys_socket(player->family, SOCK_DGRAM | O_CLOEXEC);

    if (fd < 0) return;
    (void)sys_sendto((int)fd, text, (u64)(end - text), player->address,
                     player->address_size);
    sys_close((int)fd);
}

/* The menu asked, on its Volume row: it shows the level there, not as a bar. */
static int menu_asked;

/* The bar for a new level, over whatever is on the screen: the game's host draws
 * it, else the menu if that is what is up. 1: a game's host was told. */
static int show_level(const char *label, u64 level) {
    struct player player;
    char text[40];
    char *end = text;
    int found = !menu_asked && find_player(&player);

    if (menu_asked) label = "Is";
    if (!found) {
        u64 index;
        for (index = 0; index < sizeof(player.address); index++)
            player.address[index] = 0;
        player.family = AF_UNIX;
        player.address[0] = AF_UNIX;
        append(player.address + 3, MENU_SOCKET); /* abstract, as the kiosk's */
        player.address_size = 2 + 1 + sizeof(MENU_SOCKET) - 1;
    }
    if (player.family == AF_INET) end = append(end, "BIRD_LEVEL ");
    end = append(end, label);
    *end++ = ' ';
    if (level >= 100U) *end++ = '1';
    if (level >= 10U) *end++ = (char)('0' + level / 10U % 10U);
    *end++ = (char)('0' + level % 10U);
    if (player.family != AF_INET) *end++ = '\n';
    tell_player(&player, text, end);
    return found;
}

/* Menu went down alone. RetroArch draws its menu already, unseen, while the game goes
 * on (docs/GAME_MENU.md, "Ready before the release"). */
static int menu_ready(void) {
    struct player player;
    char text[24];

    if (!find_player(&player) || player.family != AF_INET) return 0;
    tell_player(&player, text, append(text, "BIRD_MENU ready"));
    return 1;
}

/* It was for something else. Before what the other button does. */
static void menu_not_alone(struct control_state *state) {
    struct player player;
    char text[24];

    state->menu_alone = 0;
    if (!state->menu_ready) return;
    state->menu_ready = 0;
    if (find_player(&player) && player.family == AF_INET)
        tell_player(&player, text, append(text, "BIRD_MENU no"));
}

/* Let go: a thread of RetroArch waits for this, and shows the menu before the main loop
 * has heard of it. */
static void menu_now(struct control_state *state) {
    static const char text[] = "now";
    struct player player;
    u64 index;

    if (!state->menu_ready) return;
    state->menu_ready = 0;
    for (index = 0; index < sizeof(player.address); index++)
        player.address[index] = 0;
    player.family = AF_UNIX;
    player.address[0] = AF_UNIX;
    append(player.address + 3, MENU_NOW_SOCKET);
    player.address_size = 2 + 1 + sizeof(MENU_NOW_SOCKET) - 1;
    tell_player(&player, text, text + sizeof(text) - 1);
}

/* The program that shows the game pauses it and starts the menu. */
static int open_menu(int guide) {
    struct player player;
    char text[24];
    char *end = text;

    if (!find_player(&player)) return 0;
    if (player.family == AF_INET)
        end = append(end, guide ? "BIRD_MENU guide" : "BIRD_MENU game");
    else
        end = append(end, guide ? "GUIDE\n" : "MENU\n");
    tell_player(&player, text, end);
    return 1;
}

/* The menu that the first tap asked for becomes the switcher. When it was
 * said, in milliseconds of the clock that can't be set: an old word means nothing. */
static void say_twice(void) {
    char text[24];
    u64 at = now_ns() / 1000000U;
    int first = (int)sizeof(text) - 1;
    long fd = sys_open_mode(MENU_TWICE, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);

    if (fd < 0) return;
    text[first] = '\n';
    do {
        text[--first] = (char)('0' + at % 10U);
        at /= 10U;
    } while (at);
    (void)sys_write((int)fd, text + first, sizeof(text) - (u64)first);
    sys_close((int)fd);
}

/* We draw our own levels. Only a Sway session needs the helper. */
static int needs_osd_program(const char *label, u64 level) {
    return !show_level(label, level) && sys_faccessat(SWAY_SOCKET) == 0;
}

static int report_exec_failure(int fd) {
    const char marker = 'E';
    long result;

    do {
        result = sys_write(fd, &marker, 1);
    } while (result == -EINTR);
    return result == 1;
}

/* A worker failed, so the level shown at its press never came. Show the one
 * that holds, and leave it for the next press to step from (tmpfs). */
static void report_unsaved(void) {
    u64 level = saved_volume();
    long fd = sys_open_mode(VOLUME_UNSAVED, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC,
                            0600);

    if (fd >= 0) {
        char text[4] = {(char)('0' + level / 100U), (char)('0' + level / 10U % 10U),
                        (char)('0' + level % 10U), '\n'};
        write_all((int)fd, text, sizeof(text));
        sys_close((int)fd);
    }
    (void)show_level("Volume", level);
}

/*
 * Detach every potentially long-running action with a double fork.  The short
 * intermediate child is reaped synchronously; the action itself is adopted by
 * PID 1 and can sleep for ROCKNIX's full fake-suspend timeout without blocking
 * input processing or leaving a daemon-owned zombie.
 *
 * A close-on-exec pipe distinguishes a successful dispatch from a missing,
 * non-executable, or incompatible helper.  A successful exec closes the
 * grandchild's write descriptor in the kernel, so the parent observes EOF as
 * soon as exec completes rather than waiting for the action to finish.  An
 * exec failure writes one marker before the detached child exits.
 */
static int dispatch_action(const char *path, const char *first,
                           const char *second, int then) {
    int handshake[2];
    long child;
    int status = 0;
    char marker;
    long result;

    if (sys_pipe2(handshake, O_CLOEXEC) < 0) return SPAWN_INTERNAL_FAILED;
    child = sys_clone();
    if (child < 0) {
        sys_close(handshake[0]);
        sys_close(handshake[1]);
        return SPAWN_INTERNAL_FAILED;
    }
    if (child == 0) {
        long action = sys_clone();

        sys_close(handshake[0]);
        if (action < 0) {
            report_exec_failure(handshake[1]);
            sys_close(handshake[1]);
            sys_exit(127);
        }
        if (action == 0) {
            char *const argv[] = {
                (char *)path, (char *)first, (char *)second, 0};
            /* The sleeping worker already recorded the provider. Match
             * bird-suspend.sh's recovery entry, including the original
             * arguments, and retain its route on older roots. */
            if (then == THEN_SHOW_VOLUME) {
                /* The worker saves the level as its last step. Stay behind
                 * it, and let the caller go once it has started. */
                char *const osd[] = {OSD_PROGRAM, "volume", 0};
                long worker = sys_clone();
                if (worker > 0) {
                    sys_close(handshake[1]);
                    do {
                        result = sys_wait4(worker, &status, 0);
                    } while (result == -EINTR);
                    /* The bar was shown with the press (run_volume). A
                     * worker that could not start is run_volume's. */
                    struct player player;
                    int ran = result == worker && status != 127 << 8;
                    if (ran && status) report_unsaved();
                    if (ran && !find_player(&player) &&
                        sys_faccessat(SWAY_SOCKET) == 0)
                        sys_execve(OSD_PROGRAM, osd);
                    sys_exit(0);
                }
                /* Without a second process the key still works. */
            }
            if (then == THEN_RESUME && path_exists(STANDBY_STATE)) {
                char *const wake[] = {STANDBY_PROGRAM, "stock",
                                      (char *)first, (char *)second, 0};
                sys_execve(STANDBY_PROGRAM, wake);
            }
            sys_execve(path, argv);
            report_exec_failure(handshake[1]);
            sys_close(handshake[1]);
            sys_exit(127);
        }
        sys_close(handshake[1]);
        sys_exit(0);
    }
    sys_close(handshake[1]);
    do {
        result = sys_wait4(child, &status, 0);
    } while (result == -EINTR);
    if (result < 0 || status != 0) {
        sys_close(handshake[0]);
        return SPAWN_INTERNAL_FAILED;
    }
    do {
        result = sys_read(handshake[0], &marker, 1);
    } while (result == -EINTR);
    sys_close(handshake[0]);
    if (result == 0) return SPAWN_DISPATCHED;
    if (result == 1 && marker == 'E') return SPAWN_EXEC_FAILED;
    return SPAWN_INTERNAL_FAILED;
}

static int spawn_action(const char *path, const char *first,
                        const char *second) {
    return dispatch_action(path, first, second, THEN_NOTHING);
}

/* The chosen step sizes (MENU > settings), read when the card's folder can
 * first be watched and again only when one of the two files changes. */
static int input_watch_fd = -1;
static int step_watch; /* 0 until the folder is watched */
static u64 volume_step = BIRD_STEP;
static u64 brightness_step = BIRD_STEP;

static u64 step_in(const char *path) {
    char text[8];
    long count;
    long fd = sys_open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return BIRD_STEP;
    count = sys_read((int)fd, text, sizeof(text));
    sys_close((int)fd);
    return bird_step_of(text, count);
}

static void read_steps(void) {
    volume_step = step_in(MENU_DIM_SETTING_DIRECTORY "/" BIRD_VOLUME_STEP_NAME);
    brightness_step = step_in(MENU_DIM_SETTING_DIRECTORY "/" BIRD_BRIGHTNESS_STEP_NAME);
}

/* Watch first, then read: a change between the two is read again. */
static void watch_steps(void) {
    long watch;
    if (step_watch || input_watch_fd < 0) return;
    watch = sys_inotify_add_watch(input_watch_fd, MENU_DIM_SETTING_DIRECTORY,
                                  IN_CLOSE_WRITE | IN_MOVED_TO | IN_DELETE);
    if (watch <= 0) return; /* no card yet */
    step_watch = (int)watch;
    read_steps();
}

/* The bar comes with the press, before the slow worker has saved anything. The
 * level is read from the card once, then stepped here as the workers, one after
 * another, step the saved one: a stuck card holds up no later button. */
static u64 volume_level;
static int volume_known;

static void run_volume(int direction) {
    u64 before;

    if (read_number(VOLUME_UNSAVED, &volume_level)) {
        (void)sys_unlink(VOLUME_UNSAVED);
        volume_known = 1;
    }
    if (!volume_known) {
        volume_level = saved_volume();
        volume_known = settings_read; /* not before storage is there */
    }
    before = volume_level;
    watch_steps();
    if (direction > 0)
        volume_level = before + volume_step > 100U ? 100U : before + volume_step;
    else
        volume_level = before < volume_step ? 0U : before - volume_step;
    (void)show_level("Volume", volume_level);

    int result = dispatch_action(VOLUME_PROGRAM, direction > 0 ? "up" : "down",
                                 0, THEN_SHOW_VOLUME);

    if (result != SPAWN_DISPATCHED) {
        volume_level = before;
        (void)show_level("Volume", before);
    }
    if (result == SPAWN_DISPATCHED)
        log_text(direction > 0
                     ? "bird-fixed-controls: volume-up\n"
                     : "bird-fixed-controls: volume-down\n");
    else if (result == SPAWN_EXEC_FAILED)
        log_text("bird-fixed-controls: volume-exec-failed\n");
    else
        log_text("bird-fixed-controls: volume-spawn-failed\n");
}

/* The menu cannot see these keys. End its dimming first, so that a step
 * starts from the user's level and not from the dimmed one. */
static void light_menu(void) {
    u64 raw;
    if (read_number(MENU_DIM_RECORD, &raw) && raw &&
        sys_unlink(MENU_DIM_RECORD) == 0)
        (void)write_number(BRIGHTNESS_CURRENT, raw);
}

static void run_brightness(int direction) {
    u64 current;
    u64 maximum;
    u64 raw;
    if (!read_number(BRIGHTNESS_CURRENT, &current) ||
        !read_number(BRIGHTNESS_MAX, &maximum) || !maximum) {
        log_text("bird-fixed-controls: brightness-read-failed\n");
        return;
    }
    watch_steps();
    raw = bird_brightness_step(current, maximum, direction, brightness_step);
    if (write_number(BRIGHTNESS_CURRENT, raw)) {
        u64 percent = (raw * 100U + maximum / 2U) / maximum;
        if (needs_osd_program("Brightness", percent ? percent : 1U))
            (void)spawn_action(OSD_PROGRAM, "brightness", 0);
        log_text(direction > 0
                     ? "bird-fixed-controls: brightness-up-direct\n"
                     : "bird-fixed-controls: brightness-down-direct\n");
    } else
        log_text("bird-fixed-controls: brightness-write-failed\n");
}

static int run_suspend(const char *source, const char *action,
                       const char *decision,
                       const struct suspend_trace_snapshot *snapshot) {
    int result;

    result = dispatch_action(SUSPEND_PROGRAM, source, action,
                             strings_equal(decision, "resume"));

    if (result == SPAWN_DISPATCHED) {
        trace_suspend(source, action, "dispatched", decision, snapshot);
        log_text(action ? (action[0] == 'c'
                               ? "bird-fixed-controls: lid-close\n"
                               : "bird-fixed-controls: lid-open\n")
                        : "bird-fixed-controls: power\n");
    } else if (result == SPAWN_EXEC_FAILED) {
        trace_suspend(source, action, "exec-failed", decision, snapshot);
        log_text("bird-fixed-controls: suspend-exec-failed\n");
    } else {
        trace_suspend(source, action, "spawn-failed", decision, snapshot);
        log_text("bird-fixed-controls: suspend-spawn-failed\n");
    }
    return result == SPAWN_DISPATCHED;
}

static void run_exit(void) {
    /* No shell between the chord and the game's signal. The script remains
     * for a SYSTEM without the program, which runs it itself when in doubt. */
    int result = spawn_action(EXIT_PROGRAM, "exit", 0);

    if (result == SPAWN_EXEC_FAILED) result = spawn_action(EXIT_HELPER, 0, 0);

    if (result == SPAWN_DISPATCHED)
        log_text("bird-fixed-controls: content-exit\n");
    else if (result == SPAWN_EXEC_FAILED)
        log_text("bird-fixed-controls: content-exit-exec-failed\n");
    else
        log_text("bird-fixed-controls: content-exit-spawn-failed\n");
}

/* The program follows the buttons from here on, until Menu is let go. */
static void run_switch(void) {
    if (sys_faccessat(SWITCH_ENABLED) != 0) return;
    if (spawn_action(EXIT_PROGRAM, "switch", 0) == SPAWN_DISPATCHED)
        log_text("bird-fixed-controls: game-switch\n");
    else
        log_text("bird-fixed-controls: game-switch-failed\n");
}

/* The recorder's own program writes the film behind the game. */
static void run_clip(void) {
    if (spawn_action(CLIP_PROGRAM, 0, 0) != SPAWN_DISPATCHED)
        log_text("bird-fixed-controls: clip-failed\n");
}

static void run_emergency(void) {
    int result = spawn_action(EMERGENCY_HELPER, 0, 0);

    if (result == SPAWN_DISPATCHED)
        log_text("bird-fixed-controls: emergency-recovery\n");
    else if (result == SPAWN_EXEC_FAILED)
        log_text("bird-fixed-controls: emergency-recovery-exec-failed\n");
    else
        log_text("bird-fixed-controls: emergency-recovery-spawn-failed\n");
}

static int missing_sources(const struct input_source *sources) {
    int index;
    for (index = 0; index < SOURCE_COUNT; index++) {
        if (sources[index].fd < 0) return 1;
    }
    return 0;
}

struct input_mask {
    u32 type;
    u32 codes_size;
    u64 codes;
};

/* This process needs three of the pad's keys and no axis, and all of its keys
 * only while Menu is held and one of them could mean something with it. Without a mask
 * evdev wakes it for every stick frame and every other button, at up to
 * 100 Hz while a game is using a stick. The kernel drops the filtered
 * events and their empty reports for this reader only. A kernel that
 * refuses the mask leaves the previous behaviour. */
static void filter_gamepad(int fd, int every_button) {
    static const u64 types = (1UL << EV_SYN) | (1UL << EV_KEY);
    static const u64 keys[BTN_MODE / 64 + 1] = {
        [BTN_MODE / 64] = (1UL << (BTN_SELECT % 64)) |
                          (1UL << (BTN_START % 64)) | (1UL << (BTN_MODE % 64)),
    };
    static const u64 every[BTN_DPAD_RIGHT / 64 + 1] = {
        [BTN_MODE / 64] = ~0UL, [BTN_DPAD_RIGHT / 64] = ~0UL,
    };
    struct input_mask mask = {EV_KEY,
                              every_button > 0 ? sizeof(every) : sizeof(keys),
                              (u64)(every_button > 0 ? every : keys)};

    (void)sys_ioctl(fd, EVIOCSMASK, &mask);
    if (every_button >= 0) return;
    mask = (struct input_mask){EV_SYN, sizeof(types), (u64)&types};
    (void)sys_ioctl(fd, EVIOCSMASK, &mask);
}

static void discover_inputs(struct input_source *sources) {
    static const char *const ready[SOURCE_COUNT] = {
        "bird-fixed-controls: gamepad-ready\n",
        "bird-fixed-controls: volume-ready\n",
        "bird-fixed-controls: power-ready\n",
        "bird-fixed-controls: lid-ready\n",
    };
    int index;

    for (index = 0; index < SOURCE_COUNT; index++) {
        long fd;

        if (sources[index].fd >= 0) continue;
        fd = sys_open(sources[index].node, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
        if (fd < 0) continue;
        sources[index].fd = (int)fd;
        if (index == SOURCE_GAMEPAD) filter_gamepad((int)fd, -1);
        log_text(ready[index]);
    }
}

static int open_input_watch(void) {
    int fd = (int)sys_inotify_init1(O_NONBLOCK | O_CLOEXEC);

    if (fd < 0) return -1;
    if (sys_inotify_add_watch(fd, "/dev/input", IN_CREATE | IN_MOVED_TO) < 0) {
        sys_close(fd);
        return -1;
    }
    return fd;
}

/* Whether a batch of records says a step file changed or the folder went. */
static void note_steps(const unsigned char *buffer, long bytes) {
    long at = 0;
    int changed = 0;
    while (at + 16 <= bytes) {
        const u32 *record = (const u32 *)(const void *)(buffer + at);
        const char *name = (const char *)buffer + at + 16;
        if (record[1] & IN_Q_OVERFLOW) changed = 1;
        if (step_watch && (int)record[0] == step_watch) {
            if (record[1] & IN_IGNORED) step_watch = 0;
            else if (record[3] && (strings_equal(name, BIRD_VOLUME_STEP_NAME) ||
                                   strings_equal(name, BIRD_BRIGHTNESS_STEP_NAME)))
                changed = 1;
        }
        at += 16 + (long)record[3];
    }
    if (changed && step_watch) read_steps();
}

/* Any new node, or a lost record, is a reason to try the missing ones. */
static int process_input_watch(int watch_fd, struct input_source *sources) {
    _Alignas(8) unsigned char buffer[512];

    for (;;) {
        long bytes = sys_read(watch_fd, buffer, sizeof(buffer));

        if (bytes == -EINTR) continue;
        if (bytes == -EAGAIN) break;
        if (bytes <= 0) return 0;
        note_steps(buffer, bytes);
    }
    discover_inputs(sources);
    return 1;
}

static void clear_gamepad_state(struct control_state *state) {
    state->menu_held = 0;
    state->select_held = 0;
    state->start_held = 0;
    state->exit_latched = 0;
    state->emergency_latched = 0;
    state->switch_latched = 0;
    menu_not_alone(state);
    state->twice_until_us = 0;
    state->all_buttons = 0;
}

/* The menu has no volume of its own to change: it sends "+", "-" or "?" and
 * gets "Is 45" back. */
static int open_ask_socket(void) {
    /* An abstract name: a zero, then its bytes. The end that C adds isn't sent. */
    static const struct { u16 family; char name[sizeof(ASK_SOCKET) + 1]; } address = {
        AF_UNIX, "\0" "bird-controls-volume"};
    int fd = (int)sys_socket(AF_UNIX, SOCK_DGRAM | O_NONBLOCK | O_CLOEXEC);
    if (fd >= 0 && syscall6(200, fd, (long)&address, 2 + sizeof(ASK_SOCKET), 0, 0, 0) < 0) {
        sys_close(fd);
        return -1;
    }
    return fd;
}

static void menu_ask(char asked) {
    menu_asked = 1;
    if (asked == '+')
        run_volume(1);
    else if (asked == '-')
        run_volume(-1);
    else if (asked == '?') {
        if (!volume_known) {
            volume_level = saved_volume();
            volume_known = settings_read;
        }
        (void)show_level("Volume", volume_level);
    }
    menu_asked = 0;
}

static void clear_volume_state(struct control_state *state) {
    state->volume_up_held = 0;
    state->volume_down_held = 0;
    state->repeat_direction = 0;
    state->repeat_at_ns = 0;
}

static void close_source(struct input_source *source, int source_index,
                         struct control_state *state) {
    if (source->fd >= 0) sys_close(source->fd);
    source->fd = -1;
    if (source_index == SOURCE_GAMEPAD) {
        clear_gamepad_state(state);
        state->all_reported = 0;
    }
    if (source_index == SOURCE_VOLUME) clear_volume_state(state);
    log_text("bird-fixed-controls: device-reconnect\n");
}

static int classify_poll_result(long result) {
    if (result >= 0) return POLL_RESULT_READY;
    if (result == -EINTR) return POLL_RESULT_INTERRUPTED;
    return POLL_RESULT_FAILED;
}

static int poll_descriptor_failed(short revents) {
    return (revents & (POLLERR | POLLHUP | POLLNVAL)) != 0;
}

static u64 next_poll_error_delay(u64 delay) {
    if (delay >= (u64)DISCOVERY_RETRY_NS / 2U)
        return (u64)DISCOVERY_RETRY_NS;
    return delay * 2U;
}

static u64 recover_poll_failure(struct input_source *sources,
                                struct control_state *state, u64 delay) {
    struct timespec timeout;
    int index;

    log_text("bird-fixed-controls: poll-failed-recovering\n");
    for (index = 0; index < SOURCE_COUNT; index++)
        close_source(&sources[index], index, state);
    ns_to_timespec(delay, &timeout);
    (void)sys_ppoll(0, 0, &timeout);
    return next_poll_error_delay(delay);
}

static void update_exit_combo(struct control_state *state) {
    if (!state->select_held || !state->start_held) {
        state->exit_latched = 0;
        state->emergency_latched = 0;
        return;
    }
    if (state->menu_held) {
        if (!state->emergency_latched) {
            state->emergency_latched = 1;
            state->exit_latched = 1;
            run_emergency();
        }
    } else if (!state->exit_latched) {
        state->exit_latched = 1;
        run_exit();
    }
}

/* Menu itself. What it can open is looked up when it goes down, so nothing of
 * this costs a wakeup or a call in play. */
static void handle_menu(const struct input_event *event,
                        struct control_state *state) {
    s64 at = event->seconds * 1000000 + event->microseconds;

    if (event->value == 1) {
        state->clip_wanted = sys_faccessat(CLIP_ENABLED) == 0;
        state->menu_alone = !state->select_held && !state->start_held;
        state->menu_at_us = at;
        state->all_buttons = 1;
        /* Not a second menu then: its release opens nothing. */
        if (state->menu_alone && at < state->twice_until_us &&
            sys_faccessat(SWITCH_ENABLED) == 0) {
            say_twice();
            state->menu_alone = 0;
        }
        state->twice_until_us = 0;
        state->menu_ready = state->menu_alone && menu_ready();
    } else if (event->value == 0) {
        if (state->menu_alone && at - state->menu_at_us <= MENU_TAP_US) {
            menu_now(state);
            if (open_menu(0)) state->twice_until_us = at + MENU_TWICE_US;
        }
        menu_not_alone(state);
        state->all_buttons = 0;
    }
}

/* Any other button. They only arrive while Menu is held. */
/* Zoom in a game (docs/ZOOM.md): R3 zooms in, L3 out, the D-pad moves the picture.
 * Only RetroArch knows the words; the other players' menus have no zoom. */
static void send_zoom(u16 code) {
    struct player player;
    char text[24];
    const char *word = code == BTN_THUMBR ? "in" :
                       code == BTN_THUMBL ? "out" :
                       code == BTN_DPAD_UP ? "up" :
                       code == BTN_DPAD_DOWN ? "down" :
                       code == BTN_DPAD_LEFT ? "left" :
                       code == BTN_DPAD_RIGHT ? "right" : 0;

    if (!word || !find_player(&player) || player.family != AF_INET) return;
    tell_player(&player, text, append(append(text, "BIRD_ZOOM "), word));
}

#ifdef BIRD_DEVICE_NO_STICKS
static long sys_fsync(int fd) {
    return syscall6(82, fd, 0, 0, 0, 0, 0);
}

static long fixed_rename(const char *from, const char *to) {
    return syscall6(38, AT_FDCWD, (long)from, AT_FDCWD, (long)to, 0, 0);
}

#define BIRD_DPAD_SMALL
#define fixed_open sys_open
#define fixed_create sys_open_mode
#define fixed_unlink sys_unlink
#include "bird-dpad-mode.h"
#undef fixed_open
#undef fixed_create
#undef fixed_unlink
#undef BIRD_DPAD_SMALL
#endif

/* The driver changes what the D-pad sends. Whoever shows the game says so. */
static void change_dpad(void) {
    struct player player;
    char text[40];
    char *end = text;

#ifdef BIRD_DEVICE_NO_STICKS
    if (!find_player(&player))
        return;
    int arrows = player.family == AF_UNIX && !sys_faccessat(BIRD_DPAD_ARROWS);
    int next = pad_update(PAD_TOGGLE, arrows ? 0 : DPAD_STICK);
    end = append(end, player.family == AF_INET ? "SHOW_MSG " : "SAY ");
    end = append(end, next == PAD_BAD ? "SETTING NOT SAVED" :
                      next == PAD_STICK ? "D-PAD: LEFT STICK" : "D-PAD: BUTTONS");
#else
    u64 stick;
    if (!find_player(&player) || !read_number(DPAD_STICK, &stick))
        return;
    if (!write_number(DPAD_STICK, !stick))
        return;
    end = append(end, player.family == AF_INET ? "SHOW_MSG " : "SAY ");
    end = append(end, stick ? "D-PAD: BUTTONS" : "D-PAD: LEFT STICK");
#endif
    if (player.family != AF_INET) end = append(end, "\n");
    tell_player(&player, text, end);
}

/* Menu + A with a video window open (docs/PIP.md): the game's program stops the
 * game and the window takes the buttons. Without one, A pauses as it did. */
static void move_video(void) {
    struct player player;
    char text[24];

    if (sys_faccessat(PIP_WINDOW) != 0 || !find_player(&player) || player.family != AF_INET) return;
    tell_player(&player, text, append(text, "BIRD_MENU pip"));
}

static void handle_with_menu(const struct input_event *event,
                             struct control_state *state) {
    if (!state->menu_held || event->value != 1) return;
    menu_not_alone(state);
    send_zoom(event->code);
    if (event->code == BTN_X)
        change_dpad();
    else if (event->code == BTN_Y)
        open_menu(1);
    else if (event->code == BTN_A)
        move_video();
    else if (event->code == BTN_B && state->clip_wanted)
        run_clip();
}

static void handle_gamepad(const struct input_event *event,
                           struct control_state *state) {
    int pressed;

    if (event->type == EV_SYN && event->code == SYN_DROPPED) {
        clear_gamepad_state(state);
        return;
    }
    if (event->type != EV_KEY) return;
    pressed = event->value != 0;
    if (event->code == BTN_MODE) {
        state->menu_held = pressed;
        handle_menu(event, state);
    } else if (event->code == BTN_SELECT)
        state->select_held = pressed;
    else if (event->code == BTN_START)
        state->start_held = pressed;
    else {
        handle_with_menu(event, state);
        return;
    }
    if (pressed && event->code != BTN_MODE) menu_not_alone(state);
    if (!state->menu_held)
        state->switch_latched = 0;
    else if (event->code == BTN_SELECT && event->value == 1 &&
             !state->start_held && !state->switch_latched) {
        state->switch_latched = 1;
        run_switch();
    }
    update_exit_combo(state);
}

static void start_repeat(struct control_state *state, int direction) {
    state->repeat_direction = direction;
    state->repeat_at_ns = now_ns() + (u64)VOLUME_REPEAT_DELAY_NS;
}

/* Is Menu down now? A program that keeps the pad for itself (the in-game menu)
 * is not heard here, and it closes while Menu is still held: that press would be
 * missed and Menu and volume would change the volume. The kernel is asked
 * through a descriptor of its own, because asking drops the keys that wait in
 * the one asked. Only for this one press: nothing is remembered from it. */
static int menu_down(const struct control_state *state) {
    unsigned char keys[96] = {0};
    long fd = sys_open(GAMEPAD_NODE, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    long got;

    if (fd < 0) return state->menu_held;
    got = sys_ioctl((int)fd, EVIOCGKEY_768, keys);
    sys_close((int)fd);
    return got > BTN_MODE / 8 ? keys[BTN_MODE / 8] >> (BTN_MODE % 8) & 1
                              : state->menu_held;
}

static void handle_volume(const struct input_event *event,
                          struct control_state *state) {
    int direction;

    if (event->type == EV_SYN && event->code == SYN_DROPPED) {
        clear_volume_state(state);
        return;
    }
    if (event->type != EV_KEY) return;
    if (event->code == KEY_VOLUMEUP)
        direction = 1;
    else if (event->code == KEY_VOLUMEDOWN)
        direction = -1;
    else
        return;

    if (direction > 0)
        state->volume_up_held = event->value != 0;
    else
        state->volume_down_held = event->value != 0;

    if (event->value == 1) {
        menu_not_alone(state);
        light_menu();
        if (menu_down(state)) {
            state->repeat_direction = 0;
            state->repeat_at_ns = 0;
            run_brightness(direction);
        } else {
            run_volume(direction);
            start_repeat(state, direction);
        }
    } else if (event->value == 0 && state->repeat_direction == direction) {
        state->repeat_direction = 0;
        state->repeat_at_ns = 0;
    }
}

static void queue_power_suspend(struct suspend_state *suspend) {
    /* The lid is shut meanwhile: that sleep stays, and a press is nothing. */
    if (suspend->pending_suspend == PENDING_SUSPEND_LID_CLOSE) return;
    suspend->pending_suspend =
        suspend->pending_suspend == PENDING_SUSPEND_POWER
            ? PENDING_SUSPEND_NONE
            : PENDING_SUSPEND_POWER;
}

static void queue_lid_suspend(struct suspend_state *suspend) {
    suspend->pending_suspend = PENDING_SUSPEND_LID_CLOSE;
}

static void begin_resume(struct suspend_state *suspend, const char *source,
                         const char *action,
                         const struct suspend_trace_snapshot *snapshot) {
    (void)sys_unlink(SUSPEND_RESUME_READY);
    if (!run_suspend(source, action, "resume", snapshot)) return;
    suspend->resume_in_flight = 1;
    suspend->pending_suspend = PENDING_SUSPEND_NONE;
    suspend->resume_deadline_ns = now_ns() + RESUME_READY_TIMEOUT_NS;
}

static void handle_power(const struct input_event *event,
                         struct suspend_state *suspend) {
    int provider_active;
    struct suspend_trace_snapshot snapshot;

    if (event->type == EV_SYN && event->code == SYN_DROPPED) {
        provider_active = path_exists(POWER_SUSPEND_ACTIVE);
        capture_suspend_trace(&snapshot, event, provider_active);
        trace_suspend("power", "unknown", "syn-dropped", "uncertain",
                      &snapshot);
        suspend->power_off_at_ns = 0;
        return;
    }
    if (event->type != EV_KEY || event->code != KEY_POWER) return;
    if (event->value == 0) suspend->power_off_at_ns = 0;
    if (event->value != 1) return;
    provider_active = path_exists(POWER_SUSPEND_ACTIVE);
    capture_suspend_trace(&snapshot, event, provider_active);
    if (suspend->resume_in_flight) {
        queue_power_suspend(suspend);
        trace_suspend("power", 0,
                      suspend->pending_suspend == PENDING_SUSPEND_POWER
                          ? "queued"
                          : "cancelled",
                      suspend->pending_suspend == PENDING_SUSPEND_POWER
                          ? "queued"
                          : "cancelled",
                      &snapshot);
    } else if (provider_active) {
        begin_resume(suspend, "power", 0, &snapshot);
    } else {
        /* The screen goes dark with the press, as always. Holding on saves
         * the game and switches off behind it. */
        (void)run_suspend("power", 0, "suspend", &snapshot);
        suspend->power_off_at_ns = now_ns() + POWER_HOLD_NS;
    }
}

static void process_power_hold(struct suspend_state *suspend) {
    if (!suspend->power_off_at_ns || now_ns() < suspend->power_off_at_ns)
        return;
    suspend->power_off_at_ns = 0;
    log_text(dispatch_action(SUSPEND_PROGRAM, "power", "hold", THEN_RESUME) ==
                     SPAWN_DISPATCHED
                 ? "bird-fixed-controls: power-hold\n"
                 : "bird-fixed-controls: power-hold-failed\n");
}

static void handle_lid(const struct input_event *event,
                       struct suspend_state *suspend) {
    int provider_active;
    struct suspend_trace_snapshot snapshot;

    if (event->type == EV_SYN && event->code == SYN_DROPPED) {
        provider_active = path_exists(POWER_SUSPEND_ACTIVE);
        capture_suspend_trace(&snapshot, event, provider_active);
        trace_suspend("lid", "unknown", "syn-dropped", "uncertain",
                      &snapshot);
        return;
    }
    if (event->type != EV_SW || event->code != SW_LID) return;
    provider_active = path_exists(POWER_SUSPEND_ACTIVE);
    capture_suspend_trace(&snapshot, event, provider_active);
    /* An open always goes out, also during a wake. Standby doesn't answer a press
     * behind a shut lid, and that wake would swallow the open that follows it. */
    if (suspend->resume_in_flight && event->value == 1) {
        queue_lid_suspend(suspend);
        trace_suspend("lid", "close", "queued", "queued", &snapshot);
    } else if (event->value == 1) {
        (void)run_suspend("lid", "close", "suspend", &snapshot);
    } else if (event->value == 0) {
        begin_resume(suspend, "lid", "open", &snapshot);
    }
}

static int process_source(struct input_source *source, int source_index,
                          struct control_state *state,
                          struct suspend_state *suspend) {
    struct input_event events[16];
    long bytes;

    for (;;) {
        int count;
        int index;

        bytes = sys_read(source->fd, events, sizeof(events));
        if (bytes <= 0) break;
        count = (int)(bytes / (long)sizeof(events[0]));
        /* Standby lets Menu up when the lid or Power comes. That is no tap. */
        if (source_index >= SOURCE_POWER) menu_not_alone(state);
        for (index = 0; index < count; index++) {
            if (source_index == SOURCE_GAMEPAD)
                handle_gamepad(&events[index], state);
            else if (source_index == SOURCE_VOLUME)
                handle_volume(&events[index], state);
            else if (source_index == SOURCE_POWER)
                handle_power(&events[index], suspend);
            else
                handle_lid(&events[index], suspend);
        }
        if (source_index == SOURCE_GAMEPAD &&
            state->all_buttons != state->all_reported) {
            state->all_reported = state->all_buttons;
            filter_gamepad(source->fd, state->all_reported);
        }
    }
    if (bytes == 0) return 0;
    if (bytes == -EAGAIN || bytes == -EINTR) return 1;
    return 0;
}

static int complete_resume_state(struct suspend_state *suspend) {
    int pending = suspend->pending_suspend;

    suspend->resume_in_flight = 0;
    suspend->pending_suspend = PENDING_SUSPEND_NONE;
    suspend->resume_deadline_ns = 0;
    return pending;
}

static void process_resume_transition(struct suspend_state *suspend) {
    int pending;
    int provider_active;
    struct suspend_trace_snapshot snapshot;

    if (!suspend->resume_in_flight) return;
    if (!path_exists(SUSPEND_RESUME_READY)) {
        if (now_ns() < suspend->resume_deadline_ns) return;
        provider_active = path_exists(POWER_SUSPEND_ACTIVE);
        capture_suspend_trace(&snapshot, 0, provider_active);
        trace_suspend("coordinator", "resume", "timeout", "resume",
                      &snapshot);
        (void)complete_resume_state(suspend);
        return;
    }
    (void)sys_unlink(SUSPEND_RESUME_READY);
    pending = complete_resume_state(suspend);
    provider_active = path_exists(POWER_SUSPEND_ACTIVE);
    capture_suspend_trace(&snapshot, 0, provider_active);
    trace_suspend("coordinator", "resume", "complete", "resume", &snapshot);
    if (pending == PENDING_SUSPEND_POWER) {
        capture_suspend_trace(&snapshot, 0,
                              path_exists(POWER_SUSPEND_ACTIVE));
        (void)run_suspend("power", 0, "suspend", &snapshot);
    } else if (pending == PENDING_SUSPEND_LID_CLOSE) {
        capture_suspend_trace(&snapshot, 0,
                              path_exists(POWER_SUSPEND_ACTIVE));
        (void)run_suspend("lid", "close", "suspend", &snapshot);
    }
}

static void process_boot_lid(const struct input_source *sources,
                             struct suspend_state *suspend) {
    struct suspend_trace_snapshot snapshot;
    u64 switches = 0;
    int fd = sources[SOURCE_LID].fd;

    if (!suspend->boot_lid_at_ns || now_ns() < suspend->boot_lid_at_ns) return;
    suspend->boot_lid_at_ns = 0;
    /* A sleeping handheld has the lid event already. */
    if (fd < 0 || path_exists(STANDBY_STATE) ||
        sys_ioctl(fd, EVIOCGSW_8, &switches) < 0 ||
        !(switches >> SW_LID & 1U))
        return;
    if (suspend->resume_in_flight) {
        queue_lid_suspend(suspend);
        return;
    }
    capture_suspend_trace(&snapshot, 0, path_exists(POWER_SUSPEND_ACTIVE));
    (void)run_suspend("lid", "close", "suspend", &snapshot);
}

static int repeat_is_held(const struct control_state *state) {
    if (state->repeat_direction > 0) return state->volume_up_held;
    if (state->repeat_direction < 0) return state->volume_down_held;
    return 0;
}

static void process_repeat(struct control_state *state) {
    u64 now;

    if (!state->repeat_direction || !repeat_is_held(state)) {
        state->repeat_direction = 0;
        state->repeat_at_ns = 0;
        return;
    }
    now = now_ns();
    if (now < state->repeat_at_ns) return;
    run_volume(state->repeat_direction);
    state->repeat_at_ns = now + (u64)VOLUME_REPEAT_INTERVAL_NS;
}

static const struct timespec *poll_timeout(
    const struct input_source *sources, const struct control_state *state,
    const struct suspend_state *suspend, int discovery_poll_fallback,
    struct timespec *timeout) {
    u64 delay = 0;

    if (discovery_poll_fallback && missing_sources(sources))
        delay = (u64)DISCOVERY_RETRY_NS;
    if (suspend->resume_in_flight &&
        (!delay || (u64)RESUME_READY_RETRY_NS < delay))
        delay = (u64)RESUME_READY_RETRY_NS;
    if (suspend->power_off_at_ns) {
        u64 now = now_ns();
        u64 hold = suspend->power_off_at_ns > now
                       ? suspend->power_off_at_ns - now
                       : 1U;
        if (!delay || hold < delay) delay = hold;
    }
    if (suspend->boot_lid_at_ns) {
        u64 now = now_ns();
        u64 wait = suspend->boot_lid_at_ns > now
                       ? suspend->boot_lid_at_ns - now
                       : 1U;
        if (!delay || wait < delay) delay = wait;
    }
    if (state->repeat_direction && repeat_is_held(state)) {
        u64 now = now_ns();
        u64 repeat_delay = state->repeat_at_ns > now
                               ? state->repeat_at_ns - now
                               : 0;
        if (!delay || repeat_delay < delay) delay = repeat_delay;
        if (!delay) {
            timeout->sec = 0;
            timeout->nsec = 0;
            return timeout;
        }
    }
    if (!delay) return 0;
    ns_to_timespec(delay, timeout);
    return timeout;
}

static void application(void) {
    struct input_source sources[SOURCE_COUNT] = {
        {-1, GAMEPAD_NODE},
        {-1, VOLUME_NODE},
        {-1, POWER_NODE},
        {-1, LID_NODE},
    };
    struct control_state state = {0};
    struct suspend_state suspend = {0};
    struct pollfd polls[SOURCE_COUNT + 2];
    int ask_fd;
    u64 poll_error_delay_ns = 1000000UL;

    kmsg_fd = (int)sys_open(KMSG_DEVICE, O_WRONLY | O_CLOEXEC);
    log_text("bird-fixed-controls: start\n");
    input_watch_fd = open_input_watch();
    ask_fd = open_ask_socket();
    discover_inputs(sources);
    suspend.boot_lid_at_ns = now_ns() + BOOT_LID_WAIT_NS;
    for (;;) {
        struct timespec timeout;
        const struct timespec *timeout_pointer;
        long ready;
        u64 poll_count = SOURCE_COUNT;
        int rescan_required = 0;
        int index;

        if (missing_sources(sources) && input_watch_fd < 0) {
            input_watch_fd = open_input_watch();
            discover_inputs(sources);
        }
        watch_steps();
        for (index = 0; index < SOURCE_COUNT; index++) {
            polls[index].fd = sources[index].fd;
            polls[index].events = POLLIN;
            polls[index].revents = 0;
        }
        /* ppoll passes over a descriptor below zero. */
        polls[SOURCE_COUNT].fd = input_watch_fd;
        polls[SOURCE_COUNT].events = POLLIN;
        polls[SOURCE_COUNT].revents = 0;
        polls[SOURCE_COUNT + 1].fd = ask_fd;
        polls[SOURCE_COUNT + 1].events = POLLIN;
        polls[SOURCE_COUNT + 1].revents = 0;
        poll_count += 2U;
        timeout_pointer = poll_timeout(sources, &state, &suspend,
                                       input_watch_fd < 0, &timeout);
        ready = sys_ppoll(polls, poll_count, timeout_pointer);
        if (classify_poll_result(ready) == POLL_RESULT_INTERRUPTED) continue;
        if (classify_poll_result(ready) == POLL_RESULT_FAILED) {
            /* A bad auxiliary descriptor must not turn the fixed controls
             * service into a full-core spin. Drop every descriptor, clear
             * held-key state, sleep with capped backoff, and rediscover the
             * immutable devices on the next iteration. */
            if (input_watch_fd >= 0) sys_close(input_watch_fd);
            input_watch_fd = -1;
            step_watch = 0;
            poll_error_delay_ns = recover_poll_failure(
                sources, &state, poll_error_delay_ns);
            continue;
        }
        poll_error_delay_ns = 1000000UL;
        if (input_watch_fd >= 0) {
            if (poll_descriptor_failed(polls[SOURCE_COUNT].revents) ||
                ((polls[SOURCE_COUNT].revents & POLLIN) &&
                 !process_input_watch(input_watch_fd, sources))) {
                sys_close(input_watch_fd);
                input_watch_fd = -1;
                step_watch = 0;
                rescan_required = 1;
            }
        }
        for (index = 0; index < SOURCE_COUNT; index++) {
            if (sources[index].fd < 0) continue;
            if (poll_descriptor_failed(polls[index].revents)) {
                close_source(&sources[index], index, &state);
                if (index == SOURCE_POWER) suspend.power_off_at_ns = 0;
                rescan_required = 1;
                continue;
            }
            if ((polls[index].revents & POLLIN) &&
                !process_source(&sources[index], index, &state, &suspend)) {
                close_source(&sources[index], index, &state);
                rescan_required = 1;
            }
        }
        if (rescan_required && missing_sources(sources)) {
            if (input_watch_fd < 0) input_watch_fd = open_input_watch();
            discover_inputs(sources);
        }
        if (polls[SOURCE_COUNT + 1].revents) {
            char asked[2];
            if (sys_read(ask_fd, asked, sizeof(asked)) == 1) {
                menu_ask(asked[0]);
            } else if (poll_descriptor_failed(polls[SOURCE_COUNT + 1].revents)) {
                sys_close(ask_fd);
                ask_fd = -1;
            }
        }
        process_resume_transition(&suspend);
        process_boot_lid(sources, &suspend);
        process_power_hold(&suspend);
        process_repeat(&state);
    }
}

#ifndef BIRD_HOST_TEST
__attribute__((noreturn, visibility("default"))) void _start(void) {
    application();
    sys_exit(0);
}
#endif
