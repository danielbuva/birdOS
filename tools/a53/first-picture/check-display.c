/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#define DRM_MODE_CONNECTOR_DSI 16
#define GBM_FORMAT_XRGB8888 0x34325258
#define DRM_MODE_PAGE_FLIP_EVENT 1
#define RARCH_DBG(...) ((void)0)
#define RARCH_LOG(...) ((void)0)
typedef struct {
    unsigned clock, flags, hdisplay, hsync_start, hsync_end, htotal, hskew;
    unsigned vdisplay, vsync_start, vsync_end, vtotal, vscan;
} drmModeModeInfo;
typedef struct {
    unsigned width, height, crtc_id, buffer_id, x, y;
    bool mode_valid;
    drmModeModeInfo mode;
} drmModeCrtc;
typedef struct {
    unsigned width, height, pixel_format, handles[4];
} drmModeFB2;
typedef struct {
    unsigned encoder_id, connector_id, connector_type;
} drmModeConnector;
struct drm_fb { unsigned fb_id; };
struct gbm_bo { unsigned id, held; struct drm_fb *fb; };
typedef struct {
    struct gbm_bo *bo, *next_bo;
    void *gbm_surface;
    bool bird_keep_mode, waiting_for_flip;
} gfx_ctx_drm_data_t;

static unsigned g_crtc_id = 22, g_connector_id = 2;
static int g_drm_fd = 5;
static drmModeCrtc original, *g_orig_crtc = &original;
static drmModeModeInfo desired, *g_drm_mode = &desired;
static drmModeConnector panel, *g_drm_connector = &panel;
static drmModeFB2 buffer;
static struct gbm_bo *next;
static bool switch_mode, no_buffer, no_fb;
static bool *event;
static int reject, busy, pages, commits, release_count;
static int refs[16], free_count;
bool bird_dsi_alone;
static drmModeFB2 *drmModeGetFB2(int fd, unsigned n)
{
    assert(fd == g_drm_fd && n == original.buffer_id);
    return no_buffer ? NULL : &buffer;
}
static void drmCloseBufferHandle(int fd, unsigned gem)
{
    assert(fd == g_drm_fd && gem < 16 && gem);
    ++refs[gem];
}
static void drmModeFreeFB2(drmModeFB2 *p)
{
    assert(p == &buffer);
    ++free_count;
}
static struct gbm_bo *gbm_surface_lock_front_buffer(void *s)
{
    (void)s;
    if (next)
        assert(next->held++ == 0);
    return next;
}
static void gbm_surface_release_buffer(void *s, struct gbm_bo *bo)
{
    (void)s;
    assert(bo && bo->held-- == 1);
    ++release_count;
}
static struct drm_fb *gbm_bo_get_user_data(struct gbm_bo *bo) { return bo->fb; }
static struct drm_fb *drm_fb_get_from_bo(struct gbm_bo *bo)
{
    static struct drm_fb x;
    if (no_fb)
        return NULL;
    x.fb_id = bo->id;
    return &x;
}
static int drmModePageFlip(int fd, unsigned id, unsigned fb, int flags, bool *complete)
{
    assert(fd == g_drm_fd && id == g_crtc_id && fb == next->id && flags == DRM_MODE_PAGE_FLIP_EVENT);
    ++pages;
    if (reject)
        return -EINVAL;
    event = complete;
    return 0;
}
static int drmModeSetCrtc(int fd, unsigned id, unsigned fb, int x, int y,
                         unsigned *out, int n, drmModeModeInfo *mode)
{
    assert(fd == g_drm_fd && id == g_crtc_id && fb == next->id && !x && !y);
    assert(*out == g_connector_id && n == 1 && mode == g_drm_mode);
    ++commits;
    return busy ? -EACCES : 0;
}
static bool drm_wait_flip(int timeout)
{
    assert(event && *event);
    if (!timeout)
        return false;
    *event = false;
    event = NULL;
    return true;
}

#include "display.inc"

static void formats(void)
{
    desired = (drmModeModeInfo){ .clock = 25175, .flags = 1, .hdisplay = 640,
        .hsync_start = 656, .hsync_end = 752, .htotal = 800, .vdisplay = 480,
        .vsync_start = 490, .vsync_end = 492, .vtotal = 525 };
    original = (drmModeCrtc){ .width = 640, .height = 480, .crtc_id = 22,
        .buffer_id = 18, .mode_valid = 1, .mode = desired };
    panel = (drmModeConnector){ .encoder_id = 1, .connector_id = 2,
        .connector_type = DRM_MODE_CONNECTOR_DSI };
    buffer = (drmModeFB2){ .width = 640, .height = 480,
        .pixel_format = GBM_FORMAT_XRGB8888, .handles = {3, 3, 0, 7} };
    assert(!bird_same_mode(NULL, &desired));
    assert(!bird_same_mode(&original, NULL));
    assert(bird_same_mode(&original, &desired));
#define CHANGE(member) do { original.member++; assert(!bird_same_mode(&original, &desired)); original.member--; } while (0)
    CHANGE(width); CHANGE(height); CHANGE(x); CHANGE(y); CHANGE(crtc_id);
    CHANGE(mode.clock); CHANGE(mode.flags); CHANGE(mode.hdisplay); CHANGE(mode.hsync_start);
    CHANGE(mode.hsync_end); CHANGE(mode.htotal); CHANGE(mode.hskew); CHANGE(mode.vdisplay);
    CHANGE(mode.vsync_start); CHANGE(mode.vsync_end); CHANGE(mode.vtotal); CHANGE(mode.vscan);
    original.mode_valid = false;
    assert(!bird_same_mode(&original, &desired));
    original.mode_valid = true;
    original.buffer_id = 0;
    assert(!bird_same_mode(&original, &desired));
    original.buffer_id = 18;
    assert(!bird_menu_buffer());
    bird_dsi_alone = true;
    panel.connector_type = 11;
    assert(!bird_menu_buffer());
    panel.connector_type = DRM_MODE_CONNECTOR_DSI;
    no_buffer = true;
    assert(!bird_menu_buffer());
    no_buffer = false;
    assert(bird_menu_buffer());
    buffer.pixel_format++;
    assert(!bird_menu_buffer());
    assert(refs[3] == 2 && refs[7] == 2 && free_count == 2);
}
static bool queue(gfx_ctx_drm_data_t *drm)
{
    return gfx_ctx_drm_queue_flip(drm, gbm_surface_lock_front_buffer(drm->gbm_surface));
}
static void flip(int refuse, int owned_elsewhere)
{
    gfx_ctx_drm_data_t d = { .bird_keep_mode = true };
    struct gbm_bo a = { .id = 11 }, b = { .id = 12 };
    reject = refuse; busy = owned_elsewhere; pages = commits = release_count = 0;
    next = NULL;
    assert(!queue(&d));
    next = &a;
    no_fb = true;
    assert(!queue(&d));
    assert(!a.held && d.bo == NULL && d.next_bo == NULL && pages == 0 && commits == 0);
    no_fb = false;
    d.waiting_for_flip = queue(&d);
    assert(pages == 1 && commits == refuse);
    if (busy) {
        assert(!a.held && !d.waiting_for_flip && !d.bo && !d.next_bo && release_count == 2);
        busy = reject = 0;
        d.waiting_for_flip = queue(&d);
    }
    if (d.waiting_for_flip) {
        assert(gfx_ctx_drm_wait_flip(&d, false));
        assert(d.bo == NULL && d.next_bo == &a);
        assert(!gfx_ctx_drm_wait_flip(&d, true));
    }
    assert(!d.bird_keep_mode && d.bo == &a && !d.next_bo && a.held == 1);
    next = &b;
    reject = 1;
    int n = commits;
    assert(!queue(&d));
    assert(commits == n && !b.held && a.held == 1);
    reject = 0;
    d.waiting_for_flip = queue(&d);
    assert(d.waiting_for_flip && b.held == 1 && a.held == 1);
    assert(!gfx_ctx_drm_wait_flip(&d, true));
    assert(!a.held && b.held && d.bo == &b && !d.next_bo);
    gbm_surface_release_buffer(NULL, d.bo);
}
int main(void)
{
    formats();
    flip(0,0);
    flip(1,0);
    flip(1,1);
    puts("display modes and buffer ownership passed");
    return 0;
}
