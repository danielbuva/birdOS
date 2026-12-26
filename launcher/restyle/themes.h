/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A theme is this table and nothing else: colors, letters, shapes. The layouts
 * read it; it is settled when the program is built, so the compiler folds every
 * field and no theme pays for another. */
#include "fonts.generated.h"

struct rs_theme {
    u32 top, low;               /* the backdrop, top to bottom */
    u32 panel, panel_share;     /* a surface laid on it, 256: solid */
    u32 text, soft;
    u32 accent, on_accent;      /* the chosen thing, and words on it */
    u32 line;                   /* rules and edges */
    int radius;                 /* of panels and rows */
    int edge;                   /* width of the edge round things, 0: none */
    int hard;                   /* 0: soft shadow; else a solid one this far off */
    u32 shade;                  /* how dark the shadow is, of 256 */
    int mat;                    /* white border round a cover */
    int grain;                  /* paper's unevenness */
    const struct ink_font *title, *row, *note;
};

#if RS_THEME == 1
static const struct rs_theme rs_theme = {
    0x1d2748U, 0x0c0f1aU, 0xaab8ffU, 22U, RS_TEXT, RS_SOFT, RS_ACCENT, 0x071225U,
    0x3a456bU, 16, 0, 0, 150U, 0, 0, &ink_big, &ink_mid, &ink_small};
#elif RS_THEME == 2
static const struct rs_theme rs_theme = {
    0xf5eedfU, 0xede4d1U, 0xfffcf4U, 256U, RS_TEXT, RS_SOFT, RS_ACCENT, 0xfff8ecU,
    0xc4b599U, 3, 1, 0, 70U, 6, 5, &rs_paper_title, &rs_paper_text, &rs_paper_note};
#else
static const struct rs_theme rs_theme = {
    0xffcf33U, 0xffcf33U, 0xfffaf0U, 256U, RS_TEXT, RS_SOFT, RS_ACCENT, 0xfffaf0U,
    0x14110dU, 0, 3, 6, 256U, 0, 0, &rs_poster_title, &rs_poster_text, &rs_poster_note};
#endif
