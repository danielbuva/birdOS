/* SPDX-License-Identifier: GPL-2.0-or-later */
/* xmbird as a look (launcher/bird-look.h). */
#define LOOK_NAME "xmbird"
#define LOOK_CODE "xmbird/xmbird.h"
#define LOOK_OWNS_LEFT_RIGHT 1
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(wave) xmb_compose((wave) ? XWAVE_TOP : 0, (wave) ? XWAVE_END : XH)
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
#define LOOK_LEVEL_COLOURS 0x10182cU, 0x7f89b0U, 0xffffffU, 0x34405cU, 0xffffffU
#define LOOK_GROUPED_HOME 1 /* a made Home is one category, before the roots */
