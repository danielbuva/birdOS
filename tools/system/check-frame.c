// SPDX-License-Identifier: GPL-3.0-or-later
/* A pretend display for bird-frame.h: which lines of the choices file win, what
 * the plane's picture holds, and what is asked of the kernel and when.
 * test-bird-frame.py builds and runs it. With a folder as its argument it also
 * writes pictures of each look there (PPM, a drawn stand-in for the game). */
#include <assert.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static char choices[512];
#define BIRD_FRAME_CHOICES choices
static char pip_file[520];
#define BIRD_PIP_FILE pip_file
#include "bird-frame.h"
#include "bird-menu-plane.h"

enum { CRTC = 50, GAME = 31, PRIMARY = 32, ABOVE = 33 };
static struct
{
   unsigned calls, sets, offs, live;
   int x, y, w, h, left, top;      /* left, top: of the menu's picture on a TV */
   bool on, refuse, no_plane, menu;
   void *map;
} fake;

int drmSetClientCap(int fd, uint64_t cap, uint64_t value) { fake.calls++; return 0; }
drmModeRes *drmModeGetResources(int fd)
{
   static uint32_t crtc = CRTC;
   static drmModeRes res = { .count_crtcs = 1, .crtcs = &crtc };
   fake.calls++;
   return &res;
}
void drmModeFreeResources(drmModeRes *res) {}
drmModePlaneRes *drmModeGetPlaneResources(int fd)
{
   static uint32_t ids[] = { GAME, PRIMARY, ABOVE };
   static drmModePlaneRes res = { .count_planes = 3, .planes = ids };
   return &res;
}
void drmModeFreePlaneResources(drmModePlaneRes *res) {}
drmModePlane *drmModeGetPlane(int fd, uint32_t id)
{
   static uint32_t formats[] = { DRM_FORMAT_XRGB8888, DRM_FORMAT_RGBA4444 };
   static drmModePlane plane;
   plane = (drmModePlane){ .plane_id = id, .possible_crtcs = 1, .formats = formats, .count_formats = 2,
                           .fb_id = id == PRIMARY ? 1 : 0 };
   return &plane;
}
void drmModeFreePlane(drmModePlane *plane) {}
static uint64_t values[2];
drmModeObjectProperties *drmModeObjectGetProperties(int fd, uint32_t id, uint32_t type)
{
   static uint32_t props[] = { 1, 2 };
   static drmModeObjectProperties all = { .count_props = 2, .props = props, .prop_values = values };
   values[0] = id == PRIMARY ? DRM_PLANE_TYPE_PRIMARY : DRM_PLANE_TYPE_OVERLAY;
   values[1] = id == GAME ? 0 : id == PRIMARY ? 1 : fake.no_plane ? 0 : 2;
   return &all;
}
void drmModeFreeObjectProperties(drmModeObjectProperties *all) {}
drmModePropertyRes *drmModeGetProperty(int fd, uint32_t id)
{
   static drmModePropertyRes one;
   one = (drmModePropertyRes){ .prop_id = id };
   strcpy(one.name, id == 1 ? "type" : "zpos");
   return &one;
}
void drmModeFreeProperty(drmModePropertyRes *one) {}
int drmIoctl(int fd, unsigned long request, void *data)
{
   fake.calls++;
   if (request == DRM_IOCTL_MODE_CREATE_DUMB)
   {
      struct drm_mode_create_dumb *dumb = data;
      dumb->handle = 7;
      dumb->pitch = (dumb->width * dumb->bpp / 8 + 63) & ~63u;
      dumb->size = (uint64_t)dumb->pitch * dumb->height;
      fake.live++;
   }
   else if (request == DRM_IOCTL_MODE_DESTROY_DUMB)
      fake.live--;
   return 0;
}
int drmModeAddFB2(int fd, uint32_t w, uint32_t h, uint32_t format, const uint32_t handles[4],
      const uint32_t pitches[4], const uint32_t offsets[4], uint32_t *fb, uint32_t flags)
{
   assert(format == (fake.menu ? DRM_FORMAT_XRGB8888 : DRM_FORMAT_RGBA4444));
   *fb = 9;
   return 0;
}
int drmPrimeHandleToFD(int fd, uint32_t handle, uint32_t flags, int *file)
{
   *file = 77;
   return fake.refuse ? -1 : 0;
}
int drmModeRmFB(int fd, uint32_t fb) { return 0; }
int drmModeSetPlane(int fd, uint32_t plane, uint32_t crtc, uint32_t fb, uint32_t flags,
      int32_t x, int32_t y, uint32_t w, uint32_t h,
      uint32_t sx, uint32_t sy, uint32_t sw, uint32_t sh)
{
   assert(plane == ABOVE);
   if (!fb)
   {
      fake.offs++;
      fake.on = false;
      return 0;
   }
   if (fake.refuse)
      return -1;
   if (fake.menu)
   {
      assert(sx >> 16 == (uint32_t)(x - fake.left) && sy >> 16 == (uint32_t)(y - fake.top) && sw == w << 16 && sh == h << 16);
      goto seen;
   }
   assert(crtc == CRTC && x >= 0 && y >= 0 && x + w <= 720 && y + h <= 480);
   assert(sx == (uint32_t)x << 16 && sy == (uint32_t)y << 16 && sw == w << 16 && sh == h << 16);
seen:
   fake.sets++;
   fake.on = true;
   fake.x = x, fake.y = y, fake.w = w, fake.h = h;
   return 0;
}
/* The header maps the buffer; a descriptor of /dev/zero stands for the card. */

#define CHECK(x) do { if (!(x)) { fprintf(stderr, "line %d: %s\n", __LINE__, #x); exit(1); } } while (0)

static void choose(const char *text, const char *content, int frame, int effect)
{
   int f, e;
   FILE *file = fmemopen((void *)text, strlen(text), "r");
   bird_frame_choose(file, content, &f, &e);
   fclose(file);
   CHECK(f == frame && e == effect);
}

static void reset(const char *text)
{
   FILE *file;
   bird_frame_close();
   memset(&bird_frame, 0, sizeof(bird_frame));
   bird_frame.fd = -1;
   bird_pip_unmap(bird_pip.map);
   memset(&bird_pip, 0, sizeof(bird_pip));
   memset(&fake, 0, sizeof(fake));
   remove(choices);
   if (text)
   {
      CHECK((file = fopen(choices, "w")));
      fputs(text, file);
      fclose(file);
   }
}

static struct bird_view view(int w, int h, int src_w, int src_h)
{
   return (struct bird_view){ (720 - w) / 2, (480 - h) / 2, w, h, 720, 480, src_w, src_h };
}

static uint16_t at(int x, int y) { return bird_frame.map[(size_t)y * bird_frame.pitch + x]; }

/* A picture of what the panel would show, for a person to look at. */
static void picture(const char *folder, const char *name, const struct bird_view *v,
      int frame, int effect, const char *system)
{
   static uint16_t plane[480 * 720];
   char path[600];
   FILE *file;
   int x, y;
   snprintf(path, sizeof(path), "%s/%s.ppm", folder, name);
   CHECK((file = fopen(path, "wb")));
   bird_frame_draw(plane, 720, v, frame, effect, bird_frame_tint(system), &(struct bird_box){0});
   fprintf(file, "P6 720 480 255\n");
   for (y = 0; y < 480; y++)
      for (x = 0; x < 720; x++)
      {
         unsigned p = plane[y * 720 + x], a = p & 15, c[3] = { 0, 0, 0 };
         if (x >= v->x && x < v->x + v->w && y >= v->y && y < v->y + v->h)
         {
            /* Sky, hills, ground and a figure, in the game's own pixels. */
            int gx = (x - v->x) * v->src_w / v->w, gy = (y - v->y) * v->src_h / v->h;
            unsigned rgb = gy > v->src_h * 3 / 4 ? ((gx / 8 + gy / 8) & 1 ? 0xb06030 : 0x804020)
               : gy > v->src_h / 2 + abs((gx % 64) - 32) / 2 ? 0x40a040 : 0x80c0f8;
            if (abs(gx - v->src_w / 3) < 7 && abs(gy - v->src_h * 3 / 4 + 9) < 9)
               rgb = gy & 4 ? 0xd03030 : 0xf8f8f8;
            c[0] = rgb >> 16, c[1] = rgb >> 8 & 255, c[2] = rgb & 255;
         }
         for (int i = 0; i < 3; i++)
         {
            unsigned over = (p >> (12 - 4 * i) & 15) * 17 + c[i] * (15 - a) / 15;
            fputc(over > 255 ? 255 : over, file);
         }
      }
   fclose(file);
}

int main(int argc, char **argv)
{
   const char *tmp = getenv("TMPDIR");
   snprintf(choices, sizeof(choices), "%s/bird-frame-check.%d", tmp ? tmp : "/tmp", (int)getpid());
   snprintf(pip_file, sizeof(pip_file), "%s.pip", choices);

   /* The narrowest line wins, each half on its own; junk changes nothing. */
   const char *lines = "slate scanlines *\nshell - GB\n- off GB/Tetris (World).gb\n"
                       "glow grid GBC\nbogus grid GB\n\nshort\noff - SNES\n";
   choose(lines, "/storage/roms/GB/Alleyway.gb", BIRD_FRAME_SHELL, BIRD_EFFECT_SCANLINES);
   choose(lines, "/storage/roms/GB/Tetris (World).gb", BIRD_FRAME_SHELL, 0);
   choose(lines, "/storage/roms/GB/Tetris (World).gb#Tetris.gb", BIRD_FRAME_SHELL, 0);
   choose(lines, "/storage/roms/GBC/Tetris (World).gb", BIRD_FRAME_GLOW, BIRD_EFFECT_GRID);
   choose(lines, "/storage/roms/SNES/a.sfc", 0, BIRD_EFFECT_SCANLINES);
   choose(lines, "/storage/roms/MD/sub/a.md", BIRD_FRAME_SLATE, BIRD_EFFECT_SCANLINES);
   choose("- grid MD/sub/a.md\n", "/storage/roms/MD/sub/a.md", 0, BIRD_EFFECT_GRID);
   choose(lines, "/elsewhere/a.gb", 0, 0);
   choose(lines, "/storage/roms/a.gb", 0, 0);

   int card = open("/dev/zero", O_RDWR);
   CHECK(card >= 0);
   struct bird_view gb = view(480, 432, 160, 144);

   /* Nothing chosen: not one call to the kernel. */
   for (const char *text = NULL;; text = "off off *\n")
   {
      reset(text);
      CHECK(!bird_frame_read("/storage/roms/GB/a.gb"));
      for (int i = 0; i < 100; i++)
         bird_frame_step_at(card, CRTC, &gb, i & 1);
      bird_frame_close();
      CHECK(!fake.calls && !fake.sets && !fake.offs);
      if (text)
         break;
   }

   reset("shell grid *\n");
   CHECK(bird_frame_read("/storage/roms/GB/a.gb"));
   for (int i = 0; i < 600; i++)
      bird_frame_step_at(card, CRTC, &gb, false);
   CHECK(fake.sets == 1 && !fake.offs && fake.w == 720 && fake.h == 480);
   CHECK(at(360, 240) == 0);                       /* the game shows */
   CHECK((at(gb.x + 2, 240) & 15) == 4);           /* between two of its pixels */
   CHECK((at(gb.x + 100, gb.y + 2) & 15) == 4);
   CHECK((at(20, 240) & 15) == 15);                /* the frame */
   CHECK(at(20, 0) == 0 && at(20, 479) == 0 && at(40, 440) == 0); /* room for messages */
   /* The menu has the whole panel; after it the frame is back. */
   bird_frame_step_at(card, CRTC, &gb, true);
   bird_frame_step_at(card, CRTC, &gb, true);
   CHECK(!fake.on && fake.offs == 1);
   bird_frame_step_at(card, CRTC, &gb, false);
   CHECK(fake.on && fake.sets == 2);
   /* A repeated picture has no size of its own. */
   struct bird_view repeated = gb;
   repeated.src_w = repeated.src_h = 0;
   bird_frame_step_at(card, CRTC, &repeated, false);
   CHECK(fake.sets == 2);
   bird_frame_close();
   CHECK(!fake.on && !fake.live);

   /* An effect alone fetches only the picture's own rectangle. */
   reset("off scanlines *\n");
   CHECK(bird_frame_read("/storage/roms/SNES/a.sfc"));
   struct bird_view snes = view(597, 448, 256, 224);
   bird_frame_step_at(card, CRTC, &snes, false);
   CHECK(fake.on && fake.x == snes.x && fake.y == snes.y && fake.w == 597 && fake.h == 448);
   CHECK((at(360, snes.y + 1) & 15) == 7 && at(360, snes.y) == 0 && at(360, snes.y + 2) == 0);
   /* The game changes to 448 lines: no whole step left, so the plane goes. */
   snes.src_h = 448;
   bird_frame_step_at(card, CRTC, &snes, false);
   CHECK(!fake.on);
   unsigned calls = fake.calls, offs = fake.offs;
   for (int i = 0; i < 100; i++)
      bird_frame_step_at(card, CRTC, &snes, false);
   CHECK(fake.calls == calls && fake.sets == 1 && fake.offs <= offs);
   snes.src_h = 224;
   bird_frame_step_at(card, CRTC, &snes, false);
   CHECK(fake.on && fake.sets == 2);

   /* A frame with nowhere to go (GBA at three times) needs no plane at all. */
   reset("slate off *\n");
   CHECK(bird_frame_read("/storage/roms/GBA/a.gba"));
   struct bird_view gba = view(720, 480, 240, 160);
   for (int i = 0; i < 10; i++)
      bird_frame_step_at(card, CRTC, &gba, false);
   CHECK(!fake.sets && !fake.on);

   /* A guest: the display engine fetches its box too, and nothing of ours is
    * ever drawn there, not even for one picture. */
   {
      const struct bird_box guest = { 484, 4, 232, 74 };
      const struct { const char *look; struct bird_view v; int x, y, w, h; } parts[] = {
         { "shell grid *\n", gb, 0, 0, 720, 480 },
         { "off scanlines *\n", view(597, 448, 256, 224), 61, 4, 655, 460 },
         { "off grid *\n", view(720, 480, 240, 160), 0, 0, 720, 480 },
         { "slate off *\n", view(720, 480, 240, 160), 484, 4, 232, 74 },
      };
      for (unsigned n = 0; n < sizeof(parts) / sizeof(*parts); n++)
      {
         struct bird_view one = parts[n].v;
         reset(parts[n].look);
         CHECK(bird_frame_read("/storage/roms/GB/a.gb"));
         CHECK(bird_frame_ready(card, CRTC, 720, 480));
         bird_frame.guest = guest;
         for (int y = 0; y < guest.h; y++)
            for (int x = 0; x < guest.w; x++)
               bird_frame.map[(size_t)(guest.y + y) * bird_frame.pitch + guest.x + x] = 0xabcd;
         for (int i = 0; i < 6; i++)
         {
            /* Its place changes, the game is zoomed, and it is back. */
            one.y = parts[n].v.y + (i == 2);
            bird_frame_step_at(card, CRTC, &one, i == 3 || i == 4);
            if (i == 3 || i == 4)
               CHECK(fake.on && fake.x == guest.x && fake.y == guest.y && fake.w == guest.w && fake.h == guest.h);
            else if (i != 2)
               CHECK(fake.on && fake.x == parts[n].x && fake.y == parts[n].y && fake.w == parts[n].w && fake.h == parts[n].h);
            for (int y = 0; y < guest.h; y++)
               for (int x = 0; x < guest.w; x++)
                  CHECK(at(guest.x + x, guest.y + y) == 0xabcd);
         }
         CHECK(fake.sets == 4);                    /* a step of the zoom sets nothing again */
         /* The guest goes: the frame is whole again, or nothing is shown. */
         memset(&bird_frame.guest, 0, sizeof(bird_frame.guest));
         bird_frame_step_at(card, CRTC, &one, false);
         CHECK(at(600, 6) != 0xabcd && fake.on == (n != 3));
         bird_frame_step_at(card, CRTC, &one, true);
         CHECK(!fake.on);
      }
   }

   /* A TV, a kernel without a plane above, a refusal: the game goes on. */
   reset("slate off *\n");
   CHECK(bird_frame_read("/storage/roms/GB/a.gb"));
   struct bird_view tv = gb;
   tv.screen_w = 1280, tv.screen_h = 720;
   bird_frame_step_at(card, CRTC, &tv, false);
   CHECK(!fake.sets);
   fake.no_plane = true;
   bird_frame_step_at(card, CRTC, &gb, false);
   CHECK(!fake.sets && !fake.live && bird_frame.chosen < 0);
   reset("slate off *\n");
   CHECK(bird_frame_read("/storage/roms/GB/a.gb"));
   fake.refuse = true;
   bird_frame_step_at(card, CRTC, &gb, false);
   CHECK(!fake.on && !fake.live && bird_frame.chosen < 0);
   reset(NULL);

   /* The in-game menu takes the frame's plane, and gives it back. */
   reset("shell grid *\n");
   CHECK(bird_frame_read("/storage/roms/GB/a.gb"));
   bird_frame_step_at(card, CRTC, &gb, false);
   CHECK(fake.on && fake.live == 1);
   fake.menu = true;
   CHECK(bird_menu_plane_open(card, CRTC, 720, 480) == 77);
   CHECK(!fake.on && fake.live == 1);              /* nothing is seen before it was drawn */
   CHECK(bird_menu_plane_show(140, 32, 440, 416) && fake.on && fake.x == 140 && fake.w == 440);
   CHECK(bird_menu_plane_show(0, 0, 720, 480) && fake.w == 720);
   bird_menu_plane_close();
   CHECK(!fake.on && !fake.live && !bird_menu_plane_show(0, 0, 720, 480));
   fake.menu = false;
   bird_frame_step_at(card, CRTC, &gb, false);
   CHECK(fake.on && fake.w == 720 && fake.live == 1);
   /* In the middle of a TV, as big as on the panel. */
   reset(NULL);
   fake.menu = true;
   fake.left = 280, fake.top = 120;
   CHECK(bird_menu_plane_open(card, CRTC, 1280, 720) == 77);
   CHECK(bird_menu_plane_show(140, 32, 440, 416) && fake.x == 420 && fake.y == 152);
   bird_menu_plane_close();
   /* No plane, no buffer to lend, or a screen too small: RetroArch's own menu then. */
   CHECK(bird_menu_plane_open(card, CRTC, 640, 480) < 0);
   fake.refuse = true;
   CHECK(bird_menu_plane_open(card, CRTC, 720, 480) < 0 && !fake.live);
   fake.refuse = false, fake.no_plane = true;
   CHECK(bird_menu_plane_open(card, CRTC, 720, 480) < 0 && !fake.live);
   reset(NULL);

   /* Effects only where they fit between the game's pixels. */
   struct bird_view v = view(720, 480, 240, 160);
   CHECK(bird_frame_effect_at(&v, BIRD_EFFECT_GRID) == BIRD_EFFECT_GRID);
   v = view(512, 480, 256, 240);
   CHECK(bird_frame_effect_at(&v, BIRD_EFFECT_SCANLINES) == BIRD_EFFECT_SCANLINES);
   CHECK(!bird_frame_effect_at(&v, BIRD_EFFECT_GRID));    /* two times is too fine */
   v = view(640, 480, 640, 480);
   CHECK(!bird_frame_effect_at(&v, BIRD_EFFECT_SCANLINES));

   if (argc > 1)
   {
      v = view(480, 432, 160, 144);
      picture(argv[1], "gb-shell-grid", &v, BIRD_FRAME_SHELL, BIRD_EFFECT_GRID, "GB");
      picture(argv[1], "gbc-glow", &v, BIRD_FRAME_GLOW, BIRD_EFFECT_NONE, "GBC");
      v = view(597, 448, 256, 224);
      picture(argv[1], "snes-slate-scanlines", &v, BIRD_FRAME_SLATE, BIRD_EFFECT_SCANLINES, "SNES");
      v = view(720, 480, 240, 160);
      picture(argv[1], "gba-grid", &v, BIRD_FRAME_NONE, BIRD_EFFECT_GRID, "GBA");
   }
   remove(choices);
   puts("PASS frame and effect: choices, drawing and the plane on a pretend display");
   /* The video window (docs/PIP.md): a player's file in memory, over a game
    * with and without a frame. */
   for (int framed = 0; framed < 2; framed++)
   {
      const struct bird_box guest = {0};
      struct bird_pip_shared *p;
      (void)guest;
      reset(framed ? "shell off *\n" : NULL);
      bird_frame_read("/storage/roms/GB/a.gb");
      CHECK((p = bird_pip_map(true)));
      memset(p, 0, sizeof(*p));
      p->magic = BIRD_PIP_MAGIC;
      p->pid = getpid();
      p->x = 409, p->y = 11, p->w = 300, p->h = 168, p->bar_y = 424;
      for (int i = 0; i < BIRD_PIP_MAX_W * BIRD_PIP_MAX_H; i++)
         p->px[0][i] = 0xf00f, p->px[1][i] = 0x0f0f;
      for (int i = 0; i < BIRD_PIP_BAR_W * BIRD_PIP_BAR_H; i++)
         p->bar[i] = 0xfffe;
      /* Nobody asked for a window: no game looks for one, with a frame or without. */
      bird_pip.woken = bird_pip.looks = 0;
      bird_frame_step_at(card, CRTC, &gb, false);
      CHECK(!bird_pip.looks && !bird_pip.map && (framed || !fake.sets));
      bird_pip_wake();
      bird_frame_step_at(card, CRTC, &gb, false);
      CHECK(fake.on && at(409, 11) == 0xf00f && at(708, 178) == 0xf00f && at(406, 8) == 0x000f);
      if (framed)
         CHECK(fake.w == 720 && fake.h == 480);
      else
         CHECK(fake.x == 406 && fake.y == 8 && fake.w == 306 && fake.h == 174 && at(0, 0) == 0);
      /* The video's next picture changes its box and asks nothing of the kernel. */
      unsigned sets = fake.sets;
      p->front = 1, p->seq++;
      bird_frame_step_at(card, CRTC, &gb, false);
      CHECK(at(409, 11) == 0x0f0f && fake.sets == sets);
      /* Moved: the old place is clear, or the frame's again. */
      p->x = 11, p->seq++;
      bird_frame_step_at(card, CRTC, &gb, false);
      CHECK(at(11, 11) == 0x0f0f && at(700, 100) != 0x0f0f && at(700, 11) != 0x000f);
      if (!framed)
         CHECK(at(700, 100) == 0 && fake.x == 8);
      /* With the buttons: a yellow edge, the help lines, the game behind darkened. */
      p->focus = 1, p->seq++;
      bird_frame_step_at(card, CRTC, &gb, false);
      CHECK(fake.x == 0 && fake.y == 0 && fake.w == 720 && fake.h == 480);
      CHECK(at(8, 8) == bird_frame_pixel(0xffcc33, 15) && at(360, 430) == 0xfffe);
      CHECK(at(360, 240) == bird_frame_pixel(0, 8));
      p->focus = 0, p->seq++;
      bird_frame_step_at(card, CRTC, &gb, false);
      CHECK(at(8, 8) == 0x000f && at(360, 240) == 0 && at(360, 430) != 0xfffe);
      /* Numbers that would leave the panel or the file's buffer show nothing. */
      p->w = 500, p->seq++;
      bird_frame_step_at(card, CRTC, &gb, false);
      CHECK(at(11, 11) != 0x0f0f && fake.on == (framed != 0));
      p->w = 300, p->seq++;
      bird_frame_step_at(card, CRTC, &gb, false);
      CHECK(at(11, 11) == 0x0f0f && fake.on);
      /* It closes. */
      p->leaving = 1;
      bird_frame_step_at(card, CRTC, &gb, false);
      CHECK(at(11, 11) != 0x0f0f && fake.on == (framed != 0));
      bird_pip_unmap(p);
   }
   reset(NULL);
   remove(pip_file);

   return 0;
}
