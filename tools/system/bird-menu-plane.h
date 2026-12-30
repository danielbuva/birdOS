// SPDX-License-Identifier: GPL-3.0-or-later
/* The in-game menu's picture (docs/GAME_MENU.md): a display plane above
 * the game, whose memory the menu's own program draws into. The GPU has no part in it,
 * and the game's last picture stays around it.
 *
 * bird-menu.patch includes this in drm_ctx.c after bird-frame.h, whose plane it takes
 * over while the menu is open. bird-kiosk includes it alone, the host test with a
 * pretend display. */
#ifndef BIRD_MENU_PLANE_H
#define BIRD_MENU_PLANE_H
#include <unistd.h>
#include "bird-plane-find.h"

#ifdef BIRD_CONTRACT_HEADER
#include BIRD_CONTRACT_HEADER
#define BIRD_MENU_W ((int)BIRD_DEVICE_FB_WIDTH)
#else
#define BIRD_MENU_W 720
#endif
enum { BIRD_MENU_H = 480 };

static struct bird_menu_plane
{
   int fd;
   uint32_t crtc, plane, fb, handle;
   int screen_w, screen_h;
   bool shown;
} bird_menu_plane = { .fd = -1 };

static void bird_menu_plane_close(void)
{
   struct bird_menu_plane *p = &bird_menu_plane;
   if (p->fd < 0)
      return;
   if (p->shown)       /* waits for a refresh */
      drmModeSetPlane(p->fd, p->plane, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0);
   if (p->fb)
      drmModeRmFB(p->fd, p->fb);
   if (p->handle)
      drmIoctl(p->fd, DRM_IOCTL_MODE_DESTROY_DUMB, &(struct drm_mode_destroy_dumb){ .handle = p->handle });
   memset(p, 0, sizeof(*p));
   p->fd = -1;
#ifdef BIRD_FRAME_H
   bird_plane_held = false;
#endif
}

/* Memory for the menu's picture, as a file for its program, or -1. Nothing is seen yet. */
static int bird_menu_plane_open(int fd, uint32_t crtc, int screen_w, int screen_h)
{
   struct bird_menu_plane *p = &bird_menu_plane;
   struct drm_mode_create_dumb dumb = { .width = BIRD_MENU_W, .height = BIRD_MENU_H, .bpp = 32 };
   uint32_t offsets[4] = {0};
   int file = -1;
   if (fd < 0 || !crtc || screen_w < BIRD_MENU_W || screen_h < BIRD_MENU_H)
      return -1;
   bird_menu_plane_close();
#ifdef BIRD_FRAME_H
   /* The game's frame lies on the plane the menu needs. The next picture of the
    * game finds that it is gone and shows it again. */
   if (bird_frame.fd >= 0 && bird_frame.plane)
   {
      if (bird_frame.shown)
         bird_frame_hide();
      bird_frame_free();
   }
#endif
#ifdef BIRD_FRAME_H
   bird_plane_held = true;
#endif
   p->fd       = fd;
   p->crtc     = crtc;
   p->screen_w = screen_w;
   p->screen_h = screen_h;
   if (   (p->plane = bird_frame_find(fd, crtc, DRM_FORMAT_XRGB8888))
       && !drmIoctl(fd, DRM_IOCTL_MODE_CREATE_DUMB, &dumb))
   {
      p->handle = dumb.handle;
      /* The program knows one size and no gaps. */
      if (   dumb.pitch == BIRD_MENU_W * 4
          && !drmModeAddFB2(fd, BIRD_MENU_W, BIRD_MENU_H, DRM_FORMAT_XRGB8888,
                (uint32_t[4]){ dumb.handle }, (uint32_t[4]){ dumb.pitch }, offsets, &p->fb, 0)
          && !drmPrimeHandleToFD(fd, dumb.handle, DRM_CLOEXEC | DRM_RDWR, &file))
         return file;
   }
   bird_menu_plane_close();
   return -1;
}

/* This part of it, at the same place of the panel. A TV has its own size: there the
 * panel picture stands in the middle, unscaled. */
static bool bird_menu_plane_show(int x, int y, int w, int h)
{
   struct bird_menu_plane *p = &bird_menu_plane;
   if (p->fd < 0)
      return false;
   p->shown = true;
   return !drmModeSetPlane(p->fd, p->plane, p->crtc, p->fb, 0,
         (p->screen_w - BIRD_MENU_W) / 2 + x, (p->screen_h - BIRD_MENU_H) / 2 + y, w, h,
         (uint32_t)x << 16, (uint32_t)y << 16, (uint32_t)w << 16, (uint32_t)h << 16);
}
#endif
