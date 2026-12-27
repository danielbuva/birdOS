/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Shearwater as a look (launcher/bird-look.h): a shelf of covers turned in
 * depth, the reached one standing upright (apps/shearwater/README.md). */
#define LOOK_NAME "shearwater"
#define LOOK_CODE "shearwater/shearwater.h"
#define LOOK_PICTURES 2
#define LOOK_HOME_DEFAULT HOME_STYLE_GAMES /* the shelf opens on the games */
#define LOOK_FILM_COST(wave) ((void)(wave), sw_redraw())
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS PT_PANEL, PT_FAINT, PT_INK
#define LOOK_TOAST_WIDTH(text) pt_wide(PT_SMALL, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) pt_word(PT_SMALL, x, (mid) - pt_cap[PT_SMALL] / 2, text, colour)
#define LOOK_TOAST_BEGIN pt_into(saver_hold, PT_W, PT_H)
#define LOOK_TOAST_MID 428
#define LOOK_TOAST_HIGH 30
#define LOOK_LEVEL_COLOURS 0x09121dU, 0xfece6dU, 0xfece6dU, 0x203948U, 0xffffffU
#define LOOK_LEVEL_Y 96 /* under the header, over the pictures */
