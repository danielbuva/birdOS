// SPDX-License-Identifier: GPL-3.0-or-later
/* A frame around the game's picture (bezel) and a screen effect over it, on a
 * plane of the display engine above the game (docs/PICTURE_FRAMES.md). The
 * plane's picture is drawn once, here, and the display engine blends it while
 * it scans out: no GPU work, no waiting, no extra frame.
 *
 * bird-frame.patch includes this in RetroArch's drm_ctx.c. The host test
 * includes it with a pretend display (check-frame.c). */
#ifndef BIRD_FRAME_H
#define BIRD_FRAME_H
#include <math.h>
#include <pthread.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#ifndef BIRD_FRAME_DRAWS_ONLY /* apps/player draws a frame into its own picture */
#include <drm_fourcc.h>
#include <xf86drm.h>
#include <xf86drmMode.h>
#include "bird-plane-find.h"
#include "bird-pip.h"
#endif

/* Written by the picture app. One choice a line, "<frame> <effect> <scope>":
 * the scope is "*" (every game), a folder of ROMS, or folder/file of one game.
 * "-" leaves that half to a wider line. No file: no frame and no effect. */
#ifndef BIRD_FRAME_CHOICES
#define BIRD_FRAME_CHOICES "/storage/bird-data/Bird/state/picture-look"
#endif

enum { BIRD_FRAME_NONE, BIRD_FRAME_SLATE, BIRD_FRAME_SHELL, BIRD_FRAME_GLOW, BIRD_FRAMES };
enum { BIRD_EFFECT_NONE, BIRD_EFFECT_SCANLINES, BIRD_EFFECT_GRID, BIRD_EFFECTS };
static const char *const bird_frame_names[BIRD_FRAMES] = { "off", "slate", "shell", "glow" };
static const char *const bird_effect_names[BIRD_EFFECTS] = { "off", "scanlines", "grid" };

/* The rows of the panel a frame leaves clear, so RetroArch's messages (bottom)
 * and frame counter (top) can be read. The fade into them is as tall. */
enum { BIRD_FRAME_TOP = 32, BIRD_FRAME_BOTTOM = 48, BIRD_FRAME_FADE = 32 };

struct bird_view { int x, y, w, h, screen_w, screen_h, src_w, src_h; };
struct bird_box { int x, y, w, h; };

static int bird_frame_word(const char *word, size_t length, const char *const *names, int count)
{
   int i;
   if (length == 1 && *word == '-')
      return -1;
   for (i = 0; i < count; i++)
      if (strlen(names[i]) == length && !memcmp(word, names[i], length))
         return i;
   return -2;
}

/* The folder under /roms/ and the path under that folder, without the member
 * of an archive ("game.zip#game.sfc"). */
static bool bird_frame_title(const char *content, char *folder, size_t folder_size,
      char *title, size_t title_size)
{
   const char *at = content ? strstr(content, "/roms/") : NULL;
   const char *slash, *end;
   if (!at)
      return false;
   at += 6;
   if (!(slash = strchr(at, '/')) || slash == at || (size_t)(slash - at) >= folder_size)
      return false;
   if (!(end = strchr(slash, '#')))
      end = slash + strlen(slash);
   if ((size_t)(end - at) >= title_size)
      return false;
   memcpy(folder, at, slash - at);
   folder[slash - at] = 0;
   memcpy(title, at, end - at);
   title[end - at] = 0;
   return true;
}

/* The narrowest line that says something wins, for each half on its own. */
static void bird_frame_choose(FILE *file, const char *content, int *frame, int *effect)
{
   char folder[64], title[512], line[600];
   int rank[2] = {0, 0}, got[2] = {0, 0};
   *frame = *effect = 0;
   if (!bird_frame_title(content, folder, sizeof(folder), title, sizeof(title)))
      return;
   while (fgets(line, sizeof(line), file))
   {
      const char *one, *two, *scope;
      size_t n = strlen(line), first, second;
      int value[2], level, i;
      while (n && (line[n - 1] == '\n' || line[n - 1] == '\r'))
         line[--n] = 0;
      one = line;
      first = strcspn(one, " ");
      if (!one[first])
         continue;
      two = one + first + 1;
      second = strcspn(two, " ");
      if (!two[second])
         continue;
      scope = two + second + 1;
      level = !strcmp(scope, "*") ? 1 : !strcmp(scope, folder) ? 2 : !strcmp(scope, title) ? 3 : 0;
      value[0] = bird_frame_word(one, first, bird_frame_names, BIRD_FRAMES);
      value[1] = bird_frame_word(two, second, bird_effect_names, BIRD_EFFECTS);
      if (value[0] == -2 || value[1] == -2)
         continue;
      for (i = 0; level && i < 2; i++)
         if (value[i] >= 0 && level >= rank[i])
         {
            rank[i] = level;
            got[i]  = value[i];
         }
   }
   *frame  = got[0];
   *effect = got[1];
}

/* RGBA4444, the colour already multiplied by the alpha, as the plane blends. */
static uint16_t bird_frame_pixel(uint32_t rgb, unsigned alpha)
{
   unsigned a = alpha > 15 ? 15 : alpha;
   unsigned r = ((rgb >> 20 & 15) * a + 7) / 15, g = ((rgb >> 12 & 15) * a + 7) / 15,
            b = ((rgb >> 4 & 15) * a + 7) / 15;
   return (uint16_t)(r << 12 | g << 8 | b << 4 | a);
}

/* Our own colours, one for each kind of machine. No logos and no artwork. */
static uint32_t bird_frame_tint(const char *folder)
{
   static const struct { const char *folder; uint32_t rgb; } tints[] = {
      {"GB", 0x556655}, {"GBC", 0x553377}, {"GBA", 0x333366}, {"SGB", 0x444455},
      {"GG", 0x223344}, {"NGP", 0x224455}, {"WS", 0x335555}, {"LYNX", 0x443322},
      {"FC", 0x662222}, {"SNES", 0x444466}, {"MD", 0x222233}, {"MS", 0x552222},
      {"PCE", 0x664422}, {"PS", 0x444444}, {"N64", 0x224433},
   };
   size_t i;
   for (i = 0; i < sizeof(tints) / sizeof(*tints); i++)
      if (!strcmp(folder, tints[i].folder))
         return tints[i].rgb;
   return 0x334455;
}

/* Alpha of a frame's background in a row: clear at the top and the bottom. */
static unsigned bird_frame_fade(int x, int y, int height)
{
   /* The plane has 16 levels a colour, too few for a smooth ramp: pixels drop
    * out one by one in an ordered pattern instead. */
   static const unsigned char order[4][4] =
      {{0, 8, 2, 10}, {12, 4, 14, 6}, {3, 11, 1, 9}, {15, 7, 13, 5}};
   int top = y - BIRD_FRAME_TOP, bottom = height - 1 - BIRD_FRAME_BOTTOM - y;
   int inside = top < bottom ? top : bottom;
   if (inside < 0)
      return 0;
   return inside >= BIRD_FRAME_FADE || order[y & 3][x & 3] * BIRD_FRAME_FADE < inside * 16 ? 15 : 0;
}

static uint16_t bird_frame_colour(int frame, uint32_t tint, int x, int y, float d, unsigned fade)
{
   uint32_t light = tint + 0x222222;
   switch (frame)
   {
      case BIRD_FRAME_SLATE:
         if (d <= 4)
            return bird_frame_pixel(0x111111, 15);
         if (d <= 6)
            return bird_frame_pixel(0x667788, 15);
         return bird_frame_pixel((x + y) % 8 ? 0x222233 : 0x333344, fade);
      case BIRD_FRAME_SHELL:
         if (d <= 10)
            return bird_frame_pixel(0x111111, 15);
         if (d <= 12)
            return bird_frame_pixel(light, 15);
         return bird_frame_pixel(tint, fade);
      default: /* glow */
         if (d > 40)
            return 0;
         return bird_frame_pixel(light + 0x222222, (unsigned)((40 - d) * 8 / 40));
   }
}

/* What an effect can do at this size. It needs every pixel of the game to be a
 * whole number of pixels of the panel, or the lines would not sit between them. */
static int bird_frame_effect_at(const struct bird_view *v, int effect)
{
   if (effect == BIRD_EFFECT_NONE || v->src_w <= 0 || v->src_h <= 0 || v->h % v->src_h)
      return BIRD_EFFECT_NONE;
   if (effect == BIRD_EFFECT_SCANLINES)
      return v->h / v->src_h >= 2 ? effect : BIRD_EFFECT_NONE;
   return v->w % v->src_w || v->w / v->src_w < 3 || v->h / v->src_h < 3 ? BIRD_EFFECT_NONE : effect;
}

static bool bird_box_holds(const struct bird_box *box, int x, int y)
{
   return x >= box->x && x < box->x + box->w && y >= box->y && y < box->y + box->h;
}

/* The whole plane, screen_w by screen_h, but for the guest's box, which is not
 * ours to write. pitch is in pixels. */
static void bird_frame_draw(uint16_t *pixels, unsigned pitch, const struct bird_view *v,
      int frame, int effect, uint32_t tint, const struct bird_box *guest)
{
   int x, y, i;
   for (y = 0; y < v->screen_h; y++)
   {
      uint16_t *row  = pixels + (size_t)y * pitch;
      int dy         = y < v->y ? v->y - y : y >= v->y + v->h ? y - (v->y + v->h - 1) : 0;
      bool beside    = y >= guest->y && y < guest->y + guest->h;
      for (x = 0; x < v->screen_w; x++)
      {
         int dx = x < v->x ? v->x - x : x >= v->x + v->w ? x - (v->x + v->w - 1) : 0;
         if (beside && bird_box_holds(guest, x, y))
            continue;
         row[x] = frame && (dx || dy)
               ? bird_frame_colour(frame, tint, x, y, sqrtf((float)(dx * dx + dy * dy)),
                  bird_frame_fade(x, y, v->screen_h)) : 0;
      }
   }
   effect = bird_frame_effect_at(v, effect);
   if (effect)
   {
      uint16_t dark = bird_frame_pixel(0, effect == BIRD_EFFECT_GRID ? 4 : 7);
      /* The last panel row, and for a grid column, of each pixel of the game. */
      for (i = 0; i < v->src_h; i++)
      {
         y = v->y + (i + 1) * (v->h / v->src_h) - 1;
         if (y >= 0 && y < v->screen_h)
            for (x = v->x > 0 ? v->x : 0; x < v->x + v->w && x < v->screen_w; x++)
               if (!bird_box_holds(guest, x, y))
                  pixels[(size_t)y * pitch + x] = dark;
      }
      for (i = 0; effect == BIRD_EFFECT_GRID && i < v->src_w; i++)
      {
         x = v->x + (i + 1) * (v->w / v->src_w) - 1;
         if (x >= 0 && x < v->screen_w)
            for (y = v->y > 0 ? v->y : 0; y < v->y + v->h && y < v->screen_h; y++)
               if (!bird_box_holds(guest, x, y))
                  pixels[(size_t)y * pitch + x] = dark;
      }
   }
}

/* The part of the plane that holds anything. The display engine fetches no more.
 * w is 0 for nothing: the picture fills the panel and no line fits it. */
static struct bird_box bird_frame_box(const struct bird_view *v, int frame, int effect,
      const struct bird_box *guest)
{
   int left = 0, top = 0, right = 0, bottom = 0;
   if (frame && (v->x > 0 || v->y > 0 || v->x + v->w < v->screen_w || v->y + v->h < v->screen_h))
   {
      right  = v->screen_w;
      bottom = v->screen_h;
   }
   else if (bird_frame_effect_at(v, effect))
   {
      left   = v->x > 0 ? v->x : 0;
      top    = v->y > 0 ? v->y : 0;
      right  = v->x + v->w > v->screen_w ? v->screen_w : v->x + v->w;
      bottom = v->y + v->h > v->screen_h ? v->screen_h : v->y + v->h;
   }
   if (right <= left || bottom <= top)
      return *guest;
   if (guest->w)
   {
      left   = guest->x < left ? guest->x : left;
      top    = guest->y < top ? guest->y : top;
      right  = guest->x + guest->w > right ? guest->x + guest->w : right;
      bottom = guest->y + guest->h > bottom ? guest->y + guest->h : bottom;
   }
   return (struct bird_box){ left, top, right - left, bottom - top };
}

/* ---- The plane ---- */
#ifndef BIRD_FRAME_DRAWS_ONLY

static struct bird_frame
{
   int chosen;                 /* 0 not read yet, 1 something, -1 nothing */
   int frame, effect;
   uint32_t tint;
   int fd;
   uint32_t crtc, plane, fb, handle, pitch;
   uint16_t *map;
   size_t size;
   struct bird_view view;      /* what the plane's picture was drawn for */
   /* The panel has one plane above the game. The performance display is drawn
    * into this picture then, by its own thread (bird-stats.h). w 0: nobody. */
   struct bird_box guest, drawn_guest;
   bool shown, drawn;
} bird_frame = { .fd = -1 };

/* Over map and pitch: the guest's thread writes while the game's may unmap. */
static pthread_mutex_t bird_frame_lock = PTHREAD_MUTEX_INITIALIZER;

/* Read once in a game's process. */
static bool bird_frame_read(const char *content)
{
   char folder[64], title[512];
   FILE *file;
   if (bird_frame.chosen)
      return bird_frame.chosen > 0;
   if (!content || !*content)
      return false;
   if ((file = fopen(BIRD_FRAME_CHOICES, "re")))
   {
      bird_frame_choose(file, content, &bird_frame.frame, &bird_frame.effect);
      fclose(file);
   }
   bird_frame.chosen = bird_frame.frame || bird_frame.effect ? 1 : -1;
   if (bird_frame.chosen > 0 && bird_frame_title(content, folder, sizeof(folder), title, sizeof(title)))
      bird_frame.tint = bird_frame_tint(folder);
   return bird_frame.chosen > 0;
}

static void bird_frame_free(void)
{
   pthread_mutex_lock(&bird_frame_lock);
   if (bird_frame.map)
      munmap(bird_frame.map, bird_frame.size);
   bird_frame.map    = NULL;
   pthread_mutex_unlock(&bird_frame_lock);
   if (bird_frame.fb)
      drmModeRmFB(bird_frame.fd, bird_frame.fb);
   if (bird_frame.handle)
      drmIoctl(bird_frame.fd, DRM_IOCTL_MODE_DESTROY_DUMB,
            &(struct drm_mode_destroy_dumb){ .handle = bird_frame.handle });
   bird_frame.fb     = bird_frame.handle = bird_frame.plane = 0;
   bird_frame.drawn  = bird_frame.shown = false;
   bird_frame.fd     = -1;
}

static bool bird_frame_open(int fd, uint32_t crtc, int width, int height)
{
   struct drm_mode_create_dumb dumb = { .width = width, .height = height, .bpp = 16 };
   struct drm_mode_map_dumb map = {0};
   uint32_t offsets[4] = {0};
   void *pixels;
   bird_frame.fd   = fd;
   bird_frame.crtc = crtc;
   if (!(bird_frame.plane = bird_frame_find(fd, crtc, DRM_FORMAT_RGBA4444)) || drmIoctl(fd, DRM_IOCTL_MODE_CREATE_DUMB, &dumb))
      return false;
   bird_frame.handle = map.handle = dumb.handle;
   bird_frame.pitch  = dumb.pitch / 2;
   bird_frame.size   = dumb.size;
   if (drmModeAddFB2(fd, width, height, DRM_FORMAT_RGBA4444, (uint32_t[4]){ dumb.handle },
            (uint32_t[4]){ dumb.pitch }, offsets, &bird_frame.fb, 0) ||
         drmIoctl(fd, DRM_IOCTL_MODE_MAP_DUMB, &map) ||
         (pixels = mmap(NULL, bird_frame.size, PROT_READ | PROT_WRITE, MAP_SHARED,
               fd, map.offset)) == MAP_FAILED)
      return false;
   bird_frame.map = (uint16_t*)pixels;
   return true;
}

/* The picture in memory, for this display. The guest asks for it first. */
static bool bird_frame_ready(int fd, uint32_t crtc, int width, int height)
{
   if (bird_frame.fd == fd && bird_frame.crtc == crtc)
      return true;
   if (bird_frame.fd >= 0)
      bird_frame_free();
   if (bird_frame_open(fd, crtc, width, height))
      return true;
   fprintf(stderr, "Bird picture frame: no plane for it.\n");
   bird_frame_free();
   bird_frame.chosen = -1;
   return false;
}

static void bird_frame_hide(void)
{
   if (bird_frame.shown)
      drmModeSetPlane(bird_frame.fd, bird_frame.plane, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0);
   bird_frame.shown = false;
}

/* The in-game menu has the plane: a picture drawn behind it leaves it alone. */
static bool bird_plane_held;

/* ---- The video window (bird-pip.h) ---- */

/* What of it goes on the plane. w 0: there is none. */
struct bird_pip_look { int x, y, w, h, focus, bar_y; unsigned seq; };

static struct
{
   struct bird_pip_shared *map;
   unsigned looks;             /* pictures since the file was last asked for */
   struct bird_pip_look drawn;
   int woken;
} bird_pip;

/* The in-game menu asked for a window: from now on every picture looks for it. */
void bird_pip_wake(void)
{
   bird_frame.chosen = 1;
   bird_pip.woken    = 1;
   bird_pip.looks    = 0;
}

static struct bird_pip_look bird_pip_now(void)
{
   struct bird_pip_look now = {0};
   struct bird_pip_shared *p = bird_pip.map;
   /* A game that never opened a window looks for none, frame chosen or not. */
   if (!bird_pip.woken)
      return now;
   /* A player that went away is noticed within a second, and a new file taken. */
   if (!(bird_pip.looks++ % 32) && !bird_pip_alive(p))
   {
      bird_pip_unmap(p);
      p = bird_pip.map = bird_pip_map(false);
      if (p && !bird_pip_alive(p))
      {
         bird_pip_unmap(p);
         p = bird_pip.map = NULL;
      }
   }
   if (!p || p->leaving || p->w <= 0 || p->h <= 0)
      return now;
   now.x     = p->x;
   now.y     = p->y;
   now.w     = p->w;
   now.h     = p->h;
   now.focus = p->focus != 0;
   now.bar_y = p->bar_y;
   now.seq   = __atomic_load_n(&p->seq, __ATOMIC_ACQUIRE);
   /* Somebody else's numbers: nothing of them may leave the panel or the buffer. */
   if (now.w > BIRD_PIP_MAX_W || now.h > BIRD_PIP_MAX_H || now.x < BIRD_PIP_BORDER ||
         now.y < BIRD_PIP_BORDER || now.x + now.w + BIRD_PIP_BORDER > BIRD_PIP_PANEL_W ||
         now.y + now.h + BIRD_PIP_BORDER > 480 || now.bar_y < 0 ||
         now.bar_y + BIRD_PIP_BAR_H > 480)
      now.w = 0;
   return now;
}

static struct bird_box bird_pip_box(const struct bird_pip_look *look)
{
   struct bird_box box = {0};
   if (look->w)
      box = (struct bird_box){ look->x - BIRD_PIP_BORDER, look->y - BIRD_PIP_BORDER,
            look->w + 2 * BIRD_PIP_BORDER, look->h + 2 * BIRD_PIP_BORDER };
   return box;
}

/* The video's newest picture, and while the window has the buttons its yellow
 * edge and the help lines. */
static void bird_pip_paint(const struct bird_pip_look *look)
{
   const struct bird_pip_shared *p = bird_pip.map;
   const uint16_t *from = p->px[__atomic_load_n(&p->front, __ATOMIC_ACQUIRE) & 1];
   uint16_t edge = look->focus ? bird_frame_pixel(0xffcc33, 15) : bird_frame_pixel(0x000000, 15);
   struct bird_box box = bird_pip_box(look);
   int x, y;
   for (y = 0; y < box.h; y++)
   {
      uint16_t *row = bird_frame.map + (size_t)(box.y + y) * bird_frame.pitch + box.x;
      int inner     = y - BIRD_PIP_BORDER;
      if (inner < 0 || inner >= look->h)
         for (x = 0; x < box.w; x++)
            row[x] = edge;
      else
      {
         for (x = 0; x < BIRD_PIP_BORDER; x++)
            row[x] = row[box.w - 1 - x] = edge;
         memcpy(row + BIRD_PIP_BORDER, from + (size_t)inner * look->w, (size_t)look->w * 2);
      }
   }
   if (look->focus)
      for (y = 0; y < BIRD_PIP_BAR_H; y++)
         memcpy(bird_frame.map + (size_t)(look->bar_y + y) * bird_frame.pitch,
               p->bar + (size_t)y * BIRD_PIP_BAR_W, BIRD_PIP_BAR_W * 2);
}

/* The game behind a window that has the buttons is darkened. */
static void bird_pip_dim(int width, int height)
{
   uint16_t half = bird_frame_pixel(0, 8);
   int x, y;
   for (y = 0; y < height; y++)
   {
      uint16_t *row = bird_frame.map + (size_t)y * bird_frame.pitch;
      for (x = 0; x < width; x++)
         if (!row[x] && !bird_box_holds(&bird_frame.guest, x, y))
            row[x] = half;
   }
}

/* Before each picture goes to the panel. In a game without a choice this is one
 * comparison. With one it is a few more, until the picture's place or the game's
 * own size changes: then the plane is drawn again and set, which waits for up
 * to one refresh, once. menu: a frame and lines have no place now, in RetroArch's
 * menu and in a zoomed game. A guest stays; the menu has sent it away before. */
static void bird_frame_step_at(int fd, uint32_t crtc, const struct bird_view *view, bool menu)
{
   struct bird_view v = *view;
   const struct bird_view *last = &bird_frame.view;
   int frame = bird_frame.frame, effect = bird_frame.effect;
   struct bird_box box, window;
   struct bird_pip_look pip, *was = &bird_pip.drawn;
   bool moved;
   if (bird_plane_held || bird_frame.chosen <= 0 || fd < 0)
      return;
   pip = bird_pip_now();
   if (menu)
   {
      if (!bird_frame.guest.w && !pip.w)
      {
         bird_frame_hide();
         return;
      }
      /* Without the picture's place: a step of the zoom draws nothing again. */
      v = (struct bird_view){ .screen_w = v.screen_w, .screen_h = v.screen_h };
      frame = effect = 0;
   }
   else
   {
      if (v.src_w <= 0 || v.src_h <= 0)
      {
         v.src_w = last->src_w;
         v.src_h = last->src_h;
      }
      if (v.w <= 0 || v.h <= 0 || v.src_w <= 0 || v.src_h <= 0)
         return;
   }
   if (v.screen_w <= 0 || v.screen_h <= 0)
      return;
   if (bird_frame.fd >= 0 && (bird_frame.fd != fd || bird_frame.crtc != crtc))
      bird_frame_free();
   moved = pip.x != was->x || pip.y != was->y || pip.w != was->w || pip.h != was->h ||
         pip.focus != was->focus || pip.bar_y != was->bar_y;
   if (bird_frame.shown && !moved && !memcmp(&v, last, sizeof(v)) &&
         !memcmp(&bird_frame.guest, &bird_frame.drawn_guest, sizeof(bird_frame.guest)))
   {
      /* The video's next picture: only its box changes. */
      if (pip.w && pip.seq != was->seq && bird_frame.map && v.screen_w == BIRD_PIP_PANEL_W && v.screen_h == 480)
      {
         bird_pip_paint(&pip);
         was->seq = pip.seq;
      }
      return;
   }
   /* The panel only: a TV has other sizes, and may have other planes. */
   if (v.screen_w != BIRD_PIP_PANEL_W || v.screen_h != 480)
   {
      bird_frame_hide();
      return;
   }
   if (!bird_frame_ready(fd, crtc, v.screen_w, v.screen_h))
      return;
   if (bird_frame.drawn && !memcmp(&v, last, sizeof(v)) && !frame && !effect &&
         !pip.focus && !was->focus && moved &&
         !memcmp(&bird_frame.guest, &bird_frame.drawn_guest, sizeof(bird_frame.guest)))
   {
      /* Nothing else is on the plane: only where the window was has to go. */
      struct bird_box old = bird_pip_box(was);
      int y;
      for (y = 0; y < old.h; y++)
         memset(bird_frame.map + (size_t)(old.y + y) * bird_frame.pitch + old.x, 0, (size_t)old.w * 2);
   }
   else if (!bird_frame.drawn || moved || memcmp(&v, last, sizeof(v)) ||
         memcmp(&bird_frame.guest, &bird_frame.drawn_guest, sizeof(bird_frame.guest)))
   {
      bird_frame_draw(bird_frame.map, bird_frame.pitch, &v, frame, effect,
            bird_frame.tint, &bird_frame.guest);
      if (effect && !bird_frame_effect_at(&v, effect))
         fprintf(stderr, "Bird picture frame: no %s at %dx%d from %dx%d.\n",
               bird_effect_names[effect], v.w, v.h, v.src_w, v.src_h);
      if (pip.focus)
         bird_pip_dim(v.screen_w, v.screen_h);
   }
   bird_frame.view        = v;
   bird_frame.drawn_guest = bird_frame.guest;
   bird_frame.drawn       = true;
   *was                   = pip;
   if (pip.w)
      bird_pip_paint(&pip);
   box    = bird_frame_box(&v, frame, effect, &bird_frame.guest);
   window = bird_pip_box(&pip);
   if (pip.focus)
      box = (struct bird_box){ 0, 0, v.screen_w, v.screen_h };
   else if (window.w)
   {
      if (!box.w)
         box = window;
      else
      {
         int right  = box.x + box.w > window.x + window.w ? box.x + box.w : window.x + window.w;
         int bottom = box.y + box.h > window.y + window.h ? box.y + box.h : window.y + window.h;
         box.x = box.x < window.x ? box.x : window.x;
         box.y = box.y < window.y ? box.y : window.y;
         box.w = right - box.x;
         box.h = bottom - box.y;
      }
   }
   if (!box.w)
   {
      bird_frame_hide();
      /* Don't try again until something changes. */
      bird_frame.shown = true;
      return;
   }
   if (drmModeSetPlane(fd, bird_frame.plane, crtc, bird_frame.fb, 0, box.x, box.y,
            box.w, box.h, (uint32_t)box.x << 16, (uint32_t)box.y << 16,
            (uint32_t)box.w << 16, (uint32_t)box.h << 16))
   {
      fprintf(stderr, "Bird picture frame: the plane was refused.\n");
      bird_frame_free();
      bird_frame.chosen = -1;
      return;
   }
   bird_frame.shown = true;
}

/* Before the display is given back. */
static void bird_frame_close(void)
{
   if (bird_frame.fd < 0)
      return;
   bird_frame_hide();
   bird_frame_free();
}
#endif
#endif
