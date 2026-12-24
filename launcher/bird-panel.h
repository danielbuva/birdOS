/*
 * Which of the two RG34XX-SP panels does this unit have?
 *
 * Part of bird-rescue.c, which asks once, when a card is set up or with L2+R2
 * held. The answer picks one of the two display trees signed in the build, and
 * no other start asks (docs/UNIT_SETUP.md). Two signs, and both must say
 * "revised":
 *
 *   - the panel's own ID. The original panel's controller (NV3052C) answers
 *     305201, read on A and C. No revised panel has been read yet. A panel
 *     that is awake but whose ID can't be read is not the original either.
 *   - pin PE6 with its pull-up on. The vendor's loader calls low the original
 *     panel and high the revised one, and looks at nothing else.
 *
 * The includer defines u32, u64, same, the four calls and pause_ns.
 */
#ifndef BIRD_PANEL_H
#define BIRD_PANEL_H
enum { ORIGINAL_PANEL = 0, REVISED_PANEL = 1, UNKNOWN_PANEL = -1 };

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

#define STILL_WAKING -11 /* EAGAIN */

/* 1 yes, 0 no, -1 no answer yet */
static int says_original(void) {
    char id[8];
    long got;
    int i;
    long fd = sys_open(PANEL_ID);
    if (fd < 0) return -1;
    got = sys_read(fd, id, sizeof id);
    sys_close(fd);
    if (got < 0 && got != STILL_WAKING) return 0; /* awake, but the read failed */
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
    long fd;
    int n, result = -1;

    for (n = 0; n < 4; n++) {
        path[13] = (char)('0' + n);
        if ((fd = sys_open(path)) < 0) continue;
        if (sys_ioctl(fd, GET_CHIP, &chip) >= 0 && same(chip.label, CHIP) && chip.lines > PE6) {
            line.offsets[0] = PE6;
            line.consumer[0] = 'b';
            line.flags = INPUT_PULL_UP;
            line.num_lines = 1;
            if (sys_ioctl(fd, GET_LINE, &line) >= 0) {
                pause_ns(100000); /* for the pull-up */
                if (sys_ioctl(line.fd, GET_VALUES, &value) >= 0) result = (int)(value.bits & 1);
                sys_close(line.fd);
            }
            n = 4;
        }
        sys_close(fd);
    }
    return result;
}

/* The driver may still be waking the panel, which then has no ID to give yet. */
static int which_panel(void) {
    int tries, answer, wrong = 0;
    for (tries = 0; tries < 20 && wrong < 3; tries++) {
        if ((answer = says_original()) == 1) return ORIGINAL_PANEL;
        if (!answer) wrong++;
        else pause_ns(100000000);
    }
    if (!wrong || (answer = pin_high()) < 0) return UNKNOWN_PANEL;
    return answer ? REVISED_PANEL : ORIGINAL_PANEL;
}

#endif
