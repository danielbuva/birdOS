/* SPDX-License-Identifier: GPL-2.0-or-later */
/* tern as a look (launcher/bird-look.h). */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "tern"
#define LOOK_CODE "tern/tern.h"
#define LOOK_OWNS_LEFT_RIGHT 1
#define LOOK_PICTURES 1
#define LOOK_THEMES 3
#define LOOK_THEME_NAMES "SLATE", "PAPER", "EMBER"
/* "full" composes every column and the whole screen anew, "wave" one glide frame. */
#define LOOK_FILM_COST(wave) ((wave) ? tern_blit(tern_at.pos) : (tern_forget(), tern_compose()))
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS TBG, 0x5a6072U, TINK
#define LOOK_TOAST_WIDTH(text) tern_width(&tern_small, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) tern_text(&tern_small, x, mid, text, colour, 640)
#define LOOK_TOAST_BEGIN tern_into(saver_hold, 720, 480)
#define LOOK_TOAST_NAME tern_name
#define LOOK_TOAST_WORDS(words, out, size) tern_case(words, out, size, 1)
#define LOOK_GROUPED_HOME 1 /* a made Home is one category, before the roots */
#define LOOK_LEVEL_COLOURS 0x1a1d26U, 0x8ed36aU, 0x8ed36aU, 0x3b5039U, 0xedeef3U
#define LOOK_LEVEL_Y 388 /* the title is at the top */
