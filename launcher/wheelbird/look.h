/* SPDX-License-Identifier: GPL-2.0-or-later */
/* wheelbird as a look (launcher/bird-look.h). */
#define LOOK_NAME "wheelbird"
#define LOOK_CODE "wheelbird/wheelbird.h"
#define LOOK_OWNS_LEFT_RIGHT 1
#define LOOK_PICTURES 2
#define LOOK_THEMES 3
#define LOOK_THEME_NAMES "SILVER", "BLACK", "RED"
#define LOOK_VIEWS 2 /* games as names or as covers, on Select */
#define LOOK_FILM_COST(wave) ((wave) ? wb_panel(item_on_row(selection)) : wb_draw(1))
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS wb_toned(WB_WHITE), wb_toned(0x55585eU), wb_toned(WB_INK)
#define LOOK_TOAST_WIDTH(text) wb_width(&wb_small, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) wb_text(&wb_small, x, mid, text, colour, 640)
#define LOOK_TOAST_INTO wb_back
#define LOOK_TOAST_BEGIN wb_to = wb_back, wb_top = 0, wb_bottom = WH
#define LOOK_TOAST_NAME wb_name
#define LOOK_TOAST_WORDS(words, out, size) wb_case(words, out, size, 1)
#define LOOK_LEVEL_COLOURS 0xffffffU, 0x8a8f99U, 0x2b75d7U, 0xd5d8deU, 0x1c1c1eU
#define LOOK_LEVEL_Y 388 /* the title is at the top */
