// SPDX-License-Identifier: GPL-3.0-or-later
/* A software game's picture on the H700 display engine, without the GPU
 * (docs/PLANE_DISPLAY.md). RetroArch's bird_plane.c includes this. It knows
 * libdrm and nothing about RetroArch, so the host test runs these same lines.
 *
 * Three planes, bottom to top:
 *   game      the core's own pixels at the core's own size. The display engine
 *             scales them while it scans out (needs h700-plane.patch).
 *   menu      a full screen in RGBA4444, the format RGUI draws. The kernel's
 *             primary plane. It holds the launcher's page before the first
 *             picture and is off in play.
 *   messages  a strip in RGBA4444, on from the first message, drawn in place.
 *
 * One flip per picture, as RetroArch's KMS driver does it: with two images
 * bird_plane_present() returns when the picture is on its way to the panel,
 * with three it returns at once and waits before the next one. */
#include <errno.h>
#include <poll.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

#include <drm_fourcc.h>
#include <xf86drm.h>
#include <xf86drmMode.h>

/* Image memory is mapped at offsets above 4 GB, on the 32-bit frontend too. */
_Static_assert(sizeof(off_t) == 8, "build with _FILE_OFFSET_BITS=64");

#define BIRD_PLANE_IMAGES 3
#define BIRD_PLANE_MIN    8 /* the scaler's smallest side */

enum { BIRD_PLANE_GAME, BIRD_PLANE_MENU, BIRD_PLANE_TEXT, BIRD_PLANES };

enum bird_plane_prop
{
   BIRD_PROP_FB, BIRD_PROP_CRTC,
   BIRD_PROP_SRC_X, BIRD_PROP_SRC_Y, BIRD_PROP_SRC_W, BIRD_PROP_SRC_H,
   BIRD_PROP_X, BIRD_PROP_Y, BIRD_PROP_W, BIRD_PROP_H,
   BIRD_PROP_FILTER, BIRD_PROPS
};

struct bird_image
{
   uint32_t handle, fb, width, height, pitch, size;
   uint8_t *map;
};

/* Which part of an image goes where. Whole pixels only. */
struct bird_shape
{
   uint32_t src_x, src_y, src_w, src_h;
   int32_t x, y;
   uint32_t w, h;
   bool blend; /* average where pixels meet, instead of the nearest one */
};

struct bird_plane
{
   int fd;
   uint32_t crtc, connector, plane[BIRD_PLANES], prop[BIRD_PLANES][BIRD_PROPS];
   uint32_t screen_w, screen_h;
   uint64_t nearest, blended; /* the kernel's numbers for the two filters */

   uint32_t format;           /* of the game's pixels */
   unsigned count;            /* 2 or 3 images */
   struct bird_image game[BIRD_PLANE_IMAGES], old[BIRD_PLANE_IMAGES];
   struct bird_shape shape;   /* what the game plane was last given */
   int front, queued;         /* on the panel, and on its way there */
   bool pending;              /* a flip has not been reported yet */
   bool shaped, covered;      /* covered: the launcher's page is still up */

   struct bird_image menu[2], text;
   int menu_front, menu_next; /* -1: off */
   bool menu_changed, text_on, text_wanted;
   int32_t text_y;

   /* For the log line at the end, and for a pacer. */
   uint64_t flips, direct, copied, repeated, late, failed;
   uint64_t flip_us, period_us;
};

static uint32_t bird_plane_bytes(uint32_t format)
{
   return format == DRM_FORMAT_XRGB8888 ? 4 : 2;
}

static void bird_image_free(int fd, struct bird_image *image)
{
   if (image->map)
      munmap(image->map, image->size);
   if (image->fb)
      drmModeRmFB(fd, image->fb);
   if (image->handle)
      drmIoctl(fd, DRM_IOCTL_MODE_DESTROY_DUMB,
            &(struct drm_mode_destroy_dumb){ .handle = image->handle });
   memset(image, 0, sizeof(*image));
}

/* The kernel hands these out cleared: black, or see-through in RGBA4444. */
static bool bird_image_new(int fd, struct bird_image *image,
      uint32_t width, uint32_t height, uint32_t format)
{
   struct drm_mode_create_dumb dumb = { .width = width, .height = height,
      .bpp = bird_plane_bytes(format) * 8 };
   struct drm_mode_map_dumb map = {0};
   uint32_t offsets[4] = {0};
   void *pixels;

   memset(image, 0, sizeof(*image));
   if (drmIoctl(fd, DRM_IOCTL_MODE_CREATE_DUMB, &dumb))
      return false;
   image->handle = map.handle = dumb.handle;
   image->width  = width;
   image->height = height;
   image->pitch  = dumb.pitch;
   image->size   = (uint32_t)dumb.size;
   if (!drmModeAddFB2(fd, width, height, format,
            (uint32_t[4]){ dumb.handle }, (uint32_t[4]){ dumb.pitch }, offsets, &image->fb, 0) &&
       !drmIoctl(fd, DRM_IOCTL_MODE_MAP_DUMB, &map) &&
       (pixels = mmap(NULL, image->size, PROT_READ | PROT_WRITE, MAP_SHARED,
            fd, map.offset)) != MAP_FAILED)
   {
      image->map = (uint8_t*)pixels;
      return true;
   }
   bird_image_free(fd, image);
   return false;
}

/* Find every property the driver sets, the plane's type and its height in the
 * stack. A plane without SCALING_FILTER is one this kernel will not scale. */
static bool bird_plane_props(struct bird_plane *p, uint32_t id,
      uint32_t prop[BIRD_PROPS], uint64_t *type, uint64_t *zpos)
{
   static const char *const names[BIRD_PROPS] = {
      "FB_ID", "CRTC_ID", "SRC_X", "SRC_Y", "SRC_W", "SRC_H",
      "CRTC_X", "CRTC_Y", "CRTC_W", "CRTC_H", "SCALING_FILTER"
   };
   drmModeObjectProperties *all = drmModeObjectGetProperties(p->fd, id, DRM_MODE_OBJECT_PLANE);
   uint32_t i;
   int j, k;

   memset(prop, 0, sizeof(uint32_t) * BIRD_PROPS);
   *type = *zpos = 0;
   for (i = 0; all && i < all->count_props; i++)
   {
      drmModePropertyRes *one = drmModeGetProperty(p->fd, all->props[i]);
      if (!one)
         continue;
      for (j = 0; j < BIRD_PROPS; j++)
         if (!strcmp(one->name, names[j]))
            prop[j] = one->prop_id;
      if (!strcmp(one->name, "type"))
         *type = all->prop_values[i];
      else if (!strcmp(one->name, "zpos"))
         *zpos = all->prop_values[i];
      else if (!strcmp(one->name, "SCALING_FILTER"))
         for (k = 0; k < one->count_enums; k++)
         {
            if (!strcmp(one->enums[k].name, "Nearest Neighbor"))
               p->nearest = one->enums[k].value;
            else if (!strcmp(one->enums[k].name, "Default"))
               p->blended = one->enums[k].value;
         }
      drmModeFreeProperty(one);
   }
   drmModeFreeObjectProperties(all);
   for (j = 0; j < BIRD_PROP_FILTER; j++)
      if (!prop[j])
         return false;
   return true;
}

static bool bird_plane_shows(const drmModePlane *plane, uint32_t format)
{
   uint32_t i;
   for (i = 0; i < plane->count_formats; i++)
      if (plane->formats[i] == format)
         return true;
   return false;
}

/* The game goes on a plane that scales, with the primary above it for the menu
 * and another above that for messages. Anything else is not our kernel. */
static bool bird_plane_find(struct bird_plane *p)
{
   uint64_t height[BIRD_PLANES] = {0};
   drmModeRes *res             = drmModeGetResources(p->fd);
   drmModePlaneRes *planes     = NULL;
   int crtc                    = -1, i;
   uint32_t j;

   for (i = 0; res && i < res->count_crtcs; i++)
      if (res->crtcs[i] == p->crtc)
         crtc = i;
   drmModeFreeResources(res);
   if (crtc < 0 || !(planes = drmModeGetPlaneResources(p->fd)))
      return false;
   for (j = 0; j < planes->count_planes; j++)
   {
      drmModePlane *plane = drmModeGetPlane(p->fd, planes->planes[j]);
      uint32_t prop[BIRD_PROPS];
      uint64_t type, zpos;
      int role = -1;

      if (!plane)
         continue;
      if ((plane->possible_crtcs & (1u << crtc)) &&
          bird_plane_props(p, plane->plane_id, prop, &type, &zpos))
      {
         if (type == DRM_PLANE_TYPE_PRIMARY)
            role = bird_plane_shows(plane, DRM_FORMAT_RGBA4444) ? BIRD_PLANE_MENU : -1;
         else if (type == DRM_PLANE_TYPE_OVERLAY && prop[BIRD_PROP_FILTER])
            role = bird_plane_shows(plane, p->format) ? BIRD_PLANE_GAME : -1;
         else if (type == DRM_PLANE_TYPE_OVERLAY)
            role = bird_plane_shows(plane, DRM_FORMAT_RGBA4444) ? BIRD_PLANE_TEXT : -1;
      }
      if (role >= 0 && !p->plane[role])
      {
         p->plane[role] = plane->plane_id;
         height[role]   = zpos;
         memcpy(p->prop[role], prop, sizeof(prop));
      }
      drmModeFreePlane(plane);
   }
   drmModeFreePlaneResources(planes);
   return p->plane[BIRD_PLANE_GAME] && p->plane[BIRD_PLANE_MENU] && p->plane[BIRD_PLANE_TEXT] &&
          height[BIRD_PLANE_GAME] < height[BIRD_PLANE_MENU] &&
          height[BIRD_PLANE_MENU] < height[BIRD_PLANE_TEXT];
}

static void bird_plane_set(struct bird_plane *p, drmModeAtomicReq *req, int plane,
      enum bird_plane_prop prop, uint64_t value)
{
   drmModeAtomicAddProperty(req, p->plane[plane], p->prop[plane][prop], value);
}

static void bird_plane_place(struct bird_plane *p, drmModeAtomicReq *req, int plane,
      const struct bird_shape *s)
{
   bird_plane_set(p, req, plane, BIRD_PROP_CRTC,  p->crtc);
   bird_plane_set(p, req, plane, BIRD_PROP_SRC_X, (uint64_t)s->src_x << 16);
   bird_plane_set(p, req, plane, BIRD_PROP_SRC_Y, (uint64_t)s->src_y << 16);
   bird_plane_set(p, req, plane, BIRD_PROP_SRC_W, (uint64_t)s->src_w << 16);
   bird_plane_set(p, req, plane, BIRD_PROP_SRC_H, (uint64_t)s->src_h << 16);
   bird_plane_set(p, req, plane, BIRD_PROP_X, (uint64_t)(int64_t)s->x);
   bird_plane_set(p, req, plane, BIRD_PROP_Y, (uint64_t)(int64_t)s->y);
   bird_plane_set(p, req, plane, BIRD_PROP_W, s->w);
   bird_plane_set(p, req, plane, BIRD_PROP_H, s->h);
   if (plane == BIRD_PLANE_GAME)
      bird_plane_set(p, req, plane, BIRD_PROP_FILTER, s->blend ? p->blended : p->nearest);
}

static void bird_plane_off(struct bird_plane *p, drmModeAtomicReq *req, int plane)
{
   bird_plane_set(p, req, plane, BIRD_PROP_FB, 0);
   bird_plane_set(p, req, plane, BIRD_PROP_CRTC, 0);
}

static void bird_plane_flipped(int fd, unsigned sequence, unsigned sec, unsigned usec, void *data)
{
   struct bird_plane *p = (struct bird_plane*)data;
   uint64_t now         = (uint64_t)sec * 1000000 + usec;
   int i;
   (void)fd;
   (void)sequence;
   p->pending = false;
   p->front   = p->queued;
   if (p->flip_us && p->period_us && now - p->flip_us > p->period_us * 3 / 2)
      p->late++;
   p->flip_us = now;
   p->flips++;
   /* Nothing scans out the images of a smaller picture any more. */
   for (i = 0; i < BIRD_PLANE_IMAGES; i++)
      if (p->old[i].handle)
         bird_image_free(p->fd, &p->old[i]);
   if (p->menu_front < 0 && p->menu_next < 0)
      for (i = 0; i < 2; i++)
         if (p->menu[i].handle)
            bird_image_free(p->fd, &p->menu[i]);
}

/* False: still pending. A second without an event means that the screen went
 * off under us, so stop waiting rather than hang the game. */
static bool bird_plane_wait(struct bird_plane *p, bool block)
{
   drmEventContext events = { .version = 2, .page_flip_handler = bird_plane_flipped };
   while (p->pending)
   {
      struct pollfd ready = { .fd = p->fd, .events = POLLIN };
      int n = poll(&ready, 1, block ? 1000 : 0);
      if (n < 0 && errno == EINTR)
         continue;
      if (n > 0 && (ready.revents & POLLIN))
         drmHandleEvent(p->fd, &events);
      else if (!block)
         return false;
      else
      {
         p->failed++;
         p->pending = false;
         p->front   = p->queued;
      }
   }
   return true;
}

/* An image that is neither on the panel nor on its way there. */
static int bird_plane_free_image(const struct bird_plane *p)
{
   unsigned i;
   for (i = 0; i < p->count; i++)
      if ((int)i != p->front && !(p->pending && (int)i == p->queued))
         return (int)i;
   return -1;
}

/* Images only grow: a SNES game that changes width keeps the wide ones. */
static bool bird_plane_fit(struct bird_plane *p, uint32_t width, uint32_t height)
{
   struct bird_image fresh[BIRD_PLANE_IMAGES] = {{0}};
   unsigned i;

   if (p->game[0].handle && width <= p->game[0].width && height <= p->game[0].height)
      return true;
   if (width < p->game[0].width)
      width = p->game[0].width;
   if (height < p->game[0].height)
      height = p->game[0].height;
   for (i = 0; i < p->count; i++)
      if (!bird_image_new(p->fd, &fresh[i], width, height, p->format))
      {
         while (i--)
            bird_image_free(p->fd, &fresh[i]);
         return false;
      }
   /* The one on the panel stays until a new one has replaced it. */
   bird_plane_wait(p, true);
   for (i = 0; i < p->count; i++)
   {
      if ((int)i == p->front)
         p->old[i] = p->game[i];
      else
         bird_image_free(p->fd, &p->game[i]);
      p->game[i] = fresh[i];
   }
   p->front  = p->queued = -1;
   p->shaped = false;
   return true;
}

/* Send one image, and whatever changed above it, in a single update. */
static bool bird_plane_send(struct bird_plane *p, int image, const struct bird_shape *shape,
      uint32_t flags)
{
   drmModeAtomicReq *req = drmModeAtomicAlloc();
   const struct bird_shape page  = { 0, 0, p->screen_w, p->screen_h, 0, 0, p->screen_w, p->screen_h, false };
   const struct bird_shape strip = { 0, 0, p->text.width, p->text.height,
      0, p->text_y, p->text.width, p->text.height, false };
   bool reshape = !p->shaped || memcmp(shape, &p->shape, sizeof(*shape));
   bool text    = p->text_wanted && !p->text_on;
   bool ok;

   if (!req)
      return false;
   bird_plane_set(p, req, BIRD_PLANE_GAME, BIRD_PROP_FB, p->game[image].fb);
   if (reshape)
      bird_plane_place(p, req, BIRD_PLANE_GAME, shape);
   if (p->menu_changed && p->menu_next >= 0)
   {
      bird_plane_set(p, req, BIRD_PLANE_MENU, BIRD_PROP_FB, p->menu[p->menu_next].fb);
      if (p->menu_front < 0)
         bird_plane_place(p, req, BIRD_PLANE_MENU, &page);
   }
   else if ((p->menu_changed || p->covered) && !(flags & DRM_MODE_ATOMIC_TEST_ONLY))
      bird_plane_off(p, req, BIRD_PLANE_MENU);
   if (text)
   {
      bird_plane_set(p, req, BIRD_PLANE_TEXT, BIRD_PROP_FB, p->text.fb);
      bird_plane_place(p, req, BIRD_PLANE_TEXT, &strip);
   }
   do
      ok = !drmModeAtomicCommit(p->fd, req, flags, p);
   while (!ok && errno == EINTR);
   drmModeAtomicFree(req);
   if (flags & DRM_MODE_ATOMIC_TEST_ONLY)
      return ok;
   if (!ok)
   {
      p->failed++;
      return false;
   }
   memcpy(&p->shape, shape, sizeof(*shape));
   p->shaped       = true;
   p->covered      = false;
   p->text_on     |= text;
   p->menu_front   = p->menu_changed ? p->menu_next : p->menu_front;
   p->menu_changed = false;
   p->queued       = image;
   p->pending      = !!(flags & DRM_MODE_PAGE_FLIP_EVENT);
   return true;
}

/* Where a core may draw its next picture. NULL: it must use its own memory.
 * This memory is not cached, so a core that reads its picture back gets none. */
static uint8_t *bird_plane_draw(struct bird_plane *p, uint32_t width, uint32_t height,
      size_t *pitch)
{
   int image;
   if (width < BIRD_PLANE_MIN || height < BIRD_PLANE_MIN || !bird_plane_fit(p, width, height))
      return NULL;
   if ((image = bird_plane_free_image(p)) < 0)
   {
      bird_plane_wait(p, true);
      image = bird_plane_free_image(p);
   }
   *pitch = p->game[image].pitch;
   return p->game[image].map;
}

/* Show a picture. NULL repeats the last one. False: this one was not shown,
 * because the last is still on its way and the caller must not wait. */
static bool bird_plane_present(struct bird_plane *p, const void *pixels,
      uint32_t width, uint32_t height, size_t pitch, const struct bird_shape *shape, bool block)
{
   int image = -1, last = p->pending ? p->queued : p->front;
   unsigned i;
   uint32_t row;

   for (i = 0; pixels && i < p->count; i++)
      if (pixels == p->game[i].map)
         image = (int)i;
   if (image >= 0 && image != last)
      p->direct++;
   if (!pixels)
      image = last;
   if (!bird_plane_wait(p, block))
      return false;
   if (image < 0)
   {
      const uint8_t *from = (const uint8_t*)pixels;
      uint32_t bytes      = width * bird_plane_bytes(p->format);
      uint8_t *to;
      if (!pixels || !bird_plane_fit(p, width, height))
         return false;
      image = bird_plane_free_image(p);
      to    = p->game[image].map;
      for (row = 0; row < height; row++, from += pitch, to += p->game[image].pitch)
         memcpy(to, from, bytes);
      p->copied += (uint64_t)bytes * height;
   }
   else if (image == p->front)
   {
      p->repeated++;
      /* A repeat may come with the size of a picture that never came. */
      if (shape->src_x + shape->src_w > p->game[image].width ||
          shape->src_y + shape->src_h > p->game[image].height)
         shape = &p->shape;
   }
   if (!bird_plane_send(p, image, shape, DRM_MODE_PAGE_FLIP_EVENT | DRM_MODE_ATOMIC_NONBLOCK))
      return false;
   if (p->count < 3 && block)
      bird_plane_wait(p, true);
   return true;
}

/* A full screen for the menu to draw, in RGBA4444. Shown with the next
 * picture, so follow it with bird_plane_menu(p, true). */
static uint16_t *bird_plane_menu_page(struct bird_plane *p, size_t *pitch)
{
   int next = p->menu_front == 0 ? 1 : 0;
   bird_plane_wait(p, true);
   if (!p->menu[next].handle &&
       !bird_image_new(p->fd, &p->menu[next], p->screen_w, p->screen_h, DRM_FORMAT_RGBA4444))
      return NULL;
   p->menu_next = next;
   *pitch       = p->menu[next].pitch;
   return (uint16_t*)p->menu[next].map;
}

static void bird_plane_menu(struct bird_plane *p, bool on)
{
   if (!on && p->menu_front < 0 && !p->menu_changed)
      return;
   if (!on)
      p->menu_next = -1;
   p->menu_changed = true;
}

/* The strip messages are drawn on. The panel shows it from the next picture
 * on, and every later message is only a write to memory. */
static uint16_t *bird_plane_text(struct bird_plane *p, int32_t y, uint32_t height, size_t *pitch)
{
   if (!p->text.handle)
   {
      if (!bird_image_new(p->fd, &p->text, p->screen_w, height, DRM_FORMAT_RGBA4444))
         return NULL;
      p->text_y = y;
   }
   p->text_wanted = true;
   *pitch         = p->text.pitch;
   return (uint16_t*)p->text.map;
}

/* Take the panel over with a black picture under the launcher's page, so the
 * address is in place before anything uncovers it. False leaves the screen as
 * it was, for the ordinary driver to use. */
static bool bird_plane_open(struct bird_plane *p, int fd, uint32_t crtc, uint32_t connector,
      const drmModeModeInfo *mode, bool new_mode, uint32_t format, unsigned images,
      uint32_t width, uint32_t height, const struct bird_shape *shape)
{
   unsigned i;
   bool ok;

   memset(p, 0, sizeof(*p));
   p->fd         = fd;
   p->crtc       = crtc;
   p->connector  = connector;
   p->format     = format;
   p->count      = images < 3 ? 2 : 3;
   p->screen_w   = mode->hdisplay;
   p->screen_h   = mode->vdisplay;
   p->front      = p->queued = p->menu_front = p->menu_next = -1;
   if (mode->clock)
      p->period_us = (uint64_t)mode->htotal * mode->vtotal * 1000 / mode->clock;
   if (drmSetClientCap(fd, DRM_CLIENT_CAP_UNIVERSAL_PLANES, 1) ||
       drmSetClientCap(fd, DRM_CLIENT_CAP_ATOMIC, 1) ||
       !bird_plane_find(p) || !bird_plane_fit(p, width, height))
      goto fail;
   if (!bird_plane_send(p, 0, shape, DRM_MODE_ATOMIC_TEST_ONLY))
      goto fail;
   if (new_mode)
   {
      /* The panel's own record for this console's refresh, by the same call
       * the ordinary driver uses. The launcher's page stays up. */
      drmModeCrtc *now = drmModeGetCrtc(fd, crtc);
      ok = now && !drmModeSetCrtc(fd, crtc, now->buffer_id, 0, 0, &p->connector, 1,
            (drmModeModeInfo*)mode);
      drmModeFreeCrtc(now);
      if (!ok)
         goto fail;
   }
   if (!bird_plane_send(p, 0, shape, DRM_MODE_PAGE_FLIP_EVENT | DRM_MODE_ATOMIC_NONBLOCK))
      goto fail;
   p->covered = true;
   return true;
fail:
   for (i = 0; i < p->count; i++)
      bird_image_free(fd, &p->game[i]);
   drmSetClientCap(fd, DRM_CLIENT_CAP_ATOMIC, 0);
   drmSetClientCap(fd, DRM_CLIENT_CAP_UNIVERSAL_PLANES, 0);
   return false;
}

/* Call once the page that follows is on the primary plane, above the game. */
static void bird_plane_close(struct bird_plane *p)
{
   drmModeAtomicReq *req;
   unsigned i;

   bird_plane_wait(p, true);
   if ((req = drmModeAtomicAlloc()))
   {
      bird_plane_off(p, req, BIRD_PLANE_GAME);
      if (p->text_on)
         bird_plane_off(p, req, BIRD_PLANE_TEXT);
      drmModeAtomicCommit(p->fd, req, 0, NULL);
      drmModeAtomicFree(req);
   }
   for (i = 0; i < BIRD_PLANE_IMAGES; i++)
   {
      bird_image_free(p->fd, &p->game[i]);
      bird_image_free(p->fd, &p->old[i]);
   }
   bird_image_free(p->fd, &p->menu[0]);
   bird_image_free(p->fd, &p->menu[1]);
   bird_image_free(p->fd, &p->text);
}
