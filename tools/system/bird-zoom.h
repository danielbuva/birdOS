/* SPDX-License-Identifier: GPL-3.0-or-later
 * Zoom in a game (docs/ZOOM.md). bird-zoom.patch includes this in video_driver.c.
 * The game's picture is one quad that the GPU draws each frame anyway, so zoom
 * only draws it larger and lets the screen's edge cut it: no pass is added and
 * no frame waits. bird-fixed-controls sends "BIRD_ZOOM next" for Menu and R3,
 * and "BIRD_ZOOM left" and so on for Menu and the D-pad.
 *
 * Off is one comparison where the picture's place is worked out. */
#ifndef BIRD_ZOOM_H
#define BIRD_ZOOM_H
#include <stdbool.h>
#include <string.h>

/* In percent of the usual picture. The first is off. */
static const int bird_zoom_percent[] = {100, 150, 200};
#define BIRD_ZOOM_LEVELS ((int)(sizeof(bird_zoom_percent) / sizeof(*bird_zoom_percent)))
#define BIRD_ZOOM_PAN 4 /* presses from the middle to an edge */

struct bird_zoom {
   int level;
   int right, up; /* where one looks, in presses from the middle */
};

/* False: the word is none of ours, or there is nothing to move. */
static inline bool bird_zoom_word(struct bird_zoom *z, const char *word)
{
   int right = 0, up = 0;
   if (!strcmp(word, "next") || !strcmp(word, "back"))
   {
      z->level = (z->level + (*word == 'n' ? 1 : BIRD_ZOOM_LEVELS - 1)) % BIRD_ZOOM_LEVELS;
      if (!z->level)
         z->right = z->up = 0;
      return true;
   }
   /* The buttons stop at both ends; the menu's row goes round, as every setting does. */
   if (!strcmp(word, "in") || !strcmp(word, "out"))
   {
      int level = z->level + (*word == 'i' ? 1 : -1);
      if (level < 0 || level >= BIRD_ZOOM_LEVELS)
         return false;
      z->level = level;
      if (!level)
         z->right = z->up = 0;
      return true;
   }
   if (!strcmp(word, "right"))
      right = 1;
   else if (!strcmp(word, "left"))
      right = -1;
   else if (!strcmp(word, "up"))
      up = 1;
   else if (!strcmp(word, "down"))
      up = -1;
   else
      return false;
   if (!z->level
         || z->right + right > BIRD_ZOOM_PAN || z->right + right < -BIRD_ZOOM_PAN
         || z->up + up > BIRD_ZOOM_PAN || z->up + up < -BIRD_ZOOM_PAN)
      return false;
   z->right += right;
   z->up    += up;
   return true;
}

/* One side of the picture: where it starts and how long it is, on a screen of
 * `full`. Looking towards the far end moves the picture back. An edge of the
 * picture never comes further in than the edge of the screen, and a picture
 * that still fits stays in the middle. */
static inline void bird_zoom_side(int *at, unsigned *length, unsigned full, int percent, int look)
{
   int large = (int)(*length * (unsigned)percent / 100);
   int room  = large > (int)full ? (large - (int)full) / 2 : 0;
   *at      += ((int)*length - large) / 2 - look * room / BIRD_ZOOM_PAN;
   *length   = (unsigned)large;
}

/* `y_down`: the screen's lines are counted from the top. GL counts from the
 * bottom. */
static inline void bird_zoom_place(const struct bird_zoom *z, int *x, int *y,
      unsigned *width, unsigned *height, unsigned full_width, unsigned full_height, bool y_down)
{
   if (!z->level)
      return;
   bird_zoom_side(x, width, full_width, bird_zoom_percent[z->level], z->right);
   bird_zoom_side(y, height, full_height, bird_zoom_percent[z->level], y_down ? -z->up : z->up);
}

static inline const char *bird_zoom_name(const struct bird_zoom *z)
{
   static const char *const name[] = {"OFF", "150%", "200%"};
   return name[z->level];
}
#endif
