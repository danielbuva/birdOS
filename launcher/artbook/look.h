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
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS 0x141418U, 0x5a5a62U, 0xe6e6eaU
/* Without its art pack: the menu's own letters. */
#define LOOK_TOAST_WIDTH(text) (abn_ready ? abn_width(abn_help, text) : (int)string_length(text) * 12)
#define LOOK_TOAST_TEXT(x, mid, text, colour) \
    (abn_ready ? (void)abn_text(abn_help, x, mid, text, 0xff000000U | (colour), 640) \
               : (void)draw_text(x, (mid) - 7, text, 2, colour))
#define LOOK_TOAST_INTO (abn_ready ? (volatile u32 *)abn_back : (volatile u32 *)saver_hold)
#define LOOK_TOAST_BEGIN abn_top = 0, abn_bottom = ABN_H
#define LOOK_TOAST_NAME(text, out, size) (abn_ready ? abn_cased(text, out, size) : (text))
#define LOOK_TOAST_WORDS(words, out, size) (abn_ready ? toast_sentence(words, out, size) : (words))
#define LOOK_LEVEL_Y 388 /* the title is at the top */
