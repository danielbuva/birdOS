/*
 * Native handheld input tester, on-demand battery settings screen, the
 * Tools > Problem report result screen and Tools > Wi-Fi (bird-wifi-screen.h).
 *
 * This is deliberately the same kind of program as the Bird launcher: one
 * freestanding static AArch64 process, direct access to the fixed framebuffer
 * and exact H700, volume and power evdev devices, no libc, SDL, compositor,
 * parser or allocator.  It never grabs the shared gamepad; it exclusively
 * holds volume and power only while testing them so their normal actions do
 * not interrupt the test.  The display sleeps in ppoll while idle and only
 * redraws controls whose accepted state changed.
 */

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long u64;
typedef signed short s16;
typedef signed int s32;
typedef signed long s64;

#ifdef BIRD_CONTRACT_HEADER /* another screen: devices/README.md */
#include BIRD_CONTRACT_HEADER
#else
#include "bird-device-contract.h"
#endif
#include "bird-battery-policy.h"

/* Every screen here is laid out 720 wide. A narrower handheld shows the middle
 * of it, as the menu does: nothing but the button test reaches the edges. */
#define LAYOUT_W 720U
#define LAYOUT_SIDE (((int)LAYOUT_W - (int)BIRD_DEVICE_FB_WIDTH) / 2)

#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_WRONLY 1
#define O_RDWR 2
#define O_CREAT 0100
#define O_TRUNC 01000
#define O_APPEND 02000
#define O_NONBLOCK 04000
#define O_DSYNC 010000
#define O_CLOEXEC 02000000
#define PROT_READ 1
#define PROT_WRITE 2
#define MAP_SHARED 1
#define POLLIN 0x0001
#define POLLERR 0x0008
#define POLLHUP 0x0010
#define POLLNVAL 0x0020
#define EINTR 4
#define ENOENT 2
#define EAGAIN 11
#define CLOCK_BOOTTIME 7

#define EV_SYN 0x00
#define EV_KEY 0x01
#define EV_ABS 0x03
#define EV_FF 0x15
#define SYN_REPORT 0
#define SYN_DROPPED 3
#define ABS_X 0
#define ABS_Y 1
#define ABS_RX 3
#define ABS_RY 4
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
#define BTN_THUMBL 317
#define BTN_THUMBR 318
#define BTN_DPAD_UP 544
#define BTN_DPAD_DOWN 545
#define BTN_DPAD_LEFT 546
#define BTN_DPAD_RIGHT 547
#define KEY_VOLUMEDOWN 114
#define KEY_VOLUMEUP 115
#define KEY_POWER 116
#define FF_RUMBLE 0x50

/* Raw H700 cardinal positions mapped to the printed face-button legends. */
#define BIRD_BUTTON_A BTN_EAST
#define BIRD_BUTTON_B BTN_SOUTH
#define BIRD_BUTTON_X BTN_NORTH
#define BIRD_BUTTON_Y BTN_WEST

#define EVIOCGNAME_128 0x80804506UL
#define EVIOCGID 0x80084502UL
#define EVIOCGBIT_EV 0x80084520UL
#define EVIOCGBIT_KEY 0x80604521UL
#define EVIOCGBIT_ABS 0x80084523UL
#define EVIOCGBIT_FF 0x80104535UL
#define EVIOCGKEY_768 0x80604518UL
#define EVIOCGABS_X 0x80184540UL
#define EVIOCGABS_Y 0x80184541UL
#define EVIOCGABS_RX 0x80184543UL
#define EVIOCGABS_RY 0x80184544UL
#define EVIOCSFF 0x40304580UL
#define EVIOCRMFF 0x40044581UL
#define EVIOCGRAB 0x40044590UL

#define INPUT_SCAN_COUNT ((int)BIRD_DEVICE_INPUT_SCAN_COUNT)
#define RECONNECT_NS 250000000L
#define INPUT_ACCEPT_DELAY_NS 400000000UL
#define EXIT_HOLD_NS 1000000000UL
#define RESET_HOLD_NS 1000000000UL
#define RUMBLE_LENGTH_MS 300U
#define LOG_PATH "/storage/bird-data/Bird/log/input-tester-latest.log"
#define O_NOFOLLOW 0100000
#define BATTERY_POLICY_TEMP BATTERY_POLICY_PATH ".tmp"
#ifdef BIRD_DEVICE_NO_STICKS
#define TEST_AXES 0
#define TEST_FRACTION "/19"
#else
#define TEST_AXES 4
#define TEST_FRACTION "/29"
#endif
#define TEST_TOTAL (BUTTON_COUNT + AUXILIARY_COUNT + 2 * TEST_AXES + 1)

#define COLOR_BACKGROUND 0x0010151cU
#define COLOR_PANEL 0x001b2530U
#define COLOR_UNTESTED 0x00526170U
#define COLOR_TESTED 0x0036d17dU
#define COLOR_ACTIVE 0x00ffd24aU
#define COLOR_TEXT 0x00f4f7faU
#define COLOR_MUTED 0x0095a3b3U
#define COLOR_DANGER 0x00ff6677U

#define AUXILIARY_COUNT 3
#define AUX_VOLUME_DOWN 0
#define AUX_VOLUME_UP 1
#define AUX_POWER 2
#define DIRTY_AUXILIARY(index) (1U << (BUTTON_COUNT + (index)))
#define DIRTY_AXIS_LEFT (1U << (BUTTON_COUNT + AUXILIARY_COUNT))
#define DIRTY_AXIS_RIGHT (1U << (BUTTON_COUNT + AUXILIARY_COUNT + 1))
#define DIRTY_STATUS (1U << (BUTTON_COUNT + AUXILIARY_COUNT + 2))
#define DIRTY_EVENT (1U << (BUTTON_COUNT + AUXILIARY_COUNT + 3))
#define DIRTY_ALL ((1U << (BUTTON_COUNT + AUXILIARY_COUNT + 4)) - 1U)

#define HANDLE_NONE 0
#define HANDLE_CHANGED 1
#define HANDLE_RESYNC 2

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

struct input_id {
    u16 bus;
    u16 vendor;
    u16 product;
    u16 version;
};

struct input_absinfo {
    s32 value;
    s32 minimum;
    s32 maximum;
    s32 fuzz;
    s32 flat;
    s32 resolution;
};

struct ff_trigger {
    u16 button;
    u16 interval;
};

struct ff_replay {
    u16 length;
    u16 delay;
};

struct ff_rumble_effect {
    u16 strong_magnitude;
    u16 weak_magnitude;
};

union ff_effect_data {
    struct ff_rumble_effect rumble;
    u64 alignment_and_size[4];
};

struct ff_effect {
    u16 type;
    s16 id;
    u16 direction;
    struct ff_trigger trigger;
    struct ff_replay replay;
    union ff_effect_data data;
};

struct glyph {
    char c;
    u8 rows[7];
};

enum button_index {
    BUTTON_DPAD_UP,
    BUTTON_DPAD_DOWN,
    BUTTON_DPAD_LEFT,
    BUTTON_DPAD_RIGHT,
    BUTTON_A,
    BUTTON_B,
    BUTTON_X,
    BUTTON_Y,
    BUTTON_L1,
    BUTTON_R1,
    BUTTON_L2,
    BUTTON_R2,
    BUTTON_SELECT,
    BUTTON_START,
    BUTTON_MENU,
#if TEST_AXES
    BUTTON_L3,
    BUTTON_R3,
#endif
    BUTTON_COUNT,
};

struct button_layout {
    int x;
    int y;
    int width;
    int height;
    const char *label;
    int round;
};

struct tester_state {
    u32 held_buttons;
    u32 seen_buttons;
    u32 held_auxiliary;
    u32 seen_auxiliary;
    u32 seen_axis_directions;
    u32 dirty;
    s32 axes[4];
    s32 axis_minimum[4];
    s32 axis_maximum[4];
    s32 axis_observed_minimum[4];
    s32 axis_observed_maximum[4];
    u32 axis_observed_valid;
    u64 input_accept_after_ns;
    u64 b_exit_deadline_ns;
    u64 reset_deadline_ns;
    u32 connections;
    char last_event[40];
    int connected;
    int input_armed;
    int discard_until_report;
    int rumble_enabled;
    int rumble_attempted;
    int rumble_failed;
    int rumble_sent;
    int effect_id;
};

_Static_assert(sizeof(struct input_id) == 8U, "input ID ABI changed");
_Static_assert(sizeof(struct input_absinfo) == 24U, "ABS info ABI changed");
_Static_assert(sizeof(struct ff_effect) == 48U, "force-feedback ABI changed");

static volatile u32 *framebuffer;
static int framebuffer_fd = -1;
static int discovered_event_index = -1;
static int discovered_volume_event_index = -1;
static int discovered_power_event_index = -1;

static const u16 button_codes[BUTTON_COUNT] = {
    BTN_DPAD_UP, BTN_DPAD_DOWN, BTN_DPAD_LEFT, BTN_DPAD_RIGHT,
    BIRD_BUTTON_A, BIRD_BUTTON_B, BIRD_BUTTON_X, BIRD_BUTTON_Y,
    BTN_TL, BTN_TR, BTN_TL2, BTN_TR2, BTN_SELECT, BTN_START, BTN_MODE,
#if TEST_AXES
    BTN_THUMBL, BTN_THUMBR,
#endif
};

static const char *const button_log_names[BUTTON_COUNT] = {
    "DPAD-UP", "DPAD-DOWN", "DPAD-LEFT", "DPAD-RIGHT",
    "A", "B", "X", "Y", "L1", "R1", "L2", "R2",
    "SELECT", "START", "MENU",
#if TEST_AXES
    "L3", "R3",
#endif
};

static const u16 auxiliary_codes[AUXILIARY_COUNT] = {
    KEY_VOLUMEDOWN, KEY_VOLUMEUP, KEY_POWER,
};

static const char *const auxiliary_log_names[AUXILIARY_COUNT] = {
    "VOLUME-DOWN", "VOLUME-UP", "POWER",
};

static const struct button_layout button_layouts[BUTTON_COUNT] = {
#ifdef BIRD_DEVICE_NO_STICKS
    {122, 234, 64, 54, "UP", 0},      {122, 354, 64, 54, "DOWN", 0},
    {54, 294, 64, 54, "LEFT", 0},    {190, 294, 64, 54, "RIGHT", 0},
    {604, 290, 60, 60, "A", 1},      {536, 358, 60, 60, "B", 1},
    {536, 222, 60, 60, "X", 1},      {468, 290, 60, 60, "Y", 1},
    {60, 72, 112, 38, "L1", 0},      {548, 72, 112, 38, "R1", 0},
    {185, 72, 112, 38, "L2", 0},     {423, 72, 112, 38, "R2", 0},
    {269, 344, 76, 34, "SELECT", 0}, {375, 344, 76, 34, "START", 0},
    {333, 251, 54, 34, "M", 0},
#else
    {105, 205, 62, 48, "UP", 0},       {105, 301, 62, 48, "DOWN", 0},
    {43, 253, 62, 48, "LEFT", 0},     {167, 253, 62, 48, "RIGHT", 0},
    {625, 253, 48, 48, "A", 1},       {577, 301, 48, 48, "B", 1},
    {529, 253, 48, 48, "X", 1},       {577, 205, 48, 48, "Y", 1},
    {20, 72, 112, 38, "L1", 0},       {588, 72, 112, 38, "R1", 0},
    {145, 72, 112, 38, "L2", 0},      {463, 72, 112, 38, "R2", 0},
    {269, 214, 76, 34, "SELECT", 0},  {375, 214, 76, 34, "START", 0},
    {333, 263, 54, 34, "M", 0},    {227, 337, 86, 32, "L3", 0},
    {407, 337, 86, 32, "R3", 0},
#endif
};

static const struct button_layout auxiliary_layouts[AUXILIARY_COUNT] = {
    {228, 128, 76, 34, "VOL-", 0},
    {416, 128, 76, 34, "VOL+", 0},
    {322, 128, 76, 34, "POWER", 0},
};

/* Five-wide uppercase font; the tester uses no runtime font service. */
static const struct glyph font[] = {
    {' ', {0, 0, 0, 0, 0, 0, 0}},       {'+', {0, 4, 4, 31, 4, 4, 0}},
    {'%', {17, 18, 4, 8, 19, 17, 0}},
    {'-', {0, 0, 0, 31, 0, 0, 0}},      {'.', {0, 0, 0, 0, 0, 0, 4}},
    {'/', {1, 2, 4, 8, 16, 0, 0}},      {':', {0, 4, 0, 0, 4, 0, 0}},
    {'0', {14, 17, 19, 21, 25, 17, 14}}, {'1', {4, 12, 4, 4, 4, 4, 14}},
    {'2', {14, 17, 1, 2, 4, 8, 31}},    {'3', {30, 1, 1, 14, 1, 1, 30}},
    {'4', {2, 6, 10, 18, 31, 2, 2}},    {'5', {31, 16, 16, 30, 1, 1, 30}},
    {'6', {14, 16, 16, 30, 17, 17, 14}}, {'7', {31, 1, 2, 4, 8, 8, 8}},
    {'8', {14, 17, 17, 14, 17, 17, 14}}, {'9', {14, 17, 17, 15, 1, 1, 14}},
    {'A', {14, 17, 17, 31, 17, 17, 17}}, {'B', {30, 17, 17, 30, 17, 17, 30}},
    {'C', {14, 17, 16, 16, 16, 17, 14}}, {'D', {30, 17, 17, 17, 17, 17, 30}},
    {'E', {31, 16, 16, 30, 16, 16, 31}}, {'F', {31, 16, 16, 30, 16, 16, 16}},
    {'G', {14, 17, 16, 23, 17, 17, 15}}, {'H', {17, 17, 17, 31, 17, 17, 17}},
    {'I', {14, 4, 4, 4, 4, 4, 14}},     {'J', {7, 2, 2, 2, 2, 18, 12}},
    {'K', {17, 18, 20, 24, 20, 18, 17}}, {'L', {16, 16, 16, 16, 16, 16, 31}},
    {'M', {17, 27, 21, 21, 17, 17, 17}}, {'N', {17, 25, 21, 19, 17, 17, 17}},
    {'O', {14, 17, 17, 17, 17, 17, 14}}, {'P', {30, 17, 17, 30, 16, 16, 16}},
    {'Q', {14, 17, 17, 17, 21, 18, 13}}, {'R', {30, 17, 17, 30, 20, 18, 17}},
    {'S', {15, 16, 16, 14, 1, 1, 30}},  {'T', {31, 4, 4, 4, 4, 4, 4}},
    {'U', {17, 17, 17, 17, 17, 17, 14}}, {'V', {17, 17, 17, 17, 17, 10, 4}},
    {'W', {17, 17, 17, 21, 21, 21, 10}}, {'X', {17, 17, 10, 4, 10, 17, 17}},
    {'Y', {17, 17, 10, 4, 4, 4, 4}},    {'Z', {31, 1, 2, 4, 8, 16, 31}},
};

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

static long sys_clock_gettime(struct timespec *value) {
    return syscall6(113, CLOCK_BOOTTIME, (long)value, 0, 0, 0, 0);
}

static void *sys_mmap(int fd, u64 length) {
    return (void *)syscall6(222, 0, (long)length, PROT_READ | PROT_WRITE,
                            MAP_SHARED, fd, 0);
}

static long sys_munmap(void *address, u64 length) {
    return syscall6(215, (long)address, (long)length, 0, 0, 0, 0);
}

__attribute__((noreturn)) static void sys_exit(int status) {
    syscall6(93, status, 0, 0, 0, 0, 0);
    __builtin_unreachable();
}

static u64 monotonic_ns(void) {
    struct timespec now;
    if (sys_clock_gettime(&now) < 0) return 0U;
    return (u64)now.sec * 1000000000UL + (u64)now.nsec;
}

static int strings_equal(const char *left, const char *right) {
    while (*left && *left == *right) {
        left++;
        right++;
    }
    return *left == *right;
}

static int string_length(const char *text) {
    int length = 0;
    while (text[length]) length++;
    return length;
}

static int input_words_equal(const u64 *left, const u64 *right, u32 count) {
    u32 index;
    for (index = 0U; index < count; index++)
        if (left[index] != right[index]) return 0;
    return 1;
}

static void event_path(char *path, int event_index) {
    static const char prefix[] = "/dev/input/event";
    int position = 0;
    int divisor = 1;
    int value = event_index;
    while (prefix[position]) {
        path[position] = prefix[position];
        position++;
    }
    while (value >= divisor * 10) divisor *= 10;
    do {
        path[position++] = (char)('0' + value / divisor);
        value %= divisor;
        divisor /= 10;
    } while (divisor);
    path[position] = '\0';
}

static int h700_input_contract_matches(int fd) {
    static const u64 expected_key[BIRD_DEVICE_INPUT_KEY_BITMAP_WORD_COUNT] =
        BIRD_DEVICE_INPUT_KEY_BITMAP_WORDS;
    static const u64 expected_ff[BIRD_DEVICE_INPUT_FF_BITMAP_WORD_COUNT] =
        BIRD_DEVICE_INPUT_FF_BITMAP_WORDS;
    struct input_id id;
    char name[128];
    u64 event_bits = 0U;
    u64 key_bits[BIRD_DEVICE_INPUT_KEY_BITMAP_WORD_COUNT] = {0U};
    u64 absolute_bits = 0U;
    u64 force_feedback_bits[BIRD_DEVICE_INPUT_FF_BITMAP_WORD_COUNT] = {0U};

    name[0] = '\0';
    if (sys_ioctl(fd, EVIOCGNAME_128, name) < 0 ||
        sys_ioctl(fd, EVIOCGID, &id) < 0 ||
        sys_ioctl(fd, EVIOCGBIT_EV, &event_bits) < 0 ||
        sys_ioctl(fd, EVIOCGBIT_KEY, key_bits) < 0 ||
        sys_ioctl(fd, EVIOCGBIT_ABS, &absolute_bits) < 0 ||
        sys_ioctl(fd, EVIOCGBIT_FF, force_feedback_bits) < 0)
        return 0;
    name[sizeof(name) - 1U] = '\0';
    return strings_equal(name, BIRD_DEVICE_INPUT_NAME) &&
           id.bus == BIRD_DEVICE_INPUT_BUS &&
           id.vendor == BIRD_DEVICE_INPUT_VENDOR &&
           id.product == BIRD_DEVICE_INPUT_PRODUCT &&
           id.version == BIRD_DEVICE_INPUT_VERSION &&
           event_bits == BIRD_DEVICE_INPUT_EV_BITMAP &&
           input_words_equal(key_bits, expected_key,
                             BIRD_DEVICE_INPUT_KEY_BITMAP_WORD_COUNT) &&
           absolute_bits == BIRD_DEVICE_INPUT_ABS_BITMAP &&
           input_words_equal(force_feedback_bits, expected_ff,
                             BIRD_DEVICE_INPUT_FF_BITMAP_WORD_COUNT);
}

static int try_input_event(int index) {
    char path[32];
    long fd;
    event_path(path, index);
    fd = sys_open(path, O_RDWR | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) fd = sys_open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return -1;
    if (!h700_input_contract_matches((int)fd)) {
        sys_close((int)fd);
        return -1;
    }
    return (int)fd;
}

static int discover_input(void) {
    int preferred = (int)BIRD_DEVICE_INPUT_PREFERRED_EVENT;
    int index;
    int fd = try_input_event(preferred);
    if (fd >= 0) {
        discovered_event_index = preferred;
        return fd;
    }
    for (index = 0; index < INPUT_SCAN_COUNT; index++) {
        if (index == preferred) continue;
        fd = try_input_event(index);
        if (fd >= 0) {
            discovered_event_index = index;
            return fd;
        }
    }
    return -1;
}

static int auxiliary_contract_matches(int fd, const char *expected_name,
                                      u16 first_code, u16 second_code) {
    char name[128];
    u64 key_bits[12] = {0U};
    name[0] = '\0';
    if (sys_ioctl(fd, EVIOCGNAME_128, name) < 0 ||
        sys_ioctl(fd, EVIOCGBIT_KEY, key_bits) < 0)
        return 0;
    name[sizeof(name) - 1U] = '\0';
    return strings_equal(name, expected_name) &&
           (key_bits[first_code / 64U] & (1UL << (first_code % 64U))) &&
           (!second_code ||
            (key_bits[second_code / 64U] & (1UL << (second_code % 64U))));
}

static int discover_auxiliary(const char *name, u16 first_code,
                              u16 second_code, int *event_index) {
    int index;
    for (index = 0; index < INPUT_SCAN_COUNT; index++) {
        char path[32];
        long fd;
        event_path(path, index);
        fd = sys_open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
        if (fd < 0) continue;
        if (auxiliary_contract_matches((int)fd, name, first_code,
                                       second_code)) {
            *event_index = index;
            return (int)fd;
        }
        sys_close((int)fd);
    }
    return -1;
}

static int set_auxiliary_exclusive(int fd, int exclusive) {
    int value = exclusive;
    return sys_ioctl(fd, EVIOCGRAB, &value) >= 0;
}

static int read_rumble_enabled(void) {
    char value[8];
    long fd = sys_open(BIRD_DEVICE_RUMBLE_ENABLE_PATH, O_RDONLY | O_CLOEXEC);
    long bytes;
    if (fd < 0) return 0;
    bytes = sys_read((int)fd, value, sizeof(value));
    sys_close((int)fd);
    return bytes > 0 && value[0] == '1';
}

static int button_index_for_code(u16 code) {
    int index;
    for (index = 0; index < BUTTON_COUNT; index++)
        if (button_codes[index] == code) return index;
    return -1;
}

static int axis_index_for_code(u16 code) {
    if (code == ABS_X) return 0;
    if (code == ABS_Y) return 1;
    if (code == ABS_RX) return 2;
    if (code == ABS_RY) return 3;
    return -1;
}

static int decimal_text(char *out, s32 value);

static void live_event_parts(struct tester_state *state, const char *prefix,
                             const char *name, const char *suffix) {
    int length = 0;
    while (*prefix && length < (int)sizeof(state->last_event) - 1)
        state->last_event[length++] = *prefix++;
    while (*name && length < (int)sizeof(state->last_event) - 1)
        state->last_event[length++] = *name++;
    while (*suffix && length < (int)sizeof(state->last_event) - 1)
        state->last_event[length++] = *suffix++;
    state->last_event[length] = '\0';
    state->dirty |= DIRTY_EVENT;
}

static void live_axis_event(struct tester_state *state, int axis, s32 value) {
    static const char *const names[4] = {"LX", "LY", "RX", "RY"};
    char number[16];
    int length;
    int index = 0;
    (void)decimal_text(number, value);
    live_event_parts(state, "ABS ", names[axis], " ");
    length = string_length(state->last_event);
    while (number[index] && length < (int)sizeof(state->last_event) - 1)
        state->last_event[length++] = number[index++];
    state->last_event[length] = '\0';
}

static u32 axis_direction_bits(const struct tester_state *state, int axis,
                               s32 value) {
    s64 center = ((s64)state->axis_minimum[axis] +
                  (s64)state->axis_maximum[axis]) / 2;
    s64 negative_span = center - (s64)state->axis_minimum[axis];
    s64 positive_span = (s64)state->axis_maximum[axis] - center;
    s64 delta = (s64)value - center;
    u32 bits = 0U;
    if (negative_span > 0 && -delta * 5 >= negative_span * 3)
        bits |= 1U << (axis * 2);
    if (positive_span > 0 && delta * 5 >= positive_span * 3)
        bits |= 1U << (axis * 2 + 1);
    return bits;
}

static int update_axis(struct tester_state *state, int axis, s32 value) {
    u32 old_seen = state->seen_axis_directions;
    if (state->axes[axis] == value &&
        !(axis_direction_bits(state, axis, value) & ~old_seen))
        return 0;
    state->axes[axis] = value;
    if (!(state->axis_observed_valid & (1U << axis)) ||
        value < state->axis_observed_minimum[axis])
        state->axis_observed_minimum[axis] = value;
    if (!(state->axis_observed_valid & (1U << axis)) ||
        value > state->axis_observed_maximum[axis])
        state->axis_observed_maximum[axis] = value;
    state->axis_observed_valid |= 1U << axis;
    state->seen_axis_directions |= axis_direction_bits(state, axis, value);
    live_axis_event(state, axis, value);
    state->dirty |= axis < 2 ? DIRTY_AXIS_LEFT : DIRTY_AXIS_RIGHT;
    if (state->seen_axis_directions != old_seen) state->dirty |= DIRTY_STATUS;
    return 1;
}

static int update_button(struct tester_state *state, int index, int pressed,
                         u64 now_ns) {
    const u32 reset_mask = (1U << BUTTON_L1) | (1U << BUTTON_R1);
    const u32 exit_mask = (1U << BUTTON_SELECT) | (1U << BUTTON_START);
    u32 bit = 1U << index;
    u32 old_held = state->held_buttons;
    u32 old_seen = state->seen_buttons;
    if (pressed) {
        state->held_buttons |= bit;
        state->seen_buttons |= bit;
    } else {
        state->held_buttons &= ~bit;
    }
    /* B held, or the two that leave a game. */
    if ((state->held_buttons & 1U << BUTTON_B) || (state->held_buttons & exit_mask) == exit_mask) {
        if (!state->b_exit_deadline_ns) state->b_exit_deadline_ns = now_ns + EXIT_HOLD_NS;
    } else {
        state->b_exit_deadline_ns = 0U;
    }
    if ((state->held_buttons & reset_mask) == reset_mask) {
        if ((old_held & reset_mask) != reset_mask)
            state->reset_deadline_ns = now_ns + RESET_HOLD_NS;
    } else {
        state->reset_deadline_ns = 0U;
    }
    if (state->held_buttons != old_held || state->seen_buttons != old_seen) {
        const char *name = button_log_names[index];
#ifdef BIRD_DEVICE_MENU_M
        if (index == BUTTON_MENU) name = "M";
#endif
        live_event_parts(state, "KEY ", name,
                         pressed ? " DOWN" : " UP");
        state->dirty |= bit;
        if (state->seen_buttons != old_seen) state->dirty |= DIRTY_STATUS;
        return 1;
    }
    return 0;
}

static int update_auxiliary(struct tester_state *state, int index,
                            int pressed) {
    u32 bit = 1U << index;
    u32 old_held = state->held_auxiliary;
    u32 old_seen = state->seen_auxiliary;
    if (pressed) {
        state->held_auxiliary |= bit;
        state->seen_auxiliary |= bit;
    } else {
        state->held_auxiliary &= ~bit;
    }
    if (state->held_auxiliary == old_held &&
        state->seen_auxiliary == old_seen)
        return 0;
    live_event_parts(state, "KEY ", auxiliary_log_names[index],
                     pressed ? " DOWN" : " UP");
    state->dirty |= DIRTY_AUXILIARY(index);
    if (state->seen_auxiliary != old_seen) state->dirty |= DIRTY_STATUS;
    return 1;
}

static int handle_event(struct tester_state *state,
                        const struct input_event *event, u64 now_ns) {
    int index;
    if (state->discard_until_report) {
        if (event->type == EV_SYN && event->code == SYN_REPORT) {
            state->discard_until_report = 0;
            return HANDLE_RESYNC;
        }
        return HANDLE_NONE;
    }
    if (event->type == EV_SYN && event->code == SYN_DROPPED) {
        state->discard_until_report = 1;
        return HANDLE_NONE;
    }
    if (!state->input_armed) return HANDLE_NONE;
    if (event->type == EV_KEY) {
        index = button_index_for_code(event->code);
        if (index >= 0 && update_button(state, index, event->value != 0, now_ns))
            return HANDLE_CHANGED;
    } else if (TEST_AXES && event->type == EV_ABS) {
        index = axis_index_for_code(event->code);
        if (index >= 0 && update_axis(state, index, event->value))
            return HANDLE_CHANGED;
    }
    return HANDLE_NONE;
}

static int key_bit_set(const u64 *bits, u16 code) {
    return (bits[code / 64U] & (1UL << (code % 64U))) != 0U;
}

static u64 abs_request_for_axis(int axis) {
    if (axis == 0) return EVIOCGABS_X;
    if (axis == 1) return EVIOCGABS_Y;
    if (axis == 2) return EVIOCGABS_RX;
    return EVIOCGABS_RY;
}

static int resync_input(int fd, struct tester_state *state, u64 now_ns) {
    u64 keys[12] = {0U};
    int index;
    if (sys_ioctl(fd, EVIOCGKEY_768, keys) < 0) return 0;
    if (state->input_armed) {
        for (index = 0; index < BUTTON_COUNT; index++)
            (void)update_button(state, index,
                                key_bit_set(keys, button_codes[index]), now_ns);
    }
    for (index = 0; index < TEST_AXES; index++) {
        struct input_absinfo info;
        if (sys_ioctl(fd, abs_request_for_axis(index), &info) < 0) return 0;
        state->axis_minimum[index] = info.minimum;
        state->axis_maximum[index] = info.maximum;
        if (state->input_armed)
            (void)update_axis(state, index, info.value);
        else
            state->axes[index] = info.value;
    }
    return 1;
}

static int resync_auxiliary(int fd, struct tester_state *state, int first,
                            int count) {
    u64 keys[12] = {0U};
    int index;
    if (sys_ioctl(fd, EVIOCGKEY_768, keys) < 0) return 0;
    if (state->input_armed) {
        for (index = first; index < first + count; index++)
            (void)update_auxiliary(state, index,
                                   key_bit_set(keys, auxiliary_codes[index]));
    }
    return 1;
}

static void begin_input_guard(struct tester_state *state, u64 now_ns) {
    int index;
    state->held_buttons = 0U;
    state->seen_buttons = 0U;
    state->held_auxiliary = 0U;
    state->seen_auxiliary = 0U;
    state->seen_axis_directions = 0U;
    state->axis_observed_valid = 0U;
    for (index = 0; index < TEST_AXES; index++) {
        state->axis_observed_minimum[index] = 0;
        state->axis_observed_maximum[index] = 0;
    }
    state->input_accept_after_ns = now_ns + INPUT_ACCEPT_DELAY_NS;
    state->b_exit_deadline_ns = 0U;
    state->reset_deadline_ns = 0U;
    state->last_event[0] = '\0';
    state->input_armed = 0;
    state->discard_until_report = 0;
    state->rumble_attempted = 0;
    state->rumble_failed = 0;
    state->rumble_sent = 0;
    state->dirty |= DIRTY_ALL;
}

static int arm_input_if_ready(struct tester_state *state, u64 now_ns) {
    if (state->input_armed || now_ns < state->input_accept_after_ns) return 0;
    state->input_armed = 1;
    state->dirty |= DIRTY_STATUS | DIRTY_EVENT;
    return 1;
}

static void clear_live_state(struct tester_state *state) {
    state->held_buttons = 0U;
    state->b_exit_deadline_ns = 0U;
    state->connected = 0;
    state->discard_until_report = 0;
    state->effect_id = -1;
    state->dirty |= DIRTY_ALL;
}

static int exit_hold_complete(const struct tester_state *state, u64 now_ns) {
    return state->b_exit_deadline_ns != 0U &&
           now_ns >= state->b_exit_deadline_ns;
}

static int reset_hold_complete(const struct tester_state *state, u64 now_ns) {
    return state->reset_deadline_ns != 0U &&
           now_ns >= state->reset_deadline_ns;
}

static void erase_rumble(int fd, struct tester_state *state);

static int upload_rumble(int fd, struct tester_state *state) {
    struct ff_effect effect = {0};
    struct input_event play = {0};
    state->rumble_attempted = 1;
    if (!state->rumble_enabled) {
        state->rumble_failed = 1;
        state->dirty |= DIRTY_STATUS;
        return 0;
    }
    if (state->effect_id >= 0) {
        play.type = EV_FF;
        play.code = (u16)state->effect_id;
        play.value = 1;
        if (sys_write(fd, &play, sizeof(play)) == (long)sizeof(play)) {
            live_event_parts(state, "FF ", "RUMBLE", "");
            state->rumble_failed = 0;
            state->rumble_sent = 1;
            state->dirty |= DIRTY_STATUS;
            return 1;
        }
        state->rumble_failed = 1;
        state->dirty |= DIRTY_STATUS;
        return 0;
    }
    effect.type = FF_RUMBLE;
    effect.id = -1;
    effect.replay.length = RUMBLE_LENGTH_MS;
    effect.data.rumble.strong_magnitude = 0xc000U;
    effect.data.rumble.weak_magnitude = 0x6000U;
    if (sys_ioctl(fd, EVIOCSFF, &effect) < 0 || effect.id < 0) {
        state->rumble_failed = 1;
        state->dirty |= DIRTY_STATUS;
        return 0;
    }
    play.type = EV_FF;
    play.code = (u16)effect.id;
    play.value = 1;
    if (sys_write(fd, &play, sizeof(play)) != (long)sizeof(play)) {
        int id = effect.id;
        (void)sys_ioctl(fd, EVIOCRMFF, &id);
        state->rumble_failed = 1;
        state->dirty |= DIRTY_STATUS;
        return 0;
    }
    state->effect_id = effect.id;
    live_event_parts(state, "FF ", "RUMBLE", "");
    state->rumble_failed = 0;
    if (!state->rumble_sent) {
        state->rumble_sent = 1;
        state->dirty |= DIRTY_STATUS;
    }
    return 1;
}

static void erase_rumble(int fd, struct tester_state *state) {
    if (fd >= 0 && state->effect_id >= 0) {
        struct input_event stop = {0};
        int id = state->effect_id;
        stop.type = EV_FF;
        stop.code = (u16)id;
        stop.value = 0;
        (void)sys_write(fd, &stop, sizeof(stop));
        (void)sys_ioctl(fd, EVIOCRMFF, &id);
    }
    state->effect_id = -1;
}

static int tested_count(const struct tester_state *state);

static int buffer_text(char *buffer, int length, int limit, const char *text) {
    while (*text && length < limit) buffer[length++] = *text++;
    return length;
}

static int buffer_number(char *buffer, int length, int limit, s32 value) {
    char number[16];
    int index;
    int count = decimal_text(number, value);
    for (index = 0; index < count && length < limit; index++)
        buffer[length++] = number[index];
    return length;
}

static void write_log_snapshot(const struct tester_state *state,
                               const char *phase, int truncate) {
    char buffer[2048];
    int length = 0;
    int index;
    long fd;
    length = buffer_text(buffer, length, sizeof(buffer),
                         "schema\tbird-input-test-v1\nphase\t");
    length = buffer_text(buffer, length, sizeof(buffer), phase);
    length = buffer_text(buffer, length, sizeof(buffer),
                         "\ncontract\texact-h700-gamepad\nevent\t/dev/input/event");
    length = buffer_number(buffer, length, sizeof(buffer),
                           discovered_event_index);
    length = buffer_text(buffer, length, sizeof(buffer),
                         "\nvolume-event\t/dev/input/event");
    length = buffer_number(buffer, length, sizeof(buffer),
                           discovered_volume_event_index);
    length = buffer_text(buffer, length, sizeof(buffer),
                         "\npower-event\t/dev/input/event");
    length = buffer_number(buffer, length, sizeof(buffer),
                           discovered_power_event_index);
    length = buffer_text(buffer, length, sizeof(buffer), "\nconnections\t");
    length = buffer_number(buffer, length, sizeof(buffer),
                           (s32)state->connections);
    length = buffer_text(buffer, length, sizeof(buffer), "\n");
    for (index = 0; index < BUTTON_COUNT; index++) {
        length = buffer_text(buffer, length, sizeof(buffer), "button\t");
        length = buffer_text(buffer, length, sizeof(buffer),
                             button_log_names[index]);
        length = buffer_text(buffer, length, sizeof(buffer), "\t");
        length = buffer_number(buffer, length, sizeof(buffer),
                               (state->seen_buttons & (1U << index)) ? 1 : 0);
        length = buffer_text(buffer, length, sizeof(buffer), "\n");
    }
    for (index = 0; index < AUXILIARY_COUNT; index++) {
        length = buffer_text(buffer, length, sizeof(buffer), "auxiliary\t");
        length = buffer_text(buffer, length, sizeof(buffer),
                             auxiliary_log_names[index]);
        length = buffer_text(buffer, length, sizeof(buffer), "\t");
        length = buffer_number(buffer, length, sizeof(buffer),
                               (state->seen_auxiliary & (1U << index)) ? 1 : 0);
        length = buffer_text(buffer, length, sizeof(buffer), "\n");
    }
    for (index = 0; index < TEST_AXES; index++) {
        static const char *const axis_names[4] = {"LX", "LY", "RX", "RY"};
        length = buffer_text(buffer, length, sizeof(buffer), "axis\t");
        length = buffer_text(buffer, length, sizeof(buffer), axis_names[index]);
        length = buffer_text(buffer, length, sizeof(buffer), "\t");
        length = buffer_number(buffer, length, sizeof(buffer),
                               state->axis_observed_minimum[index]);
        length = buffer_text(buffer, length, sizeof(buffer), "\t");
        length = buffer_number(buffer, length, sizeof(buffer),
                               state->axis_observed_maximum[index]);
        length = buffer_text(buffer, length, sizeof(buffer), "\n");
    }
    length = buffer_text(buffer, length, sizeof(buffer), "rumble-enabled\t");
    length = buffer_number(buffer, length, sizeof(buffer), state->rumble_enabled);
    length = buffer_text(buffer, length, sizeof(buffer), "\nrumble-sent\t");
    length = buffer_number(buffer, length, sizeof(buffer), state->rumble_sent);
    length = buffer_text(buffer, length, sizeof(buffer), "\nrumble-failed\t");
    length = buffer_number(buffer, length, sizeof(buffer), state->rumble_failed);
    length = buffer_text(buffer, length, sizeof(buffer), "\ntested\t");
    length = buffer_number(buffer, length, sizeof(buffer), tested_count(state));
    length = buffer_text(buffer, length, sizeof(buffer), TEST_FRACTION "\n");
    /* Keep the opening diagnostic durable, but never put a storage flush on
     * the normal app-to-menu return path. */
    fd = sys_open_mode(LOG_PATH,
                       O_WRONLY | O_CREAT |
                           (truncate ? O_TRUNC | O_DSYNC : O_APPEND), 0644);
    if (fd >= 0) {
        int offset = 0;
        while (offset < length) {
            long written = sys_write((int)fd, buffer + offset,
                                     (u64)(length - offset));
            if (written <= 0) break;
            offset += (int)written;
        }
        sys_close((int)fd);
    }
}

static void pixel(int x, int y, u32 color) {
    x -= LAYOUT_SIDE;
    if ((u32)x >= BIRD_DEVICE_FB_WIDTH || (u32)y >= BIRD_DEVICE_FB_HEIGHT)
        return;
    framebuffer[(u32)y * (BIRD_DEVICE_FB_STRIDE / 4U) + (u32)x] = color;
}

static void rectangle(int x, int y, int width, int height, u32 color) {
#if BIRD_DEVICE_FB_WIDTH < LAYOUT_W
    /* Clip the 720-wide drawing once. In particular a screen clear
     * should visit just the visible part of each row. */
    s64 left = (s64)x - LAYOUT_SIDE, right = left + width;
    s64 top = y, bottom = top + height;
    if (left < 0) left = 0;
    if (top < 0) top = 0;
    if (right > BIRD_DEVICE_FB_WIDTH) right = BIRD_DEVICE_FB_WIDTH;
    if (bottom > BIRD_DEVICE_FB_HEIGHT) bottom = BIRD_DEVICE_FB_HEIGHT;
    if (left >= right) return;
    for (s64 yy = top; yy < bottom; yy++) {
        volatile u32 *row = framebuffer + yy * (BIRD_DEVICE_FB_STRIDE / 4U);
        for (s64 xx = left; xx < right; xx++) row[xx] = color;
    }
#else
    int xx;
    int yy;
    for (yy = y; yy < y + height; yy++)
        for (xx = x; xx < x + width; xx++) pixel(xx, yy, color);
#endif
}

static void circle(int center_x, int center_y, int radius, u32 color,
                   int filled) {
    int x;
    int y;
    int outer = radius * radius;
    int inner = (radius - 3) * (radius - 3);
    for (y = -radius; y <= radius; y++) {
        for (x = -radius; x <= radius; x++) {
            int distance = x * x + y * y;
            if (distance <= outer && (filled || distance >= inner))
                pixel(center_x + x, center_y + y, color);
        }
    }
}

static const struct glyph *find_glyph(char c) {
    u32 index;
    for (index = 0U; index < sizeof(font) / sizeof(font[0]); index++)
        if (font[index].c == c) return &font[index];
    return &font[0];
}

static void draw_character(int x, int y, char c, int scale, u32 color) {
    const struct glyph *glyph = find_glyph(c);
    int row;
    int column;
    for (row = 0; row < 7; row++)
        for (column = 0; column < 5; column++)
            if (glyph->rows[row] & (1U << (4 - column)))
                rectangle(x + column * scale, y + row * scale,
                          scale, scale, color);
}

#include "bird-label.h"
#include "bird-words.h"

static void draw_text(int x, int y, const char *text, int scale, u32 color) {
    /* This face has plain capitals only, so a translation uses the label face. */
    if (words_of(text) != text) {
        label_text(x, y, text, scale, color);
        return;
    }
    while (*text) {
        draw_character(x, y, *text++, scale, color);
        x += 6 * scale;
    }
}

static int decimal_text(char *out, s32 value) {
    char reverse[16];
    u32 magnitude;
    int count = 0;
    int length = 0;
    if (value < 0) {
        out[length++] = '-';
        magnitude = (u32)(-(s64)value);
    } else {
        magnitude = (u32)value;
    }
    do {
        reverse[count++] = (char)('0' + magnitude % 10U);
        magnitude /= 10U;
    } while (magnitude);
    while (count) out[length++] = reverse[--count];
    out[length] = '\0';
    return length;
}

static int tested_count(const struct tester_state *state) {
    u32 value;
    int count = 0;
    value = state->seen_buttons;
    while (value) {
        count += (int)(value & 1U);
        value >>= 1;
    }
    value = TEST_AXES ? state->seen_axis_directions : 0;
    while (value) {
        count += (int)(value & 1U);
        value >>= 1;
    }
    value = state->seen_auxiliary;
    while (value) {
        count += (int)(value & 1U);
        value >>= 1;
    }
    if (state->rumble_sent) count++;
    return count;
}

static void render_control(const struct button_layout *layout, int held,
                           int seen) {
    u32 color = held ? COLOR_ACTIVE : (seen ? COLOR_TESTED : COLOR_UNTESTED);
    int length = string_length(layout->label);
    int scale = 2;
    int text_width = (6 * length - 1) * scale;
    rectangle(layout->x - 4, layout->y - 4,
              layout->width + 8, layout->height + 8, COLOR_BACKGROUND);
    if (layout->round) {
        circle(layout->x + layout->width / 2,
               layout->y + layout->height / 2,
               layout->width / 2, color, 1);
    } else {
        rectangle(layout->x, layout->y, layout->width, layout->height, color);
    }
    draw_text(layout->x + (layout->width - text_width) / 2,
              layout->y + (layout->height - 7 * scale) / 2,
              layout->label, scale, held ? COLOR_BACKGROUND : COLOR_TEXT);
}

static void render_button(const struct tester_state *state, int index) {
    u32 bit = 1U << index;
    render_control(&button_layouts[index],
                   (state->held_buttons & bit) != 0U,
                   (state->seen_buttons & bit) != 0U);
}

static void render_auxiliary(const struct tester_state *state, int index) {
    u32 bit = 1U << index;
    render_control(&auxiliary_layouts[index],
                   (state->held_auxiliary & bit) != 0U,
                   (state->seen_auxiliary & bit) != 0U);
}

static int axis_pixel(const struct tester_state *state, int axis) {
    s64 center = ((s64)state->axis_minimum[axis] +
                  (s64)state->axis_maximum[axis]) / 2;
    s64 delta = (s64)state->axes[axis] - center;
    s64 span = delta < 0 ? center - state->axis_minimum[axis]
                         : state->axis_maximum[axis] - center;
    s64 result;
    if (span <= 0) return 0;
    result = delta * 27 / span;
    if (result < -27) result = -27;
    if (result > 27) result = 27;
    return (int)result;
}

static void render_axis_history(const struct tester_state *state, int axis,
                                int center_x, int center_y) {
    int x;
    int y;
    int outer = 34 * 34;
    int inner = 31 * 31;
    for (y = -34; y <= 34; y++) {
        for (x = -34; x <= 34; x++) {
            int distance = x * x + y * y;
            int bit;
            u32 color;
            if (distance > outer || distance < inner) continue;
            if (x * x >= y * y)
                bit = axis * 2 + (x >= 0 ? 1 : 0);
            else
                bit = (axis + 1) * 2 + (y >= 0 ? 1 : 0);
            color = (state->seen_axis_directions & (1U << bit))
                        ? COLOR_ACTIVE : COLOR_UNTESTED;
            pixel(center_x + x, center_y + y, color);
        }
    }
}

static void render_axis_pair(const struct tester_state *state, int right) {
    char values[32];
    int axis = right ? 2 : 0;
    int center_x = right ? 450 : 270;
    int center_y = 411;
    int dot_x = center_x + axis_pixel(state, axis);
    int dot_y = center_y + axis_pixel(state, axis + 1);
    int length = 0;
    rectangle(center_x - 36, center_y - 36, 73, 73, COLOR_BACKGROUND);
    render_axis_history(state, axis, center_x, center_y);
    rectangle(center_x - 31, center_y, 63, 1, COLOR_MUTED);
    rectangle(center_x, center_y - 31, 1, 63, COLOR_MUTED);
    circle(dot_x, dot_y, 6, COLOR_ACTIVE, 1);
    length = buffer_text(values, length, sizeof(values), right ? "R " : "L ");
    length = buffer_number(values, length, sizeof(values), state->axes[axis]);
    length = buffer_text(values, length, sizeof(values), "/");
    length = buffer_number(values, length, sizeof(values), state->axes[axis + 1]);
    values[length] = '\0';
    rectangle(center_x - 84, 451, 168, 18, COLOR_BACKGROUND);
    draw_text(center_x - (6 * length - 1), 453, values, 2, COLOR_TEXT);
}

/* Text stays at its native size. Leave space even for DISCONNECTED,
 * two digits in the count and RUMBLE DISABLED together. */
#ifdef BIRD_DEVICE_MENU_M
#define RUMBLE_HINT "M RUMBLE"
#else
#define RUMBLE_HINT "MENU RUMBLE"
#endif

#define STATUS_X(wide, narrow) (LAYOUT_SIDE ? LAYOUT_SIDE + (narrow) : (wide))

static void render_status(const struct tester_state *state) {
    char count_text[16];
    int count = tested_count(state);
    rectangle(0, 0, LAYOUT_W, 66, COLOR_BACKGROUND);
    draw_text(20 + LAYOUT_SIDE, 12, "INPUT TEST", 2, COLOR_TEXT);
    draw_text(STATUS_X(160, 150), 12,
              !state->connected ? "DISCONNECTED" :
              (state->input_armed ? "CONNECTED" : "GET READY"),
              2, !state->connected ? COLOR_DANGER :
                 (state->input_armed ? COLOR_TESTED : COLOR_ACTIVE));
    draw_text(STATUS_X(320, 305), 12, "TESTED", 2, COLOR_MUTED);
    (void)decimal_text(count_text, count);
    draw_text(STATUS_X(400, 385), 12, count_text, 2,
              count == TEST_TOTAL ? COLOR_TESTED : COLOR_TEXT);
    draw_text(STATUS_X(430, 410), 12, TEST_FRACTION, 2, COLOR_MUTED);
    draw_text(STATUS_X(530, 452), 12,
              state->rumble_failed ? "RUMBLE FAILED" :
              (state->rumble_sent ? "RUMBLE OK" :
               (state->rumble_enabled ? RUMBLE_HINT : "RUMBLE DISABLED")),
              2, state->rumble_failed ? COLOR_DANGER :
                 (state->rumble_sent ? COLOR_TESTED :
                 (state->rumble_enabled ? COLOR_TEXT : COLOR_DANGER)));
}

static void render_event(const struct tester_state *state) {
    rectangle(0, 38, LAYOUT_W, 27, COLOR_BACKGROUND);
    draw_text(20 + LAYOUT_SIDE, 42, "EVENT", 2, COLOR_MUTED);
    draw_text(92 + LAYOUT_SIDE, 42,
              !state->input_armed ? "INPUT PAUSED" :
              (state->last_event[0] ? state->last_event : "WAITING"),
              2, !state->input_armed ? COLOR_ACTIVE :
                 (state->last_event[0] ? COLOR_TEXT : COLOR_MUTED));
}

static void render_static(void) {
    rectangle(0, 0, LAYOUT_W,
              (int)BIRD_DEVICE_FB_HEIGHT, COLOR_BACKGROUND);
    rectangle(12, 65, 696, 53, COLOR_PANEL);
    draw_text(60, 177, "HOLD B TO EXIT", 2, COLOR_TEXT);
    draw_text(380, 177, "HOLD L1 + R1 TO RESET", 2, COLOR_TEXT);
}

static void render_all(struct tester_state *state) {
    int index;
    render_static();
    render_status(state);
    render_event(state);
    for (index = 0; index < BUTTON_COUNT; index++) render_button(state, index);
    for (index = 0; index < AUXILIARY_COUNT; index++)
        render_auxiliary(state, index);
    if (TEST_AXES) {
        render_axis_pair(state, 0);
        render_axis_pair(state, 1);
    }
    state->dirty = 0U;
}

static void render_dirty(struct tester_state *state) {
    u32 dirty = state->dirty;
    int index;
    if (!dirty) return;
    if (dirty & DIRTY_STATUS) {
        render_status(state);
        render_event(state);
    } else if (dirty & DIRTY_EVENT) {
        render_event(state);
    }
    for (index = 0; index < BUTTON_COUNT; index++)
        if (dirty & (1U << index)) render_button(state, index);
    for (index = 0; index < AUXILIARY_COUNT; index++)
        if (dirty & DIRTY_AUXILIARY(index)) render_auxiliary(state, index);
    if (TEST_AXES && (dirty & DIRTY_AXIS_LEFT)) render_axis_pair(state, 0);
    if (TEST_AXES && (dirty & DIRTY_AXIS_RIGHT)) render_axis_pair(state, 1);
    state->dirty = 0U;
}

static int process_input(int fd, struct tester_state *state) {
    struct input_event events[32];
    for (;;) {
        long bytes = sys_read(fd, events, sizeof(events));
        u64 count;
        u64 index;
        if (bytes == -EINTR) continue;
        if (bytes == -EAGAIN) return 1;
        if (bytes <= 0 || (u64)bytes % sizeof(events[0])) return 0;
        count = (u64)bytes / sizeof(events[0]);
        for (index = 0U; index < count; index++) {
            int result = handle_event(state, &events[index], monotonic_ns());
            if (result == HANDLE_RESYNC) {
                if (!resync_input(fd, state, monotonic_ns())) return 0;
                render_dirty(state);
                continue;
            }
            if (state->input_armed && events[index].type == EV_KEY &&
                events[index].code == BTN_MODE && events[index].value == 1)
                (void)upload_rumble(fd, state);
            if (events[index].type == EV_SYN &&
                events[index].code == SYN_REPORT)
                render_dirty(state);
        }
    }
}

static int process_auxiliary(int fd, struct tester_state *state, int first,
                             int count) {
    struct input_event events[16];
    for (;;) {
        long bytes = sys_read(fd, events, sizeof(events));
        u64 event_count;
        u64 event_index;
        if (bytes == -EINTR) continue;
        if (bytes == -EAGAIN) return 1;
        if (bytes <= 0 || (u64)bytes % sizeof(events[0])) return 0;
        event_count = (u64)bytes / sizeof(events[0]);
        for (event_index = 0U; event_index < event_count; event_index++) {
            int index;
            if (state->input_armed && events[event_index].type == EV_KEY) {
                for (index = first; index < first + count; index++) {
                    if (events[event_index].code == auxiliary_codes[index]) {
                        (void)update_auxiliary(state, index,
                                               events[event_index].value != 0);
                        break;
                    }
                }
            }
            if (events[event_index].type == EV_SYN &&
                events[event_index].code == SYN_REPORT)
                render_dirty(state);
        }
    }
}

static int read_battery_settings(struct battery_settings *settings) {
    u8 record[5];
    long fd = sys_open(BATTERY_NATIVE_READY, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    long count;
    if (fd == -ENOENT)
        fd = sys_open(BATTERY_POLICY_READY, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return 0;
    sys_close((int)fd);
    fd = sys_open(BATTERY_POLICY_PATH, O_RDONLY | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
    if (fd == -ENOENT) {
        settings->limit = 80U;
        settings->passthrough = 0U;
        return 1;
    }
    if (fd < 0) return 0;
    count = sys_read((int)fd, record, sizeof(record));
    sys_close((int)fd);
    return decode_battery_settings(settings, record, count);
}

static void edit_battery_settings(struct battery_settings *settings,
                                  int row, int direction) {
    if (row == 0) {
        int next = settings->limit + 5 * direction;
        settings->limit = (u8)(next > 100 ? 50 : (next < 50 ? 100 : next));
    } else {
        settings->passthrough ^= 1U;
    }
}

static int save_battery_settings(const struct battery_settings *settings) {
    const u8 record[] = {'B', '1', settings->limit, settings->passthrough};
    long fd = sys_open_mode(BATTERY_POLICY_TEMP,
                            O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC | O_DSYNC | O_NOFOLLOW, 0600);
    long count;
    long closed;
    if (fd < 0) return 0;
    do {
        count = sys_write((int)fd, record, sizeof(record));
    } while (count == -EINTR);
    closed = sys_close((int)fd);
    if (count == sizeof(record) && closed == 0 &&
        syscall6(38, AT_FDCWD, (long)BATTERY_POLICY_TEMP,
                 AT_FDCWD, (long)BATTERY_POLICY_PATH, 0, 0) == 0)
        return 1;
    (void)syscall6(35, AT_FDCWD, (long)BATTERY_POLICY_TEMP, 0, 0, 0, 0);
    return 0;
}

/* Tools > Problem report could not write its file (docs/CRASH_LOG.md#problem-report).
 * One that is saved is a --notice from supervisor.sh. */
static void draw_report_result(void) {
    const u32 panel = 0x00240a12U;
    const u32 paper = 0x00efe2d9U;
    rectangle(0, 0, LAYOUT_W, BIRD_DEVICE_FB_HEIGHT, 0x000a0e14U);
    rectangle(88, 54, 544, 52, paper);
    draw_text(108, 70, "SYSTEM / PROBLEM REPORT", 3, panel);
    rectangle(88, 130, 544, 176, panel);
    draw_text(108, 150, "REPORT NOT SAVED", 3, paper);
    draw_text(108, 196, "COULDN'T WRITE TO THE CARD", 2, paper);
    draw_text(108, 226, "CHECK THAT BIRD-DATA HAS FREE SPACE", 2, paper);
    draw_text(108, 405, "A OR B BACK", 2, paper);
#ifndef BIRD_HOST_TEST
    __asm__ volatile("dmb ishst" ::: "memory");
#endif
}

/* A game or tool whose optional part cannot start (docs/CHOICES.md). */
static void draw_part_result(const char *title, int damaged) {
    const u32 panel = 0x00240a12U;
    const u32 paper = 0x00efe2d9U;
    rectangle(0, 0, LAYOUT_W, BIRD_DEVICE_FB_HEIGHT, 0x000a0e14U);
    rectangle(88, 54, 544, 52, paper);
    draw_text(108, 70, title, 3, panel);
    rectangle(88, 130, 544, 176, panel);
    if (damaged) {
        draw_text(108, 150, "COULD NOT START", 3, paper);
        draw_text(108, 196, "ITS FILE ON THE CARD IS DAMAGED", 2, paper);
        draw_text(108, 226, "REPAIR IT WITH AN UPDATE", 2, paper);
    } else {
        draw_text(108, 150, "NOT ON THIS CARD", 3, paper);
        draw_text(108, 196, "IT WASN'T ADDED TO THIS CARD", 2, paper);
        /* Every part but this one is in Add or delete. */
        if (strings_equal(title, "SAVE IMPORT"))
            draw_text(108, 226, "ADD IT WITH AN UPDATE", 2, paper);
        else
            draw_text(108, 226, "ADD IT IN SETTINGS > GAMES > EMULATORS", 2, paper);
    }
    draw_text(108, 405, "A OR B BACK", 2, paper);
#ifndef BIRD_HOST_TEST
    __asm__ volatile("dmb ishst" ::: "memory");
#endif
}

/* The built-in gamepad for the screens below. Only the tester itself, a
 * diagnostic, still checks what the node says it is. */
static int open_gamepad(void) {
    return (int)sys_open(BIRD_DEVICE_INPUT_NODE,
                         O_RDONLY | O_NONBLOCK | O_CLOEXEC);
}

/* One page of a message whose lines are already wrapped to fit
 * (bird-port-notice.py). Returns whether another page follows. */
#define NOTICE_ROWS 13
static int draw_notice(const char *title, const char *text, int page) {
    const u32 paper = 0x00efe2d9U;
    int row = -page * NOTICE_ROWS;
    int more;
    rectangle(0, 0, LAYOUT_W, BIRD_DEVICE_FB_HEIGHT, 0x000a0e14U);
    rectangle(48, 40, 624, 48, paper);
    label_text(62, 51, title, 3, 0x00240a12U);
    while (*text && row < NOTICE_ROWS) {
        int length = 0;
        while (text[length] && text[length] != '\n') length++;
        if (row >= 0) {
            /* A line that has a translation shows it. */
            char line[64];
            int copied = length < (int)sizeof(line) ? length : 0;
            for (int i = 0; i < copied; i++) line[i] = text[i];
            line[copied] = 0;
            if (copied && words_of(line) != line)
                label_text(48, 112 + row * 24, line, 2, paper);
            else
                label_bytes(48, 112 + row * 24, (const u8 *)text, length, 2, paper);
        }
        text += length + (text[length] == '\n');
        row++;
    }
    more = *text != 0;
    draw_text(48, 444, more ? "A NEXT PAGE   B BACK" : "A OR B BACK", 2, paper);
#ifndef BIRD_HOST_TEST
    __asm__ volatile("dmb ishst" ::: "memory");
#endif
    return more;
}

#include "bird-keyboard.h"
#include "bird-wifi-screen.h"
static long fixed_open(const char *path, int flags);
#include "bird-person.h"
static long fixed_open(const char *path, int flags) { return sys_open(path, flags); }
#include "bird-collection-screen.h"

#ifndef BIRD_HOST_TEST
/* Shows the result until A or B, then returns to the menu. */
static void result_application(const char *name, int part, const char *text) {
    int page = 0;
    int more = 0;
    struct pollfd poll;
    int input = open_gamepad();
    if (input < 0) return;
    framebuffer_fd = (int)sys_open(BIRD_DEVICE_FRAMEBUFFER_NODE, O_RDWR | O_CLOEXEC);
    if (framebuffer_fd < 0) {
        sys_close(input);
        return;
    }
    framebuffer = sys_mmap(framebuffer_fd, BIRD_DEVICE_FB_MAPPING_BYTES);
    if ((long)framebuffer >= 0) {
        if (text) more = draw_notice(name, text, page);
        else if (part) draw_part_result(name, part == 2);
        else draw_report_result();
        for (;;) {
            struct input_event event;
            long result;
            poll.fd = input;
            poll.events = POLLIN;
            poll.revents = 0;
            result = sys_ppoll(&poll, 1, 0);
            if (result == -EINTR) continue;
            if (result < 0 || !(poll.revents & POLLIN)) break;
            result = sys_read(input, &event, sizeof(event));
            if (result == -EINTR || result == -EAGAIN) continue;
            if (result != sizeof(event) || input_leaves(&event)) break;
            if (event.type != EV_KEY || event.value != 1) continue;
            event.code = (u16)layout_code(press_layout, event.code);
            if (event.code == BIRD_BUTTON_A && more)
                more = draw_notice(name, text, ++page);
            else if (event.code == BIRD_BUTTON_A || event.code == BIRD_BUTTON_B)
                break;
        }
        (void)sys_munmap((void *)framebuffer, BIRD_DEVICE_FB_MAPPING_BYTES);
    }
    sys_close(framebuffer_fd);
    sys_close(input);
}

static void draw_battery_settings(const struct battery_settings *settings,
                                  int selected, int available, const char *status) {
    const u32 panel = 0x00240a12U;
    const u32 paper = 0x00efe2d9U;
    char percent[5];
    int digits = decimal_text(percent, settings->limit);
    percent[digits] = '%';
    percent[digits + 1] = 0;
    for (int row = 0; row < 2; row++) {
        int y = 130 + 72 * row;
        u32 ink = row == selected ? panel : paper;
        const char *value = !available ? "--" :
            (row == 0 ? percent : (settings->passthrough ? "ON" : "OFF"));
        rectangle(88, y, 544, 60, row == selected ? paper : panel);
        draw_text(108, y + 19, row == 0 ? "CHARGE LIMIT" : "BYPASS CHARGE", 3, ink);
        draw_text(608 - 18 * words_length(value), y + 19, value, 3, ink);
    }
    rectangle(88, 319, 544, 48, panel);
    draw_text(108, 334, status, 2, paper);
    __asm__ volatile("dmb ishst" ::: "memory");
}

static void battery_application(void) {
    struct battery_settings settings = {80U, 0U};
    struct pollfd poll;
    int selected = 0;
    int input = open_gamepad();
    int available;
    if (input < 0) return;
    framebuffer_fd = (int)sys_open(BIRD_DEVICE_FRAMEBUFFER_NODE, O_RDWR | O_CLOEXEC);
    if (framebuffer_fd < 0) {
        sys_close(input);
        return;
    }
    framebuffer = sys_mmap(framebuffer_fd, BIRD_DEVICE_FB_MAPPING_BYTES);
    if ((long)framebuffer >= 0) {
        const char *help = "A OR LEFT/RIGHT TO CHANGE   B BACK";
        available = read_battery_settings(&settings);
        rectangle(0, 0, LAYOUT_W, BIRD_DEVICE_FB_HEIGHT, 0x000a0e14U);
        rectangle(88, 54, 544, 52, 0x00efe2d9U);
        draw_text(108, 70, "TOOLS / BATTERY", 3, 0x00240a12U);
        draw_text(108, 405, help, 2, 0x00efe2d9U);
        draw_battery_settings(&settings, selected, available,
                              available ? "LIMIT APPLIES WHEN BYPASS CHARGE IS OFF"
                                        : "CAN'T READ THE BATTERY");
        for (;;) {
            struct input_event event;
            long result;
            poll.fd = input;
            poll.events = POLLIN;
            poll.revents = 0;
            result = sys_ppoll(&poll, 1, 0);
            if (result == -EINTR) continue;
            if (result < 0 || !(poll.revents & POLLIN)) break;
            result = sys_read(input, &event, sizeof(event));
            if (result == -EINTR || result == -EAGAIN) continue;
            if (result != sizeof(event) || input_leaves(&event)) break;
            if (event.type != EV_KEY || event.value != 1) continue;
            event.code = (u16)layout_code(press_layout, event.code);
            if (event.code == BIRD_BUTTON_B) break;
            if (event.code == BTN_DPAD_UP || event.code == BTN_DPAD_DOWN) {
                selected ^= 1;
                draw_battery_settings(&settings, selected, available,
                                      available ? (selected ? "RUN ON USB POWER WITHOUT CHARGING"
                                                            : "ADJUST IN 5% STEPS")
                                                : "CAN'T READ THE BATTERY");
            } else if (event.code == BIRD_BUTTON_A || event.code == BTN_DPAD_LEFT ||
                       event.code == BTN_DPAD_RIGHT) {
                if (available) {
                    struct battery_settings proposed = settings;
                    edit_battery_settings(&proposed, selected, event.code == BTN_DPAD_LEFT ? -1 : 1);
                    draw_battery_settings(&proposed, selected, 1, "SAVING SETTINGS");
                    if (save_battery_settings(&proposed)) {
                        settings = proposed;
                        draw_battery_settings(&settings, selected, 1, "SETTINGS SAVED");
                    } else {
                        draw_battery_settings(&settings, selected, 1, "COULDN'T SAVE THE SETTINGS");
                    }
                } else {
                    available = read_battery_settings(&settings);
                    draw_battery_settings(&settings, selected, available,
                                          available ? "BATTERY SETTINGS READY" : "CAN'T READ THE BATTERY");
                }
            }
        }
        (void)sys_munmap((void *)framebuffer, BIRD_DEVICE_FB_MAPPING_BYTES);
    }
    sys_close(framebuffer_fd);
    sys_close(input);
}

static int connect_input(struct tester_state *state) {
    int fd = discover_input();
    if (fd < 0) return -1;
    state->rumble_enabled = read_rumble_enabled();
    state->effect_id = -1;
    if (!resync_input(fd, state, monotonic_ns())) {
        sys_close(fd);
        return -1;
    }
    state->connected = 1;
    state->connections++;
    state->dirty |= DIRTY_ALL;
    render_dirty(state);
    write_log_snapshot(state, state->connections == 1U ? "connected" :
                       "reconnected", state->connections == 1U);
    return fd;
}

static int connect_auxiliary(struct tester_state *state, int power) {
    int fd;
    if (power) {
        fd = discover_auxiliary("axp20x-pek", KEY_POWER, 0,
                                &discovered_power_event_index);
        if (fd >= 0 &&
            (!set_auxiliary_exclusive(fd, 1) ||
             !resync_auxiliary(fd, state, AUX_POWER, 1))) {
            sys_close(fd);
            return -1;
        }
    } else {
        fd = discover_auxiliary("gpio-keys-volume", KEY_VOLUMEDOWN,
                                KEY_VOLUMEUP,
                                &discovered_volume_event_index);
        if (fd >= 0 &&
            (!set_auxiliary_exclusive(fd, 1) ||
             !resync_auxiliary(fd, state, AUX_VOLUME_DOWN, 2))) {
            sys_close(fd);
            return -1;
        }
    }
    if (fd >= 0) render_dirty(state);
    return fd;
}

static void disconnect_auxiliary(int *fd, struct tester_state *state,
                                 int first, int count) {
    int index;
    if (*fd >= 0) {
        (void)set_auxiliary_exclusive(*fd, 0);
        sys_close(*fd);
    }
    *fd = -1;
    for (index = first; index < first + count; index++) {
        u32 bit = 1U << index;
        if (state->held_auxiliary & bit) {
            state->held_auxiliary &= ~bit;
            state->dirty |= DIRTY_AUXILIARY(index);
        }
    }
    render_dirty(state);
}

static void disconnect_input(int *fd, struct tester_state *state) {
    erase_rumble(*fd, state);
    if (*fd >= 0) sys_close(*fd);
    *fd = -1;
    clear_live_state(state);
    render_dirty(state);
}

static void application(void) {
    static struct tester_state state = {
        .axis_minimum = {-32768, -32768, -32768, -32768},
        .axis_maximum = {32767, 32767, 32767, 32767},
        .effect_id = -1,
    };
    struct pollfd polls[3];
    long mapped;
    int input_fd = -1;
    int volume_fd = -1;
    int power_fd = -1;

    framebuffer_fd = (int)sys_open(BIRD_DEVICE_FRAMEBUFFER_NODE,
                                   O_RDWR | O_CLOEXEC);
    if (framebuffer_fd < 0) return;
    mapped = (long)sys_mmap(framebuffer_fd, BIRD_DEVICE_FB_MAPPING_BYTES);
    if (mapped < 0) {
        sys_close(framebuffer_fd);
        return;
    }
    framebuffer = (volatile u32 *)mapped;
    begin_input_guard(&state, monotonic_ns());
    render_all(&state);
    input_fd = connect_input(&state);
    volume_fd = connect_auxiliary(&state, 0);
    power_fd = connect_auxiliary(&state, 1);

    for (;;) {
        struct timespec timeout;
        const struct timespec *timeout_pointer = 0;
        u64 now = monotonic_ns();
        u64 next_deadline = 0U;
        long ready;

        if (reset_hold_complete(&state, now)) {
            begin_input_guard(&state, now);
            render_dirty(&state);
        }
        (void)arm_input_if_ready(&state, now);
        render_dirty(&state);
        if (exit_hold_complete(&state, now)) break;
        if (input_fd < 0 || volume_fd < 0 || power_fd < 0) {
            timeout.sec = 0;
            timeout.nsec = RECONNECT_NS;
            timeout_pointer = &timeout;
        }
        if (!state.input_armed) next_deadline = state.input_accept_after_ns;
        if (state.b_exit_deadline_ns &&
            (!next_deadline || state.b_exit_deadline_ns < next_deadline))
            next_deadline = state.b_exit_deadline_ns;
        if (state.reset_deadline_ns &&
            (!next_deadline || state.reset_deadline_ns < next_deadline))
            next_deadline = state.reset_deadline_ns;
        if (next_deadline) {
            u64 remaining = next_deadline > now ? next_deadline - now : 0U;
            u64 current = timeout_pointer
                              ? (u64)timeout.sec * 1000000000UL +
                                    (u64)timeout.nsec
                              : 0U;
            if (!timeout_pointer || remaining < current) {
                timeout.sec = (s64)(remaining / 1000000000UL);
                timeout.nsec = (s64)(remaining % 1000000000UL);
            }
            timeout_pointer = &timeout;
        }
        polls[0].fd = input_fd;
        polls[1].fd = volume_fd;
        polls[2].fd = power_fd;
        for (int poll_index = 0; poll_index < 3; poll_index++) {
            polls[poll_index].events = POLLIN;
            polls[poll_index].revents = 0;
        }
        ready = sys_ppoll(polls, 3U, timeout_pointer);
        if (ready == -EINTR) continue;
        if (ready < 0) break;
        if (input_fd < 0) {
            input_fd = connect_input(&state);
        }
        if (volume_fd < 0) volume_fd = connect_auxiliary(&state, 0);
        if (power_fd < 0) power_fd = connect_auxiliary(&state, 1);
        if (input_fd >= 0 &&
            (polls[0].revents & (POLLERR | POLLHUP | POLLNVAL))) {
            disconnect_input(&input_fd, &state);
        } else if (input_fd >= 0 && (polls[0].revents & POLLIN) &&
                   !process_input(input_fd, &state)) {
            disconnect_input(&input_fd, &state);
        }
        if (volume_fd >= 0 &&
            (polls[1].revents & (POLLERR | POLLHUP | POLLNVAL))) {
            disconnect_auxiliary(&volume_fd, &state, AUX_VOLUME_DOWN, 2);
        } else if (volume_fd >= 0 && (polls[1].revents & POLLIN) &&
                   !process_auxiliary(volume_fd, &state,
                                      AUX_VOLUME_DOWN, 2)) {
            disconnect_auxiliary(&volume_fd, &state, AUX_VOLUME_DOWN, 2);
        }
        if (power_fd >= 0 &&
            (polls[2].revents & (POLLERR | POLLHUP | POLLNVAL))) {
            disconnect_auxiliary(&power_fd, &state, AUX_POWER, 1);
        } else if (power_fd >= 0 && (polls[2].revents & POLLIN) &&
                   !process_auxiliary(power_fd, &state, AUX_POWER, 1)) {
            disconnect_auxiliary(&power_fd, &state, AUX_POWER, 1);
        }
    }

    write_log_snapshot(&state, "exit-b-hold", 0);
    erase_rumble(input_fd, &state);
    if (input_fd >= 0) sys_close(input_fd);
    if (volume_fd >= 0) {
        (void)set_auxiliary_exclusive(volume_fd, 0);
        sys_close(volume_fd);
    }
    if (power_fd >= 0) {
        (void)set_auxiliary_exclusive(power_fd, 0);
        sys_close(power_fd);
    }
    (void)sys_munmap((void *)framebuffer, BIRD_DEVICE_FB_MAPPING_BYTES);
    sys_close(framebuffer_fd);
}

static void start_c(u64 *stack) __attribute__((used, noinline, noreturn));
#ifndef BIRD_LANGUAGE_PATH
#define BIRD_LANGUAGE_PATH "/storage/bird-data/Bird/state/language"
#endif
#ifndef BIRD_WORDS_DIR
#define BIRD_WORDS_DIR "/storage/bird-data/Bird/languages/"
#endif

/* A file of up to size bytes, or -1. */
static long read_words_file(const char *path, char *out, u64 size) {
    long fd = sys_open(path, O_RDONLY | O_CLOEXEC), total = 0, got;
    if (fd < 0) return -1;
    while ((u64)total < size && (got = sys_read((int)fd, out + total, size - (u64)total)) > 0)
        total += got;
    sys_close((int)fd);
    return total;
}

/* The menu's language for these screens (docs/LANGUAGES.md). English has no
 * catalogue, so then only the setting is read. */
static __attribute__((noinline)) void words_start(void) {
    static char file[131072];
    char path[sizeof(BIRD_WORDS_DIR) + 24] = BIRD_WORDS_DIR;
    char code[8];
    long size = read_words_file(BIRD_LANGUAGE_PATH, code, sizeof(code) - 1U);
    u32 at = sizeof(BIRD_WORDS_DIR) - 1U;
    for (long i = 0; i < size && code[i] >= 'a' && code[i] <= 'z'; i++) path[at++] = code[i];
    if (at == sizeof(BIRD_WORDS_DIR) - 1U) return;
    for (const char *end = ".birdlang"; *end;) path[at++] = *end++;
    path[at] = 0;
    size = read_words_file(path, file, sizeof(file));
    if (size > 0) (void)words_file(file, size);
}

static void read_press_layout(void) {
    char chosen[LAYOUT_RECORD_BYTES];
    long fd = sys_open(LAYOUT_CONTROLS_SETTING, O_RDONLY | O_CLOEXEC);
    if (fd >= 0) {
        long n = sys_read((int)fd, chosen, sizeof(chosen));
        sys_close((int)fd);
        press_layout = layout_controls(chosen, n);
        if (press_layout) return;
    }
    static const char *const file[2] = {LAYOUT_SETTING, LAYOUT_STYLE_SETTING};
    char text[2][16];
    long count[2] = {0, 0};
    for (int i = 0; i < 2; i++) {
        long fd = sys_open(file[i], O_RDONLY | O_CLOEXEC);
        if (fd < 0) continue;
        count[i] = sys_read((int)fd, text[i], sizeof(text[i]));
        sys_close((int)fd);
    }
    press_layout = layout_named(text[0], count[0], text[1], count[1]);
}

static void start_c(u64 *stack) {
    words_start();
    /* Our screens go by the layout; the button test shows the buttons as they are. */
    if (stack[0] != 1U) read_press_layout();
    if (stack[0] == 2U && strings_equal((const char *)stack[2], "--battery-settings"))
        battery_application();
    else if (stack[0] == 2U && strings_equal((const char *)stack[2], "--problem-report"))
        result_application(0, 0, 0);
    else if (stack[0] == 2U && strings_equal((const char *)stack[2], "--collection"))
        collection_application();
    else if (stack[0] == 3U &&
             strings_equal((const char *)stack[2], "--part-missing"))
        result_application((const char *)stack[3], 1, 0);
    else if (stack[0] == 3U &&
             strings_equal((const char *)stack[2], "--part-damaged"))
        result_application((const char *)stack[3], 2, 0);
    else if (stack[0] == 4U &&
             strings_equal((const char *)stack[2], "--notice"))
        result_application((const char *)stack[3], 0, (const char *)stack[4]);
#ifndef BIRD_NO_WIFI
    else if (stack[0] == 2U && strings_equal((const char *)stack[2], "--wifi"))
        wifi_application((char *const *)&stack[stack[0] + 2U], 0);
    else if (stack[0] == 2U && strings_equal((const char *)stack[2], "--wifi-page"))
        wifi_application((char *const *)&stack[stack[0] + 2U], 1);
#endif
    else if (stack[0] == 1U)
        application();
    else
        sys_exit(2);
    sys_exit(0);
}

__attribute__((naked, noreturn)) void _start(void) {
    __asm__ volatile("mov x0, sp\n"
                     "b start_c\n");
}
#endif
