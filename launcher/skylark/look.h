/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Skylark as a look (launcher/bird-look.h). */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "skylark"
#define LOOK_CODE "skylark/skylark.h"
#define LOOK_PICTURES 1
/* "full" paints the sky and the whole screen anew, "wave" one frame of the row. */
#define LOOK_FILM_COST(wave) ((wave) ? sk_slide_frame() : (sk_forget(), (void)look_frame()))
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
