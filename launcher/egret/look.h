/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Egret as a look (launcher/bird-look.h): the buttons keep the menu's own meaning. */
#define LOOK_NAME "egret"
#define LOOK_CODE "egret/egret.h"
#define LOOK_PICTURES 1
#define LOOK_PANEL 1
#define LOOK_FILM_COST(wave) ((void)(wave), fk_frame_at(boot_ms()))

/* bird-toast.h: the small message. */
#define LOOK_TOAST_STILL 1
