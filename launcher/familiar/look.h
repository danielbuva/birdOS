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
