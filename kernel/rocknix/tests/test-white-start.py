#!/usr/bin/env python3
"""A Game Boy or Game Boy Advance game's start on plain white or gray is shown as black, until its first
picture (tools/system/bird-white.h). The header runs against a pretended frontend."""
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

LIBRETRO = "#define RETRO_ENVIRONMENT_GET_AUDIO_VIDEO_ENABLE 1\ntypedef bool (*retro_environment_t)(unsigned, void*);\n"
TEST = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include "bird-white.h"
static int av = 3;
static bool environment(unsigned command, void* data) { (void) command; *(int*) data = av; return true; }
static uint16_t picture[160][256];
static void fill(uint16_t dot) {
	for (int y = 0; y < 160; ++y)
		for (int x = 0; x < 256; ++x) picture[y][x] = x < 240 ? dot : 0x1234; /* past the edge: not looked at */
}
static const void* show(bool logo) { return bird_white(environment, picture, 240, 160, sizeof picture[0], logo); }
static bool hidden(void) {
	const uint16_t* p = show(false);
	if (p == &picture[0][0]) return false;
	assert(p == bird_white_black && !p[0]);
	return true;
}
int main(void) {
	bird_white_start();
	fill(0);
	assert(!hidden()); /* black is shown as it is, and the start goes on */
	fill(0xffff);
	assert(hidden());
	fill(0x8410); /* gray, as a fade has it */
	assert(hidden());
	picture[159][239] = 0; /* one dot of a picture ends it for good */
	assert(!hidden());
	fill(0xffff);
	assert(!hidden());

	bird_white_start(); /* a plain colour is a picture */
	fill(0xf800);
	assert(!hidden());
	fill(0xffff);
	assert(!hidden());

	bird_white_start(); /* a game that stays white is not left black */
	for (int i = 0; i < BIRD_WHITE_PICTURES; ++i) assert(hidden());
	assert(!hidden());

	bird_white_start(); /* a position that is loaded is shown as it was saved */
	av = 3;
	bird_white_loaded(environment);
	assert(!hidden());

	bird_white_start(); /* running ahead loads too, and hides pictures that nobody sees */
	av = 5;
	bird_white_loaded(environment);
	av = 2;
	for (int i = 0; i < 1000; ++i) assert(!hidden());
	av = 3;
	assert(hidden());
	assert(bird_white(environment, NULL, 240, 160, 512, false) == NULL);

	bird_white_start(); /* the logo a Game Boy's start leaves, for its one picture */
	fill(0xffff);
	picture[80][100] = 0;
	assert(show(true) == bird_white_black);
	assert(show(true) == &picture[0][0]);

	bird_white_start(); /* and no logo to hide behind a coloured first dot */
	fill(0x07e0);
	assert(show(true) == &picture[0][0]);
	puts("PASS a start on plain white is shown as black, and nothing else is");
}
'''

with tempfile.TemporaryDirectory() as temporary:
    work = Path(temporary)
    (work / "libretro.h").write_text("#include <stdbool.h>\n" + LIBRETRO)
    (work / "bird-white.h").write_text((ROOT / "tools/system/bird-white.h").read_text())
    (work / "test.c").write_text(TEST)
    subprocess.run(["cc", "-Wall", "-Werror", "-o", work / "test", work / "test.c"], check=True)
    subprocess.run([work / "test"], check=True)
