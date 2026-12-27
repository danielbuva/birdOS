/* SPDX-License-Identifier: GPL-2.0-or-later */
/* What bird-leave.patch does with a picture that the kernel refuses, for a RetroArch from
 * before it (builds up to 23): the picture goes back to where it came from. Without that
 * the fourth one ends RetroArch in the middle of its save, once the menu has the display.
 *
 *     $CC -O2 -shared -fPIC -o refused-flip.so refused-flip.c -ldl
 *
 * Preloaded into RetroArch by the lab, never part of a build. How many it gave back is
 * said at the end, on stderr. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>

static void *surface, *picture;
static unsigned refused;

void *gbm_surface_lock_front_buffer(void *from)
{
    static void *(*next)(void *);
    if (!next)
        next = dlsym(RTLD_NEXT, "gbm_surface_lock_front_buffer");
    surface = from;
    return picture = next(from);
}

int drmModePageFlip(int fd, uint32_t crtc, uint32_t fb, uint32_t flags, void *data)
{
    static int (*next)(int, uint32_t, uint32_t, uint32_t, void *);
    static void (*give_back)(void *, void *);
    if (!next) {
        next = dlsym(RTLD_NEXT, "drmModePageFlip");
        give_back = dlsym(RTLD_DEFAULT, "gbm_surface_release_buffer");
    }
    int result = next(fd, crtc, fb, flags, data);
    if (result && picture && give_back) {
        give_back(surface, picture);
        picture = NULL;
        refused++;
    }
    return result;
}

__attribute__((destructor)) static void say(void)
{
    if (refused)
        fprintf(stderr, "Bird lab: %u refused pictures given back\n", refused);
}
