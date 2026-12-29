/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * An app's screens under fingers that press anything: the real app kit draws
 * into its canvas, and every wait for a button gets one by chance. Time is what
 * the app waited for, so nothing here takes any. */
#ifndef DAMAGED_FINGERS_H
#define DAMAGED_FINGERS_H
#include "card.h"
#include "../../../apps/kit/bird-kit.h"

static int presses_left;
static int finger_patience;     /* milliseconds that a press waits for the watched files */
static int64_t finger_time = 5000000;
static bool finger_posted;
static struct { struct pollfd *files; int count; void (*ready)(void *); void *data; } finger_watch;

static struct kit_event fingers(int limit_ms, void *data)
{
    static const uint8_t often[] = {
        KIT_DOWN, KIT_DOWN, KIT_DOWN, KIT_UP, KIT_LEFT, KIT_RIGHT, KIT_RIGHT, KIT_A, KIT_A, KIT_A, KIT_A, KIT_B, KIT_X,
        KIT_Y, KIT_L1, KIT_R1, KIT_START, KIT_SELECT, KIT_MENU, KIT_L2, KIT_R2 };
    finger_time += 30;
    if (finger_watch.count) {
        int ready = poll(finger_watch.files, (nfds_t)finger_watch.count, finger_patience);
        if (ready > 0)
            finger_watch.ready(finger_watch.data);
    }
    if (finger_posted) {
        finger_posted = false;
        return (struct kit_event){ KIT_POSTED, 0 };
    }
    if (presses_left-- <= 0)
        return (struct kit_event){ KIT_QUIT, 0 };
    if (limit_ms >= 0 && chance(2)) {
        finger_time += limit_ms;
        return (struct kit_event){ KIT_TIME, 0 };
    }
    if (!chance(12))
        return (struct kit_event){ KIT_CHAR, chance(3) ? ' ' + (int)chance(95) : KIT_KEY_DELETE + (int)chance(3) };
    return (struct kit_event){ chance(6) ? KIT_PRESS : KIT_REPEAT, often[chance(sizeof(often))] };
}

bool __wrap_kit_open(int flags)
{
    kit_open_inside(fingers, NULL);
    return true;
}
bool __wrap_kit_open_on(int fd, int flags) { return __wrap_kit_open(flags); }
void __wrap_kit_close(void) { }
void __wrap_kit_post(void) { finger_posted = true; }
int64_t __wrap_kit_now(void) { return finger_time; }
void __wrap_kit_watch(struct pollfd *files, int count, void (*ready)(void *), void *data)
{
    finger_watch.files = files;
    finger_watch.count = files && ready ? count : 0;
    finger_watch.ready = ready;
    finger_watch.data = data;
}
int __wrap_usleep(useconds_t t) { finger_time += t / 1000; return 0; }
int __wrap_nanosleep(const struct timespec *t, struct timespec *left) { finger_time += t->tv_sec * 1000; return 0; }
unsigned __wrap_sleep(unsigned t) { finger_time += t * 1000LL; return 0; }
#endif
