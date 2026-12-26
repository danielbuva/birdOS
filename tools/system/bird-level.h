// SPDX-License-Identifier: GPL-3.0-or-later
/* The volume and brightness bar over a RetroArch game (docs/MENU.md, The level
 * bar), in place of RetroArch's message. bird-fixed-controls sends
 * "BIRD_LEVEL Volume 40". The GL driver draws it into the picture it is about to
 * show, as cleared boxes: no plane, shader, texture or buffer, and the frame and
 * the performance display stay. Not shown, it is one comparison a picture.
 *
 * bird-level.patch includes this in runloop.c, which owns the state, in
 * video_driver.c, and in gl2.c and gl3.c with BIRD_LEVEL_DRAWS. */
#ifndef BIRD_LEVEL_HOST
#define BIRD_LEVEL_HOST
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

#define BIRD_LEVEL_SHOW_US 1200000

struct bird_level
{
   int64_t until;   /* 0: not shown */
   int kind;
   unsigned percent;
};
extern struct bird_level bird_level;

static inline int64_t bird_level_now(void)
{
   struct timespec t;
   clock_gettime(CLOCK_MONOTONIC, &t);
   return (int64_t)t.tv_sec * 1000000 + t.tv_nsec / 1000;
}

/* "Volume 40" or "Brightness 40". */
static inline bool bird_level_take(const char *text)
{
   char word[16];
   unsigned percent;
   if (!text || sscanf(text, "%15s %u", word, &percent) != 2 ||
         (strcmp(word, "Volume") && strcmp(word, "Brightness")) || percent > 100)
      return false;
   bird_level.kind    = *word == 'B';
   bird_level.percent = percent;
   bird_level.until   = bird_level_now() + BIRD_LEVEL_SHOW_US;
   return true;
}

#ifdef BIRD_LEVEL_DRAWS
#include "bird-level-draw.h"

extern bool bird_drawn_over; /* gl3.c: this picture is not the game's alone */

struct bird_level_screen
{
   int left, top, height, scale;
};

static void bird_level_clear(void *to, int x, int y, int w, int h, unsigned colour)
{
   const struct bird_level_screen *s = (const struct bird_level_screen*)to;
   glScissor(s->left + x * s->scale, s->height - s->top - (y + h) * s->scale,
         w * s->scale, h * s->scale);
   glClearColor((colour >> 16 & 255) / 255.0f, (colour >> 8 & 255) / 255.0f,
         (colour & 255) / 255.0f, 1.0f);
   glClear(GL_COLOR_BUFFER_BIT);
}

/* Last of all, into the screen's own buffer, width by height. */
static void bird_level_gl(unsigned width, unsigned height)
{
   static const struct bird_level_colours colours = { BIRD_LEVEL_GAME_COLOURS };
   struct bird_level_screen s;
   if (!bird_level.until)
      return;
   /* This picture or the one that takes the bar away again: either way the next
    * one is drawn anew, also when the core sends none. */
   bird_drawn_over = true;
   if (bird_level_now() >= bird_level.until)
   {
      bird_level.until = 0;
      return;
   }
   s.scale  = height >= 960 ? (int)height / 480 : 1;
   s.height = (int)height;
   s.left   = ((int)width - BIRD_LEVEL_W * s.scale) / 2;
   s.top    = BIRD_LEVEL_TOP * s.scale;
   glBindFramebuffer(GL_FRAMEBUFFER, 0);
   glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
   glEnable(GL_SCISSOR_TEST);
   bird_level_draw(bird_level_clear, &s, 0, 0, bird_level.kind, bird_level.percent, &colours);
   glDisable(GL_SCISSOR_TEST);
   glClearColor(0.0f, 0.0f, 0.0f, 0.0f);
}
#endif
#endif
