/*
 * With no arguments, succeed only while L2 and R2 are both held on the
 * fixed H700 gamepad. --volume-down is the earlier recovery key check.
 * --failed fills the screen with the message for a start that cannot go on
 * (bird-early.sh), before any program from the card can be used.
 *
 * Freestanding AArch64 Linux. The joypad driver samples every button when the
 * device is opened, so EVIOCGKEY reports buttons held since power-on.
 */

typedef unsigned char u8;
typedef unsigned int u32;

#include "bird-device-contract.h"

#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_WRONLY 1
#define O_NONBLOCK 04000
#define EVIOCGKEY_768 0x80604518UL
#define KEY_VOLUMEDOWN 114
#define BTN_TL2 312
#define BTN_TR2 313

static long syscall4(long number, long a0, long a1, long a2, long a3) {
    register long x0 __asm__("x0") = a0;
    register long x1 __asm__("x1") = a1;
    register long x2 __asm__("x2") = a2;
    register long x3 __asm__("x3") = a3;
    register long x8 __asm__("x8") = number;
    __asm__ volatile("svc 0" : "+r"(x0)
                     : "r"(x1), "r"(x2), "r"(x3), "r"(x8)
                     : "memory", "cc");
    return x0;
}

static void sys_exit(int status) __attribute__((noreturn));
static void sys_exit(int status) {
    syscall4(93, status, 0, 0, 0);
    for (;;) {}
}

static int held(const u8 *keys, int code) {
    return (keys[code / 8] >> (code % 8)) & 1;
}

static int same(const char *a, const char *b) {
    while (*a && *a == *b) { ++a; ++b; }
    return *a == *b;
}

/* PID 1 reads the pipe until EOF. Publish one complete sample and close
 * stdout before releasing evdev, whose last close can wait for two RCU
 * grace periods. Silence means the caller must use its ordinary query. */
static int volume_down(void) {
    u8 keys[96];
    /* gpio-keys-volume is always this node (tools/system/dev-table.txt). */
    long fd = syscall4(56, AT_FDCWD, (long)"/dev/input/event2", O_RDONLY | O_NONBLOCK, 0);
    if (fd < 0) return 1;
    if (syscall4(29, fd, EVIOCGKEY_768, (long)keys, 0) <= KEY_VOLUMEDOWN / 8)
        return 1;
    char result = held(keys, KEY_VOLUMEDOWN) ? '1' : '0';
    long written = syscall4(64, 1, (long)&result, 1, 0);
    syscall4(57, 1, 0, 0, 0);
    return written == 1 ? 0 : 1;
}

/* 1: both held, 0: the gamepad says no, -1: no gamepad yet. */
static int probe(void) {
    u8 keys[96];
    int result = -1;
    long fd = syscall4(56, AT_FDCWD, (long)BIRD_DEVICE_INPUT_NODE,
                       O_RDONLY | O_NONBLOCK, 0);

    if (fd < 0) return -1;
    if (syscall4(29, fd, EVIOCGKEY_768, (long)keys, 0) > BTN_TR2 / 8)
        result = held(keys, BTN_TL2) && held(keys, BTN_TR2);
    syscall4(57, fd, 0, 0, 0);
    return result;
}

#define WIDTH 720
#define HEIGHT 480
#define SCALE 3
#define ADVANCE (6 * SCALE)
#define BACKGROUND 0x00102040u
#define TEXT 0x00ffffffu
/* 5x7 columns, bit 0 on top, for ' ' to 'Z'. bird-rescue.c has the same. */
static const u8 FONT[][5] = {
    ['.'-' '] = {0,96,96,0,0}, ['2'-' '] = {66,97,81,73,70},
    ['A'-' '] = {126,17,17,17,126}, {127,73,73,73,54}, {62,65,65,65,34}, {127,65,65,34,28}, {127,73,73,73,65},
    {127,9,9,9,1}, {62,65,73,73,122}, {127,8,8,8,127}, {0,65,127,65,0}, {32,64,65,63,1}, {127,8,20,34,65},
    {127,64,64,64,64}, {127,2,12,2,127}, {127,4,8,16,127}, {62,65,65,65,62}, {127,9,9,9,6}, {62,65,81,33,94},
    {127,9,25,41,70}, {70,73,73,73,49}, {1,1,127,1,1}, {63,64,64,64,63}, {31,32,64,32,31}, {63,64,56,64,63},
    {99,20,8,20,99}, {7,8,112,8,7}, {97,81,73,69,67},
};

static int failed(void) {
    static const char *const lines[] = {
        "THE SYSTEM COULD NOT OPEN ITS FILES",
        "IT WILL SWITCH OFF NOW.",
        "TURN IT ON TO TRY AGAIN.",
        "IF THIS COMES BACK HOLD L2 AND R2",
        "WHILE YOU TURN IT ON TO REPAIR IT.",
    };
    static u32 row[WIDTH];
    long fd = syscall4(56, AT_FDCWD, (long)BIRD_DEVICE_FRAMEBUFFER_NODE, O_WRONLY, 0);
    if (fd < 0) return 1;
    for (int y = 0; y < HEIGHT; y++) {
        int line = (y - 90) / 64, inside = (y - 90) % 64;
        const char *s = y >= 90 && line < 5 && inside < 7 * SCALE ? lines[line] : "";
        int n = 0;
        while (s[n]) n++;
        int left = (WIDTH - n * ADVANCE) / 2;
        for (int x = 0; x < WIDTH; x++) {
            int at = x - left, column = at % ADVANCE / SCALE;
            row[x] = at >= 0 && at < n * ADVANCE && column < 5 &&
                     FONT[s[at / ADVANCE] - ' '][column] >> inside / SCALE & 1 ? TEXT : BACKGROUND;
        }
        if (syscall4(64, fd, (long)row, sizeof(row), 0) != (long)sizeof(row)) return 1;
    }
    return 0;
}

static void start_c(const long *stack) __attribute__((used, noinline, noreturn));
static void start_c(const long *stack) {
    if (stack[0] != 1) {
        if (stack[0] == 2 && same((const char *)stack[2], "--volume-down"))
            sys_exit(volume_down());
        if (stack[0] == 2 && same((const char *)stack[2], "--failed"))
            sys_exit(failed());
        sys_exit(1);
    }
    int result = probe();
    /* Only a confirmed negative sample lets PID 1 skip the second check.
     * Reserve generic failures for a late or unreadable gamepad. */
    sys_exit(result == 1 ? 0 : result == 0 ? 10 : 1);
}

__attribute__((naked, noreturn)) void _start(void) {
    __asm__ volatile("mov x0, sp\nb start_c\n");
}
