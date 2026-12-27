/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Peacock as a look (launcher/bird-look.h): one level at a time, as very
 * large cards of art (apps/peacock/README.md). */
#define LOOK_NAME "peacock"
#define LOOK_CODE "peacock/peacock.h"
#define LOOK_HOME_DEFAULT HOME_STYLE_GAMES /* it opens on the games' art */
#define LOOK_PICTURES 2 /* it reads them itself, behind the frame */
#define LOOK_MOVES 1    /* Left and Right go along the row of cards */
#define LOOK_FILM_COST(wave) ((wave) ? pk_compose_moving() : pk_rebuild())
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS 0x12141eU, 0x3a4058U, KINK
#define LOOK_TOAST_WIDTH(text) pk_width(&pk_small, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) pk_text(&pk_small, x, mid, text, colour, 640, 256)
#define LOOK_TOAST_BEGIN pk_to = saver_hold, pk_w = 720, pk_y0 = 0, pk_y1 = 480
#define LOOK_TOAST_NAME pk_title
#define LOOK_TOAST_WORDS toast_sentence
#define LOOK_TOAST_MID 385
#define LOOK_TOAST_HIGH 28
#define LOOK_LEVEL_COLOURS 0x0c1c1cU, 0xffffffU, 0xffffffU, 0x46575aU, 0xffffffU
