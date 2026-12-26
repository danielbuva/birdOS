/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Courser as a look (launcher/bird-look.h). On Home the D-pad walks the map's
 * stations (look_move); on a line, Left and Right change line (look_press). */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "courser"
#define LOOK_CODE "courser/courser.h"
#define LOOK_HOME_CAP 9U /* more are a page on */
#define LOOK_HOME_DEFAULT HOME_STYLE_SYSTEMS /* a line for each console */
#define LOOK_OWNS_LEFT_RIGHT 1
#define LOOK_PICTURES 1
#define LOOK_MOVES 1
/* "full" draws the whole screen anew, "wave" one frame of a glide. */
#define LOOK_FILM_COST(wave) ((wave) ? cr_blit_glide(96U) : (cr_forget(), cr_compose()))

/* The panel on the Menu button, in this look's own character. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS 0xf6f4eeU, 0x15181dU, 0x15181dU
#define LOOK_TOAST_WIDTH(text) cr_width(&cr_small, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) cr_text(&cr_small, x, mid, text, colour, 640)
#define LOOK_TOAST_BEGIN cr_into(saver_hold, CW, CW, CH)
#define LOOK_TOAST_NAME cr_name
#define LOOK_TOAST_WORDS(words, out, size) cr_case(words, out, size, 1)
#define LOOK_LEVEL_COLOURS 0xffffffU, 0x14141cU, 0x0066b0U, 0xd5d1c9U, 0x14141cU
#define LOOK_LEVEL_Y 388 /* the title is at the top */
