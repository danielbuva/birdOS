/* Host behavioral harness for the exact production exec handshake and poll
 * recovery code. Linux syscall numbers are mapped to host libc only here. */

#define _DEFAULT_SOURCE
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>

/* The program below brings Linux flag values. This is the host's own. */
enum { HOST_APPEND = O_WRONLY | O_CREAT | O_APPEND, HOST_CREAT = O_CREAT };

#define timespec bird_timespec
#define pollfd bird_pollfd
#define BIRD_HOST_TEST 1
#include "../stock-root/bird-fixed-controls.c"
#undef pollfd
#undef timespec

#define EBADF_LINUX 9
#define ENOENT_LINUX 2

static pid_t test_parent;
static int inject_wait_eintr;
static int inject_read_eintr;
static int fake_standby_state;
static int fake_standby_attempted;
static int fake_input_read;
static long fake_input_result;
static int fake_poll_recovery;
static unsigned fake_close_calls;
static unsigned fake_sleep_calls;
static u64 fake_sleep_ns;
static int fake_discovery;
#define FAKE_EVENTS 32
static int fake_event_present[FAKE_EVENTS];
static int fake_foreign_open;
static unsigned fake_discovery_open_calls;
static unsigned fake_discovery_ioctl_calls;
static long fake_lid_switch = -1; /* the switches, or -1 for no answer */
static unsigned fake_discovery_close_calls;
static unsigned fake_mask_calls;
static int fake_mask_refused;
static long fake_inotify_init_result;
static long fake_inotify_add_result;
static unsigned fake_inotify_init_calls;
static unsigned fake_inotify_add_calls;
static int fake_watch_fd;
static const void *fake_watch_payload;
static u64 fake_watch_payload_bytes;
static int fake_watch_consumed;
static int fake_trace_snapshot;
static u64 fake_trace_clock_ns;
static const char *fake_trace_boot_id;
static const char *fake_trace_bl_power;
static int fake_switch, fake_switch_asked, *fake_switched;
static int fake_clip;
static int fake_menu_down = -1; /* what the pad itself says, or -1 for no pad */
static unsigned fake_keys_let_through; /* by the last key mask */
static int fake_sway;
static int fake_family;
static int fake_worker; /* 1: cannot start, else its exit status */
static char fake_panel[64]; /* a directory with the panel and the record */

static const char *panel_path(const char *path, char *buffer, size_t size) {
    snprintf(buffer, size, "%s/%s", fake_panel, strrchr(path, '/') + 1);
    return buffer;
}

static void put_level(const char *name, int level) {
    char path[128];
    FILE *file = fopen(panel_path(name, path, sizeof(path)), "w");
    if (!file || fprintf(file, "%d\n", level) < 0 || fclose(file)) abort();
}

static int get_level(const char *name) {
    char path[128];
    int level = -1;
    FILE *file = fopen(panel_path(name, path, sizeof(path)), "r");
    if (!file) return -1;
    if (fscanf(file, "%d", &level) != 1) level = -1;
    fclose(file);
    return level;
}

static void put_text(const char *name, const char *text) {
    char path[128];
    FILE *file = fopen(panel_path(name, path, sizeof(path)), "w");
    if (!file || fputs(text, file) < 0 || fclose(file)) abort();
}

static void forget(const char *name) {
    char path[128];
    unlink(panel_path(name, path, sizeof(path)));
}

/* What was shown since the last call. A detached process gets two seconds. */
static int shown(const char *want) {
    char path[128], text[256] = "";
    int wait;
    for (wait = 0; wait < 200; wait++) {
        FILE *file = fopen(panel_path("/sent", path, sizeof(path)), "r");
        if (file) {
            text[fread(text, 1, sizeof(text) - 1, file)] = 0;
            fclose(file);
        }
        if (*want ? !strcmp(text, want) : wait == 40) break;
        usleep(10000);
    }
    forget("/sent");
    if (!strcmp(text, want)) return 1;
    fprintf(stderr, "wanted \"%s\", shown \"%s\"\n", want, text);
    return 0;
}

/* One button of the pad, as the kernel reports it. */
static void pad(struct control_state *state, int code, int value) {
    struct input_event key = {0};
    key.type = EV_KEY;
    key.code = (unsigned short)code;
    key.value = value;
    handle_gamepad(&key, state);
}

/* One event of the pad through the descriptor, with its time. */
static void pad_at(struct control_state *state, long ms, int code, int value) {
    struct input_event key = {0};
    struct suspend_state suspend = {0};
    struct input_source source = {-1, "pad"};
    int ends[2];
    key.seconds = ms / 1000;
    key.microseconds = ms % 1000 * 1000;
    key.type = EV_KEY;
    key.code = (unsigned short)code;
    key.value = value;
    if (pipe(ends) || write(ends[1], &key, sizeof(key)) != sizeof(key)) abort();
    close(ends[1]);
    source.fd = ends[0];
    (void)process_source(&source, SOURCE_GAMEPAD, state, &suspend);
    close(ends[0]);
}

static int check(int condition, const char *message) {
    if (condition) return 1;
    fprintf(stderr, "fixed-controls C test failure: %s\n", message);
    return 0;
}

static void reset_discovery_fixture(void) {
    memset(fake_event_present, 0, sizeof(fake_event_present));
    fake_foreign_open = 0;
    fake_discovery = 1;
    fake_discovery_open_calls = 0;
    fake_discovery_ioctl_calls = 0;
    fake_discovery_close_calls = 0;
    fake_mask_calls = 0;
    fake_mask_refused = 0;
    fake_inotify_init_result = -EBADF_LINUX;
    fake_inotify_add_result = -EBADF_LINUX;
    fake_inotify_init_calls = 0;
    fake_inotify_add_calls = 0;
    fake_watch_fd = -1;
    fake_watch_payload = 0;
    fake_watch_payload_bytes = 0;
    fake_watch_consumed = 0;
}

long bird_test_syscall6(long number, long a0, long a1, long a2, long a3,
                        long a4, long a5) {
    (void)a3;
    (void)a4;
    (void)a5;
    if (number == 26) {
        fake_inotify_init_calls++;
        return fake_inotify_init_result;
    }
    if (number == 27) {
        fake_inotify_add_calls++;
        return fake_inotify_add_result;
    }
    if (number == 56 && !strcmp((const char *)a1, STANDBY_STATE))
        return fake_standby_state ? open("/dev/null", O_RDONLY) : -ENOENT_LINUX;
    if (number == 56 && fake_menu_down >= 0 && !strcmp((const char *)a1, GAMEPAD_NODE))
        return 900;
    if (number == 57 && a0 == 900) return 0;
    if (number == 29 && a0 == 900 && (u64)a1 == EVIOCGKEY_768) {
        ((unsigned char *)a2)[BTN_MODE / 8] =
            (unsigned char)(fake_menu_down << (BTN_MODE % 8));
        return 96;
    }
    if (number == 56 && fake_panel[0]) {
        char path[128];
        int fd = open(panel_path((const char *)a1, path, sizeof(path)),
                      ((int)a2 & O_ACCMODE) | ((int)a2 & O_CREAT ? HOST_CREAT : 0), 0600);
        return fd < 0 ? -ENOENT_LINUX : fd;
    }
#ifdef BIRD_DEVICE_NO_STICKS
    if (number == 82 && fake_panel[0]) return fsync((int)a0);
    if (number == 38 && fake_panel[0]) {
        char from[128], to[128];
        return rename(panel_path((const char *)a1, from, sizeof(from)),
                      panel_path((const char *)a3, to, sizeof(to)));
    }
    if (number == 48 && !strcmp((const char *)a1, BIRD_DPAD_ARROWS)) {
        char path[128];
        return access(panel_path((const char *)a1, path, sizeof(path)), F_OK) ? -ENOENT_LINUX : 0;
    }
#endif
    if (number == 48 && !strcmp((const char *)a1, SWITCH_ENABLED)) {
        fake_switch_asked++;
        return fake_switch ? 0 : -ENOENT_LINUX;
    }
    if (number == 48 && !strcmp((const char *)a1, CLIP_ENABLED))
        return fake_clip ? 0 : -ENOENT_LINUX;
    if (number == 48) return fake_sway ? 0 : -ENOENT_LINUX;
    if (number == 198) {
        if ((int)a1 != (SOCK_DGRAM | O_CLOEXEC)) return -EBADF_LINUX;
        fake_family = (int)a0;
        return open("/dev/null", O_RDONLY);
    }
    if (number == 206) {
        /* One line per datagram, also from a detached process. */
        static const unsigned char udp[16] = {2, 0, 55355 >> 8, 55355 & 255, 127, 0, 0, 1};
        static const char name[] = "\1\0\0bird-kiosk-osd";
        static const char menu[] = "\1\0\0bird-menu-level", now[] = "\1\0\0bird-menu-now";
        char path[128], line[64];
        int length, fd;
        int to_menu = fake_family == 1 && a5 == 18 && !memcmp((void *)a4, menu, 18);
        int known = fake_family == 2 ? a5 == 16 && !memcmp((void *)a4, udp, 16)
                                     : to_menu || (a5 == 16 && !memcmp((void *)a4, now, 16)) || (a5 == 17 && !memcmp((void *)a4, name, 17));
        if (!known || a3 != MSG_DONTWAIT) return -EBADF_LINUX;
        length = snprintf(line, sizeof(line), "%d<%s%.*s>", fake_family, to_menu ? "menu " : "",
                          (int)a2, (char *)a1);
        fd = open(panel_path("/sent", path, sizeof(path)), HOST_APPEND, 0600);
        if (fd < 0 || write(fd, line, (size_t)length) != length || close(fd)) abort();
        return a2;
    }
    if (number == 221 && fake_panel[0]) {
        /* The volume worker saves late. The message must follow it. */
        char command[300];
        char *const *args = (char *const *)a1;
        char *const shell[] = {"sh", "-c", command, 0};
        if (!strcmp((const char *)a0, VOLUME_PROGRAM)) {
            if (fake_worker == 1) return -ENOENT_LINUX;
            snprintf(command, sizeof(command),
                     "sleep .1; [ %d = 0 ] && printf 'x=1\\naudio.volume=%s\\n' >%s/system.cfg; exit %d",
                     fake_worker, !strcmp(args[1], "up") ? "45" : "35", fake_panel,
                     fake_worker);
        } else if (!strcmp((const char *)a0, OSD_PROGRAM))
            snprintf(command, sizeof(command), "printf '[%s]' >>%s/sent", args[1], fake_panel);
        else if (!strcmp((const char *)a0, CLIP_PROGRAM))
            snprintf(command, sizeof(command), "printf '[clip]' >>%s/sent", fake_panel);
        else
            return -ENOENT_LINUX;
        return (long)execv("/bin/sh", shell);
    }
    if (number == 35 && fake_panel[0]) {
        char path[128];
        return unlink(panel_path((const char *)a1, path, sizeof(path)))
                   ? -ENOENT_LINUX : 0;
    }
    if (number == 56 && fake_discovery) {
        int index = -1;
        fake_discovery_open_calls++;
        if (sscanf((const char *)a1, "/dev/input/event%d", &index) != 1 ||
            index < 0 || index >= FAKE_EVENTS)
            return -ENOENT_LINUX;
        if (index > 4 || index == 1) fake_foreign_open = 1;
        if (!fake_event_present[index]) return -ENOENT_LINUX;
        return 1000 + index;
    }
    if (number == 56 && fake_trace_snapshot) {
        const char *path = (const char *)a1;
        if (!strcmp(path, BOOT_ID_PATH) && fake_trace_boot_id) return 2001;
        if (!strcmp(path, BRIGHTNESS_POWER) && fake_trace_bl_power) return 2002;
        return -ENOENT_LINUX;
    }
    if (number == 59) {
        int *pipes = (int *)a0;
        if (pipe(pipes) < 0) return -1;
        if (fcntl(pipes[0], F_SETFD, FD_CLOEXEC) < 0 ||
            fcntl(pipes[1], F_SETFD, FD_CLOEXEC) < 0) {
            close(pipes[0]);
            close(pipes[1]);
            return -1;
        }
        return 0;
    }
    if (number == 57) {
        if (fake_trace_snapshot && (a0 == 2001 || a0 == 2002)) return 0;
        if (fake_discovery && (a0 >= 1000 || a0 == fake_watch_fd)) {
            fake_discovery_close_calls++;
            return 0;
        }
        if (fake_poll_recovery && a0 >= 100) {
            fake_close_calls++;
            return 0;
        }
        return close((int)a0);
    }
    if (number == 63) {
        if (fake_trace_snapshot && (a0 == 2001 || a0 == 2002)) {
            const char *token = a0 == 2001 ? fake_trace_boot_id
                                           : fake_trace_bl_power;
            size_t bytes = strlen(token);
            if (bytes > (size_t)a2) bytes = (size_t)a2;
            memcpy((void *)a1, token, bytes);
            return (long)bytes;
        }
        if ((int)a0 == fake_watch_fd && fake_watch_payload) {
            u64 bytes;
            if (fake_watch_consumed) return -EAGAIN;
            bytes = fake_watch_payload_bytes < (u64)a2
                        ? fake_watch_payload_bytes : (u64)a2;
            memcpy((void *)a1, fake_watch_payload, (size_t)bytes);
            fake_watch_consumed = 1;
            return (long)bytes;
        }
        if (fake_input_read) return fake_input_result;
        if (getpid() == test_parent && inject_read_eintr) {
            inject_read_eintr = 0;
            return -EINTR;
        }
        return (long)read((int)a0, (void *)a1, (size_t)a2);
    }
    if (number == 29 && (u64)a1 == EVIOCGSW_8) {
        if (fake_lid_switch < 0) return -EBADF_LINUX;
        *(u64 *)a2 = (u64)fake_lid_switch;
        return 0;
    }
    if (number == 29 && a0 < 1000 && (u64)a1 == EVIOCSMASK) {
        const struct input_mask *mask = (const struct input_mask *)a2;
        const u64 *bits = (const u64 *)mask->codes;
        if (mask->type != EV_KEY) return -EBADF_LINUX;
        fake_keys_let_through = 0;
        for (u32 word = 0; word < mask->codes_size / 8U; word++)
            fake_keys_let_through += (unsigned)__builtin_popcountll(bits[word]);
        return 0;
    }
    if (number == 29 && fake_discovery && a0 >= 1000) {
        int index = (int)a0 - 1000;
        if ((u64)a1 == EVIOCSMASK) {
            const struct input_mask *mask = (const struct input_mask *)a2;
            const u64 *bits = (const u64 *)mask->codes;
            unsigned set = 0;
            if (index != 4) return -EBADF_LINUX;
            for (u32 word = 0; word < mask->codes_size / 8U; word++)
                set += (unsigned)__builtin_popcountll(bits[word]);
            if (mask->type == EV_KEY) {
                if (set != 3U || mask->codes_size <= BTN_MODE / 8U ||
                    !(bits[BTN_SELECT / 64] >> (BTN_SELECT % 64) & 1U) ||
                    !(bits[BTN_START / 64] >> (BTN_START % 64) & 1U) ||
                    !(bits[BTN_MODE / 64] >> (BTN_MODE % 64) & 1U))
                    return -EBADF_LINUX;
            } else if (mask->type != EV_SYN || set != 2U ||
                       bits[0] != ((1UL << EV_SYN) | (1UL << EV_KEY)))
                return -EBADF_LINUX;
            fake_mask_calls++;
            return fake_mask_refused ? -EBADF_LINUX : 0;
        }
        fake_discovery_ioctl_calls++;
        return -EBADF_LINUX;
    }
    if (number == 64) {
        if ((int)a0 == 1) return a2; /* discard diagnostics */
        return (long)write((int)a0, (const void *)a1, (size_t)a2);
    }
    if (number == 73) {
        if (fake_poll_recovery && a0 == 0 && a1 == 0) {
            const struct bird_timespec *timeout =
                (const struct bird_timespec *)a2;
            fake_sleep_calls++;
            fake_sleep_ns = (u64)timeout->sec * 1000000000UL +
                            (u64)timeout->nsec;
            return 0;
        }
        return -EBADF_LINUX;
    }
    if (number == 113 && fake_trace_snapshot) {
        struct bird_timespec *value = (struct bird_timespec *)a1;
        value->sec = (s64)(fake_trace_clock_ns / 1000000000UL);
        value->nsec = (s64)(fake_trace_clock_ns % 1000000000UL);
        return 0;
    }
    if (number == 220) {
        pid_t child = fork();
        return child < 0 ? -1 : (long)child;
    }
    if (number == 221 && !strcmp((const char *)a0, STANDBY_PROGRAM)) {
        char *const *args = (char *const *)a1;
        fake_standby_attempted = 1;
        if (fake_standby_state == 2 || !args[0] || strcmp(args[0], STANDBY_PROGRAM) ||
            !args[1] || strcmp(args[1], "stock") || !args[2] ||
            !((!strcmp(args[2], "power") &&
               (!args[3] || (!strcmp(args[3], "hold") && !args[4]))) ||
              (!strcmp(args[2], "lid") && args[3] &&
               !strcmp(args[3], "open") && !args[4])))
            return -ENOENT_LINUX;
        return (long)execve("/usr/bin/true", args, (char *const *)a2);
    }
    if (number == 221 && !strcmp((const char *)a0, SUSPEND_PROGRAM)) {
        char *const *args = (char *const *)a1;
        if (!args[1] || strcmp(args[1], "lid") || !args[2] || args[3] ||
            (strcmp(args[2], "close") &&
             (!fake_standby_attempted || strcmp(args[2], "open"))))
            return -ENOENT_LINUX;
        return (long)execve("/usr/bin/true", args, (char *const *)a2);
    }
    if (number == 221 && !strcmp((const char *)a0, EXIT_PROGRAM) && fake_switched) {
        char *const *args = (char *const *)a1;
        if (!args[1] || strcmp(args[1], "switch") || args[2]) return -ENOENT_LINUX;
        ++*fake_switched;
        return (long)execve("/usr/bin/true", args, (char *const *)a2);
    }
    if (number == 221)
        return (long)execve((const char *)a0, (char *const *)a1,
                            (char *const *)a2);
    if (number == 260) {
        if (getpid() == test_parent && inject_wait_eintr) {
            inject_wait_eintr = 0;
            return -EINTR;
        }
        return (long)waitpid((pid_t)a0, (int *)a1, (int)a2);
    }
    if (number == 93) _exit((int)a0);
    return -EBADF_LINUX;
}

int main(int argc, char **argv) {
    struct input_source sources[SOURCE_COUNT] = {
        {100, GAMEPAD_NODE},
        {101, VOLUME_NODE},
        {102, POWER_NODE},
        {103, LID_NODE},
    };
    struct control_state state = {0};
    struct suspend_state suspend = {0};
    struct input_source read_source = {100, GAMEPAD_NODE};
    u64 delay;
    unsigned step;
    int ok = 1;
    struct input_event key = {0};
    struct control_state discovery_state = {0};
    struct input_source discovery_sources[SOURCE_COUNT] = {
        {-1, GAMEPAD_NODE},
        {-1, VOLUME_NODE},
        {-1, POWER_NODE},
        {-1, LID_NODE},
    };
    struct {
        s32 wd;
        u32 mask;
        u32 cookie;
        u32 len;
        char name[16];
    } creation_event = {0};
    struct bird_timespec discovery_timeout;
    struct suspend_trace_snapshot trace_snapshot;
    char trace_record[SUSPEND_TRACE_RECORD_BYTES];
    char trace_guard[9];
    const char *trace_decisions[] = {
        "suspend", "resume", "queued", "cancelled"};
    const char *expected_trace =
        "boottime_ns\t987654321\tsequence\t41\tsource\tpower\taction\t"
        "toggle\tphase\tdispatched\tboot_id\tboot-123\traw_clock\t"
        "input-event-default\traw_seconds\t123\traw_microseconds\t456\t"
        "raw_type\t1\traw_code\t116\traw_value\t-1\tdecision\tsuspend\t"
        "provider_active\t1\tbl_power\t4\n";
    char decision_field[48];
    u64 trace_length;

    if (argc != 2) {
        fprintf(stderr, "usage: %s NONEXECUTABLE\n", argv[0]);
        return 2;
    }
    test_parent = getpid();

    memset(&trace_snapshot, 0, sizeof(trace_snapshot));
    key.seconds = 123;
    key.microseconds = 456;
    key.type = EV_KEY;
    key.code = KEY_POWER;
    key.value = -1;
    fake_trace_snapshot = 1;
    fake_trace_clock_ns = 987654321;
    fake_trace_boot_id = "boot-123\n";
    fake_trace_bl_power = "4\n";
    capture_suspend_trace(&trace_snapshot, &key, 1);
    key.seconds = 999;
    key.microseconds = 999;
    key.type = EV_SW;
    key.code = SW_LID;
    key.value = 99;
    fake_trace_clock_ns = 111;
    fake_trace_boot_id = "changed\n";
    fake_trace_bl_power = "0\n";
    trace_length = serialize_suspend_trace(
        trace_record, sizeof(trace_record), 41, "power", 0, "dispatched",
        "suspend", &trace_snapshot);
    ok &= check(trace_length == strlen(expected_trace) &&
                    !memcmp(trace_record, expected_trace, trace_length),
                "suspend trace did not preserve the pre-dispatch ingress snapshot");
    for (step = 0; step < sizeof(trace_decisions) / sizeof(trace_decisions[0]);
         step++) {
        trace_length = serialize_suspend_trace(
            trace_record, sizeof(trace_record), 42U + step, "lid", "close",
            "queued", trace_decisions[step], &trace_snapshot);
        trace_record[trace_length] = 0;
        snprintf(decision_field, sizeof(decision_field), "\tdecision\t%s\t",
                 trace_decisions[step]);
        ok &= check(trace_length &&
                        strstr(trace_record, decision_field) != 0,
                    "suspend trace lost an explicit coordinator decision");
    }
    memset(&trace_snapshot, 0, sizeof(trace_snapshot));
    fake_trace_boot_id = 0;
    fake_trace_bl_power = 0;
    capture_suspend_trace(&trace_snapshot, 0, 0);
    trace_length = serialize_suspend_trace(
        trace_record, sizeof(trace_record), 46, "coordinator", "resume",
        "complete", "resume", &trace_snapshot);
    trace_record[trace_length] = 0;
    ok &= check(trace_length &&
                    strstr(trace_record, "\tboot_id\tunavailable\t") &&
                    strstr(trace_record, "\traw_clock\tnone\t") &&
                    strstr(trace_record, "\traw_seconds\tnone\t") &&
                    strstr(trace_record, "\tbl_power\tunavailable\n"),
                "suspend trace fallback fields are ambiguous");
    memset(trace_guard, 'Z', sizeof(trace_guard));
    ok &= check(!serialize_suspend_trace(
                    trace_guard, sizeof(trace_guard) - 1U, 47, "power", 0,
                    "dispatched", "suspend", &trace_snapshot) &&
                    trace_guard[sizeof(trace_guard) - 1U] == 'Z',
                "suspend trace did not fail closed at its output bound");
    fake_trace_snapshot = 0;

    state.menu_held = 0;
    state.select_held = 0;
    state.start_held = 0;
    state.exit_latched = 0;
    state.emergency_latched = 0;
    key.type = EV_KEY;
    key.value = 1;
    key.code = BTN_MODE;
    handle_gamepad(&key, &state);
    key.code = BTN_START;
    handle_gamepad(&key, &state);
    ok &= check(!state.exit_latched,
                "native Menu+Start incorrectly triggered Bird exit");

    key.code = BTN_SELECT;
    handle_gamepad(&key, &state);
    ok &= check(state.exit_latched && state.emergency_latched,
                "Menu+Select+Start did not trigger emergency recovery");
    key.value = 0;
    key.code = BTN_SELECT;
    handle_gamepad(&key, &state);
    ok &= check(!state.exit_latched && !state.emergency_latched,
                "emergency recovery latch did not clear on chord release");
    key.value = 0;
    key.code = BTN_MODE;
    handle_gamepad(&key, &state);
    key.value = 1;
    key.code = BTN_SELECT;
    handle_gamepad(&key, &state);
    ok &= check(state.exit_latched,
                "Select+Start did not trigger Bird exit");

    key.code = BTN_MODE;
    handle_gamepad(&key, &state);
    ok &= check(state.emergency_latched,
                "late Menu edge did not upgrade held exit chord to recovery");
    clear_gamepad_state(&state);

    /* Menu held and Select tapped goes to another game, once for each hold and
     * only while the trial file is there. */
    fake_switched = mmap(0, sizeof(int), PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    if (fake_switched == MAP_FAILED) return 2;
    pad(&state, BTN_SELECT, 1);
    pad(&state, BTN_MODE, 1);
    pad(&state, BTN_SELECT, 2);
    pad(&state, BTN_SELECT, 0);
    ok &= check(!fake_switch_asked, "Select before Menu asked for a game switch");
    pad(&state, BTN_SELECT, 1);
    ok &= check(fake_switch_asked == 1 && !*fake_switched, "a game switch without its file");
    clear_gamepad_state(&state);
    fake_switch = 1;
    pad(&state, BTN_MODE, 1);
    pad(&state, BTN_SELECT, 1);
    pad(&state, BTN_SELECT, 0);
    pad(&state, BTN_SELECT, 1);
    ok &= check(*fake_switched == 1 && !state.exit_latched, "not one game switch for a hold of Menu");
    pad(&state, BTN_START, 1);
    ok &= check(state.emergency_latched, "a game switch took the emergency chord away");
    clear_gamepad_state(&state);
    pad(&state, BTN_MODE, 1);
    pad(&state, BTN_SELECT, 1);
    pad(&state, BTN_MODE, 0);
    pad(&state, BTN_SELECT, 0);
    pad(&state, BTN_MODE, 1);
    pad(&state, BTN_SELECT, 1);
    ok &= check(*fake_switched == 3, "no second game switch after Menu was let go");
    clear_gamepad_state(&state);
    pad(&state, BTN_START, 1);
    pad(&state, BTN_MODE, 1);
    pad(&state, BTN_SELECT, 1);
    ok &= check(*fake_switched == 3 && state.emergency_latched, "a game switch from the emergency chord");
    clear_gamepad_state(&state);
    munmap(fake_switched, sizeof(int));
    fake_switched = 0;

    ok &= check(bird_brightness_step(125, 2499, -1, 5) == 75,
                "five-percent brightness did not step down to three percent");
    ok &= check(bird_brightness_step(75, 2499, -1, 5) == 25,
                "three-percent brightness did not step down to one percent");
    ok &= check(bird_brightness_step(25, 2499, -1, 5) == 25,
                "one-percent brightness did not remain lit");
    ok &= check(bird_brightness_step(25, 2499, 1, 5) == 75 &&
                    bird_brightness_step(75, 2499, 1, 5) == 125,
                "low-end brightness up ladder is not reversible");
    ok &= check(bird_brightness_step(2499, 2499, 1, 5) == 2499,
                "maximum brightness was not clamped");

    ok &= check(spawn_action("/usr/bin/true", 0, 0) == SPAWN_DISPATCHED,
                "valid executable was not dispatched");
    ok &= check(spawn_action("/definitely/missing/bird-helper", 0, 0) ==
                    SPAWN_EXEC_FAILED,
                "missing executable did not fail the exec handshake");
    ok &= check(spawn_action(argv[1], 0, 0) == SPAWN_EXEC_FAILED,
                "non-executable helper did not fail the exec handshake");
    ok &= check(dispatch_action(argv[1], "lid", "open", 1) == SPAWN_EXEC_FAILED,
                "absent state bypassed the regular provider");
    fake_standby_state = 1;
    ok &= check(dispatch_action(argv[1], "lid", "open", 1) == SPAWN_DISPATCHED &&
                    dispatch_action(argv[1], "power", 0, 1) == SPAWN_DISPATCHED,
                "native worker did not receive the wake arguments");
    ok &= check(dispatch_action(argv[1], "power", 0, 0) == SPAWN_EXEC_FAILED,
                "new suspend skipped provider selection");
    fake_standby_state = 2;
    ok &= check(dispatch_action(SUSPEND_PROGRAM, "lid", "open", 1) == SPAWN_DISPATCHED &&
                    dispatch_action(argv[1], "lid", "open", 1) == SPAWN_EXEC_FAILED,
                "failed wake exec lost fallback or handshake");
    fake_standby_state = 0;
    inject_wait_eintr = 1;
    inject_read_eintr = 1;
    ok &= check(spawn_action("/usr/bin/true", "argument", 0) == SPAWN_DISPATCHED &&
                    !inject_wait_eintr && !inject_read_eintr,
                "exec handshake did not recover from wait/read EINTR");

    ok &= check(classify_poll_result(-EINTR) == POLL_RESULT_INTERRUPTED,
                "poll EINTR was not classified as an immediate retry");
    ok &= check(classify_poll_result(-EBADF_LINUX) == POLL_RESULT_FAILED,
                "poll EBADF was not classified as recovery");
    ok &= check(poll_descriptor_failed(POLLERR) &&
                    poll_descriptor_failed(POLLHUP) &&
                    poll_descriptor_failed(POLLNVAL) &&
                    !poll_descriptor_failed(POLLIN),
                "poll error/hup/nval classification is incomplete");

    fake_input_read = 1;
    fake_input_result = -EINTR;
    ok &= check(process_source(&read_source, SOURCE_GAMEPAD, &state,
                               &suspend) == 1,
                "input read EINTR caused descriptor loss");
    fake_input_result = -EAGAIN;
    ok &= check(process_source(&read_source, SOURCE_GAMEPAD, &state,
                               &suspend) == 1,
                "input read EAGAIN caused descriptor loss");
    fake_input_result = -EBADF_LINUX;
    ok &= check(process_source(&read_source, SOURCE_GAMEPAD, &state,
                               &suspend) == 0,
                "input read EBADF did not request descriptor recovery");
    fake_input_read = 0;

    fake_poll_recovery = 1;
    delay = recover_poll_failure(sources, &state, 1000000UL);
    ok &= check(fake_close_calls == SOURCE_COUNT &&
                    fake_sleep_calls == 1 && fake_sleep_ns == 1000000UL,
                "poll recovery did not close all sources and sleep once");
    ok &= check(delay == 2000000UL,
                "poll recovery did not advance its backoff");
    for (step = 0; step < 32U; step++) delay = next_poll_error_delay(delay);
    ok &= check(delay == (u64)DISCOVERY_RETRY_NS &&
                    next_poll_error_delay(delay) == (u64)DISCOVERY_RETRY_NS,
                "control poll backoff is not capped");
    ok &= check(sources[0].fd < 0 && sources[1].fd < 0 &&
                    sources[2].fd < 0 && sources[3].fd < 0 &&
                    !state.menu_held && !state.select_held &&
                    !state.start_held && !state.exit_latched &&
                    !state.emergency_latched &&
                    !state.volume_up_held && !state.volume_down_held &&
                    !state.repeat_direction && !state.repeat_at_ns,
                "poll recovery retained descriptors or held-key state");

    queue_power_suspend(&suspend);
    ok &= check(suspend.pending_suspend == PENDING_SUSPEND_POWER,
                "resume coordinator did not retain a power intent");
    queue_power_suspend(&suspend);
    ok &= check(suspend.pending_suspend == PENDING_SUSPEND_NONE,
                "second queued power edge did not cancel the toggle");
    queue_lid_suspend(&suspend);
    ok &= check(suspend.pending_suspend == PENDING_SUSPEND_LID_CLOSE,
                "resume coordinator did not retain lid close");
    queue_power_suspend(&suspend);
    ok &= check(suspend.pending_suspend == PENDING_SUSPEND_LID_CLOSE,
                "a press behind the shut lid took its sleep away");
    {
        struct input_event lid = {.type = EV_SW, .code = SW_LID};

        fake_trace_snapshot = 1;
        fake_standby_state = 1;
        fake_trace_clock_ns = 5000000000UL;
        suspend.resume_in_flight = 1;
        suspend.resume_deadline_ns = 1;
        handle_lid(&lid, &suspend);
        ok &= check(suspend.pending_suspend == PENDING_SUSPEND_NONE &&
                        suspend.resume_deadline_ns == 5000000000UL + RESUME_READY_TIMEOUT_NS,
                    "a wake under way swallowed the lid's open");
        lid.value = 1;
        handle_lid(&lid, &suspend);
        process_resume_transition(&suspend);
        ok &= check(suspend.resume_in_flight &&
                        suspend.pending_suspend == PENDING_SUSPEND_LID_CLOSE,
                    "a lid shut during a wake did not wait for it");
        fake_standby_state = 0;
        fake_trace_snapshot = 0;
    }

    suspend.resume_in_flight = 1;
    suspend.pending_suspend = PENDING_SUSPEND_LID_CLOSE;
    suspend.resume_deadline_ns = 1234;
    ok &= check(complete_resume_state(&suspend) == PENDING_SUSPEND_LID_CLOSE &&
                    !suspend.resume_in_flight &&
                    suspend.pending_suspend == PENDING_SUSPEND_NONE &&
                    !suspend.resume_deadline_ns,
                "resume completion did not atomically consume one intent");

    suspend.resume_in_flight = 1;
    ok &= check(poll_timeout(sources, &state, &suspend, 0,
                            &discovery_timeout) == &discovery_timeout &&
                    discovery_timeout.sec == 0 &&
                    discovery_timeout.nsec == RESUME_READY_RETRY_NS,
                "resume completion lost its bounded transition poll");
    suspend.resume_in_flight = 0;

    /* A press that is held on for a second switches off, once. */
    {
        struct input_event key = {0};
        const u64 second = 1000000000UL;

        key.type = EV_KEY;
        key.code = KEY_POWER;
        fake_trace_snapshot = 1;
        fake_trace_clock_ns = 5 * second;
        fake_standby_state = 1;
        key.value = 1;
        handle_power(&key, &suspend);
        ok &= check(suspend.power_off_at_ns == 6 * second,
                    "a press that sleeps did not start the hold");
        key.value = 2;
        handle_power(&key, &suspend);
        ok &= check(suspend.power_off_at_ns == 6 * second, "a repeat moved the hold");
        ok &= check(poll_timeout(sources, &state, &suspend, 0,
                                 &discovery_timeout) == &discovery_timeout &&
                        discovery_timeout.sec == 1 && !discovery_timeout.nsec,
                    "the wait ignores the held button");
        fake_trace_clock_ns = 6 * second - 1;
        process_power_hold(&suspend);
        ok &= check(suspend.power_off_at_ns == 6 * second,
                    "the hold came early");
        fake_trace_clock_ns = 6 * second;
        process_power_hold(&suspend);
        ok &= check(!suspend.power_off_at_ns &&
                        dispatch_action(argv[1], "power", "hold", THEN_RESUME) ==
                            SPAWN_DISPATCHED,
                    "the hold did not reach the sleeping worker once");
        suspend.power_off_at_ns = 7 * second;
        key.value = 0;
        handle_power(&key, &suspend);
        ok &= check(!suspend.power_off_at_ns, "a release kept the hold");
        suspend.power_off_at_ns = 7 * second;
        key.type = EV_SYN;
        key.code = SYN_DROPPED;
        handle_power(&key, &suspend);
        ok &= check(!suspend.power_off_at_ns, "lost events kept the hold");
        fake_standby_state = 0;
        fake_trace_snapshot = 0;
    }

    reset_discovery_fixture();
    for (step = 0; step < 8U; step++) fake_event_present[step] = 1;
    discover_inputs(discovery_sources);
    ok &= check(discovery_sources[SOURCE_GAMEPAD].fd == 1004 &&
                    discovery_sources[SOURCE_VOLUME].fd == 1002 &&
                    discovery_sources[SOURCE_POWER].fd == 1000 &&
                    discovery_sources[SOURCE_LID].fd == 1003 &&
                    fake_discovery_open_calls == 4U && !fake_foreign_open &&
                    fake_discovery_ioctl_calls == 0U &&
                    fake_mask_calls == 2U &&
                    fake_discovery_close_calls == 0U,
                "the four sources took more than one open each");
    discover_inputs(discovery_sources);
    ok &= check(fake_discovery_open_calls == 4U,
                "open sources were opened again");

    /* A foreign pad on another number is never opened, nor taken as ours. */
    discovery_sources[SOURCE_GAMEPAD].fd = -1;
    reset_discovery_fixture();
    fake_event_present[7] = 1;
    discover_inputs(discovery_sources);
    ok &= check(discovery_sources[SOURCE_GAMEPAD].fd < 0 &&
                    fake_discovery_open_calls == 1U && !fake_foreign_open &&
                    !fake_discovery_ioctl_calls && !fake_mask_calls,
                "fixed controls searched other nodes for the gamepad");

    reset_discovery_fixture();
    fake_inotify_init_result = 90;
    fake_inotify_add_result = 1;
    fake_watch_fd = 90;
    ok &= check(open_input_watch() == 90 &&
                    fake_inotify_init_calls == 1U &&
                    fake_inotify_add_calls == 1U,
                "control input watch did not initialize exactly once");

    discovery_sources[SOURCE_GAMEPAD].fd = -1;
    fake_event_present[4] = 1;
    fake_event_present[7] = 1;
    fake_mask_refused = 1;
    creation_event.wd = 1;
    creation_event.mask = IN_CREATE;
    creation_event.len = sizeof(creation_event.name);
    snprintf(creation_event.name, sizeof(creation_event.name), "event4");
    fake_watch_payload = &creation_event;
    fake_watch_payload_bytes = sizeof(creation_event);
    ok &= check(process_input_watch(90, discovery_sources) == 1 &&
                    discovery_sources[SOURCE_GAMEPAD].fd == 1004 &&
                    fake_discovery_open_calls == 1U && !fake_foreign_open &&
                    fake_discovery_ioctl_calls == 0U && fake_mask_calls == 2U,
                "control creation edge opened unrelated event nodes");
    fake_watch_consumed = 0;
    ok &= check(process_input_watch(90, discovery_sources) == 1 &&
                    fake_discovery_open_calls == 1U,
                "a later hotplug reopened a control source");

    discovery_sources[SOURCE_GAMEPAD].fd = -1;
    ok &= check(poll_timeout(discovery_sources, &discovery_state, &suspend, 0,
                            &discovery_timeout) == 0,
                "live discovery watch retained a periodic retry timeout");
    ok &= check(poll_timeout(discovery_sources, &discovery_state, &suspend, 1,
                            &discovery_timeout) == &discovery_timeout &&
                    discovery_timeout.sec == 0 &&
                    discovery_timeout.nsec == DISCOVERY_RETRY_NS,
                "inotify failure lost bounded polling fallback");
    /* A start with the lid already shut: one look, after the start. */
    {
        struct suspend_state boot = {0};
        const u64 second = 1000000000UL;
        fake_trace_snapshot = 1;
        discovery_sources[SOURCE_LID].fd = 1003;
        boot.boot_lid_at_ns = 10 * second;
        fake_lid_switch = 1;
        fake_trace_clock_ns = 9 * second;
        process_boot_lid(discovery_sources, &boot);
        ok &= check(boot.boot_lid_at_ns && poll_timeout(discovery_sources,
                        &discovery_state, &boot, 0, &discovery_timeout) ==
                        &discovery_timeout && discovery_timeout.sec == 1,
                    "the lid was looked at before the start was over");
        fake_trace_clock_ns = 10 * second;
        boot.resume_in_flight = 1;
        process_boot_lid(discovery_sources, &boot);
        ok &= check(!boot.boot_lid_at_ns &&
                        boot.pending_suspend == PENDING_SUSPEND_LID_CLOSE,
                    "a shut lid at start was not put to sleep");
        /* Awake, it goes to the suspend program as a lid close does. */
        ok &= check(dispatch_action(SUSPEND_PROGRAM, "lid", "close", 0) ==
                        SPAWN_DISPATCHED, "a lid close was not dispatched");
        boot = (struct suspend_state){0};
        boot.resume_in_flight = 1;
        boot.boot_lid_at_ns = second;
        fake_lid_switch = 0;
        process_boot_lid(discovery_sources, &boot);
        ok &= check(boot.pending_suspend == PENDING_SUSPEND_NONE,
                    "an open lid was put to sleep");
        boot.boot_lid_at_ns = second;
        fake_lid_switch = -1;
        process_boot_lid(discovery_sources, &boot);
        ok &= check(boot.pending_suspend == PENDING_SUSPEND_NONE &&
                        !boot.boot_lid_at_ns,
                    "an unreadable switch was taken as shut");
        fake_trace_snapshot = 0;
        discovery_sources[SOURCE_LID].fd = -1;
    }
    /* A dimmed menu: the first press starts from the user's own level. */
    {
        struct control_state keys = {0};
        struct input_event press = {0};
        press.type = EV_KEY;
        press.code = KEY_VOLUMEDOWN;
        press.value = 1;
        snprintf(fake_panel, sizeof(fake_panel), "/tmp/bird-panel.%ld",
                 (long)getpid());
        ok &= check(mkdir(fake_panel, 0700) == 0, "no panel directory");
        put_level("/max_brightness", 2499);
        put_level("/brightness", 25);
        put_text("/system.cfg", "audio.volume=50\n");
        put_level(MENU_DIM_RECORD, 1250);
        keys.menu_held = 1;
        handle_volume(&press, &keys);
        ok &= check(get_level("/brightness") == 1125 &&
                        get_level(MENU_DIM_RECORD) == -1,
                    "a brightness step started from the dimmed level");
        put_level("/brightness", 25);
        put_level(MENU_DIM_RECORD, 1250);
        keys.menu_held = 0;
        handle_volume(&press, &keys);
        ok &= check(get_level("/brightness") == 1250 &&
                        get_level(MENU_DIM_RECORD) == -1,
                    "a volume key left the menu dimmed");
        put_level("/brightness", 125);
        handle_volume(&press, &keys);
        ok &= check(get_level("/brightness") == 125,
                    "a volume key moved an undimmed panel");
        /* The in-game menu kept the pad when Menu went down, or came up. */
        fake_menu_down = 1;
        handle_volume(&press, &keys);
        ok &= check(get_level("/brightness") < 125 && !keys.menu_held,
                    "Menu and volume right after the game's menu changed the volume");
        put_level("/brightness", 125);
        fake_menu_down = 0;
        keys.menu_held = 1;
        handle_volume(&press, &keys);
        ok &= check(get_level("/brightness") == 125,
                    "a volume key took Menu for held");
        keys.menu_held = 0;
        fake_menu_down = -1;
        /* With no game the menu hears each level. */
        ok &= check(shown("1<menu Brightness 45\n>1<menu Volume 45\n>1<menu Volume 40\n>"
                          "1<menu Brightness 3\n>1<menu Volume 35\n>"),
                    "the levels the menu was told at its keys");

        /* The program that owns the screen gets the new level with the press,
         * before the worker has saved it. The card is read once: later presses
         * step from the level last shown, whatever the file says meanwhile.
         * The pauses let earlier workers finish writing it. */
        fake_worker = 0;
        usleep(300000);
        put_text("/system.cfg", "audio.volume=40\n");
        volume_known = 0;
        put_text(OSD_TARGET, "kiosk\n");
        run_volume(1);
        ok &= check(shown("1<Volume 45\n>"), "kiosk volume message");
        put_text(OSD_TARGET, "retroarch\n");
        usleep(300000);
        put_text("/system.cfg", "audio.volume=10\n");
        run_volume(1);
        ok &= check(shown("2<BIRD_LEVEL Volume 50>"), "a second press read the card again");
        run_volume(-1);
        ok &= check(shown("2<BIRD_LEVEL Volume 45>"), "RetroArch volume message");
        usleep(300000);
        put_text("/system.cfg", "audio.volume=100\n");
        volume_known = 0;
        run_volume(1);
        ok &= check(shown("2<BIRD_LEVEL Volume 100>"), "the bar went past the top");
        usleep(300000);
        put_text("/system.cfg", "audio.volume=0\n");
        volume_known = 0;
        run_volume(-1);
        ok &= check(shown("2<BIRD_LEVEL Volume 0>"), "the bar went past the bottom");
        /* A failed change ends at the level that holds, and so does the next
         * press: a worker that ran and failed, then one that cannot start. */
        usleep(300000);
        put_text("/system.cfg", "audio.volume=40\n");
        volume_known = 0;
        for (fake_worker = 3; fake_worker > 0; fake_worker -= 2) {
            run_volume(1);
            ok &= check(shown("2<BIRD_LEVEL Volume 45>2<BIRD_LEVEL Volume 40>"),
                        "a failed change left its level on the bar");
            run_volume(1);
            ok &= check(shown("2<BIRD_LEVEL Volume 45>2<BIRD_LEVEL Volume 40>"),
                        "a press stepped from a level that never came");
        }
        fake_worker = 0;
        /* No game: the menu is told. */
        put_text(OSD_TARGET, "none\n");
        put_text("/system.cfg", "audio.volume=60\n");
        volume_known = 0;
        run_volume(1);
        ok &= check(shown("1<menu Volume 65\n>"), "the menu was not told");
        /* Its Volume row asks: the answer is for the menu, whoever has the screen. */
        put_text(OSD_TARGET, "kiosk\n");
        menu_ask('?');
        ok &= check(shown("1<menu Is 65\n>"), "the menu's question about the volume");
        usleep(300000);
        menu_ask('-');
        ok &= check(shown("1<menu Is 60\n>"), "the menu's step down");
        menu_ask('+');
        ok &= check(shown("1<menu Is 65\n>"), "the menu's step up");
        menu_ask('x');
        ok &= check(shown(""), "something else was answered");
        put_text(OSD_TARGET, "retroarch\n");
        fake_worker = 0;
        run_brightness(1);
        ok &= check(shown("2<BIRD_LEVEL Brightness 10>"), "RetroArch brightness message");
        put_text(OSD_TARGET, "kiosk\n");
        put_level("/brightness", 2499);
        run_brightness(1);
        ok &= check(shown("1<Brightness 100\n>"), "kiosk brightness message");
        put_level("/brightness", 25);
        run_brightness(-1);
        ok &= check(shown("1<Brightness 1\n>"), "lowest brightness message");
        put_text(OSD_TARGET, "kiosk2\n");
        fake_sway = 1;
        run_brightness(-1);
        ok &= check(shown("1<menu Brightness 1\n>[brightness]"), "Sway brightness helper");
        run_volume(1);
        ok &= check(shown("1<menu Volume 70\n>[volume]"), "Sway volume helper");
        fake_sway = 0;

        /* Menu alone opens the in-game menu. */
        {
            struct control_state menu = {0};
            put_text(OSD_TARGET, "retroarch\n");
            pad_at(&menu, 1000, BTN_MODE, 1);
            ok &= check(fake_keys_let_through == 128, "Menu held does not see the other buttons");
            ok &= check(shown("2<BIRD_MENU ready>"), "RetroArch does not draw its menu ahead");
            pad_at(&menu, 1100, BTN_MODE, 0);
            ok &= check(shown("1<now>2<BIRD_MENU game>") && fake_keys_let_through == 3,
                        "a tap on Menu in RetroArch");
            /* Whatever else is pressed, it hears that before, and only once. */
            pad_at(&menu, 1460, BTN_MODE, 1);
            pad_at(&menu, 1470, BTN_Y, 1);
            pad_at(&menu, 1480, BTN_B, 1);
            pad_at(&menu, 1490, BTN_MODE, 0);
            ok &= check(shown("2<BIRD_MENU ready>2<BIRD_MENU no>2<BIRD_MENU guide>"), "Menu and Y in RetroArch");
            pad_at(&menu, 1495, BTN_MODE, 1);
            pad_at(&menu, 1996, BTN_MODE, 0);
            ok &= check(shown("2<BIRD_MENU ready>2<BIRD_MENU no>"), "Menu held for long in RetroArch");
            pad_at(&menu, 1996, BTN_MODE, 1);
            pad_at(&menu, 1996, BTN_SELECT, 1);
            pad_at(&menu, 1996, BTN_SELECT, 0);
            pad_at(&menu, 1996, BTN_MODE, 0);
            ok &= check(shown("2<BIRD_MENU ready>2<BIRD_MENU no>"), "Menu with Select in RetroArch");
            pad_at(&menu, 1997, BTN_SELECT, 1);
            pad_at(&menu, 1997, BTN_MODE, 1);
            pad_at(&menu, 1997, BTN_MODE, 0);
            pad_at(&menu, 1997, BTN_SELECT, 0);
            ok &= check(shown(""), "Select and then Menu in RetroArch");
            put_text(OSD_TARGET, "kiosk\n");
            pad_at(&menu, 1999, BTN_MODE, 1);
            pad_at(&menu, 2400, BTN_MODE, 0);
            ok &= check(shown("1<MENU\n>"), "a tap on Menu under the kiosk");
            pad_at(&menu, 3000, BTN_MODE, 1);
            pad_at(&menu, 3100, BTN_Y, 1);
            pad_at(&menu, 3200, BTN_Y, 0);
            pad_at(&menu, 3300, BTN_MODE, 0);
            ok &= check(shown("1<GUIDE\n>"), "Menu and Y for the guide, and only that");
            /* Held for long, or together with anything else. */
            pad_at(&menu, 4000, BTN_MODE, 1);
            pad_at(&menu, 4501, BTN_MODE, 0);
            pad_at(&menu, 5000, BTN_MODE, 1);
            pad_at(&menu, 5050, 311, 1);
            pad_at(&menu, 5100, BTN_MODE, 0);
            pad_at(&menu, 6000, BTN_SELECT, 1);
            pad_at(&menu, 6050, BTN_MODE, 1);
            pad_at(&menu, 6100, BTN_MODE, 0);
            pad_at(&menu, 6150, BTN_SELECT, 0);
            pad_at(&menu, 7000, BTN_MODE, 1);
            pad_at(&menu, 7050, BTN_SELECT, 1);
            pad_at(&menu, 7060, BTN_SELECT, 0);
            pad_at(&menu, 7100, BTN_MODE, 0);
            pad_at(&menu, 8000, BTN_Y, 1);
            pad_at(&menu, 8050, BTN_B, 1);
            ok &= check(shown(""), "a menu that nobody asked for");
            pad_at(&menu, 9000, BTN_MODE, 1);
            handle_volume(&press, &menu);
            forget("/sent");
            pad_at(&menu, 9100, BTN_MODE, 0);
            ok &= check(shown(""), "brightness opened the menu");
            /* At the main menu nobody shows a game. */
            forget(OSD_TARGET);
            pad_at(&menu, 9500, BTN_MODE, 1);
            pad_at(&menu, 9600, BTN_MODE, 0);
            ok &= check(shown(""), "a tap at the main menu");
            /* The last 30 seconds need no menu. */
            pad_at(&menu, 10000, BTN_MODE, 1);
            pad_at(&menu, 10100, BTN_B, 1);
            pad_at(&menu, 10200, BTN_MODE, 0);
            ok &= check(shown(""), "a clip while nothing is recorded");
            fake_clip = 1;
            pad_at(&menu, 11000, BTN_MODE, 1);
            pad_at(&menu, 11100, BTN_B, 1);
            pad_at(&menu, 11200, BTN_MODE, 0);
            ok &= check(shown("[clip]"), "Menu and B did not keep the clip");
            fake_clip = 0;
            /* Menu and X: the D-pad is the left stick (docs/DPAD_STICK.md). */
            u64 stick = 9;
            put_text(DPAD_STICK, "0\n");
            put_text(OSD_TARGET, "retroarch\n");
            pad_at(&menu, 12000, BTN_MODE, 1);
            pad_at(&menu, 12100, BTN_X, 1);
            pad_at(&menu, 12150, BTN_X, 0);
            ok &= check(shown("2<BIRD_MENU ready>2<BIRD_MENU no>2<SHOW_MSG D-PAD: LEFT STICK>") && read_number(DPAD_STICK, &stick) && stick == 1,
                        "Menu and X in RetroArch");
#ifdef BIRD_DEVICE_NO_STICKS
            ok &= check(pad_choice() == PAD_STICK, "the game chose the global stick");
#endif
            put_text(OSD_TARGET, "kiosk\n");
            pad_at(&menu, 12200, BTN_X, 1);
            pad_at(&menu, 12300, BTN_MODE, 0);
            ok &= check(shown("1<SAY D-PAD: BUTTONS\n>") && read_number(DPAD_STICK, &stick) && stick == 0,
                        "Menu and X under the kiosk, and no menu after it");
#ifdef BIRD_DEVICE_NO_STICKS
            ok &= check(pad_choice() == PAD_BUTTONS, "global choice in a kiosk game");
            put_text(BIRD_DPAD_ARROWS, "1\n");
            change_dpad();
            ok &= check(shown("1<SAY D-PAD: LEFT STICK\n>") && pad_choice() == PAD_STICK &&
                        pad_live(DPAD_STICK) == 0, "a reader keeps its arrows after the chord");
            put_text(BIRD_DPAD_DIR "/lock", "yes\n");
            change_dpad();
            ok &= check(shown("1<SAY SETTING NOT SAVED\n>") && pad_choice() == PAD_STICK &&
                        pad_live(DPAD_STICK) == 0, "a locked choice is untouched");
            forget(BIRD_DPAD_DIR "/lock");
            forget(BIRD_DPAD_ARROWS);
            forget(BIRD_DPAD_MODE);
#endif
            forget(OSD_TARGET);
            pad_at(&menu, 12400, BTN_MODE, 1);
            pad_at(&menu, 12500, BTN_X, 1);
            pad_at(&menu, 12600, BTN_MODE, 0);
            ok &= check(shown("") && read_number(DPAD_STICK, &stick) && stick == 0, "Menu and X at the main menu");
            forget(DPAD_STICK);
        }
        /* A second tap soon after the first: the in-game menu that was asked
         * for is to become the switcher, and no other one opens. */
        {
            struct control_state menu = {0};
            put_text(OSD_TARGET, "kiosk\n");
            forget(MENU_TWICE);
            fake_switch = 1;
            pad_at(&menu, 1000, BTN_MODE, 1);
            pad_at(&menu, 1100, BTN_MODE, 0);
            ok &= check(shown("1<MENU\n>") && get_level(MENU_TWICE) == -1, "one tap said twice");
            pad_at(&menu, 1449, BTN_MODE, 1);
            pad_at(&menu, 1550, BTN_MODE, 0);
            ok &= check(shown("") && get_level(MENU_TWICE) >= 0, "a double tap");
            /* A third is a first one again. */
            forget(MENU_TWICE);
            pad_at(&menu, 1600, BTN_MODE, 1);
            pad_at(&menu, 1700, BTN_MODE, 0);
            ok &= check(shown("1<MENU\n>") && get_level(MENU_TWICE) == -1, "a tap after a double tap");
            /* Too late, another button between, or no trial file: as before. */
            pad_at(&menu, 2051, BTN_MODE, 1);
            pad_at(&menu, 2100, BTN_MODE, 0);
            ok &= check(shown("1<MENU\n>") && get_level(MENU_TWICE) == -1, "a slow second tap");
            pad_at(&menu, 2150, BTN_SELECT, 1);
            pad_at(&menu, 2200, BTN_MODE, 1);
            pad_at(&menu, 2250, BTN_MODE, 0);
            pad_at(&menu, 2300, BTN_SELECT, 0);
            (void)shown("");
            ok &= check(get_level(MENU_TWICE) == -1, "Menu with Select said twice");
            fake_switch = 0;
            pad_at(&menu, 3000, BTN_MODE, 1);
            pad_at(&menu, 3100, BTN_MODE, 0);
            pad_at(&menu, 3200, BTN_MODE, 1);
            pad_at(&menu, 3300, BTN_MODE, 0);
            ok &= check(shown("1<MENU\n>1<MENU\n>") && get_level(MENU_TWICE) == -1,
                        "a double tap without the trial file");
        }
        {
            static const struct { const char *text; u64 level; } saved[] = {
                {"", 50}, {"audio.volume=0\n", 0}, {"audio.volume=7", 7},
                {"audio.volume=100\naudio.volume=30\n", 30},
                {"audio.volume=30\nsystem.audio.volume=60\nglobal.audio.volume=9\n", 60},
                {"global.audio.volume=9\nsystem.audio.volume=\n", 9},
                {"audio.volume=101\n", 50}, {"audio.volume=1000\n", 50},
                {"audio.volume=4x\n", 50}, {"my.audio.volume=4\naudio.volumes=4\n#audio.volume=4\n", 50},
            };
            static char big[3000];
            for (step = 0; step < sizeof(saved) / sizeof(*saved); step++) {
                put_text(SETTINGS, saved[step].text);
                ok &= check(saved_volume() == saved[step].level, saved[step].text);
            }
            /* The line can cross the edge of a read at any place. */
            for (step = 480; step < 520; step++) {
                memset(big, 'k', sizeof(big));
                big[step] = '\n';
                strcpy(big + step + 1, "audio.volume=65\nother=1\n");
                put_text(SETTINGS, big);
                ok &= check(saved_volume() == 65, "a level across two reads");
            }
            forget(SETTINGS);
            ok &= check(saved_volume() == 50, "a missing settings file");
        }
        {
            /* The chosen step sizes (docs/MENU.md). */
            static const struct { const char *text; unsigned step; } said[] = {
                {"2", 2}, {"10\n", 10}, {"10  ", 10}, {"", 5}, {"5", 5},
                {"20", 5}, {"1", 5}, {"junk", 5},
            };
            _Alignas(4) unsigned char record[32] = {0};
            u32 *head = (u32 *)(void *)record;
            for (step = 0; step < sizeof(said) / sizeof(*said); step++)
                ok &= check(bird_step_of(said[step].text, (long)strlen(said[step].text)) ==
                                said[step].step, "a step size's word");
            ok &= check(bird_brightness_step(1250, 2500, 1, 10) == 1500 &&
                            bird_brightness_step(1250, 2500, -1, 2) == 1200 &&
                            bird_brightness_step(200, 2500, -1, 10) == 125 &&
                            bird_brightness_step(125, 2500, 1, 2) == 175,
                        "brightness with a chosen step");
            /* No card yet: nothing watched, 5. */
            step_watch = 0;
            input_watch_fd = 90;
            fake_inotify_add_result = -EBADF_LINUX;
            watch_steps();
            ok &= check(!step_watch && volume_step == 5, "steps without a card");
            put_text("/volume-step", "2");
            put_text("/brightness-step", "10");
            fake_inotify_add_result = 2;
            watch_steps();
            ok &= check(step_watch == 2 && volume_step == 2 && brightness_step == 10,
                        "steps were not read with the card");
            /* Another file of the folder is not a reason to read. */
            put_text("/volume-step", "10");
            head[0] = 2;
            head[1] = IN_MOVED_TO;
            head[3] = 16;
            strcpy((char *)record + 16, "resume");
            note_steps(record, sizeof(record));
            ok &= check(volume_step == 2, "read again for another file");
            strcpy((char *)record + 16, "volume-step");
            note_steps(record, sizeof(record));
            ok &= check(volume_step == 10, "a changed step was not read");
            forget("/volume-step");
            forget("/brightness-step");
            head[1] = IN_DELETE;
            note_steps(record, sizeof(record));
            ok &= check(volume_step == 5 && brightness_step == 5, "a removed step file");
            head[1] = IN_IGNORED;
            note_steps(record, sizeof(record));
            ok &= check(!step_watch, "a pulled card kept its watch");
            input_watch_fd = -1;
        }
        forget(OSD_TARGET);
        forget("/brightness");
        forget("/max_brightness");
        ok &= check(rmdir(fake_panel) == 0, "leftover files");
        fake_panel[0] = 0;
    }
    if (!ok) return 1;
    puts("fixed-controls C tests: PASS");
    return 0;
}
