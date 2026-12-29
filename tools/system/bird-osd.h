// SPDX-License-Identifier: GPL-3.0-or-later
/* RetroArch's messages over a game, drawn as ours (docs/MENU.md, Messages over a
 * game): the in-game menu's letters in the level bar's box, sliding up from the
 * bottom edge, with the person's language for the messages we word ourselves. bird-message.patch keeps every message in RetroArch's own queue,
 * which already decides what shows and for how long, and hands the text of the
 * moment to bird_osd_gl() instead of RetroArch's font.
 *
 * The box is drawn in memory once for a new text. A picture then costs one copy
 * of it into the screen's buffer, and a few scissored clears for the round
 * corners at its two ends: no shader, no blending. Without a message a picture
 * costs one comparison.
 *
 * gl2.c and gl3.c include this, one of them at a time draws. check-osd.c includes
 * it with a pretend GL. */
#ifndef BIRD_OSD_H
#define BIRD_OSD_H
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "bird-level-draw.h"

#define u8 uint8_t
#define u16 uint16_t
#define u32 uint32_t
#define rectangle bird_osd_rectangle
static void bird_osd_rectangle(int x, int y, int w, int h, uint32_t colour);
#include "bird-label.h"
#include "bird-words.h"
#undef rectangle
#undef u32
#undef u16
#undef u8

enum
{
   BIRD_OSD_LETTER = 3,                     /* screen pixels to a letter's pixel */
   BIRD_OSD_ADVANCE = 6 * BIRD_OSD_LETTER,
   BIRD_OSD_PAD = 18, BIRD_OSD_EDGE = 3,
   BIRD_OSD_HIGH = 48, BIRD_OSD_LINE = 32,  /* one line; each further one */
   BIRD_OSD_LINES = 3, BIRD_OSD_COLUMNS = 34,
   BIRD_OSD_BOTTOM = 20,                    /* from the screen's edge */
   BIRD_OSD_SLIDE_US = 150000,
   /* Chinese, Japanese and Korean letters are taller. */
   BIRD_OSD_HIGH_WIDE = 54, BIRD_OSD_LINE_WIDE = 39
};

#ifndef BIRD_OSD_DATA
#define BIRD_OSD_DATA "/storage/bird-data/Bird"
#endif

/* video_driver.c asks: a picture has to be drawn although the core sent none. */
extern bool bird_osd_up;

struct bird_osd_text
{
   uint32_t line[BIRD_OSD_LINES][BIRD_OSD_COLUMNS];
   int length[BIRD_OSD_LINES], cells[BIRD_OSD_LINES];
   int lines, columns, pitch, width, height;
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

/* The language chosen in the menu and that language's words, read when the
 * first message comes. English has no file. */
static void bird_osd_words(void)
{
   static bool done;
   char code[8] = "", path[256];
   char *file = NULL;
   long size  = 0;
   FILE *from;
   if (done)
      return;
   done = true;
   if ((from = fopen(BIRD_OSD_DATA "/state/language", "re")))
   {
      if (!fgets(code, sizeof(code), from))
         *code = 0;
      fclose(from);
   }
   code[strcspn(code, "\r\n ")] = 0;
   if (!*code || strchr(code, '/') || strchr(code, '.'))
      return;
   snprintf(path, sizeof(path), "%s/languages/%s.birdlang", BIRD_OSD_DATA, code);
   if (!(from = fopen(path, "rbe")))
      return;
   if (!fseek(from, 0, SEEK_END) && (size = ftell(from)) > 0 && size < (1 << 22)
         && !fseek(from, 0, SEEK_SET) && (file = (char*)malloc((size_t)size + 1))
         && (fread(file, 1, (size_t)size, from) != (size_t)size || !words_file(file, size)))
      free(file);
   fclose(from);
}

/* The message as it is to be read. Its first line is translated when we have
 * the words for it, with a number at its end kept. */
static void bird_osd_said(const char *message, char *out, size_t size)
{
   char first[256];
   const char *said, *rest, *number = "";
   size_t n, digits;
   /* A finished job's text comes with "100%: " in front. */
   if (!strncmp(message, "100%: ", 6))
      message += 6;
   n    = strcspn(message, "\n");
   rest = message + n;
   if (n >= sizeof(first))
   {
      snprintf(out, size, "%s", message);
      return;
   }
   memcpy(first, message, n);
   first[n] = 0;
   said     = words_of(first);
   if (said == first)
   {
      for (digits = n; digits && first[digits - 1] >= '0' && first[digits - 1] <= '9'; digits--) {}
      if (digits > 1 && digits < n && first[digits - 1] == ' ')
      {
         first[digits - 1] = 0;
         said = words_of(first);
         if (said == first)
            first[digits - 1] = ' ';
         else
            number = first + digits;
      }
   }
   snprintf(out, size, "%s%s%s%s", said, *number ? " " : "", number, rest);
}

/* The message as characters we can all draw, or 0: then RetroArch's font
 * draws it, as it knows more alphabets. */
static int bird_osd_characters(const char *message, uint32_t *out, int most)
{
   char said[sizeof(bird_osd.message)];
   const char *at = said;
   int n = 0;
   bird_osd_words();
   bird_osd_said(message, said, sizeof(said));
   while (*at && n < most)
   {
      uint32_t rows[12], c = words_decode(&at);
      if (c != '\n' && (c < 0x20 || c == 0x7f || c == 0xa0))
         c = ' ';
      if (!words_columns(c))
         continue;
      if (c >= 0x7f && !(c >= 0xc0 && c < 0x100) && c != 0xbf && c != 0xa1
            && !words_rows(c, rows) && words_plain(c) == '?')
         return 0;
      out[n++] = c;
   }
   return n;
}

/* Asked for every picture a message is up, so the answer is kept. */
static bool bird_osd_draws(const char *message)
{
   static char asked[sizeof(bird_osd.message)];
   static bool answer;
   uint32_t characters[sizeof(bird_osd.message)];
   if (!message || !*message)
      return false;
   if (strncmp(message, asked, sizeof(asked) - 1))
   {
      strncpy(asked, message, sizeof(asked) - 1);
      answer = bird_osd_characters(asked, characters, (int)sizeof(bird_osd.message)) > 0;
   }
   return answer;
}

/* A line may end beside it. Korean is broken at its spaces. */
static bool bird_osd_splits(uint32_t c)
{
   return words_columns(c) == 2 && !(c >= 0xac00 && c < 0xd800);
}

/* Broken at a space, beside a Chinese or Japanese letter, or inside a word that
 * is too long. What does not fit ends in three dots. */
static bool bird_osd_break(const char *message, int columns, struct bird_osd_text *t)
{
   uint32_t c[sizeof(bird_osd.message)];
   int n = bird_osd_characters(message, c, (int)sizeof(bird_osd.message));
   int at = 0, i;
   bool wide = false;
   if (columns > BIRD_OSD_COLUMNS)
      columns = BIRD_OSD_COLUMNS;
   if (columns < 8)
      return false;
   memset(t, 0, sizeof(*t));
   while (t->lines < BIRD_OSD_LINES)
   {
      int cells = 0, space = 0, end, *length = &t->length[t->lines];
      while (at < n && (c[at] == ' ' || c[at] == '\n'))
         at++;
      if (at == n)
         break;
      for (end = at; end < n && c[end] != '\n' && cells + words_columns(c[end]) <= columns; end++)
      {
         if (end > at && (c[end] == ' ' || bird_osd_splits(c[end]) || bird_osd_splits(c[end - 1])))
            space = end;
         cells += words_columns(c[end]);
      }
      if (end < n && c[end] != '\n' && c[end] != ' ' && !bird_osd_splits(c[end]) && space)
         end = space;
      for (i = at; i < end; i++)
         t->line[t->lines][(*length)++] = c[i];
      for (at = end; at < n && (c[at] == ' ' || c[at] == '\n'); at++) {}
      for (cells = 0, i = 0; i < *length; i++)
         cells += words_columns(t->line[t->lines][i]);
      if (t->lines == BIRD_OSD_LINES - 1 && at < n)
      {
         while (cells > columns - 3)
            cells -= words_columns(t->line[t->lines][--*length]);
         for (i = 0; i < 3; i++)
            t->line[t->lines][(*length)++] = '.';
         cells += 3;
      }
      while (*length && t->line[t->lines][*length - 1] == ' ')
         --*length, cells--;
      for (i = 0; i < *length; i++)
         wide |= words_columns(t->line[t->lines][i]) == 2;
      t->cells[t->lines++] = cells;
      if (cells > t->columns)
         t->columns = cells;
   }
   if (!t->lines)
      return false;
   t->pitch  = wide ? BIRD_OSD_LINE_WIDE : BIRD_OSD_LINE;
   t->width  = t->columns * BIRD_OSD_ADVANCE - BIRD_OSD_LETTER + 2 * BIRD_OSD_PAD;
   t->height = (wide ? BIRD_OSD_HIGH_WIDE : BIRD_OSD_HIGH) + (t->lines - 1) * t->pitch;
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
   (void)label_bytes;          /* bird-words.h draws one character at a time */
   bird_osd_pixels = pixels;
   bird_osd_stride = t->width;
   bird_osd_rows   = t->height;
   bird_level_box(bird_osd_fill, NULL, 0, 0, t->width, t->height, c.edge);
   bird_level_box(bird_osd_fill, NULL, BIRD_OSD_EDGE, BIRD_OSD_EDGE,
         t->width - 2 * BIRD_OSD_EDGE, t->height - 2 * BIRD_OSD_EDGE, c.back);
   for (i = 0; i < t->lines; i++)
   {
      int x = (t->width - t->cells[i] * BIRD_OSD_ADVANCE + BIRD_OSD_LETTER) / 2, j;
      for (j = 0; j < t->length[i]; j++)
      {
         words_character(x, 13 + i * t->pitch, t->line[i][j], BIRD_OSD_LETTER, c.ink);
         x += words_columns(t->line[i][j]) * BIRD_OSD_ADVANCE;
      }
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

/* A column at each end holds the round corners. It is drawn with clears, which
 * stay in the picture's own drawing pass, so that the rest can be one copy:
 * each copy starts another pass in the graphics driver. */
#define BIRD_OSD_END 6

static void bird_osd_clear(const struct bird_osd_screen *s, int x, int y, int w, int h, unsigned colour)
{
   if (w <= 0 || h <= 0)
      return;
   glScissor(s->left + x * s->scale, s->height - s->top - (y + h) * s->scale,
         w * s->scale, h * s->scale);
   glClearColor((colour >> 16 & 255) / 255.0f, (colour >> 8 & 255) / 255.0f,
         (colour & 255) / 255.0f, 1.0f);
   glClear(GL_COLOR_BUFFER_BIT);
}

/* The part of a rectangle of the box that lies in one of its ends. */
static void bird_osd_ends(void *to, int x, int y, int w, int h, unsigned colour)
{
   const struct bird_osd_screen *s = (const struct bird_osd_screen*)to;
   int right = bird_osd.text.width - BIRD_OSD_END;
   int from  = x > right ? x : right;
   bird_osd_clear(s, x, y, (x + w < BIRD_OSD_END ? x + w : BIRD_OSD_END) - x, h, colour);
   bird_osd_clear(s, from, y, x + w - from, h, colour);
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
   glEnable(GL_SCISSOR_TEST);
   {
      static const struct bird_level_colours c = { BIRD_LEVEL_GAME_COLOURS };
      bird_level_box(bird_osd_ends, &s, 0, 0, bird_osd.text.width, bird_osd.text.height, c.edge);
      bird_level_box(bird_osd_ends, &s, BIRD_OSD_EDGE, BIRD_OSD_EDGE,
            bird_osd.text.width - 2 * BIRD_OSD_EDGE, bird_osd.text.height - 2 * BIRD_OSD_EDGE, c.back);
   }
   glDisable(GL_SCISSOR_TEST);
   glClearColor(0.0f, 0.0f, 0.0f, 0.0f);
   {
      /* The picture's top row is the box's: GL counts the screen's rows from below. */
      int wide = bird_osd.text.width - 2 * BIRD_OSD_END, high = bird_osd.text.height;
      int left = s.left + BIRD_OSD_END * s.scale, top = s.height - s.top;
      glBlitFramebuffer(BIRD_OSD_END, 0, BIRD_OSD_END + wide, high,
            left, top, left + wide * s.scale, top - high * s.scale,
            GL_COLOR_BUFFER_BIT, GL_NEAREST);
   }
   glBindFramebuffer(GL_FRAMEBUFFER, 0);
}
#endif
