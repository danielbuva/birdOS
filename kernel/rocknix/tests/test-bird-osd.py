#!/usr/bin/env python3
"""RetroArch's messages drawn as ours (tools/system/bird-osd.h), with a pretend GL.

Checked: which messages our letters can write, the lines they are broken into,
that a box is painted once per text and copied four times a picture, and that it
slides up, stands and slides away. The drawing itself in a real RetroArch is not
tested here."""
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
static int uploads, blits, top, bottom, left, right;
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
static void glBlitFramebuffer(int x0, int y0, int x1, int y1, int a, int b, int c, int d, int mask, int filter)
{
   (void)x0; (void)y0; (void)x1; (void)y1; (void)mask; (void)filter;
   if (!blits || a < left) left = a;
   if (!blits || c > right) right = c;
   if (!blits || b > top) top = b;       /* flipped: b is above d */
   if (!blits || d < bottom) bottom = d;
   blits++;
}
static long long clock_us = 1000000;
#define BIRD_OSD_CLOCK clock_us
#include "bird-osd.h"
bool bird_osd_up;

static void frame(const char *message)
{
   blits = 0;
   bird_osd_gl(message, 720, 480);
}

int main(void)
{
   struct bird_osd_text t;
   char plain[64];
   assert(bird_osd_plain("Pok\xc3\xa9mon \xe2\x80\x9cred\xe2\x80\x9d\xe2\x80\xa6\n", plain, sizeof(plain)));
   assert(!strcmp(plain, "Pokemon \"red\"... "));
   assert(bird_osd_plain("100%: Saved state to slot: 0.", plain, sizeof(plain)));
   assert(!strcmp(plain, "Saved state to slot: 0."));
   assert(bird_osd_plain("40%: Saving state", plain, sizeof(plain)) && !strncmp(plain, "40%", 3));
   assert(!bird_osd_draws("\xe3\x82\xbb\xe3\x83\xbc\xe3\x83\x96") && !bird_osd_draws("\xc3") && !bird_osd_draws(NULL));

   assert(bird_osd_break("Battery low. Plug in.", 34, &t) && t.lines == 1 && t.height == 48 && t.width == 411);
   assert(bird_osd_break("one two three four five six seven eight nine ten", 20, &t) && t.lines == 3);
   assert(!strcmp(t.line[0], "one two three four") && !strcmp(t.line[1], "five six seven eight"));
   assert(!strcmp(t.line[2], "nine ten") && t.height == 112);
   assert(bird_osd_break("abcdefghijklmnopqrstuvwxyz abcdefghijklmnopqrstuvwxyz abcdefghijklmnopqrstuvwxyz", 10, &t));
   assert(t.lines == 3 && !strcmp(t.line[2] + strlen(t.line[2]) - 3, "...") && t.columns == 10);
   assert(!bird_osd_break("    ", 34, &t));

   /* Nothing to say: no work at all. */
   frame("");
   assert(!blits && !uploads && !bird_osd_up);

   frame("Battery low. Plug in.");             /* comes: still below the edge */
   assert(uploads == 1 && blits == 4 && bird_osd_up && top == 0);
   assert(corner >> 24 == 0 && middle >> 24 == 255); /* the corners are not copied anyway */
   clock_us += BIRD_OSD_SLIDE_US;
   frame("Battery low. Plug in.");             /* stands, 20 above the edge */
   assert(uploads == 1 && blits == 4 && bottom == 20 && top == 68 && left == 154 && right == 565);
   frame("Volume of another kind");            /* another text: at once */
   assert(uploads == 2 && bottom == 20);

   frame("");                                  /* goes */
   assert(blits == 4 && bottom == 20 && bird_osd_up);
   clock_us += BIRD_OSD_SLIDE_US / 2;
   frame("");
   assert(blits == 4 && top == 68 - 17 && bird_osd_up);
   clock_us += BIRD_OSD_SLIDE_US;
   frame("");
   assert(!blits && !bird_osd_up);

   /* A new context: the box is made again. */
   frame("Battery low. Plug in.");
   bird_osd_reset();
   assert(!bird_osd_up && !bird_osd.texture);
   frame("Battery low. Plug in.");
   assert(uploads == 4 && blits == 4);

   /* A television: twice the size. */
   bird_osd_reset();
   bird_osd_gl("Hi", 1280, 960);
   clock_us += BIRD_OSD_SLIDE_US;
   blits = 0;
   bird_osd_gl("Hi", 1280, 960);
   assert(bottom == 40 && top == 40 + 96);
   puts("ok");
   return 0;
}
'''

with tempfile.TemporaryDirectory() as tmp:
    (Path(tmp) / "test.c").write_text(PROGRAM)
    subprocess.run([compiler, "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function",
                    "-fsanitize=address,undefined", "-I", ROOT / "tools/system", "-I", ROOT / "launcher",
                    Path(tmp) / "test.c", "-o", Path(tmp) / "test"], check=True)
    subprocess.run([Path(tmp) / "test"], check=True)
print("PASS RetroArch messages drawn as ours: letters, lines, one painting a text, the slide")
