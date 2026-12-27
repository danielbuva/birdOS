/* SPDX-License-Identifier: GPL-2.0-or-later */
/* bladebird as a look (launcher/bird-look.h). */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "bladebird"
#define LOOK_CODE "bladebird/bladebird.h"
#define LOOK_OWNS_LEFT_RIGHT 1
#define LOOK_PICTURES 1
#define LOOK_THEMES 3
#define LOOK_THEME_NAMES "SILVER", "GRAPHITE", "STEEL"
/* "full" draws pages and tabs anew, "wave" only the words over the kept copy. */
#define LOOK_FILM_COST(wave) ((wave) ? (void)0 : (void)(blade_kept_for = 0U), blade_compose())
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS 0xe4e6eaU, 0x6c7178U, 0x1c1f24U
#define LOOK_TOAST_WIDTH(text) blade_width(&blade_small, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) blade_text(&blade_small, x, mid, text, colour, 256U, 640, 0)
#define LOOK_TOAST_INTO blade_back
#define LOOK_TOAST_NAME blade_name
#define LOOK_TOAST_WORDS(words, out, size) blade_case(words, out, size, 1)
#define LOOK_GROUPED_HOME 1 /* a made Home is one category, before the roots */
#define LOOK_LEVEL_COLOURS 0xf4f5f2U, 0x858782U, 0x4e9a16U, 0xcccec9U, 0x3c3c3cU
