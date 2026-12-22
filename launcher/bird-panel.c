/*
 * Which of the two RG34XX-SP panels does this unit have?
 *
 * Runs once, when a card is set up. Its answer picks one of the two display
 * trees signed in the build, and no later start asks again (dani, 2026-12-22,
 * docs/PROVISIONING.md). Two signs, and both must say "revised":
 *
 *   - the panel's own ID. The original panel's controller (NV3052C) answers
 *     305201, read on A and C. No revised panel has been read yet.
 *   - pin PE6 with its pull-up on. The vendor's loader calls low the original
 *     panel and high the revised one.
 *
 * Exit status: 0 original, 10 revised, 1 could not tell (keep the original and
 * ask again at the next start). Freestanding AArch64 Linux.
 */
typedef unsigned int u32;
typedef unsigned long long u64;

#define PANEL_ID "/sys/bus/spi/devices/spi0.0/panel_id"
#define ORIGINAL "305201"
#define CHIP "300b000.pinctrl"
#define PE6 (4 * 32 + 6)

/* linux/gpio.h, the parts used here. The host build checks them against it. */
struct chip { char name[32], label[32]; u32 lines; };
struct request {
    u32 offsets[64];
    char consumer[32];
    u64 flags;
    u32 num_attrs, pad1[5];
    u64 attrs[10][3];
    u32 num_lines, event_buffer, pad2[5];
    int fd;
};
struct values { u64 bits, mask; };
#define GET_CHIP 0x8044b401UL
#define GET_LINE 0xc250b407UL
#define GET_VALUES 0xc010b40eUL
#define INPUT_PULL_UP ((1 << 2) | (1 << 8))

#ifdef BIRD_PANEL_HOST
int sys_open(const char *path);
long sys_read(int fd, void *to, unsigned long size);
int sys_close(int fd);
int sys_ioctl(int fd, unsigned long request, void *argument);
void settle(void);
#else
static long call(long number, long a, long b, long c, long d) {
    register long x8 __asm__("x8") = number;
    register long x0 __asm__("x0") = a;
    register long x1 __asm__("x1") = b;
    register long x2 __asm__("x2") = c;
    register long x3 __asm__("x3") = d;
    __asm__ volatile("svc 0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2), "r"(x3) : "memory");
    return x0;
}
static int sys_open(const char *path) { return (int)call(56, -100, (long)path, 02000000, 0); }
static long sys_read(int fd, void *to, unsigned long size) { return call(63, fd, (long)to, (long)size, 0); }
static int sys_close(int fd) { return (int)call(57, fd, 0, 0, 0); }
static int sys_ioctl(int fd, unsigned long request, void *argument) {
    return (int)call(29, fd, (long)request, (long)argument, 0);
}
static void settle(void) { /* 0.1 ms for the pull-up */
    long wait[2] = { 0, 100000 };
    call(101, (long)wait, 0, 0, 0);
}
#endif

static int same(const char *a, const char *b) {
    while (*a && *a == *b) a++, b++;
    return *a == *b;
}

static int says_original(void) {
    char id[8];
    long got;
    int i, fd = sys_open(PANEL_ID);
    if (fd < 0) return -1;
    got = sys_read(fd, id, sizeof id);
    sys_close(fd);
    if (got != 7 || id[6] != '\n') return -1;
    for (i = 0; i < 6 && id[i] == ORIGINAL[i]; i++) {}
    return i == 6;
}

/* 1 high, 0 low, -1 could not read it */
static int pin_high(void) {
    static struct request line;
    struct values value = { 0, 1 };
    struct chip chip;
    char path[] = "/dev/gpiochip0";
    int fd, n, result = -1;

    for (n = 0; n < 4; n++) {
        path[13] = (char)('0' + n);
        if ((fd = sys_open(path)) < 0) continue;
        if (sys_ioctl(fd, GET_CHIP, &chip) >= 0 && same(chip.label, CHIP) && chip.lines > PE6) {
            line.offsets[0] = PE6;
            line.consumer[0] = 'b';
            line.flags = INPUT_PULL_UP;
            line.num_lines = 1;
            if (sys_ioctl(fd, GET_LINE, &line) >= 0) {
                settle();
                if (sys_ioctl(line.fd, GET_VALUES, &value) >= 0) result = (int)(value.bits & 1);
                sys_close(line.fd);
            }
            n = 4;
        }
        sys_close(fd);
    }
    return result;
}

int panel(void) {
    int tries, answer, answered = 0;
    for (tries = 0; tries < 3; tries++) {
        if ((answer = says_original()) == 1) return 0;
        answered |= answer == 0;
    }
    if (!answered) return 1;
    answer = pin_high();
    return answer < 0 ? 1 : answer ? 10 : 0;
}

#ifndef BIRD_PANEL_HOST
__attribute__((noreturn)) void _start(void) {
    call(93, panel(), 0, 0, 0);
    __builtin_unreachable();
}
#endif
