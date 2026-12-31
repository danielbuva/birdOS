/*
 * Fixed RG34XX-SP media controls for the retained ROCKNIX MPV provider.
 *
 * The stock player starts both mpv_sense and MPV's SDL gamepad reader.  Those
 * independent readers can translate one H700 press into two different MPV
 * commands.  Bird instead opens the one fixed evdev node and writes one
 * command stream to MPV's JSON IPC socket.  The process exists only while MPV
 * is running, never grabs the gamepad, and blocks in ppoll once both endpoints
 * are ready.
 *
 * It also dims the panel as the menu does (bird-menu-dim.h) after a minute
 * without a press, but only while nobody watches: music, or a paused film.
 * MPV says which of the two it is, once for each file and each pause.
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
#define O_EXCL 0200
#define O_NOFOLLOW 0100000
#define O_NONBLOCK 04000
#define O_CLOEXEC 02000000
#define AF_UNIX 1
#define SOCK_STREAM 1
#define SOCK_NONBLOCK O_NONBLOCK
#define SOCK_CLOEXEC O_CLOEXEC
#define MSG_NOSIGNAL 0x4000
#define POLLIN 0x0001
#define POLLOUT 0x0004
#define POLLERR 0x0008
#define POLLHUP 0x0010
#define POLLNVAL 0x0020
#define IN_MOVED_TO 0x00000080U
#define IN_CREATE 0x00000100U
#define IN_DELETE 0x00000200U
#define CLOCK_MONOTONIC 1
#define EINTR 4
#define EAGAIN 11

#define EV_SYN 0x00
#define EV_KEY 0x01
#define SYN_REPORT 0
#define SYN_DROPPED 3
#define BTN_SOUTH 304
#define BTN_EAST 305
#define BTN_NORTH 307
#define BTN_WEST 308
#define BTN_TL 310
#define BTN_TR 311
#define BTN_TL2 312
#define BTN_TR2 313
#define BTN_SELECT 314
#define BTN_START 315
#define BTN_MODE 316
#define BTN_DPAD_UP 544
#define BTN_DPAD_DOWN 545
#define BTN_DPAD_LEFT 546
#define BTN_DPAD_RIGHT 547

/* H700's Linux cardinal names do not match the RG34XX-SP legends. */
#define BIRD_BUTTON_A BTN_EAST
#define BIRD_BUTTON_B BTN_SOUTH
#define BIRD_BUTTON_X BTN_WEST
#define BIRD_BUTTON_Y BTN_NORTH

#define EVIOCGKEY_768 0x80604518UL

#define INPUT_DIRECTORY "/dev/input"
#define IPC_PATH "/tmp/mpvsocket"
#define COMMAND_QUEUE_COUNT 32U
#define IPC_RETRY_NS 10000000L
#define DISCOVERY_RETRY_NS 250000000L
#define BACKLIGHT BIRD_DEVICE_BACKLIGHT_DIRECTORY "/brightness"
/* A timer this late did not run: standby had frozen the player. */
#define FROZEN_MS 2000UL
#define REPLY_BYTES 256U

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

struct sockaddr_un {
    u16 family;
    char path[108];
};

struct queued_command {
    const char *text;
    u16 length;
    u16 sent;
};

struct command_queue {
    struct queued_command entries[COMMAND_QUEUE_COUNT];
    u32 head;
    u32 count;
};

enum pending_button_action {
    PENDING_BUTTON_NONE,
    PENDING_BUTTON_SUBTITLE,
    PENDING_BUTTON_AUDIO,
    PENDING_BUTTON_SUBTITLE_VISIBILITY,
};

struct control_state {
    int menu_held;
    int left_shoulder_held;
    int right_shoulder_held;
    int left_shoulder_used;
    int right_shoulder_used;
    int select_held;
    int start_held;
    int exit_chord_latched;
    int discard_until_syn_report;
    int music; /* MPV says there is nothing to look at */
    enum pending_button_action select_pending;
    enum pending_button_action start_pending;
};

enum light_state {
    LIGHT_LIT,
    LIGHT_DIMMED,
    LIGHT_RESTING, /* nothing to do before the next press */
};

struct light {
    enum light_state state;
    int unwatched; /* music, or no picture at all */
    int paused;
    int awake; /* 1 + the lock's descriptor while the lid may be shut on it */
    u64 quiet_since;
    char reply[REPLY_BYTES]; /* the line MPV is sending */
    u32 reply_length;
};

/* No data at all means that there is no video track. */
static const char command_observe_picture[] =
    "{\"command\":[\"observe_property\",1,\"current-tracks/video/albumart\"]}\n";
static const char command_observe_pause[] =
    "{\"command\":[\"observe_property\",2,\"pause\"]}\n";
static const char command_pause[] =
    "{\"command\":[\"cycle\",\"pause\"]}\n";
static const char command_frame_step[] =
    "{\"command\":[\"frame-step\"]}\n";
/* B on music: back to the menu, and the song goes on (tools/music). bird-music
 * quits this player once it has the song. */
static const char command_back[] =
    "{\"command\":[\"expand-properties\",\"run\",\"/usr/bin/bird-music\",\"back\","
    "\"${=time-pos}\",\"${pause}\",\"${path}\"]}\n";
static const char command_progress[] =
    "{\"command\":[\"show-progress\"]}\n";
static const char command_seek_forward_short[] =
    "{\"command\":[\"seek\",5]}\n";
static const char command_seek_backward_short[] =
    "{\"command\":[\"seek\",-5]}\n";
static const char command_seek_forward_long[] =
    "{\"command\":[\"seek\",60]}\n";
static const char command_seek_backward_long[] =
    "{\"command\":[\"seek\",-60]}\n";
static const char command_chapter_previous[] =
    "{\"command\":[\"osd-auto\",\"add\",\"chapter\",-1]}\n";
static const char command_chapter_next[] =
    "{\"command\":[\"osd-auto\",\"add\",\"chapter\",1]}\n";
static const char command_playlist_previous[] =
    "{\"command\":[\"playlist-prev\",\"weak\"]}\n";
static const char command_playlist_next[] =
    "{\"command\":[\"playlist-next\",\"weak\"]}\n";
static const char command_subtitle[] =
    "{\"command\":[\"cycle\",\"sub\"]}\n";
static const char command_subtitle_visibility[] =
    "{\"command\":[\"cycle\",\"sub-visibility\"]}\n";
static const char command_audio[] =
    "{\"command\":[\"osd-auto\",\"cycle\",\"audio\"]}\n";
static const char command_volume_down[] =
    "{\"command\":[\"osd-auto\",\"add\",\"volume\",-2]}\n";
static const char command_volume_up[] =
    "{\"command\":[\"osd-auto\",\"add\",\"volume\",2]}\n";
static const char command_brightness_down[] =
    "{\"command\":[\"osd-auto\",\"add\",\"brightness\",-1]}\n";
static const char command_brightness_up[] =
    "{\"command\":[\"osd-auto\",\"add\",\"brightness\",1]}\n";
static const char command_contrast_down[] =
    "{\"command\":[\"osd-auto\",\"add\",\"contrast\",-1]}\n";
static const char command_contrast_up[] =
    "{\"command\":[\"osd-auto\",\"add\",\"contrast\",1]}\n";
static const char command_saturation_down[] =
    "{\"command\":[\"osd-auto\",\"add\",\"saturation\",-1]}\n";
static const char command_saturation_up[] =
    "{\"command\":[\"osd-auto\",\"add\",\"saturation\",1]}\n";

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
    return syscall6(56, AT_FDCWD, (long)path, flags, 0600, 0, 0);
}

static long sys_unlink(const char *path) {
    return syscall6(35, AT_FDCWD, (long)path, 0, 0, 0, 0);
}

static long sys_write(int fd, const void *buffer, u64 size) {
    return syscall6(64, fd, (long)buffer, (long)size, 0, 0, 0);
}

static u64 now_ms(void) {
    struct timespec now = {0, 0};
    (void)syscall6(113, CLOCK_MONOTONIC, (long)&now, 0, 0, 0, 0);
    return (u64)now.sec * 1000UL + (u64)now.nsec / 1000000UL;
}

static long sys_close(int fd) {
    return syscall6(57, fd, 0, 0, 0, 0, 0);
}

static long sys_read(int fd, void *buffer, u64 size) {
    return syscall6(63, fd, (long)buffer, (long)size, 0, 0, 0);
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

static long sys_socket(int domain, int type, int protocol) {
    return syscall6(198, domain, type, protocol, 0, 0, 0);
}

static long sys_connect(int fd, const struct sockaddr_un *address,
                        u32 length) {
    return syscall6(203, fd, (long)address, length, 0, 0, 0);
}

static long sys_send(int fd, const void *buffer, u64 length) {
    return syscall6(206, fd, (long)buffer, (long)length, MSG_NOSIGNAL, 0, 0);
}

__attribute__((noreturn)) static void sys_exit(int status) {
    syscall6(93, status, 0, 0, 0, 0, 0);
    __builtin_unreachable();
}

static u64 string_length(const char *text) {
    u64 length = 0U;
    while (text[length]) length++;
    return length;
}

/* The built-in gamepad's node never changes and no other device can take it
 * (docs/KERNEL_SPECIALIZATION.md, "Kernel entry to /init"). */
static int open_input(void) {
    return (int)sys_open(BIRD_DEVICE_INPUT_NODE,
                         O_RDONLY | O_NONBLOCK | O_CLOEXEC);
}

static int open_input_watch(void) {
    int fd = (int)sys_inotify_init1(O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return -1;
    if (sys_inotify_add_watch(fd, INPUT_DIRECTORY,
                              IN_CREATE | IN_MOVED_TO) < 0) {
        sys_close(fd);
        return -1;
    }
    return fd;
}

/* Any new node, or a lost record, is a reason to try a missing gamepad. */
static int process_input_watch(int watch_fd, int *input_fd) {
    _Alignas(8) unsigned char buffer[512];

    for (;;) {
        long bytes = sys_read(watch_fd, buffer, sizeof(buffer));

        if (bytes == -EINTR) continue;
        if (bytes == -EAGAIN) break;
        if (bytes <= 0) return 0;
    }
    if (*input_fd < 0) *input_fd = open_input();
    return 1;
}

static int queue_command(struct command_queue *queue, const char *text) {
    u32 tail;
    u64 length;

    if (queue->count == COMMAND_QUEUE_COUNT) return 0;
    length = string_length(text);
    if (!length || length > 65535U) return 0;
    tail = (queue->head + queue->count) % COMMAND_QUEUE_COUNT;
    queue->entries[tail].text = text;
    queue->entries[tail].length = (u16)length;
    queue->entries[tail].sent = 0U;
    queue->count++;
    return 1;
}

static int flush_commands(int ipc_fd, struct command_queue *queue) {
    while (queue->count) {
        struct queued_command *command = &queue->entries[queue->head];
        u16 remaining = (u16)(command->length - command->sent);
        long written = sys_send(ipc_fd, command->text + command->sent,
                                remaining);

        if (written == -EINTR) continue;
        if (written == -EAGAIN) return 1;
        if (written <= 0 || written > remaining) return 0;
        command->sent = (u16)(command->sent + (u16)written);
        if (command->sent != command->length) continue;
        queue->head = (queue->head + 1U) % COMMAND_QUEUE_COUNT;
        queue->count--;
    }
    return 1;
}

static void disconnect_ipc(int *ipc_fd, struct command_queue *queue) {
    if (*ipc_fd >= 0) sys_close(*ipc_fd);
    *ipc_fd = -1;
    queue->head = 0U;
    queue->count = 0U;
}

static void clear_control_state(struct control_state *state) {
    state->menu_held = 0;
    state->left_shoulder_held = 0;
    state->right_shoulder_held = 0;
    state->left_shoulder_used = 0;
    state->right_shoulder_used = 0;
    state->select_held = 0;
    state->start_held = 0;
    state->exit_chord_latched = 0;
    state->discard_until_syn_report = 0;
    state->select_pending = PENDING_BUTTON_NONE;
    state->start_pending = PENDING_BUTTON_NONE;
}

static int key_bit(const u64 *bits, u16 code) {
    return (int)((bits[code / 64U] >> (code % 64U)) & 1U);
}

static void apply_key_snapshot(struct control_state *state, const u64 *bits) {
    clear_control_state(state);
    state->menu_held = key_bit(bits, BTN_MODE);
    state->left_shoulder_held = key_bit(bits, BTN_TL);
    state->right_shoulder_held = key_bit(bits, BTN_TR);
    state->left_shoulder_used = state->left_shoulder_held;
    state->right_shoulder_used = state->right_shoulder_held;
    state->select_held = key_bit(bits, BTN_SELECT);
    state->start_held = key_bit(bits, BTN_START);
    state->exit_chord_latched = state->select_held && state->start_held;
}

static int resync_control_state(int input_fd, struct control_state *state) {
    u64 bits[BIRD_DEVICE_INPUT_KEY_BITMAP_WORD_COUNT] = {0U};

    if (sys_ioctl(input_fd, EVIOCGKEY_768, bits) < 0) return 0;
    apply_key_snapshot(state, bits);
    return 1;
}

static int open_synchronized_input(struct control_state *state) {
    int fd = open_input();

    if (fd >= 0 && !resync_control_state(fd, state)) {
        sys_close(fd);
        fd = -1;
    }
    return fd;
}

static int flipped(const struct control_state *state) {
    return state->left_shoulder_held || state->right_shoulder_held;
}

static void use_held_shoulders(struct control_state *state) {
    if (state->left_shoulder_held) state->left_shoulder_used = 1;
    if (state->right_shoulder_held) state->right_shoulder_used = 1;
}

static void queue_pending(struct command_queue *queue,
                          enum pending_button_action pending) {
    if (pending == PENDING_BUTTON_SUBTITLE)
        (void)queue_command(queue, command_subtitle);
    else if (pending == PENDING_BUTTON_AUDIO)
        (void)queue_command(queue, command_audio);
    else if (pending == PENDING_BUTTON_SUBTITLE_VISIBILITY)
        (void)queue_command(queue, command_subtitle_visibility);
}

static void update_exit_chord(struct control_state *state) {
    if (state->select_held && state->start_held) {
        state->exit_chord_latched = 1;
        state->select_pending = PENDING_BUTTON_NONE;
        state->start_pending = PENDING_BUTTON_NONE;
    } else if (!state->select_held && !state->start_held) {
        state->exit_chord_latched = 0;
    }
}

static void handle_select(const struct input_event *event,
                          struct control_state *state,
                          struct command_queue *queue) {
    if (event->value == 1) {
        state->select_held = 1;
        state->select_pending = flipped(state) ? PENDING_BUTTON_AUDIO
                                               : PENDING_BUTTON_SUBTITLE;
        if (flipped(state)) use_held_shoulders(state);
        update_exit_chord(state);
    } else if (event->value == 0 && state->select_held) {
        enum pending_button_action pending = state->select_pending;
        state->select_held = 0;
        state->select_pending = PENDING_BUTTON_NONE;
        if (!state->exit_chord_latched && !state->start_held)
            queue_pending(queue, pending);
        update_exit_chord(state);
    }
}

static void handle_start(const struct input_event *event,
                         struct control_state *state,
                         struct command_queue *queue) {
    if (event->value == 1) {
        state->start_held = 1;
        state->start_pending = PENDING_BUTTON_SUBTITLE_VISIBILITY;
        if (flipped(state)) use_held_shoulders(state);
        update_exit_chord(state);
    } else if (event->value == 0 && state->start_held) {
        enum pending_button_action pending = state->start_pending;
        state->start_held = 0;
        state->start_pending = PENDING_BUTTON_NONE;
        if (!state->exit_chord_latched && !state->select_held)
            queue_pending(queue, pending);
        update_exit_chord(state);
    }
}

static void handle_picture_dpad(u16 code, struct command_queue *queue) {
    if (code == BTN_DPAD_LEFT)
        (void)queue_command(queue, command_contrast_down);
    else if (code == BTN_DPAD_RIGHT)
        (void)queue_command(queue, command_contrast_up);
    else if (code == BTN_DPAD_DOWN)
        (void)queue_command(queue, command_saturation_down);
    else if (code == BTN_DPAD_UP)
        (void)queue_command(queue, command_saturation_up);
}

static void handle_regular(u16 code, struct command_queue *queue, int music) {
    if (code == BIRD_BUTTON_A)
        (void)queue_command(queue, command_pause);
    else if (code == BIRD_BUTTON_B) /* music has no frames to step */
        (void)queue_command(queue, music ? command_back : command_frame_step);
    else if (code == BIRD_BUTTON_X)
        (void)queue_command(queue, command_audio);
    else if (code == BIRD_BUTTON_Y)
        (void)queue_command(queue, command_progress);
    else if (code == BTN_DPAD_LEFT)
        (void)queue_command(queue, command_seek_backward_short);
    else if (code == BTN_DPAD_RIGHT)
        (void)queue_command(queue, command_seek_forward_short);
    else if (code == BTN_DPAD_DOWN)
        (void)queue_command(queue, command_seek_backward_long);
    else if (code == BTN_DPAD_UP)
        (void)queue_command(queue, command_seek_forward_long);
    else if (code == BTN_TL2)
        (void)queue_command(queue, command_chapter_previous);
    else if (code == BTN_TR2)
        (void)queue_command(queue, command_chapter_next);
}

static void handle_flipped(u16 code, struct command_queue *queue) {
    if (code == BTN_DPAD_LEFT)
        (void)queue_command(queue, command_pause);
    else if (code == BTN_DPAD_DOWN)
        (void)queue_command(queue, command_frame_step);
    else if (code == BTN_DPAD_UP)
        (void)queue_command(queue, command_audio);
    else if (code == BTN_DPAD_RIGHT)
        (void)queue_command(queue, command_progress);
    else if (code == BIRD_BUTTON_A)
        (void)queue_command(queue, command_seek_forward_short);
    else if (code == BIRD_BUTTON_B)
        (void)queue_command(queue, command_seek_backward_long);
    else if (code == BIRD_BUTTON_X)
        (void)queue_command(queue, command_seek_forward_long);
    else if (code == BIRD_BUTTON_Y)
        (void)queue_command(queue, command_seek_backward_short);
    else if (code == BTN_TL2)
        (void)queue_command(queue, command_playlist_previous);
    else if (code == BTN_TR2)
        (void)queue_command(queue, command_playlist_next);
}

static void handle_shoulder(const struct input_event *event,
                            struct control_state *state,
                            struct command_queue *queue, int left) {
    int *held = left ? &state->left_shoulder_held
                     : &state->right_shoulder_held;
    int *used = left ? &state->left_shoulder_used
                     : &state->right_shoulder_used;

    if (event->value == 1) {
        *held = 1;
        *used = 0;
        if (state->menu_held) {
            *used = 1;
            (void)queue_command(queue, left ? command_brightness_down
                                            : command_brightness_up);
        }
    } else if (event->value == 0 && *held) {
        if (!*used)
            (void)queue_command(queue,
                                left ? command_volume_down : command_volume_up);
        *held = 0;
        *used = 0;
    }
}

static int handle_gamepad(const struct input_event *event,
                          struct control_state *state,
                          struct command_queue *queue) {
    int pressed;

    if (state->discard_until_syn_report) {
        if (event->type == EV_SYN && event->code == SYN_REPORT) {
            state->discard_until_syn_report = 0;
            return 1;
        }
        return 0;
    }
    if (event->type == EV_SYN && event->code == SYN_DROPPED) {
        clear_control_state(state);
        state->discard_until_syn_report = 1;
        return 0;
    }
    if (event->type != EV_KEY) return 0;
    if (event->code == BTN_SELECT) {
        handle_select(event, state, queue);
        return 0;
    }
    if (event->code == BTN_START) {
        handle_start(event, state, queue);
        return 0;
    }
    pressed = event->value != 0;
    if (event->code == BTN_MODE) {
        state->menu_held = pressed;
        if (event->value == 1) {
            if (state->left_shoulder_held &&
                !state->left_shoulder_used) {
                state->left_shoulder_used = 1;
                (void)queue_command(queue, command_brightness_down);
            }
            if (state->right_shoulder_held &&
                !state->right_shoulder_used) {
                state->right_shoulder_used = 1;
                (void)queue_command(queue, command_brightness_up);
            }
        }
        return 0;
    }
    if (event->code == BTN_TL) {
        handle_shoulder(event, state, queue, 1);
        return 0;
    }
    if (event->code == BTN_TR) {
        handle_shoulder(event, state, queue, 0);
        return 0;
    }
    if (event->value != 1) return 0;
#ifdef BIRD_DEVICE_NO_STICKS
    /* The global shortcut must not change tracks or seek as well. */
    if (state->menu_held && event->code == BIRD_BUTTON_X) return 0;
#endif
    if (state->menu_held &&
        (event->code == BTN_DPAD_LEFT || event->code == BTN_DPAD_RIGHT ||
         event->code == BTN_DPAD_DOWN || event->code == BTN_DPAD_UP)) {
        use_held_shoulders(state);
        handle_picture_dpad(event->code, queue);
    } else if (flipped(state)) {
        use_held_shoulders(state);
        handle_flipped(event->code, queue);
    } else {
        handle_regular(event->code, queue, state->music);
    }
    return 0;
}

static int process_input(int input_fd, struct control_state *state,
                         struct command_queue *queue, int *pressed) {
    struct input_event events[32];

    for (;;) {
        long bytes = sys_read(input_fd, events, sizeof(events));
        u64 index;
        u64 count;

        if (bytes == -EINTR) continue;
        if (bytes == -EAGAIN) return 1;
        if (bytes <= 0 || (u64)bytes % sizeof(events[0])) return 0;
        count = (u64)bytes / sizeof(events[0]);
        for (index = 0U; index < count; index++) {
            if (events[index].type == EV_KEY && events[index].value == 1)
                *pressed = 1;
            if (handle_gamepad(&events[index], state, queue)) {
                if (!resync_control_state(input_fd, state)) return 0;
                /* The ioctl snapshot can already include later records from
                 * this read batch. Discard the remainder rather than replaying
                 * an action that is now represented in synchronized state. */
                break;
            }
        }
    }
}

static int connect_ipc(void) {
    struct sockaddr_un address;
    u32 index = 0U;
    int fd = (int)sys_socket(AF_UNIX,
                             SOCK_STREAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);

    if (fd < 0) return -1;
    address.family = AF_UNIX;
    while (IPC_PATH[index] && index + 1U < sizeof(address.path)) {
        address.path[index] = IPC_PATH[index];
        index++;
    }
    address.path[index] = '\0';
    if (IPC_PATH[index] ||
        sys_connect(fd, &address, (u32)(sizeof(address.family) + index + 1U)) < 0) {
        sys_close(fd);
        return -1;
    }
    return fd;
}

static u32 read_level(const char *path) {
    char text[16];
    u32 value = 0U;
    long count, index;
    int fd = (int)sys_open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) return 0U;
    count = sys_read(fd, text, sizeof(text));
    sys_close(fd);
    for (index = 0; index < count && text[index] >= '0' && text[index] <= '9' &&
                    value <= 65535U; index++)
        value = value * 10U + (u32)(text[index] - '0');
    return value;
}

static int write_level(const char *path, int flags, u32 value) {
    char text[12];
    u32 at = sizeof(text);
    long count;
    int fd = (int)sys_open(path, O_WRONLY | O_CLOEXEC | O_NOFOLLOW | flags);
    if (fd < 0) return 0;
    text[--at] = '\n';
    do {
        text[--at] = (char)('0' + value % 10U);
        value /= 10U;
    } while (value);
    count = sys_write(fd, text + at, sizeof(text) - at);
    sys_close(fd);
    return count == (long)(sizeof(text) - at);
}

/* A press, or a film that plays again. Whoever unlinks the record writes the
 * level, so a volume key that was faster has already lit the panel. */
static void light_panel(struct light *light) {
    if (light->state == LIGHT_DIMMED) {
        u32 level = read_level(MENU_DIM_RECORD);
        if (level && sys_unlink(MENU_DIM_RECORD) == 0)
            (void)write_level(BACKLIGHT, 0, level);
    }
    light->state = LIGHT_LIT;
    light->quiet_since = now_ms();
}

static void dim_panel(struct light *light) {
    char choice[MENU_DIM_SETTING_BYTES + 1];
    long count = -1;
    u32 level;
    int fd = (int)sys_open(MENU_DIM_SETTING, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd >= 0) {
        count = sys_read(fd, choice, sizeof(choice));
        sys_close(fd);
    }
    light->state = LIGHT_RESTING;
    if (menu_dim_turned_off(choice, count)) return;
    level = read_level(BACKLIGHT);
    if (level <= MENU_DIM_RAW ||
        !write_level(MENU_DIM_RECORD, O_CREAT | O_EXCL, level))
        return;
    if (write_level(BACKLIGHT, 0, MENU_DIM_RAW)) light->state = LIGHT_DIMMED;
    else (void)sys_unlink(MENU_DIM_RECORD);
}

/* Milliseconds until the panel dims, or -1. Dims it when that is now. */
static long service_light(struct light *light) {
    u64 quiet;
    if (light->state != LIGHT_LIT || (!light->unwatched && !light->paused))
        return -1;
    quiet = now_ms() - light->quiet_since;
    if (quiet > MENU_DIM_AFTER_MS + FROZEN_MS) {
        light->quiet_since += quiet;
        quiet = 0U;
    }
    if (quiet < MENU_DIM_AFTER_MS) return (long)(MENU_DIM_AFTER_MS - quiet);
    dim_panel(light);
    return -1;
}

/* Something else lit it: a volume key, standby or bird-dim. A new minute. */
static void check_light(struct light *light) {
    int fd;
    if (light->state != LIGHT_DIMMED) return;
    fd = (int)sys_open(MENU_DIM_RECORD, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd >= 0) sys_close(fd);
    else light_panel(light);
}

static int reply_has(const struct light *light, const char *text) {
    u32 length = (u32)string_length(text), at, index;
    for (at = 0U; at + length <= light->reply_length; at++) {
        for (index = 0U; index < length; index++)
            if (light->reply[at + index] != text[index]) break;
        if (index == length) return 1;
    }
    return 0;
}

/* Sound from Listen goes on behind a closed lid (docs/MUSIC.md), unless LID AUDIO
 * is off. The lock is the one of docs/APPS.md, "Stay awake". */
static void keep_awake(struct light *light) {
    int want = light->unwatched && !light->paused;
    char text[4] = {0, 0, 0, 0};
    int fd;
    if (want && (fd = (int)sys_open("/storage/bird-data/Bird/state/lid-sound", O_RDONLY | O_CLOEXEC)) >= 0) {
        if (sys_read(fd, text, 3U) == 3 && text[0] == 'o' && text[1] == 'f' && text[2] == 'f') want = 0;
        sys_close(fd);
    }
    if (!want && light->awake) {
        sys_close(light->awake - 1);
        light->awake = 0;
    } else if (want && !light->awake) {
        fd = (int)sys_open("/run/bird/stay-awake", O_WRONLY | O_CREAT | O_CLOEXEC);
        /* bird-standby looks by taking it for a moment: try again. */
        for (int i = 0; fd >= 0 && i < 20; i++) {
            struct timespec pause = {0, 1000000};
            if (!syscall6(32, fd, 2 | 4, 0, 0, 0, 0)) { light->awake = fd + 1; break; } /* flock */
            (void)syscall6(101, (long)&pause, 0, 0, 0, 0, 0); /* nanosleep */
        }
        if (fd >= 0 && !light->awake) sys_close(fd);
    }
}

static void handle_reply(struct light *light) {
    int rested = light->unwatched || light->paused;
    if (!reply_has(light, "\"property-change\"")) return;
    if (reply_has(light, "\"current-tracks/video/albumart\""))
        light->unwatched = !reply_has(light, "\"data\":false");
    else if (reply_has(light, "\"name\":\"pause\""))
        light->paused = reply_has(light, "\"data\":true");
    else return;
    keep_awake(light);
    /* The minute starts when watching ends, and a film starts lit. */
    if (rested != (light->unwatched || light->paused)) light_panel(light);
}

static int drain_ipc(int ipc_fd, struct light *light) {
    char buffer[512];
    for (;;) {
        long bytes = sys_read(ipc_fd, buffer, sizeof(buffer));
        long index;
        if (bytes == -EINTR) continue;
        if (bytes == -EAGAIN) return 1;
        if (bytes <= 0) return 0;
        for (index = 0; index < bytes; index++) {
            if (buffer[index] == '\n') {
                handle_reply(light);
                light->reply_length = 0U;
            } else if (light->reply_length < REPLY_BYTES) {
                light->reply[light->reply_length++] = buffer[index];
            }
        }
    }
}

/* Until a new connection has said what is playing, it counts as a film. */
static void observe_player(struct light *light, struct command_queue *queue) {
    light->unwatched = 0;
    light->paused = 0;
    light->reply_length = 0U;
    light_panel(light);
    (void)queue_command(queue, command_observe_picture);
    (void)queue_command(queue, command_observe_pause);
}

static void application(void) {
    static struct control_state state;
    static struct command_queue queue;
    static struct light light;
    struct pollfd polls[3];
    int run_watched = 0;
    int watch_fd = open_input_watch();
    int input_fd = open_synchronized_input(&state);
    int ipc_fd = -1;

    for (;;) {
        struct timespec timeout;
        const struct timespec *timeout_pointer = 0;
        long ready;
        long rest;
        int pressed = 0;

        if (input_fd < 0 && watch_fd < 0) {
            watch_fd = open_input_watch();
            input_fd = open_synchronized_input(&state);
        }
        if (ipc_fd < 0) {
            ipc_fd = connect_ipc();
            if (ipc_fd >= 0) observe_player(&light, &queue);
        }
        rest = service_light(&light);
        if (light.state == LIGHT_DIMMED && !run_watched && watch_fd >= 0) {
            run_watched = sys_inotify_add_watch(
                watch_fd, MENU_DIM_DIRECTORY, IN_DELETE) >= 0;
            check_light(&light); /* it may have been lit meanwhile */
            rest = service_light(&light);
        }

        polls[0].fd = input_fd;
        polls[0].events = POLLIN;
        polls[0].revents = 0;
        polls[1].fd = watch_fd;
        polls[1].events = POLLIN;
        polls[1].revents = 0;
        polls[2].fd = ipc_fd;
        polls[2].events = POLLIN | (queue.count ? POLLOUT : 0);
        polls[2].revents = 0;

        if (ipc_fd < 0 || (input_fd < 0 && watch_fd < 0)) {
            timeout.sec = 0;
            timeout.nsec = ipc_fd < 0 ? IPC_RETRY_NS : DISCOVERY_RETRY_NS;
            timeout_pointer = &timeout;
        } else if (rest >= 0) {
            timeout.sec = rest / 1000;
            timeout.nsec = rest % 1000 * 1000000L;
            timeout_pointer = &timeout;
        }
        ready = sys_ppoll(polls, 3U, timeout_pointer);
        if (ready == -EINTR) continue;
        if (ready < 0) return;

        if (input_fd >= 0 &&
            (polls[0].revents & (POLLERR | POLLHUP | POLLNVAL))) {
            sys_close(input_fd);
            clear_control_state(&state);
            input_fd = open_synchronized_input(&state);
        } else if (input_fd >= 0 && (polls[0].revents & POLLIN) &&
                   !process_input(input_fd, &state, &queue, &pressed)) {
            sys_close(input_fd);
            clear_control_state(&state);
            input_fd = open_synchronized_input(&state);
        }

        if (pressed) light_panel(&light);

        if (watch_fd >= 0 &&
            (polls[1].revents & (POLLERR | POLLHUP | POLLNVAL))) {
            sys_close(watch_fd);
            watch_fd = -1;
            run_watched = 0;
        } else if (watch_fd >= 0 && (polls[1].revents & POLLIN)) {
            int input_was_missing = input_fd < 0;
            check_light(&light);
            if (!process_input_watch(watch_fd, &input_fd)) {
                sys_close(watch_fd);
                watch_fd = -1;
                run_watched = 0;
            } else if (input_was_missing && input_fd >= 0 &&
                       !resync_control_state(input_fd, &state)) {
                sys_close(input_fd);
                input_fd = -1;
                clear_control_state(&state);
            }
        }

        if (ipc_fd >= 0 &&
            (polls[2].revents & (POLLERR | POLLHUP | POLLNVAL))) {
            disconnect_ipc(&ipc_fd, &queue);
        }
        if (ipc_fd >= 0 && (polls[2].revents & POLLIN) && !drain_ipc(ipc_fd, &light))
            disconnect_ipc(&ipc_fd, &queue);
        state.music = light.unwatched;
        if (ipc_fd >= 0 && queue.count &&
            !flush_commands(ipc_fd, &queue))
            disconnect_ipc(&ipc_fd, &queue);
    }
}

#ifndef BIRD_HOST_TEST
void _start(void) {
    application();
    sys_exit(0);
}
#endif
