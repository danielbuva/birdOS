// SPDX-License-Identifier: GPL-3.0-or-later
/* RetroArch's messages over a game, drawn as ours (docs/MENU.md, Messages over a
 * game): the in-game menu's letters in the level bar's box, sliding up from the
 * bottom edge. bird-message.patch keeps every message in RetroArch's own queue,
 * which already decides what shows and for how long, and hands the text of the
 * moment to bird_osd_gl() instead of RetroArch's font.
 *
 * The box is drawn in memory once for a new text. A picture then costs four
 * copies of it into the screen's buffer: no shader, no blending. Without a
 * message a picture costs one comparison.
 *
 * gl2.c and gl3.c include this, one of them at a time draws. check-osd.c includes
 * it with a pretend GL. */
#ifndef BIRD_OSD_H
#define BIRD_OSD_H
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "bird-level-draw.h"

#define u8 uint8_t
#define u32 uint32_t
#define rectangle bird_osd_rectangle
static void bird_osd_rectangle(int x, int y, int w, int h, uint32_t colour);
#include "bird-label.h"
#undef rectangle
#undef u32
#undef u8

enum
{
   BIRD_OSD_LETTER = 3,                     /* screen pixels to a letter's pixel */
   BIRD_OSD_ADVANCE = 6 * BIRD_OSD_LETTER,
   BIRD_OSD_PAD = 18, BIRD_OSD_EDGE = 3,
   BIRD_OSD_HIGH = 48, BIRD_OSD_LINE = 32,  /* one line; each further one */
   BIRD_OSD_LINES = 3, BIRD_OSD_COLUMNS = 34,
   BIRD_OSD_BOTTOM = 20,                    /* from the screen's edge */
   BIRD_OSD_SLIDE_US = 150000
};

/* video_driver.c asks: a picture has to be drawn although the core sent none. */
extern bool bird_osd_up;

struct bird_osd_text
{
   char line[BIRD_OSD_LINES][BIRD_OSD_COLUMNS + 1];
   int lines, columns, width, height;
};

static struct bird_osd
{
   unsigned texture, framebuffer;
   char message[512];               /* the one that is drawn */
   struct bird_osd_text text;
   int64_t since;                   /* when it came, or when it started to go */
   bool going;
} bird_osd;

static uint32_t *bird_osd_pixels;   /* only while a box is being drawn */
static int bird_osd_stride, bird_osd_rows;

static int64_t bird_osd_now(void)
{
#ifdef BIRD_OSD_CLOCK
   return BIRD_OSD_CLOCK;
#else
   struct timespec t;
   clock_gettime(CLOCK_MONOTONIC, &t);
   return (int64_t)t.tv_sec * 1000000 + t.tv_nsec / 1000;
#endif
}

/* The message in the letters we have, or false: then RetroArch's font draws it,
 * as it can show other alphabets. Accented Latin letters lose their accent. */
static bool bird_osd_plain(const char *message, char *out, size_t size)
{
   static const char latin[] = "AAAAAAACEEEEIIIIDNOOOOOxOUUUUYTs"
                               "aaaaaaaceeeeiiiidnooooo/ouuuuyty";
   const unsigned char *at = (const unsigned char*)message;
   size_t n = 0;
   /* A finished job's text comes with "100%: " in front. */
   if (!strncmp(message, "100%: ", 6))
      at += 6;
   while (*at && n + 4 < size)
   {
      unsigned c = *at++;
      if (c >= 0x80)
      {
         int more = c >= 0xf0 ? 3 : c >= 0xe0 ? 2 : c >= 0xc0 ? 1 : -1;
         if (more < 0)
            return false;
         c &= 0x3f >> more;
         while (more--)
         {
            if ((*at & 0xc0) != 0x80)
               return false;
            c = c << 6 | (*at++ & 0x3f);
         }
         if (c >= 0xc0 && c <= 0xff)
            c = (unsigned char)latin[c - 0xc0];
         else if (c == 0x2018 || c == 0x2019)
            c = '\'';
         else if (c == 0x201c || c == 0x201d)
            c = '"';
         else if (c == 0x2013 || c == 0x2014)
            c = '-';
         else if (c == 0xa0)
            c = ' ';
         else if (c == 0x2026)
         {
            out[n++] = '.', out[n++] = '.', out[n++] = '.';
            continue;
         }
         else
            return false;
      }
      out[n++] = c < 0x20 || c == 0x7f ? ' ' : (char)c;
   }
   out[n] = 0;
   return true;
}

static bool bird_osd_draws(const char *message)
{
   char plain[sizeof(bird_osd.message)];
   return message && bird_osd_plain(message, plain, sizeof(plain));
}

/* Broken between words, or inside one that is too long. What does not fit ends
 * in three dots. */
static bool bird_osd_break(const char *message, int columns, struct bird_osd_text *t)
{
   char plain[sizeof(bird_osd.message)];
   const char *at = plain;
   if (!bird_osd_plain(message, plain, sizeof(plain)))
      return false;
   if (columns > BIRD_OSD_COLUMNS)
      columns = BIRD_OSD_COLUMNS;
   if (columns < 8)
      return false;
   memset(t, 0, sizeof(*t));
   while (t->lines < BIRD_OSD_LINES)
   {
      int length, take;
      char *line = t->line[t->lines];
      while (*at == ' ')
         at++;
      if (!*at)
         break;
      length = (int)strlen(at);
      take   = length;
      if (take > columns)
      {
         for (take = columns; take > 0 && at[take] != ' '; take--) {}
         if (!take)
            take = columns;
      }
      memcpy(line, at, take);
      at += take;
      while (*at == ' ')
         at++;
      if (++t->lines == BIRD_OSD_LINES && *at)
      {
         if (take > columns - 3)
            take = columns - 3;
         memcpy(line + take, "...", 4);
         take += 3;
      }
      while (take > 0 && line[take - 1] == ' ')
         line[--take] = 0;
      if (take > t->columns)
         t->columns = take;
   }
   if (!t->lines)
      return false;
   t->width  = t->columns * BIRD_OSD_ADVANCE - BIRD_OSD_LETTER + 2 * BIRD_OSD_PAD;
   t->height = BIRD_OSD_HIGH + (t->lines - 1) * BIRD_OSD_LINE;
   return true;
}

/* 0xrrggbb, into memory that is read as red, green, blue, alpha. */
static void bird_osd_rectangle(int x, int y, int w, int h, uint32_t colour)
{
   uint32_t pixel = 0xff000000u | (colour & 0xff) << 16 | (colour & 0xff00) | (colour >> 16 & 0xff);
   int i, j;
   for (j = y < 0 ? 0 : y; j < y + h && j < bird_osd_rows; j++)
      for (i = x < 0 ? 0 : x; i < x + w && i < bird_osd_stride; i++)
         bird_osd_pixels[j * bird_osd_stride + i] = pixel;
}

static void bird_osd_fill(void *to, int x, int y, int w, int h, unsigned colour)
{
   (void)to;
   bird_osd_rectangle(x, y, w, h, colour);
}

static void bird_osd_paint(const struct bird_osd_text *t, uint32_t *pixels)
{
   static const struct bird_level_colours c = { BIRD_LEVEL_GAME_COLOURS };
   int i;
   bird_osd_pixels = pixels;
   bird_osd_stride = t->width;
   bird_osd_rows   = t->height;
   bird_level_box(bird_osd_fill, NULL, 0, 0, t->width, t->height, c.edge);
   bird_level_box(bird_osd_fill, NULL, BIRD_OSD_EDGE, BIRD_OSD_EDGE,
         t->width - 2 * BIRD_OSD_EDGE, t->height - 2 * BIRD_OSD_EDGE, c.back);
   for (i = 0; i < t->lines; i++)
   {
      int length = (int)strlen(t->line[i]);
      int wide   = length * BIRD_OSD_ADVANCE - BIRD_OSD_LETTER;
      label_bytes((t->width - wide) / 2, 13 + i * BIRD_OSD_LINE,
            (const uint8_t*)t->line[i], length, BIRD_OSD_LETTER, c.ink);
   }
}

/* The driver's context is new: what we had went with the old one. */
static void bird_osd_reset(void)
{
   memset(&bird_osd, 0, sizeof(bird_osd));
   bird_osd_up = false;
}

static bool bird_osd_load(const char *message, int columns)
{
   struct bird_osd_text t;
   uint32_t *pixels;
   if (!bird_osd_break(message, columns, &t) || !(pixels = (uint32_t*)calloc((size_t)t.width * t.height, 4)))
      return false;
   bird_osd_paint(&t, pixels);
   if (!bird_osd.texture)
   {
      glGenTextures(1, &bird_osd.texture);
      glGenFramebuffers(1, &bird_osd.framebuffer);
   }
   glBindTexture(GL_TEXTURE_2D, bird_osd.texture);
   glBindBuffer(GL_PIXEL_UNPACK_BUFFER, 0);
   glPixelStorei(GL_UNPACK_ROW_LENGTH, 0);
   glPixelStorei(GL_UNPACK_ALIGNMENT, 4);
   glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, t.width, t.height, 0, GL_RGBA, GL_UNSIGNED_BYTE, pixels);
   glBindFramebuffer(GL_READ_FRAMEBUFFER, bird_osd.framebuffer);
   glFramebufferTexture2D(GL_READ_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, bird_osd.texture, 0);
   glBindTexture(GL_TEXTURE_2D, 0);
   free(pixels);
   bird_osd.text = t;
   return true;
}

struct bird_osd_screen
{
   int left, top, height, scale;
};

/* The picture's top row is the box's: GL counts the screen's rows from below. */
static void bird_osd_copy(void *to, int x, int y, int w, int h, unsigned colour)
{
   const struct bird_osd_screen *s = (const struct bird_osd_screen*)to;
   int bottom = s->height - s->top - y * s->scale;
   (void)colour;
   glBlitFramebuffer(x, y, x + w, y + h,
         s->left + x * s->scale, bottom, s->left + (x + w) * s->scale, bottom - h * s->scale,
         GL_COLOR_BUFFER_BIT, GL_NEAREST);
}

/* Last of all, into the screen's own buffer, width by height. `message` is what
 * RetroArch's queue shows now, empty when nothing. */
static void bird_osd_gl(const char *message, unsigned width, unsigned height)
{
   struct bird_osd_screen s;
   bool wanted = message && *message && bird_osd_draws(message);
   int64_t now, gone;
   int hidden;

   if (!wanted && !bird_osd_up)
      return;
   now     = bird_osd_now();
   s.scale = height >= 960 ? (int)height / 480 : 1;
   if (wanted)
   {
      if (!bird_osd_up || strncmp(message, bird_osd.message, sizeof(bird_osd.message) - 1))
      {
         int columns = ((int)width / s.scale - 2 * (BIRD_OSD_PAD + BIRD_OSD_BOTTOM)) / BIRD_OSD_ADVANCE;
         if (!bird_osd_load(message, columns))
            return;
         strncpy(bird_osd.message, message, sizeof(bird_osd.message) - 1);
         /* A new text where one stands is there at once. */
         if (!bird_osd_up)
            bird_osd.since = now;
         else if (bird_osd.going)
            bird_osd.since = now - BIRD_OSD_SLIDE_US;
      }
      else if (bird_osd.going)
         bird_osd.since = now - BIRD_OSD_SLIDE_US;
      bird_osd.going = false;
      bird_osd_up    = true;
   }
   else if (!bird_osd.going)
   {
      bird_osd.going = true;
      bird_osd.since = now;
   }

   gone = now - bird_osd.since;
   if (bird_osd.going)
   {
      if (gone >= BIRD_OSD_SLIDE_US)
      {
         bird_osd_up    = false;
         bird_osd.going = false;
         return;
      }
   }
   else
      gone = gone >= BIRD_OSD_SLIDE_US ? 0 : BIRD_OSD_SLIDE_US - gone;
   /* How far below its place it is: slow where it stands, fast at the edge. */
   hidden = (int)((bird_osd.text.height + BIRD_OSD_BOTTOM) * gone / BIRD_OSD_SLIDE_US
         * gone / BIRD_OSD_SLIDE_US);

   s.height = (int)height;
   s.left   = ((int)width - bird_osd.text.width * s.scale) / 2;
   s.top    = (int)height - (bird_osd.text.height + BIRD_OSD_BOTTOM - hidden) * s.scale;
   glBindFramebuffer(GL_READ_FRAMEBUFFER, bird_osd.framebuffer);
   glBindFramebuffer(GL_DRAW_FRAMEBUFFER, 0);
   glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
   glDisable(GL_SCISSOR_TEST);
   bird_level_box(bird_osd_copy, &s, 0, 0, bird_osd.text.width, bird_osd.text.height, 0);
   glBindFramebuffer(GL_FRAMEBUFFER, 0);
}
#endif
