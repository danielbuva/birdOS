/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Turnstone as a look (launcher/bird-look.h). */
#define LOOK_NAME "turnstone"
#define LOOK_CODE "turnstone/turnstone.h"
#define LOOK_PICTURES 1
/* "full" composes and writes a whole screen anew, "wave" one frame of a ride. */
#define LOOK_FILM_COST(wave) ((wave) ? ts_ride_frame() : (ts_forget(), (void)look_frame()))
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
