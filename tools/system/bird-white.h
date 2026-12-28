/* birdOS: a game's start on plain white or gray is shown as black.
 *
 * A Game Boy and a Game Boy Advance show their maker's logo on white, and many games begin with that
 * white and fade from it. The emulators leave the logo out, so after birdOS's black the white is a
 * flash. Only what reaches the screen changes: the game, its sound and its saved positions don't.
 *
 * A Game Boy emulator's first picture is not the game's: it is the logo the console's own start left
 * on the screen, for one picture, on white. That one is black too.
 *
 * It ends for good at the first picture that is neither black nor one plain white or gray, at a
 * loaded position, or after BIRD_WHITE_PICTURES, so a game that stays white is not left black.
 * docs/EMULATORS.md#a-start-without-a-white-flash */
#ifndef BIRD_WHITE_H
#define BIRD_WHITE_H
#include "libretro.h"
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* 2.5 s. The longest white seen so far ended at picture 97 (Mario Kart Super Circuit). */
#define BIRD_WHITE_PICTURES 150

static unsigned bird_white_left;
/* Never written, so it takes no memory beyond the page of zeros. As large as any picture of the two. */
static uint16_t bird_white_black[512 * 224];

/* At a start and a restart. */
static void bird_white_start(void) {
	bird_white_left = BIRD_WHITE_PICTURES;
}

/* Bit 1: this picture is shown. Bit 4: a state is being loaded to run ahead, not a person's position. */
static int bird_white_av(retro_environment_t environment) {
	int av = 0;
	return environment(RETRO_ENVIRONMENT_GET_AUDIO_VIDEO_ENABLE, &av) ? av : 1;
}

/* A position was loaded. Running ahead loads one at every frame, and that is not this. */
static void bird_white_loaded(retro_environment_t environment) {
	if (bird_white_left && !(bird_white_av(environment) & 4))
		bird_white_left = 0;
}

/* The picture to show for this one. 16 bits a dot, red 5, green 6, blue 5. */
static const void* bird_white(retro_environment_t environment, const void* picture,
		unsigned width, unsigned height, size_t pitch, bool logo_first) {
	if (!bird_white_left || !picture || !(bird_white_av(environment) & 1))
		return picture;
	bool logo = logo_first && bird_white_left == BIRD_WHITE_PICTURES;
	--bird_white_left;
	uint16_t dot = *(const uint16_t*) picture;
	unsigned red = dot >> 11, green = dot >> 5 & 63, blue = dot & 31;
	if (red != blue || green >> 1 != red || pitch * height > sizeof bird_white_black) {
		bird_white_left = 0;
		return picture;
	}
	for (unsigned y = 0; !logo && y < height; ++y) {
		const uint16_t* row = (const uint16_t*) ((const uint8_t*) picture + y * pitch);
		for (unsigned x = 0; x < width; ++x) {
			if (row[x] != dot) {
				bird_white_left = 0;
				return picture;
			}
		}
	}
	/* Black stays as it is, and the start goes on. */
	return dot ? bird_white_black : picture;
}
#endif
