/* Host behavioral harness for the exact production exec handshake and poll
 * recovery code. Linux syscall numbers are mapped to host libc only here. */

#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>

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
static const char *fake_event_names[EVENT_SCAN_COUNT];
static unsigned fake_discovery_open_calls;
static unsigned fake_discovery_ioctl_calls;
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
static int fake_input_contract_mismatch;
static int fake_trace_snapshot;
static u64 fake_trace_clock_ns;
static const char *fake_trace_boot_id;
static const char *fake_trace_bl_power;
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

static int check(int condition, const char *message) {
    if (condition) return 1;
    fprintf(stderr, "fixed-controls C test failure: %s\n", message);
    return 0;
}

static void reset_discovery_fixture(void) {
    memset(fake_event_names, 0, sizeof(fake_event_names));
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
    fake_input_contract_mismatch = 0;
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
    if (number == 56 && fake_panel[0]) {
        char path[128];
        int fd = open(panel_path((const char *)a1, path, sizeof(path)),
                      (int)a2 & O_ACCMODE);
        return fd < 0 ? -ENOENT_LINUX : fd;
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
            index < 0 || index >= EVENT_SCAN_COUNT || !fake_event_names[index])
            return -ENOENT_LINUX;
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
    if (number == 29 && fake_discovery && a0 >= 1000) {
        static const u64 expected_key[BIRD_DEVICE_INPUT_KEY_BITMAP_WORD_COUNT] =
            BIRD_DEVICE_INPUT_KEY_BITMAP_WORDS;
        static const u64 expected_ff[BIRD_DEVICE_INPUT_FF_BITMAP_WORD_COUNT] =
            BIRD_DEVICE_INPUT_FF_BITMAP_WORDS;
        int index = (int)a0 - 1000;
        if ((u64)a1 == EVIOCSMASK) {
            const struct input_mask *mask = (const struct input_mask *)a2;
            const u64 *bits = (const u64 *)mask->codes;
            unsigned set = 0;
            if (index < 0 || index >= EVENT_SCAN_COUNT ||
                !fake_event_names[index] ||
                strcmp(fake_event_names[index], GAMEPAD_NAME))
                return -EBADF_LINUX;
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
        if (index < 0 || index >= EVENT_SCAN_COUNT || !fake_event_names[index])
            return -EBADF_LINUX;
        if ((u64)a1 == EVIOCGNAME_128)
            snprintf((char *)a2, 128U, "%s", fake_event_names[index]);
        else if ((u64)a1 == EVIOCGID) {
            struct input_id *id = (struct input_id *)a2;
            id->bus = BIRD_DEVICE_INPUT_BUS;
            id->vendor = BIRD_DEVICE_INPUT_VENDOR;
            id->product = BIRD_DEVICE_INPUT_PRODUCT;
            id->version = BIRD_DEVICE_INPUT_VERSION;
        } else if ((u64)a1 == EVIOCGBIT_EV)
            *(u64 *)a2 = BIRD_DEVICE_INPUT_EV_BITMAP;
        else if ((u64)a1 == EVIOCGBIT_KEY)
            memcpy((void *)a2, expected_key, sizeof(expected_key));
        else if ((u64)a1 == EVIOCGBIT_ABS)
            *(u64 *)a2 = BIRD_DEVICE_INPUT_ABS_BITMAP;
        else if ((u64)a1 == EVIOCGBIT_FF) {
            memcpy((void *)a2, expected_ff, sizeof(expected_ff));
            if (fake_input_contract_mismatch) ((u64 *)a2)[1] ^= 1U;
        } else
            return -EBADF_LINUX;
        return 0;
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
            !((!strcmp(args[2], "power") && !args[3]) ||
              (!strcmp(args[2], "lid") && args[3] &&
               !strcmp(args[3], "open") && !args[4])))
            return -ENOENT_LINUX;
        return (long)execve("/usr/bin/true", args, (char *const *)a2);
    }
    if (number == 221 && !strcmp((const char *)a0, SUSPEND_PROGRAM)) {
        char *const *args = (char *const *)a1;
        if (!fake_standby_attempted || !args[1] || strcmp(args[1], "lid") ||
            !args[2] || strcmp(args[2], "open") || args[3])
            return -ENOENT_LINUX;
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
        {100, GAMEPAD_NAME},
        {101, VOLUME_NAME},
        {102, POWER_NAME},
        {103, LID_NAME},
    };
    struct control_state state = {0};
    struct suspend_state suspend = {0, 0, 0};
    struct input_source read_source = {100, GAMEPAD_NAME};
    u64 delay;
    unsigned step;
    int ok = 1;
    struct input_event key = {0};
    struct control_state discovery_state = {0};
    struct input_source discovery_sources[SOURCE_COUNT] = {
        {-1, GAMEPAD_NAME},
        {-1, VOLUME_NAME},
        {-1, POWER_NAME},
        {-1, LID_NAME},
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

    ok &= check(brightness_raw_target(125, 2499, -1) == 75,
                "five-percent brightness did not step down to three percent");
    ok &= check(brightness_raw_target(75, 2499, -1) == 25,
                "three-percent brightness did not step down to one percent");
    ok &= check(brightness_raw_target(25, 2499, -1) == 25,
                "one-percent brightness did not remain lit");
    ok &= check(brightness_raw_target(25, 2499, 1) == 75 &&
                    brightness_raw_target(75, 2499, 1) == 125,
                "low-end brightness up ladder is not reversible");
    ok &= check(brightness_raw_target(2499, 2499, 1) == 2499,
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
    queue_lid_suspend(&suspend, 1);
    ok &= check(suspend.pending_suspend == PENDING_SUSPEND_LID_CLOSE,
                "resume coordinator did not retain lid close");
    queue_lid_suspend(&suspend, 0);
    ok &= check(suspend.pending_suspend == PENDING_SUSPEND_NONE,
                "lid open did not cancel pending lid close");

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

    reset_discovery_fixture();
    fake_event_names[0] = POWER_NAME;
    fake_event_names[1] = "H616 Audio Codec Headphone Jack";
    fake_event_names[2] = VOLUME_NAME;
    fake_event_names[3] = LID_NAME;
    fake_event_names[4] = GAMEPAD_NAME;
    discover_inputs(discovery_sources);
    ok &= check(discovery_sources[SOURCE_GAMEPAD].fd == 1004 &&
                    discovery_sources[SOURCE_VOLUME].fd == 1002 &&
                    discovery_sources[SOURCE_POWER].fd == 1000 &&
                    discovery_sources[SOURCE_LID].fd == 1003 &&
                    fake_discovery_open_calls == 5U &&
                    fake_discovery_ioctl_calls == 10U &&
                    fake_mask_calls == 2U &&
                    fake_discovery_close_calls == 1U,
                "initial control discovery did not stop after the four sources");

    discovery_sources[SOURCE_GAMEPAD].fd = -1;
    reset_discovery_fixture();
    fake_event_names[7] = GAMEPAD_NAME;
    fake_input_contract_mismatch = 1;
    try_input_event(discovery_sources, 7);
    ok &= check(discovery_sources[SOURCE_GAMEPAD].fd < 0 &&
                    fake_discovery_open_calls == 1U &&
                    fake_discovery_ioctl_calls == 6U && !fake_mask_calls &&
                    fake_discovery_close_calls == 1U,
                "fixed controls accepted a mismatched H700 capability set");
    fake_input_contract_mismatch = 0;

    reset_discovery_fixture();
    fake_inotify_init_result = 90;
    fake_inotify_add_result = 1;
    fake_watch_fd = 90;
    ok &= check(open_input_watch() == 90 &&
                    fake_inotify_init_calls == 1U &&
                    fake_inotify_add_calls == 1U,
                "control input watch did not initialize exactly once");

    discovery_sources[SOURCE_GAMEPAD].fd = -1;
    fake_event_names[7] = GAMEPAD_NAME;
    fake_mask_refused = 1;
    creation_event.wd = 1;
    creation_event.mask = IN_CREATE;
    creation_event.len = sizeof(creation_event.name);
    snprintf(creation_event.name, sizeof(creation_event.name), "event7");
    fake_watch_payload = &creation_event;
    fake_watch_payload_bytes = sizeof(creation_event);
    ok &= check(process_input_watch(90, discovery_sources) == 1 &&
                    discovery_sources[SOURCE_GAMEPAD].fd == 1007 &&
                    fake_discovery_open_calls == 1U &&
                    fake_discovery_ioctl_calls == 6U && fake_mask_calls == 2U,
                "control creation edge rescanned unrelated event nodes");

    discovery_sources[SOURCE_GAMEPAD].fd = -1;
    ok &= check(poll_timeout(discovery_sources, &discovery_state, &suspend, 0,
                            &discovery_timeout) == 0,
                "live discovery watch retained a periodic retry timeout");
    ok &= check(poll_timeout(discovery_sources, &discovery_state, &suspend, 1,
                            &discovery_timeout) == &discovery_timeout &&
                    discovery_timeout.sec == 0 &&
                    discovery_timeout.nsec == DISCOVERY_RETRY_NS,
                "inotify failure lost bounded polling fallback");
    ok &= check(input_event_index("event4", 7U) == 4 &&
                    input_event_index("event31", 8U) == 31 &&
                    input_event_index("event32", 8U) < 0 &&
                    input_event_index("mouse0", 7U) < 0,
                "control creation event accepted an ambiguous node");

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
        {
            char path[128];
            unlink(panel_path("/brightness", path, sizeof(path)));
            unlink(panel_path("/max_brightness", path, sizeof(path)));
            rmdir(fake_panel);
        }
        fake_panel[0] = 0;
    }
    if (!ok) return 1;
    puts("fixed-controls C tests: PASS");
    return 0;
}
