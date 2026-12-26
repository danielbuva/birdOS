/* SPDX-License-Identifier: GPL-2.0-or-later
 * Whether the pad can be taken from another reader (EVIOCGRAB). Who saw
 * something go down has to see it come up, or a game keeps it until the next
 * press. That is every button, and a stick too: the D-pad as a stick
 * (docs/DPAD_STICK.md) is no button. A stick counts from half way out, so one
 * that drifts can't keep the menu from ever taking the pad.
 * Only for our own pad, whose sticks rest at 0: an outside controller whose
 * axes rest at 128 would count as held for good. */
#ifndef BIRD_HELD_H
#define BIRD_HELD_H
#include <linux/input.h>
#include <stdbool.h>
#include <stddef.h>
#include <sys/ioctl.h>

static bool nothing_held(int pad)
{
    static const int sticks[] = { ABS_X, ABS_Y, ABS_RX, ABS_RY };
    unsigned char keys[KEY_CNT / 8] = {0};
    if (ioctl(pad, EVIOCGKEY(sizeof(keys)), keys) < 0)
        return false;
    for (size_t i = 0; i < sizeof(keys); i++)
        if (keys[i])
            return false;
    for (size_t i = 0; i < sizeof(sticks) / sizeof(*sticks); i++) {
        struct input_absinfo axis;
        /* A device without sticks has no axis to ask about. */
        if (!ioctl(pad, EVIOCGABS(sticks[i]), &axis) &&
            (axis.value > axis.maximum / 2 || axis.value < axis.minimum / 2))
            return false;
    }
    return true;
}
#endif
