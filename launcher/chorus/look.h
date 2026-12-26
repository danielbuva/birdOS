/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Dawn Chorus as a look (launcher/bird-look.h). */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "chorus"
#define LOOK_CODE "chorus/chorus.h"
#define LOOK_OWNS_LEFT_RIGHT 1
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(wave) chorus_compose((wave) ? CD_Y : 0, (wave) ? CD_END : CH)
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS 0x171411U, 0x7a6a52U, 0xf1e6ccU
#define LOOK_TOAST_WIDTH(text) ch_width(&ch_small, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) ch_text(&ch_small, x, mid, text, colour, 256U, 640, 256)
#define LOOK_TOAST_INTO chorus_back
#define LOOK_TOAST_BEGIN ch_top = 0, ch_end = CH
#define LOOK_TOAST_NAME ch_name
#define LOOK_TOAST_WORDS(words, out, size) ch_case(words, out, size, 1)
#define LOOK_GROUPED_HOME 1 /* a made Home is one category, before the roots */
#define LOOK_LEVEL_COLOURS 0x312315U, 0xc2792eU, 0xf4cd7dU, 0x52391dU, 0xf4cd7dU
#define LOOK_LEVEL_Y 388 /* the title is at the top */
