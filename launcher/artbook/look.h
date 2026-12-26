/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Art Book Next's layouts as a look (launcher/bird-look.h). The art is not here:
 * apps/artbook/README.md. Without its pack the plain menu draws. */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "artbook"
#define LOOK_CODE "artbook/artbook.h"
#define LOOK_OWNS_LEFT_RIGHT (abn_ready)
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(row) abn_compose((row) ? ABN_LIST_CLIP_TOP : 0, (row) ? ABN_LIST_CLIP_END : ABN_H)
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
#define LOOK_PANEL_WHEN abn_ready /* without its art pack: the plain one */
