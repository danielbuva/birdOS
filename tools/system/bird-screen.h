/* SPDX-License-Identifier: GPL-2.0-or-later
 * The picture that is on the screen right now, for a process beside the game.
 *
 * Every game on birdOS ends as one full-screen picture on a primary plane,
 * RetroArch's directly and the others' through the kiosk. Linux lets root look
 * at it and lend its memory out. Nothing is copied and the game isn't asked.
 * Bezels lie on another plane and are not in it (docs/CLIPS.md). */
#ifndef BIRD_SCREEN_H
#define BIRD_SCREEN_H
#include <drm/drm.h>
#include <drm/drm_fourcc.h>
#include <drm/drm_mode.h>
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

#ifndef SCREEN_CARD
#define SCREEN_CARD "/dev/dri/card1"
#endif

struct screen {
    int card;
    int count;               /* primary planes: the panel's and a TV's */
    uint32_t plane[4], was[4]; /* and what each showed when we came */
    int at;                  /* the one with the game, -1 before it is there */
    uint32_t pipe;
};

struct screen_picture {
    uint32_t fb;             /* only to tell one picture from the next */
    uint32_t width, height, stride, offset, format;
    int memory;              /* a dma-buf, the caller closes it */
};

static int screen_ask(int fd, unsigned long what, void *with)
{
    int r;
    do
        r = ioctl(fd, what, with);
    while (r < 0 && errno == EINTR);
    return r;
}

static uint32_t screen_type(int card, uint32_t plane)
{
    uint32_t ids[64], type = ~0u;
    uint64_t values[64];
    struct drm_mode_obj_get_properties p = {
        .props_ptr = (uintptr_t)ids, .prop_values_ptr = (uintptr_t)values, .count_props = 64,
        .obj_id = plane, .obj_type = DRM_MODE_OBJECT_PLANE };
    if (screen_ask(card, DRM_IOCTL_MODE_OBJ_GETPROPERTIES, &p))
        return type;
    for (uint32_t i = 0; i < p.count_props && i < 64; i++) {
        struct drm_mode_get_property name = { .prop_id = ids[i] };
        if (!screen_ask(card, DRM_IOCTL_MODE_GETPROPERTY, &name) && !strcmp(name.name, "type"))
            return values[i];
    }
    return type;
}

/* The first program to open the display owns it. That has to be the game, so
 * give it back at once. */
static bool screen_open(struct screen *s)
{
    uint32_t planes[32];
    struct drm_mode_get_plane_res all = { .plane_id_ptr = (uintptr_t)planes, .count_planes = 32 };
    struct drm_set_client_cap cap = { DRM_CLIENT_CAP_UNIVERSAL_PLANES, 1 };

    memset(s, 0, sizeof(*s));
    s->at = -1;
    s->card = open(SCREEN_CARD, O_RDWR | O_CLOEXEC);
    if (s->card < 0)
        return false;
    ioctl(s->card, DRM_IOCTL_DROP_MASTER, 0);
    if (screen_ask(s->card, DRM_IOCTL_SET_CLIENT_CAP, &cap) ||
        screen_ask(s->card, DRM_IOCTL_MODE_GETPLANERESOURCES, &all))
        goto fail;
    for (uint32_t i = 0; i < all.count_planes && i < 32 && s->count < 4; i++) {
        struct drm_mode_get_plane p = { .plane_id = planes[i] };
        if (screen_type(s->card, planes[i]) != 1 /* DRM_PLANE_TYPE_PRIMARY */ ||
            screen_ask(s->card, DRM_IOCTL_MODE_GETPLANE, &p))
            continue;
        s->plane[s->count] = planes[i];
        s->was[s->count++] = p.fb_id;
    }
    if (s->count)
        return true;
fail:
    close(s->card);
    s->card = -1;
    return false;
}

/* Which picture is up. 0: none, or still the one from before the game. */
static inline uint32_t screen_now(struct screen *s)
{
    for (int n = 0; n < s->count; n++) {
        int i = s->at < 0 ? n : (s->at + n) % s->count;
        struct drm_mode_get_plane p = { .plane_id = s->plane[i] };
        if (screen_ask(s->card, DRM_IOCTL_MODE_GETPLANE, &p) || !p.crtc_id || !p.fb_id ||
            p.fb_id == s->was[i])
            continue;
        if (i != s->at) {
            uint32_t ids[8];
            struct drm_mode_card_res r = { .crtc_id_ptr = (uintptr_t)ids, .count_crtcs = 8 };
            if (screen_ask(s->card, DRM_IOCTL_MODE_GETRESOURCES, &r))
                return 0;
            for (uint32_t c = 0; c < r.count_crtcs && c < 8; c++)
                if (ids[c] == p.crtc_id)
                    s->pipe = c;
            s->at = i;
        }
        return p.fb_id;
    }
    s->at = -1;
    return 0;
}

/* Sleeps until the next refresh and says when it was, in ns of the monotonic
 * clock. 0 while the screen is off. */
static inline int64_t screen_refresh(struct screen *s)
{
    union drm_wait_vblank v = { .request = { .sequence = 1,
        .type = _DRM_VBLANK_RELATIVE | (s->pipe << _DRM_VBLANK_HIGH_CRTC_SHIFT) } };
    if (screen_ask(s->card, DRM_IOCTL_WAIT_VBLANK, &v))
        return 0;
    return v.reply.tval_sec * 1000000000LL + v.reply.tval_usec * 1000LL;
}

/* Its memory and shape. The memory stays valid until the caller closes it,
 * whatever the game does. */
static inline bool screen_picture(struct screen *s, uint32_t fb, struct screen_picture *out)
{
    struct drm_mode_fb_cmd2 f = { .fb_id = fb };
    struct drm_prime_handle share = { .fd = -1, .flags = DRM_CLOEXEC };
    bool ok;
    if (screen_ask(s->card, DRM_IOCTL_MODE_GETFB2, &f) || !f.handles[0])
        return false;
    share.handle = f.handles[0];
    ok = !screen_ask(s->card, DRM_IOCTL_PRIME_HANDLE_TO_FD, &share);
    for (int i = 0; i < 4; i++) {
        struct drm_gem_close drop = { .handle = f.handles[i] };
        if (drop.handle && !(i && f.handles[i] == f.handles[0]))
            screen_ask(s->card, DRM_IOCTL_GEM_CLOSE, &drop);
    }
    if (ok && ((f.flags & DRM_MODE_FB_MODIFIERS) && f.modifier[0] != DRM_FORMAT_MOD_LINEAR)) {
        close(share.fd);
        return false;
    }
    *out = (struct screen_picture){ fb, f.width, f.height, f.pitches[0], f.offsets[0],
                                    f.pixel_format, share.fd };
    return ok;
}
#endif
