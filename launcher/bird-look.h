/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A look: our launcher with another way of drawing itself and of moving, chosen
 * when it is built (docs/FRONTENDS.md, Adding a look). Without -DBIRD_LOOK none
 * of this is in the program.
 *
 * -DBIRD_LOOK='"NAME/look.h"' names launcher/NAME/look.h, which holds macros
 * only, because the launcher's first lines read it:
 *
 *   LOOK_NAME              "NAME", what the menu writes into the first-frame marker
 *   LOOK_CODE              "NAME/NAME.h", the look itself
 *   LOOK_OWNS_LEFT_RIGHT   1: Left and Right go to look_press, not up and down
 *   LOOK_OWNS_UP_DOWN      1: Up and Down go to look_press, moving no row
 *   LOOK_OWNS_SHOULDERS    1: L1 and R1 go to look_press, paging no list
 *                          Both may be expressions, for a look that wants them
 *                          on some screens only
 *   LOOK_OWNS_X            1: X goes to look_press, also where it does nothing
 *                          in the plain menu
 *   LOOK_PICTURES          1: the look shows game pictures itself
 *                          2: and reads them itself too, with look_read_picture
 *   LOOK_MOVES             1: look_move says what the D-pad, L1 and R1 do (a grid)
 *   LOOK_STICK             1: look_stick reads the left stick
 *   LOOK_HOME_CAP          how many Home tiles it draws at once, if not all
 *                          (home_page_rows gives the ones on screen)
 *   LOOK_DRAWS             whether the look has the screen now, for a look that
 *                          leaves it to the plain menu at times (look_frame 0)
 */
#ifndef BIRD_LOOK_H
#define BIRD_LOOK_H

#ifdef BIRD_LOOK
#include BIRD_LOOK
#define LOOK(...) __VA_ARGS__
/* A look defines all six. */
/* The whole screen anew, after anything changed. 0: not the handheld's screen,
 * and the plain menu draws. */
static int look_frame(void);
/* What can be shown before the buttons work. 0 as above. */
static int look_startup(void);
/* A press, before the menu's own handling (not in search or the Start page).
 * 0: not the look's. 1: done, and *redraw says the menu's place changed.
 * 2: do what B does. */
static int look_press(u32 code, int *redraw);
/* Any key went down or up. */
static void look_input(void);
/* How long the loop may sleep: at most timeout_ms. */
static u64 look_poll_timeout(u64 timeout_ms);
/* One turn of the loop: draw the frame that is due. */
static void look_service(void);
#ifdef LOOK_MOVES
/* A press, before the menu moves (not in search or the Start page). 1: it moves
 * *steps rows in *direction, none if *steps is 0. 0: the menu's own meaning. */
static int look_move(u32 code, int *direction, u32 *steps);
#endif
#ifdef LOOK_STICK
struct input_event;
/* An event that is no key, so a stick's axis or the end of a report. 1: it
 * changed the menu's place. */
static int look_stick(const struct input_event *event);
#endif
#else
#define LOOK(...)
#endif

#ifndef LOOK_OWNS_X
#define LOOK_OWNS_X 0
#endif
#ifndef LOOK_OWNS_LEFT_RIGHT
#define LOOK_OWNS_LEFT_RIGHT 0
#endif
#ifndef LOOK_OWNS_UP_DOWN
#define LOOK_OWNS_UP_DOWN 0
#endif
#ifndef LOOK_OWNS_SHOULDERS
#define LOOK_OWNS_SHOULDERS 0
#endif
#ifndef LOOK_PICTURES
#define LOOK_PICTURES 0
#endif
#ifndef LOOK_DRAWS
#define LOOK_DRAWS 1
#endif

/* How many Home tiles the look draws at once; 0: all of them. */
#ifndef LOOK_HOME_CAP
#define LOOK_HOME_CAP 0
#endif

#endif
