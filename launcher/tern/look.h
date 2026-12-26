/* SPDX-License-Identifier: GPL-2.0-or-later */
/* tern as a look (launcher/bird-look.h). */
#define LOOK_NAME "tern"
#define LOOK_CODE "tern/tern.h"
#define LOOK_OWNS_LEFT_RIGHT 1
#define LOOK_PICTURES 1
/* "full" composes every column and the whole screen anew, "wave" one glide frame. */
#define LOOK_FILM_COST(wave) ((wave) ? tern_blit(tern_at.pos) : (tern_forget(), tern_compose()))
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
#define LOOK_GROUPED_HOME 1 /* a made Home is one category, before the roots */
