#!/usr/bin/env python3
"""RetroArch's messages drawn as ours (tools/system/bird-osd.h), with a pretend GL.

Checked: which messages our letters can write, the lines they are broken into,
that our own messages come in the language chosen (with their accents), that a box is painted once per text and copied once a picture, and that it
slides up, stands and slides away. The drawing itself in a real RetroArch is not
tested here."""
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
compiler = os.environ.get("CC") or shutil.which("clang") or shutil.which("cc")
if not compiler:
    print("SKIP: no C compiler")
    sys.exit(77)

PROGRAM = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
typedef unsigned GLuint;
enum { GL_TEXTURE_2D, GL_PIXEL_UNPACK_BUFFER, GL_UNPACK_ROW_LENGTH, GL_UNPACK_ALIGNMENT, GL_RGBA,
   GL_UNSIGNED_BYTE, GL_READ_FRAMEBUFFER, GL_DRAW_FRAMEBUFFER, GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0,
   GL_SCISSOR_TEST, GL_COLOR_BUFFER_BIT, GL_NEAREST, GL_TRUE };
static void glEnable(int a) { (void)a; }
static int uploads, blits, clears, top, bottom, left, right;
static void glGenTextures(int n, GLuint *x) { (void)n; *x = 1; }
static void glGenFramebuffers(int n, GLuint *x) { (void)n; *x = 1; }
static void glBindTexture(int a, GLuint b) { (void)a; (void)b; }
static void glBindBuffer(int a, GLuint b) { (void)a; (void)b; }
static void glPixelStorei(int a, int b) { (void)a; (void)b; }
static void glBindFramebuffer(int a, GLuint b) { (void)a; (void)b; }
static void glFramebufferTexture2D(int a, int b, int c, GLuint d, int e) { (void)a; (void)b; (void)c; (void)d; (void)e; }
static void glColorMask(int a, int b, int c, int d) { (void)a; (void)b; (void)c; (void)d; }
static void glDisable(int a) { (void)a; }
static uint32_t corner, middle;
static void glTexImage2D(int a, int b, int c, int w, int h, int d, int e, int f, const void *pixels)
{
   const uint32_t *p = pixels;
   (void)a; (void)b; (void)c; (void)d; (void)e; (void)f;
   corner = p[0];
   middle = p[h / 2 * w + w / 2];
   uploads++;
}
/* What a picture draws: the screen's rows from below, as GL counts them. */
static void drawn(int x0, int y0, int x1, int y1)
{
   if (!blits && !clears) left = x0, right = x1, bottom = y0, top = y1;
   if (x0 < left) left = x0;
   if (x1 > right) right = x1;
   if (y0 < bottom) bottom = y0;
   if (y1 > top) top = y1;
}
static int at[4];
static void glScissor(int x, int y, int w, int h) { at[0] = x, at[1] = y, at[2] = x + w, at[3] = y + h; }
static void glClearColor(float a, float b, float c, float d) { (void)a; (void)b; (void)c; (void)d; }
static void glClear(int mask) { (void)mask; drawn(at[0], at[1], at[2], at[3]); clears++; }
static void glBlitFramebuffer(int x0, int y0, int x1, int y1, int a, int b, int c, int d, int mask, int filter)
{
   (void)x0; (void)y0; (void)x1; (void)y1; (void)mask; (void)filter;
   drawn(a, d, c, b);                     /* flipped: b is above d */
   blits++;
}
static long long clock_us = 1000000;
#define BIRD_OSD_CLOCK clock_us
#include "bird-osd.h"
#include "bird-osd-words.h"
bool bird_osd_up;
#define BIRD_LEVEL_DRAWS
#include "bird-level.h"
struct bird_level bird_level;
bool bird_drawn_over;

static void frame(const char *message)
{
   blits = clears = 0;
   bird_osd_gl(message, 720, 480);
}

/* A line of the box, its characters above U+007F shown as their number. */
static const char *line(const struct bird_osd_text *t, int i)
{
   static char out[256];
   int j, n = 0;
   for (j = 0; j < t->length[i]; j++)
      n += sprintf(out + n, t->line[i][j] < 0x7f ? "%c" : "{%X}", t->line[i][j]);
   out[n] = 0;
   return out;
}

static const char *said(const char *message)
{
   static char out[512];
   bird_osd_words();
   bird_osd_said(message, out, sizeof(out));
   return out;
}

/* German: our words, with a slot's number, and the name of an achievement kept. */
static int german(void)
{
   struct bird_osd_text t;
   assert(!strcmp(said("100%: State saved"), "Spielstand gespeichert"));
   assert(!strcmp(said("State saved to slot 3"), "Gespeichert in Platz 3"));
   assert(!strcmp(said("Achievement unlocked\nState saved"), "Erfolg freigeschaltet\nState saved"));
   assert(!strcmp(said("Slot 3"), "Slot 3") && !strcmp(said("3"), "3"));
   assert(bird_osd_break(BIRD_SAID_CARD_UNREAD, 34, &t) && t.lines == 2 && t.pitch == 32);
   puts("ok de");
   return 0;
}

/* Japanese: two cells a letter, broken without spaces, a taller line. */
static int japanese(void)
{
   struct bird_osd_text t;
   int i;
   assert(bird_osd_draws(BIRD_SAID_CARD_UNREAD));
   assert(bird_osd_break(BIRD_SAID_CARD_UNREAD, 34, &t));
   assert(t.lines == 2 && t.pitch == 39 && t.height == 93);
   for (i = 0; i < t.lines; i++)
      assert(t.cells[i] <= 34 && t.line[i][0] >= 0x3000);
   frame(BIRD_SAID_CARD_UNREAD);
   assert(uploads == 1 && blits == 1);
   puts("ok ja");
   return 0;
}

int main(int argc, char **argv)
{
   struct bird_osd_text t;
   if (argc > 1)
      return !strcmp(argv[1], "de") ? german() : japanese();
   /* English: nothing is translated, and accents stay. */
   assert(!strcmp(said("100%: State saved"), "State saved"));
   assert(bird_osd_break("Pok\xc3\xa9mon \xe2\x80\x9cred\xe2\x80\x9d\n", 34, &t));
   assert(t.lines == 1 && !strcmp(line(&t, 0), "Pok{E9}mon {201C}red{201D}"));
   assert(bird_osd_break("Achievement unlocked\nFirst Steps", 34, &t) && t.lines == 2);
   assert(!strcmp(line(&t, 0), "Achievement unlocked") && !strcmp(line(&t, 1), "First Steps"));
   /* A letter we have no drawing for: RetroArch's font shows the message. */
   assert(!bird_osd_draws("\xe3\x82\xbb\xe3\x83\xbc") && !bird_osd_draws("\xc3") && !bird_osd_draws(NULL));

   assert(bird_osd_break("Battery low. Plug in.", 34, &t) && t.lines == 1 && t.height == 48 && t.width == 411);
   assert(bird_osd_break("one two three four five six seven eight nine ten", 20, &t) && t.lines == 3);
   assert(!strcmp(line(&t, 0), "one two three four"));
   assert(!strcmp(line(&t, 1), "five six seven eight"));
   assert(!strcmp(line(&t, 2), "nine ten") && t.height == 112);
   assert(bird_osd_break("abcdefghijklmnopqrstuvwxyz abcdefghijklmnopqrstuvwxyz abcdefghijklmnopqrstuvwxyz", 10, &t));
   assert(t.lines == 3 && !strcmp(line(&t, 2) + strlen(line(&t, 2)) - 3, "...") && t.columns == 10);
   assert(!bird_osd_break("    ", 34, &t));

   /* Nothing to say: no work at all. */
   frame("");
   assert(!blits && !uploads && !bird_osd_up);

   frame("Battery low. Plug in.");             /* comes: still below the edge */
   assert(uploads == 1 && blits == 1 && clears && bird_osd_up && top == 0);
   assert(corner >> 24 == 0 && middle >> 24 == 255); /* the corners are not copied anyway */
   clock_us += BIRD_OSD_SLIDE_US;
   frame("Battery low. Plug in.");             /* stands, 20 above the edge */
   assert(uploads == 1 && blits == 1 && bottom == 20 && top == 68 && left == 154 && right == 565);
   frame("Volume of another kind");            /* another text: at once */
   assert(uploads == 2 && bottom == 20);

   frame("");                                  /* goes */
   assert(blits == 1 && bottom == 20 && bird_osd_up);
   clock_us += BIRD_OSD_SLIDE_US / 2;
   frame("");
   assert(blits == 1 && top == 68 - 17 && bird_osd_up);
   clock_us += BIRD_OSD_SLIDE_US;
   frame("");
   assert(!blits && !bird_osd_up);

   /* A new context: the box is made again. */
   frame("Battery low. Plug in.");
   bird_osd_reset();
   assert(!bird_osd_up && !bird_osd.texture);
   frame("Battery low. Plug in.");
   assert(uploads == 4 && blits == 1);

   /* The narrow panel keeps the message inside the edges. Both bars
    * are centred in the output, independently of the game's shape. */
   bird_osd_reset();
   bird_osd_gl(BIRD_SAID_SAVE_UNREAD, 640, 480);
   clock_us += BIRD_OSD_SLIDE_US;
   blits = clears = 0;
   bird_osd_gl(BIRD_SAID_SAVE_UNREAD, 640, 480);
   assert(blits && left >= 20 && right <= 620 && bottom == 20 && top <= 480);
   for (int w = 640; w <= 720; w += 80)
      for (int kind = 0; kind < 2; kind++)
      {
         blits = clears = 0;
         assert(bird_level_take(kind ? "Brightness 100" : "Volume 0"));
         bird_level_gl(w, 480);
         assert(clears && left == (w - 320) / 2 && right == left + 320);
         assert(bottom == 412 && top == 460);
      }

   /* A television: twice the size. */
   bird_osd_reset();
   bird_osd_gl("Hi", 1280, 960);
   clock_us += BIRD_OSD_SLIDE_US;
   blits = clears = 0;
   bird_osd_gl("Hi", 1280, 960);
   assert(bottom == 40 && top == 40 + 96);
   puts("ok");
   return 0;
}
'''

spec = importlib.util.spec_from_file_location("menu", ROOT / "generate-launcher-menu.py")
menu = importlib.util.module_from_spec(spec)
sys.modules["menu"] = menu
spec.loader.exec_module(menu)

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    (tmp / "test.c").write_text(PROGRAM)
    (tmp / "state").mkdir()
    (tmp / "languages").mkdir()
    subprocess.run([compiler, "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function", "-Wno-deprecated-declarations",
                    "-fsanitize=address,undefined", f'-DBIRD_OSD_DATA="{tmp}"',
                    "-I", ROOT / "tools/system", "-I", ROOT / "launcher",
                    tmp / "test.c", "-o", tmp / "test"], check=True)
    # The words and the letters are read once and kept until the program ends.
    env = os.environ | {"ASAN_OPTIONS": "detect_leaks=0"}
    subprocess.run([tmp / "test"], check=True, env=env)
    for code in ("de", "ja"):
        (tmp / "state/language").write_text(code + "\n")
        (tmp / "languages" / f"{code}.birdlang").write_bytes(
            menu.language_file([1], ["A"], menu.screen_words(code)))
        subprocess.run([tmp / "test", code], check=True, env=env)
print("PASS RetroArch messages drawn as ours: letters, languages, lines, one painting a text, the slide")
