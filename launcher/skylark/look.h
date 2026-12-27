/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Skylark as a look (launcher/bird-look.h). */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "skylark"
#define LOOK_CODE "skylark/skylark.h"
#define LOOK_PICTURES 1
/* "full" paints the sky and the whole screen anew, "wave" one frame of the row. */
#define LOOK_FILM_COST(wave) ((wave) ? sk_slide_frame() : (sk_forget(), (void)look_frame()))
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS 0x3d5fa8U, SK_SOFT, SK_PAPER
#define LOOK_TOAST_WIDTH(text) sk_width(&sk_small, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) sk_text(&sk_small, x, mid, text, colour, 256U, 640)
#define LOOK_TOAST_INTO sk_back
#define LOOK_TOAST_BEGIN sk_y0 = 0, sk_y1 = SK_H
#define LOOK_TOAST_NAME sk_name
#define LOOK_TOAST_WORDS(words, out, size) sk_case(words, out, size, 1)
#define LOOK_LEVEL_COLOURS 0x272161U, 0x986e9fU, 0xffffffU, 0x6d3b7cU, 0xfdfdfdU
#define LOOK_LEVEL_Y 388 /* the title is at the top */
