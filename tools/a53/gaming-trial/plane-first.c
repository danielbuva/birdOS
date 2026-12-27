// SPDX-License-Identifier: GPL-2.0-or-later
/* Lab only: how a display plane appears above a game, chosen while the game runs. For the flash
 * when the in-game menu opens.
 *
 *   cc -O2 -shared -fPIC -o plane-first.so plane-first.c -ldl
 *   LD_PRELOAD=/path/plane-first.so retroarch ...
 *   echo 1 >/run/bird/plane-first
 *
 * 0 or no file: as RetroArch asks. 1: see-through first, solid one refresh later (what
 * bird-menu-plane.h does). 2: the same, and it is put up in the gap between two pictures.
 * 3: put up in that gap, solid at once.
 * Each time it writes a line to /run/bird/plane-first.log: the way, when it was asked, how far into the
 * refresh the calls began and ended, in microseconds. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <xf86drm.h>
#include <xf86drmMode.h>

typedef int set_plane(int, uint32_t, uint32_t, uint32_t, uint32_t, int32_t, int32_t, uint32_t, uint32_t,
                      uint32_t, uint32_t, uint32_t, uint32_t);

static uint32_t up; /* the plane that is on */

static int64_t now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (int64_t)t.tv_sec * 1000000 + t.tv_nsec / 1000;
}

/* The start of the running refresh, or the next one's when it waits for it. */
static int64_t refresh(int fd, int wait)
{
    drmVBlank v = { .request = { .type = DRM_VBLANK_RELATIVE, .sequence = (unsigned)wait } };
    return drmWaitVBlank(fd, &v) ? 0 : (int64_t)v.reply.tval_sec * 1000000 + v.reply.tval_usec;
}

static int solid(int fd, uint32_t plane, int yes)
{
    static uint32_t id;
    drmModeObjectProperties *all = id ? NULL : drmModeObjectGetProperties(fd, plane, DRM_MODE_OBJECT_PLANE);
    for (uint32_t i = 0; all && !id && i < all->count_props; i++) {
        drmModePropertyRes *one = drmModeGetProperty(fd, all->props[i]);
        if (one && !strcmp(one->name, "alpha"))
            id = one->prop_id;
        drmModeFreeProperty(one);
    }
    drmModeFreeObjectProperties(all);
    return id ? drmModeObjectSetProperty(fd, plane, DRM_MODE_OBJECT_PLANE, id, yes ? 0xffff : 0) : -1;
}

int drmModeSetPlane(int fd, uint32_t plane, uint32_t crtc, uint32_t fb, uint32_t flags,
                    int32_t x, int32_t y, uint32_t w, uint32_t h, uint32_t sx, uint32_t sy, uint32_t sw, uint32_t sh)
{
    static set_plane *real;
    char way = '0', line[160];
    int file, result, before = 0, after = 0, appears = fb && up != plane;
    int64_t asked = now(), first, began, ended;
    if (!real)
        real = (set_plane *)dlsym(RTLD_NEXT, "drmModeSetPlane");
    if (!fb && up == plane)
        up = 0;
    if (!appears)
        return real(fd, plane, crtc, fb, flags, x, y, w, h, sx, sy, sw, sh);
    if ((file = open("/run/bird/plane-first", O_RDONLY | O_CLOEXEC)) >= 0) {
        if (read(file, &way, 1) != 1)
            way = '0';
        close(file);
    }
    if (way == '1' || way == '2')
        before = solid(fd, plane, 0);
    first = refresh(fd, way == '2' || way == '3');
    began = now();
    result = real(fd, plane, crtc, fb, flags, x, y, w, h, sx, sy, sw, sh);
    ended = now();
    if (way == '1' || way == '2')
        after = solid(fd, plane, 1);
    if (!result)
        up = plane;
    if ((file = open("/run/bird/plane-first.log", O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0644)) >= 0) {
        int n = snprintf(line, sizeof(line), "%c plane %u %ux%u+%d+%d asked %lld into-refresh %lld took %lld solid-after %lld %d %d %d\n",
                         way, plane, w, h, x, y, (long long)asked, (long long)(began - first), (long long)(ended - began),
                         (long long)(now() - ended), result, before, after);
        if (write(file, line, (size_t)n) != n)
            after = -1;
        close(file);
    }
    return result;
}
