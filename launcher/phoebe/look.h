/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Phoebe as a look (launcher/bird-look.h). */
#define LOOK_NAME "phoebe"
#define LOOK_CODE "phoebe/phoebe.h"
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(wave) ((wave) ? pb_compose(pb_left) : (void)look_frame())
