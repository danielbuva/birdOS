/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The quail's voice: one short chirp a letter, worked out from numbers, so
 * nothing recorded or borrowed ships. It is played by a thread of the welcome's
 * own through the sound server, at the person's volume and mute, and nothing
 * else waits for it. */
#include <stdint.h>

#define VOICE_RATE 48000
#define VOICE_COUNT 3
enum voice_mood { VOICE_CALM, VOICE_GLAD };

/* Milliseconds from the start of the text until letter `n` is there. Lines are
 * split by '\n', which is not a letter. The text and the voice both go by this. */
int voice_time(const char *text, int n);
/* The sound of the text, at most `room` samples. Returns how many. */
int voice_render(int voice, enum voice_mood mood, const char *text, int16_t *out, int room);
/* Say it from now. A sound server that is not up yet is joined where the text then is. */
void voice_say(int voice, enum voice_mood mood, const char *text);
void voice_hush(void);
