/* Sound and vibration, and ringing while the clock is not open. */
#ifndef CLOCK_RING_H
#define CLOCK_RING_H
#include <stdbool.h>
#include <sys/types.h>
#include "clock-data.h"

enum { SOUND_BELL, SOUND_BEEP, SOUND_NONE, SOUNDS };
/* A process of its own until sound_stop(): a stuck audio server can't hold the clock. */
pid_t sound_start(int sound, bool timer);
void sound_stop(pid_t sound);
int ring_away(const char *lock);    /* "clock ring" and the open stay-on file, if any */

#endif
