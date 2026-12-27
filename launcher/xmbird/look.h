/* SPDX-License-Identifier: GPL-2.0-or-later */
/* xmbird as a look (launcher/bird-look.h). */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "xmbird"
#define LOOK_CODE "xmbird/xmbird.h"
#define LOOK_OWNS_LEFT_RIGHT 1
#define LOOK_PICTURES 1
#define LOOK_THEMES 3
#define LOOK_THEME_NAMES "MONTH", "BLACK", "WINE"
#define LOOK_FILM_COST(wave) xmb_compose((wave) ? XWAVE_TOP : 0, (wave) ? XWAVE_END : XH)
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
#define LOOK_LEVEL_COLOURS 0x10182cU, 0x7f89b0U, 0xffffffU, 0x34405cU, 0xffffffU
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS 0x141a38U, 0x7f8cc0U, 0xffffffU
#define LOOK_TOAST_WIDTH(text) xmb_width(&xmb_small, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) ((void)(colour), xmb_text(&xmb_small, x, mid, text, 256U, 640, 0))
#define LOOK_TOAST_INTO xmb_back
#define LOOK_TOAST_BEGIN clip_top = 0, clip_bottom = XH
#define LOOK_TOAST_NAME xmb_name
#define LOOK_TOAST_WORDS(words, out, size) xmb_case(words, out, size, 1)
#define LOOK_GROUPED_HOME 1 /* a made Home is one category, before the roots */
