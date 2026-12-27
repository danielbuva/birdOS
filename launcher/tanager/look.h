/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Tanager as a look (launcher/bird-look.h). It is a grid, so the D-pad is its
 * own; A, B and every other button mean what they do in the plain menu. */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "tanager"
#define LOOK_CODE "tanager/tanager.h"
#define LOOK_PICTURES 2
#define LOOK_MOVES 1
/* For FILM_COST: a whole screen anew, or one frame of a moving cursor. */
#define LOOK_FILM_COST(wave) ((wave) ? tn_move_frame(128U) : tn_scene(256U))
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS TN_WHITE, 0xd7d9ecU, TN_INK
#define LOOK_TOAST_WIDTH(text) tn_width(&tn_small, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) tn_text(&tn_small, x, mid, text, colour, 256U, 640)
#define LOOK_TOAST_INTO tn_back
#define LOOK_TOAST_BEGIN tn_clip = (struct tn_rect){0, 0, TN_W, TN_H}
#define LOOK_TOAST_NAME tn_name
#define LOOK_TOAST_WORDS(words, out, size) tn_case(words, out, size, 1)
#define LOOK_LEVEL_COLOURS 0xffffffU, 0x1e337eU, 0xfed239U, 0xd8dceaU, 0x1e337eU
