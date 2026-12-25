// SPDX-License-Identifier: GPL-3.0-or-later
/* Finds a free plane of the display engine above the game: for a frame, the
 * performance display and the in-game menu, in RetroArch and in bird-kiosk. */
#ifndef BIRD_PLANE_FIND_H
#define BIRD_PLANE_FIND_H
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <drm_fourcc.h>
#include <xf86drm.h>
#include <xf86drmMode.h>

static uint64_t bird_frame_property(int fd, uint32_t plane, const char *name, uint64_t without)
{
   drmModeObjectProperties *all = drmModeObjectGetProperties(fd, plane, DRM_MODE_OBJECT_PLANE);
   uint32_t i;
   for (i = 0; all && i < all->count_props; i++)
   {
      drmModePropertyRes *one = drmModeGetProperty(fd, all->props[i]);
      if (one && !strcmp(one->name, name))
         without = all->prop_values[i];
      drmModeFreeProperty(one);
   }
   drmModeFreeObjectProperties(all);
   return without;
}

/* The highest free plane above the one RetroArch draws on, for this kind of pixels. */
static uint32_t bird_frame_find(int fd, uint32_t crtc, uint32_t format)
{
   drmModeRes *res;
   drmModePlaneRes *planes;
   uint32_t found = 0, i, j;
   uint64_t height = 0, primary = 0;
   int index = -1, n;
   drmSetClientCap(fd, DRM_CLIENT_CAP_UNIVERSAL_PLANES, 1);
   res    = drmModeGetResources(fd);
   planes = drmModeGetPlaneResources(fd);
   for (n = 0; res && n < res->count_crtcs; n++)
      if (res->crtcs[n] == crtc)
         index = n;
   for (i = 0; index >= 0 && planes && i < planes->count_planes; i++)
   {
      drmModePlane *plane = drmModeGetPlane(fd, planes->planes[i]);
      uint64_t type, zpos;
      bool shows = false;
      if (!plane)
         continue;
      for (j = 0; j < plane->count_formats; j++)
         shows |= plane->formats[j] == format;
      type = bird_frame_property(fd, plane->plane_id, "type", DRM_PLANE_TYPE_OVERLAY);
      zpos = bird_frame_property(fd, plane->plane_id, "zpos", 0);
      if (type == DRM_PLANE_TYPE_PRIMARY && (plane->possible_crtcs & (1u << index)))
         primary = zpos;
      else if (type == DRM_PLANE_TYPE_OVERLAY && shows && !plane->fb_id && zpos > height &&
               (plane->possible_crtcs & (1u << index)))
      {
         height = zpos;
         found  = plane->plane_id;
      }
      drmModeFreePlane(plane);
   }
   drmModeFreePlaneResources(planes);
   drmModeFreeResources(res);
   return height > primary ? found : 0;
}
#endif
