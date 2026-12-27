/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Turnstone as a look (launcher/bird-look.h). */
#define LOOK_NAME "turnstone"
#define LOOK_CODE "turnstone/turnstone.h"
#define LOOK_PICTURES 1
/* "full" composes and writes a whole screen anew, "wave" one frame of a ride. */
#define LOOK_FILM_COST(wave) ((wave) ? ts_ride_frame() : (ts_forget(), (void)look_frame()))
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters. */
#define LOOK_TOAST_COLOURS TS_PANEL, TS_WARM, TS_TEXT
#define LOOK_LEVEL_COLOURS 0x0e1f25U, 0xfeb748U, 0xfeb748U, 0x1d3844U, 0xf4edd9U
