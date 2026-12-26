/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The four colors the shared drawing wants before anything is declared. */
#if RS_THEME == 1 /* dusk: deep blue, glass panels, round, soft shadows */
#define RS_PAPER 0x0c0f1aU
#define RS_TEXT 0xf2f4fbU
#define RS_SOFT 0x98a1bcU
#define RS_ACCENT 0x5b9dffU
#elif RS_THEME == 2 /* paper: cream, serif, hairlines, pictures mounted on white */
#define RS_PAPER 0xede4d1U
#define RS_TEXT 0x2b241bU
#define RS_SOFT 0x7c6f5cU
#define RS_ACCENT 0xa23b2bU
#else /* poster: flat loud color, black edges, hard shadows, square */
#define RS_PAPER 0xffcf33U
#define RS_TEXT 0x14110dU
#define RS_SOFT 0x5c4a12U
#define RS_ACCENT 0xe8442aU
#endif
