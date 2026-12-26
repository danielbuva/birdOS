/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Familiar as a look (launcher/bird-look.h). */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "familiar"
#define LOOK_CODE "familiar/familiar.h"
/* Up and Down step a row of cards on the systems page, where Left and Right are
 * the launcher's own step of one. Elsewhere all four stay the launcher's. */
#define LOOK_OWNS_UP_DOWN (view == VIEW_SYSTEMS)
#define LOOK_PICTURES 1
/* For the film's counts: "full" is the whole page, "wave" one row moving. */
#define LOOK_FILM_COST(row) \
    do { \
        if (row) { \
            fam_compose(FAM_LIST_Y, FAM_LIST_Y + FAM_ROW_H); \
            fam_compose(FAM_LIST_Y + FAM_ROW_H, FAM_LIST_Y + 2 * FAM_ROW_H); \
            fam_compose(FAM_FOOT_Y, FH); \
        } else fam_compose(0, FH); \
    } while (0)
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS 0x1d1c20U, FAM_LINE, FAM_WHITE
#define LOOK_TOAST_WIDTH(text) fam_width(&fam_font_small, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) fam_text(&fam_font_small, x, mid, text, colour, 640)
#define LOOK_TOAST_INTO fam_back
#define LOOK_TOAST_BEGIN fam_top = 0, fam_bottom = FH
#define LOOK_TOAST_NAME jot_name
#define LOOK_TOAST_WORDS(words, out, size) jot_case(words, out, size, 1)
#define LOOK_LEVEL_COLOURS 0x141318U, 0x56524aU, 0xc57b37U, 0x3a3840U, 0xf2f1eaU
#define LOOK_LEVEL_Y 388 /* the title is at the top */
