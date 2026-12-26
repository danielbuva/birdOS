/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Phoebe as a look (launcher/bird-look.h). */
#define LOOK_NAME "phoebe"
#define LOOK_CODE "phoebe/phoebe.h"
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(wave) ((wave) ? pb_compose(pb_left) : (void)look_frame())

/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS PB_NIGHT, PB_VIOLET, DP_CREAM
#define LOOK_TOAST_WIDTH(text) dp_width(&dp_small, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) dp_text(&dp_small, x, mid, text, colour, 256U, 640)
#define LOOK_TOAST_INTO dp_back
#define LOOK_TOAST_BEGIN dp_clip = (struct dp_box){0, 0, DW, DH}
#define LOOK_TOAST_NAME dp_title
#define LOOK_TOAST_WORDS toast_sentence
#define LOOK_LEVEL_Y 388 /* the title is at the top */
