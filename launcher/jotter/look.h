/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Jotter as a look (launcher/bird-look.h). */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "jotter"
#define LOOK_CODE "jotter/jotter.h"
#define LOOK_OWNS_LEFT_RIGHT 1
#define LOOK_PICTURES 1
/* For the film's counts: "full" is the whole page, "wave" the lit row moving. */
#define LOOK_FILM_COST(row) \
    do { \
        if (row) { \
            jot_compose(JOT_LIST_Y, JOT_LIST_Y + JOT_ROW_H); \
            jot_compose(JOT_LIST_Y + JOT_ROW_H, JOT_LIST_Y + 2 * JOT_ROW_H); \
            jot_compose(JOT_FOOT_Y - 1, JH / 2); \
        } else jot_compose(0, JH / 2); \
    } while (0)

/* The panel on the Menu button, in this look's own character. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters. */
#define LOOK_TOAST_COLOURS JOT_PAPER, JOT_INK, JOT_INK
#define LOOK_GROUPED_HOME 1 /* a made Home is one category, before the roots */
#define LOOK_LEVEL_COLOURS 0xc6d2b0U, 0x1a2216U, 0x1a2216U, 0xaab694U, 0x1a2216U
#define LOOK_LEVEL_Y 388 /* the title is at the top */
