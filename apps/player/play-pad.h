// SPDX-License-Identifier: GPL-3.0-or-later
/* The built-in buttons, sticks and motor. They are the same on every RG34XX-SP, so
 * their file and codes are fixed (h700-pad.py, "H700 Gamepad.cfg"). The kernel's queue
 * is read when the core asks, which is the last moment before it uses them. */
#ifndef PLAY_PAD_H
#define PLAY_PAD_H
#include <linux/input.h>
#include <sys/ioctl.h>
#include "play-core.h"

#ifndef PLAY_PAD
#define PLAY_PAD "/dev/input/event4"
#endif
#define BIT(id) (1u << RETRO_DEVICE_ID_JOYPAD_##id)

static struct {
    int fd;
    unsigned buttons;           /* as the core numbers them */
    bool menu, was_menu;        /* the hold button. While it is down the game sees nothing */
    unsigned pressed;           /* with it, since the loop looked last */
    int axis[4];                /* left x and y, right x and y */
    int low[4], high[4];
    bool lost, stick;           /* the left one is a D-pad too */
    int effect[2];
    uint16_t strength[2], set[2];
} pad = { .fd = -1, .effect = { -1, -1 } };

static const struct { uint16_t code; uint8_t id; } pad_codes[] = {
    { 304, RETRO_DEVICE_ID_JOYPAD_B }, { 305, RETRO_DEVICE_ID_JOYPAD_A }, { 307, RETRO_DEVICE_ID_JOYPAD_Y },
    { 308, RETRO_DEVICE_ID_JOYPAD_X }, { 310, RETRO_DEVICE_ID_JOYPAD_L }, { 311, RETRO_DEVICE_ID_JOYPAD_R },
    { 312, RETRO_DEVICE_ID_JOYPAD_L2 }, { 313, RETRO_DEVICE_ID_JOYPAD_R2 }, { 314, RETRO_DEVICE_ID_JOYPAD_SELECT },
    { 315, RETRO_DEVICE_ID_JOYPAD_START }, { 317, RETRO_DEVICE_ID_JOYPAD_L3 }, { 318, RETRO_DEVICE_ID_JOYPAD_R3 },
    { 544, RETRO_DEVICE_ID_JOYPAD_UP }, { 545, RETRO_DEVICE_ID_JOYPAD_DOWN }, { 546, RETRO_DEVICE_ID_JOYPAD_LEFT },
    { 547, RETRO_DEVICE_ID_JOYPAD_RIGHT },
};
static const uint8_t pad_axes[4] = { ABS_X, ABS_Y, ABS_RX, ABS_RY };

/* As they are now: at the start, and when the kernel's queue ran over. */
static void pad_state(void)
{
    uint8_t keys[KEY_MAX / 8 + 1] = {0};
    if (ioctl(pad.fd, EVIOCGKEY(sizeof(keys)), keys) < 0)
        return;
    pad.buttons = 0;
    for (unsigned i = 0; i < sizeof(pad_codes) / sizeof(*pad_codes); i++)
        if (keys[pad_codes[i].code / 8] >> pad_codes[i].code % 8 & 1)
            pad.buttons |= 1u << pad_codes[i].id;
    pad.menu = keys[316 / 8] >> 316 % 8 & 1;
    for (int i = 0; i < 4; i++) {
        struct input_absinfo a;
        if (!ioctl(pad.fd, EVIOCGABS(pad_axes[i]), &a)) {
            pad.axis[i] = a.value;
            pad.low[i] = a.minimum;
            pad.high[i] = a.maximum;
        }
    }
}

static bool pad_open(void)
{
    if ((pad.fd = open(PLAY_PAD, O_RDWR | O_NONBLOCK | O_CLOEXEC)) < 0)
        return false;
    pad_state();
    return true;
}

static void pad_poll(void)
{
    struct input_event e[32];
    ssize_t n;
    if (pad.fd < 0)
        return;
    while ((n = read(pad.fd, e, sizeof(e))) > 0) {
        for (size_t i = 0; i < (size_t)n / sizeof(*e); i++) {
            if (e[i].type == EV_SYN) {
                if (e[i].code == SYN_DROPPED)
                    pad.lost = true;
                else if (e[i].code == SYN_REPORT && pad.lost) {
                    pad.lost = false;
                    pad_state();
                }
            } else if (pad.lost)
                continue;
            else if (e[i].type == EV_KEY) {
                if (e[i].code == 316)
                    pad.menu = e[i].value;
                for (unsigned j = 0; j < sizeof(pad_codes) / sizeof(*pad_codes); j++)
                    if (pad_codes[j].code == e[i].code) {
                        const unsigned bit = 1u << pad_codes[j].id;
                        pad.buttons = e[i].value ? pad.buttons | bit : pad.buttons & ~bit;
                        if (e[i].value == 1 && pad.menu)
                            pad.pressed |= bit;
                    }
            } else if (e[i].type == EV_ABS)
                for (int j = 0; j < 4; j++)
                    if (pad_axes[j] == e[i].code)
                        pad.axis[j] = e[i].value;
        }
        if (n < (ssize_t)sizeof(e))
            break;
    }
}

/* -32767 to 32767, as RetroArch scales it. */
static int pad_axis(int i)
{
    const int range = pad.high[i] - pad.low[i];
    if (range <= 0)
        return 0;
    int v = (int)(((int64_t)pad.axis[i] - pad.low[i]) * 0xffff / range) - 0x7fff;
    return v < -0x7fff ? -0x7fff : v > 0x7fff ? 0x7fff : v;
}

static unsigned pad_held(void)
{
    unsigned held = pad.buttons;
    if (pad.menu)
        return 0;
    if (pad.stick) {
        const int x = pad_axis(0), y = pad_axis(1);
        held |= (x < -0x4000 ? BIT(LEFT) : 0) | (x > 0x4000 ? BIT(RIGHT) : 0) |
                (y < -0x4000 ? BIT(UP) : 0) | (y > 0x4000 ? BIT(DOWN) : 0);
    }
    return held;
}

static int16_t pad_input(unsigned port, unsigned device, unsigned index, unsigned id)
{
    if (port || pad.menu)
        return 0;
    if ((device & 0xff) == RETRO_DEVICE_ANALOG && index < 2 && id < 2) {
        pad.stick = false;      /* the game has a use for it: no second D-pad then, as in RetroArch */
        return (int16_t)pad_axis((int)(index * 2 + id));
    }
    if ((device & 0xff) != RETRO_DEVICE_JOYPAD)
        return 0;
    if (id == RETRO_DEVICE_ID_JOYPAD_MASK)
        return (int16_t)pad_held();
    return id < 16 && pad_held() >> id & 1;
}

static bool pad_rumble(unsigned port, enum retro_rumble_effect effect, uint16_t strength)
{
    if (port || pad.fd < 0 || (unsigned)effect > 1)
        return false;
    const uint16_t before = pad.strength[effect];
    if (strength == before)
        return true;
    if (strength && strength != pad.set[effect]) {
        struct ff_effect e = { .type = FF_RUMBLE, .id = (int16_t)pad.effect[effect], .replay = { 0xffff, 0 } };
        if (effect == RETRO_RUMBLE_STRONG)
            e.u.rumble.strong_magnitude = strength;
        else
            e.u.rumble.weak_magnitude = strength;
        if (ioctl(pad.fd, EVIOCSFF, &e) < 0)
            return false;
        pad.effect[effect] = e.id;
        pad.set[effect] = strength;
    }
    pad.strength[effect] = strength;
    if (!strength != !before) {
        struct input_event play = { .type = EV_FF, .code = (uint16_t)pad.effect[effect], .value = !!strength };
        return write(pad.fd, &play, sizeof(play)) == sizeof(play);
    }
    return true;
}

static void pad_still(void)
{
    pad_rumble(0, RETRO_RUMBLE_STRONG, 0);
    pad_rumble(0, RETRO_RUMBLE_WEAK, 0);
}
#endif
