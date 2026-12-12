/*
 * With no arguments, succeed only while L2 and R2 are both held on the
 * fixed H700 gamepad. --volume-down is the earlier recovery key check.
 *
 * Freestanding AArch64 Linux. The joypad driver samples every button when the
 * device is opened, so EVIOCGKEY reports buttons held since power-on.
 */

typedef unsigned char u8;
typedef unsigned short u16;

#include "bird-device-contract.h"

#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_NONBLOCK 04000
#define EVIOCGID 0x80084502UL
#define EVIOCGNAME_32 0x80204506UL
#define EVIOCGKEY_768 0x80604518UL
#define KEY_VOLUMEDOWN 114
#define BTN_TL2 312
#define BTN_TR2 313

struct input_id {
    u16 bustype;
    u16 vendor;
    u16 product;
    u16 version;
};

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
    char name[32];
    u8 keys[96];
    long fd = syscall4(56, AT_FDCWD, (long)"/dev/input/event2", O_RDONLY | O_NONBLOCK, 0);
    if (fd < 0) return 1;
    if (syscall4(29, fd, EVIOCGNAME_32, (long)name, 0) != sizeof("gpio-keys-volume") ||
        !same(name, "gpio-keys-volume") ||
        syscall4(29, fd, EVIOCGKEY_768, (long)keys, 0) <= KEY_VOLUMEDOWN / 8)
        return 1;
    char result = held(keys, KEY_VOLUMEDOWN) ? '1' : '0';
    long written = syscall4(64, 1, (long)&result, 1, 0);
    syscall4(57, 1, 0, 0, 0);
    return written == 1 ? 0 : 1;
}

/* 1: both held, 0: the gamepad says no, -1: not the gamepad. */
static int probe(int event) {
    char path[] = "/dev/input/event00";
    struct input_id id;
    u8 keys[96];
    int result = -1;
    int index;
    long fd;

    if (event < 10) {
        path[16] = (char)('0' + event);
        path[17] = 0;
    } else {
        path[16] = (char)('0' + event / 10);
        path[17] = (char)('0' + event % 10);
    }
    fd = syscall4(56, AT_FDCWD, (long)path, O_RDONLY | O_NONBLOCK, 0);
    if (fd < 0) return -1;
    for (index = 0; index < (int)sizeof(keys); index++)
        ((volatile u8 *)keys)[index] = 0;
    if (syscall4(29, fd, EVIOCGID, (long)&id, 0) >= 0 &&
        id.bustype == BIRD_DEVICE_INPUT_BUS &&
        id.vendor == BIRD_DEVICE_INPUT_VENDOR &&
        id.product == BIRD_DEVICE_INPUT_PRODUCT &&
        id.version == BIRD_DEVICE_INPUT_VERSION &&
        syscall4(29, fd, EVIOCGKEY_768, (long)keys, 0) >= 0)
        result = held(keys, BTN_TL2) && held(keys, BTN_TR2);
    syscall4(57, fd, 0, 0, 0);
    return result;
}

static void start_c(const long *stack) __attribute__((used, noinline, noreturn));
static void start_c(const long *stack) {
    if (stack[0] != 1) {
        if (stack[0] == 2 && same((const char *)stack[2], "--volume-down"))
            sys_exit(volume_down());
        sys_exit(1);
    }
    int result = probe((int)BIRD_DEVICE_INPUT_PREFERRED_EVENT);
    int event;
    for (event = 0; result < 0 && event < (int)BIRD_DEVICE_INPUT_SCAN_COUNT; event++)
        result = probe(event);
    /* Only a confirmed negative sample lets PID 1 skip the second check.
     * Reserve generic failures for a late or unreadable gamepad. */
    sys_exit(result == 1 ? 0 : result == 0 ? 10 : 1);
}

__attribute__((naked, noreturn)) void _start(void) {
    __asm__ volatile("mov x0, sp\nb start_c\n");
}
