#!/usr/bin/env python3
"""Games on the display engine's own plane (docs/PLANE_DISPLAY.md).

1. h700-plane.patch: its filter functions are built from the patch text and
   write a register map. A model of the DE33 scaler reads that map, so every
   size from 8 to 720 pixels is checked against what the GPU would show.
2. bird-plane.h: check-plane.c runs it on a pretend display and compares every
   pixel of the panel, the updates sent and the bytes copied.
3. bird-plane.patch: what it falls back for, and that neither patch is in the
   build yet.
"""
import re
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
SYSTEM = ROOT/"tools/system"
kernel_patch = (SYSTEM/"h700-plane.patch").read_text()
driver_patch = (SYSTEM/"bird-plane.patch").read_text()


def files(patch):
    return {l[6:] for l in patch.splitlines() if l.startswith("+++ b/")}


def after(patch, name):
    """The lines of one file as they are after the patch."""
    part, = [p for p in patch.split("diff --git ") if p.startswith(f"a/{name} ")]
    body = part[part.index("\n@@"):].splitlines()
    return [l[1:] for l in body if l[:1] in " +"]


# An experiment until B has compared it: no build may pick it up by accident.
for script in ("apps.sh", "armhf.sh", "kernel.sh", "compose.sh"):
    text = (SYSTEM/script).read_text()
    # The existing plane-finder header does not select the experiment.
    assert "bird-plane.patch" not in text, script
    # The video decoder's film formats sit on the plane patch: only its switch, which is
    # off (test-video-decoder.py), may apply it.
    text = re.sub(r'^if \[ "\$video_decoder" = 1 \]; then\n.*?^fi\n', "", text, flags=re.M | re.S)
    assert "h700-plane.patch" not in text, script

sun4i = "drivers/gpu/drm/sun4i/"
assert files(kernel_patch) == {sun4i + n for n in (
    "sun50i_planes.c", "sun8i_mixer.h", "sun8i_ui_layer.c", "sun8i_vi_layer.c",
    "sun8i_vi_scaler.c", "sun8i_vi_scaler.h")}
assert ".scaler_mask    = BIT(0)," in "\n".join(after(kernel_patch, sun4i + "sun50i_planes.c"))
scaler = after(kernel_patch, sun4i + "sun8i_vi_scaler.c")
for line in ("hscale = h.step;", "vscale = v.step;", "hphase += h.phase;", "vphase += v.phase;",
             "(point || (dst_w >= src_w && dst_h >= src_h))) {",
             "sun8i_vi_scaler_set_pixel_coeff(layer->regs, base, &h, &v);"):
    assert any(l.strip() == line for l in scaler), line
start = scaler.index("struct sun8i_pixel_axis {")
end = next(i for i, l in enumerate(scaler) if l.startswith("void sun8i_vi_scaler_enable("))
functions = "\n".join(scaler[start:end])

# The ordinary driver must take whatever the planes cannot show.
assert files(driver_patch) == {"Makefile.common", "gfx/drivers/bird_plane.c",
                               "gfx/drivers_context/drm_ctx.c", "gfx/video_driver.c",
                               "gfx/video_driver.h"}
driver = "\n".join(after(driver_patch, "gfx/drivers/bird_plane.c"))
suits = driver[driver.index("bool bird_plane_suits(void)"):]
suits = suits[:suits.index("\n}")]
for reason in ("video_driver_is_hw_context()", "retroarch_get_rotation()", "screen_orientation",
               "video_shader_enable", "input_overlay_enable", "video_black_frame_insertion"):
    assert reason in suits, reason
assert "bird_plane_alone(g_drm_fd)" in driver and "RETRO_MEMORY_ACCESS_READ" in driver
hook = "\n".join(after(driver_patch, "gfx/video_driver.c"))
assert "bird_plane_suits() ? video_bird_plane.init(" in hook
assert "video_st->current_video     = &video_gl3;" in hook

SCALER = r"""
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint32_t u32;
typedef uint64_t u64;
#define div_u64(a, b) ((u64)(a) / (u32)(b))
#define BIT(n) (1u << (n))
#define SUN8I_VI_SCALER_SCALE_FRAC 20
#define SUN8I_VI_SCALER_PHASE_FRAC 20
#define SUN8I_VI_SCALER_COEFF_COUNT 32
#define SUN8I_VI_SCALER_SIZE(w, h) (((h) - 1) << 16 | ((w) - 1))
#define SUN8I_SCALER_VSU_CTRL(base) ((base) + 0x0)
#define SUN8I_SCALER_VSU_OUTSIZE(base) ((base) + 0x40)
#define SUN8I_SCALER_VSU_YHCOEFF0(base, i) ((base) + 0x200 + 0x4 * (i))
#define SUN8I_SCALER_VSU_YHCOEFF1(base, i) ((base) + 0x300 + 0x4 * (i))
#define SUN8I_SCALER_VSU_YVCOEFF(base, i) ((base) + 0x400 + 0x4 * (i))
#define SUN8I_SCALER_VSU_CHCOEFF0(base, i) ((base) + 0x600 + 0x4 * (i))
#define SUN8I_SCALER_VSU_CHCOEFF1(base, i) ((base) + 0x700 + 0x4 * (i))
#define SUN8I_SCALER_VSU_CVCOEFF(base, i) ((base) + 0x800 + 0x4 * (i))
#define SUN8I_SCALER_VSU_CTRL_EN BIT(0)
struct regmap { u32 v[0x240]; };
struct sun8i_layer { struct regmap *regs; u32 scaler_key[8]; bool scaler_held; };
static void regmap_write(struct regmap *m, u32 at, u32 v) { m->v[at / 4] = v; }
static void regmap_read(struct regmap *m, u32 at, u32 *v) { *v = m->v[at / 4]; }

FUNCTIONS

#define CHECK(c) do { if (!(c)) { fprintf(stderr, "line %d: %s (%u to %u)\n", __LINE__, #c, src, dst); exit(1); } } while (0)

/* The hardware: a position with 20 fraction bits, of which the lowest is not
 * wired. Its top five fraction bits pick a set of signed weights in 64ths. */
struct at { u32 pixel, own, next; };
static struct at across(const struct regmap *m, const struct sun8i_pixel_axis *a, u32 x)
{
    u64 pos = (u64)(a->phase & ~1u) + (u64)x * (a->step & ~1u);
    u32 i = pos >> 15 & 31, left = m->v[0x200 / 4 + i], right = m->v[0x300 / 4 + i];
    struct at r = { pos >> 20, left >> 24, right & 255 };
    if (left & 0xffffff || right >> 8 || m->v[0x600 / 4 + i] != left || m->v[0x700 / 4 + i] != right) exit(2);
    return r;
}
static struct at down(const struct regmap *m, const struct sun8i_pixel_axis *a, u32 y)
{
    u64 pos = (u64)(a->phase & ~1u) + (u64)y * (a->step & ~1u);
    u32 i = pos >> 15 & 31, c = m->v[0x400 / 4 + i];
    struct at r = { pos >> 20, c >> 8 & 255, c >> 16 & 255 };
    if (c & 0xff0000ff || m->v[0x800 / 4 + i] != c) exit(2);
    return r;
}

int main(void)
{
    static struct regmap map;
    double worst = 0, widest = 0;
    u32 src, dst, x, other = 0;
    for (src = 8; src <= 720; src++)
        for (dst = src; dst <= 720; dst++) {
            struct sun8i_pixel_axis p, b;
            double width[721] = {0};
            sun8i_pixel_axis_init(&p, src, dst, true);
            sun8i_vi_scaler_set_pixel_coeff(&map, 0, &p, &p);
            for (x = 0; x < dst; x++) {
                struct at h = across(&map, &p, x), v = down(&map, &p, x);
                u32 centre = (2 * x + 1) * src, want = centre / (2 * dst);
                CHECK(h.own == 64 && !h.next && v.own == 64 && !v.next && v.pixel == h.pixel);
                /* GL_NEAREST. A centre on an edge, or nearer to it than the step's
                 * 19 bits can tell after this many pixels, may take either side. */
                if (h.pixel != want) {
                    double edge = (double)(centre % (2 * dst)) / (2 * dst);
                    if (edge > 0.5) edge = 1 - edge;
                    CHECK(abs((int)h.pixel - (int)want) == 1 && edge <= (x + 2) / 1048576.0);
                    CHECK(!edge || src < 128);          /* no game is that small */
                    other++;
                }
                if (dst % src == 0)
                    CHECK(h.pixel == x / (dst / src));
            }
            /* One of the 32 positions is a 32nd of a source pixel, so the blend is
             * only as fine as the scale is small. Games start at 128 pixels. */
            if (src < 128) continue;
            sun8i_pixel_axis_init(&b, src, dst, false);
            sun8i_vi_scaler_set_pixel_coeff(&map, 0, &b, &b);
            CHECK(b.point == (dst % src == 0));
            for (x = 0; x < dst; x++) {
                struct at h = across(&map, &b, x), v = down(&map, &b, x);
                /* The share of screen pixel x that lies on the first source pixel. */
                double from = (double)x * src / dst, to = from + (double)src / dst;
                u32 first = x * src / dst;
                double own = to <= first + 1 ? 1 : (first + 1 - from) * dst / src, off;
                CHECK(h.own + h.next == 64 && h.pixel == v.pixel && h.own == v.own);
                width[h.pixel] += h.own / 64.0;
                width[h.pixel + 1] += h.next / 64.0;
                CHECK(abs((int)h.pixel - (int)first) <= 1);
                off = h.pixel == first ? h.own / 64.0 - own : h.pixel < first ? h.next / 64.0 - own
                                                                             : 1 - h.own / 64.0 - (1 - own);
                if (h.pixel > first) off = own;         /* none of it was drawn */
                if (off < 0) off = -off;
                /* Half a filter position, and the rounding to 64ths. */
                CHECK(b.point || off <= dst / 64.0 / src + 1 / 64.0);
                if (!b.point && off > worst) worst = off;
            }
            for (x = 0; !b.point && x < src; x++) {
                double off = width[x] - (double)dst / src;
                if (off < 0) off = -off;
                CHECK(off <= dst / 32.0 / src + 1 / 32.0);
                if (off > widest) widest = off;
            }
        }
    {   /* The same values are not written again, unless the registers were lost. */
        struct sun8i_layer layer = { &map, {0}, false };
        u32 key[8] = { 1, 2, 3, 4, 5, 6, 7, 8 };
        src = dst = 0;
        CHECK(!sun8i_vi_scaler_holds(&layer, 0, key));
        map.v[0] = SUN8I_SCALER_VSU_CTRL_EN; map.v[0x40 / 4] = 2;
        CHECK(sun8i_vi_scaler_holds(&layer, 0, key));
        map.v[0] = 0;
        CHECK(!sun8i_vi_scaler_holds(&layer, 0, key));
        map.v[0] = SUN8I_SCALER_VSU_CTRL_EN; key[5]++;
        CHECK(!sun8i_vi_scaler_holds(&layer, 0, key));
    }
    printf("nearest: %u pixels in all sizes took the other side of an edge\n", other);
    printf("blended: weight off by %.3f at most, a pixel's width by %.3f\n", worst, widest);
    return 0;
}
"""

# Just enough of libdrm's headers, so no host needs the package.
FOURCC = r"""
#define fourcc_code(a, b, c, d) ((uint32_t)(a) | (uint32_t)(b) << 8 | (uint32_t)(c) << 16 | (uint32_t)(d) << 24)
#define DRM_FORMAT_XRGB8888 fourcc_code('X', 'R', '2', '4')
#define DRM_FORMAT_RGB565 fourcc_code('R', 'G', '1', '6')
#define DRM_FORMAT_RGBA4444 fourcc_code('R', 'A', '1', '2')
"""
XF86DRM = r"""
#pragma once
#include <stdint.h>
enum { DRM_CLIENT_CAP_UNIVERSAL_PLANES = 2, DRM_CLIENT_CAP_ATOMIC = 3 };
enum { DRM_IOCTL_MODE_CREATE_DUMB = 0xb2, DRM_IOCTL_MODE_MAP_DUMB, DRM_IOCTL_MODE_DESTROY_DUMB };
struct drm_mode_create_dumb { uint32_t height, width, bpp, flags, handle, pitch; uint64_t size; };
struct drm_mode_map_dumb { uint32_t handle, pad; uint64_t offset; };
struct drm_mode_destroy_dumb { uint32_t handle; };
typedef struct { int version; void (*vblank_handler)(int, unsigned, unsigned, unsigned, void*);
    void (*page_flip_handler)(int, unsigned, unsigned, unsigned, void*); } drmEventContext, *drmEventContextPtr;
int drmIoctl(int, unsigned long, void*); int drmHandleEvent(int, drmEventContextPtr);
int drmSetClientCap(int, uint64_t, uint64_t); int drmSetMaster(int); int drmDropMaster(int);
"""
XF86DRMMODE = r"""
#pragma once
#include <stdint.h>
enum { DRM_PLANE_TYPE_OVERLAY, DRM_PLANE_TYPE_PRIMARY };
enum { DRM_MODE_CONNECTED = 1, DRM_MODE_DISCONNECTED = 2 };
#define DRM_MODE_OBJECT_PLANE 0xeeeeeeee
#define DRM_MODE_PAGE_FLIP_EVENT 1
#define DRM_MODE_ATOMIC_TEST_ONLY 0x100
#define DRM_MODE_ATOMIC_NONBLOCK 0x200
struct drm_mode_property_enum { uint64_t value; char name[32]; };
typedef struct { uint32_t clock; uint16_t hdisplay, hsync_start, hsync_end, htotal, hskew,
    vdisplay, vsync_start, vsync_end, vtotal, vscan; uint32_t vrefresh, flags, type; char name[32]; }
    drmModeModeInfo, *drmModeModeInfoPtr;
typedef struct { int count_fbs; uint32_t *fbs; int count_crtcs; uint32_t *crtcs; int count_connectors;
    uint32_t *connectors; int count_encoders; uint32_t *encoders; } drmModeRes, *drmModeResPtr;
typedef struct { uint32_t connector_id, encoder_id; int connection, count_modes; drmModeModeInfoPtr modes; }
    drmModeConnector, *drmModeConnectorPtr;
typedef struct { uint32_t encoder_id, crtc_id, possible_crtcs; } drmModeEncoder, *drmModeEncoderPtr;
typedef struct { uint32_t crtc_id, buffer_id; int mode_valid; drmModeModeInfo mode; } drmModeCrtc, *drmModeCrtcPtr;
typedef struct { uint32_t count_planes, *planes; } drmModePlaneRes, *drmModePlaneResPtr;
typedef struct { uint32_t count_formats, *formats, plane_id, possible_crtcs; } drmModePlane, *drmModePlanePtr;
typedef struct { uint32_t count_props, *props; uint64_t *prop_values; }
    drmModeObjectProperties, *drmModeObjectPropertiesPtr;
typedef struct { uint32_t prop_id; char name[32]; int count_enums; struct drm_mode_property_enum *enums; }
    drmModePropertyRes, *drmModePropertyPtr;
typedef struct _drmModeAtomicReq drmModeAtomicReq, *drmModeAtomicReqPtr;
drmModeAtomicReqPtr drmModeAtomicAlloc(void); void drmModeAtomicFree(drmModeAtomicReqPtr);
int drmModeAtomicAddProperty(drmModeAtomicReqPtr, uint32_t, uint32_t, uint64_t);
int drmModeAtomicCommit(int, const drmModeAtomicReqPtr, uint32_t, void*);
int drmModeAddFB2(int, uint32_t, uint32_t, uint32_t, const uint32_t[4], const uint32_t[4], const uint32_t[4],
    uint32_t*, uint32_t); int drmModeRmFB(int, uint32_t);
drmModeResPtr drmModeGetResources(int); void drmModeFreeResources(drmModeResPtr);
drmModeConnectorPtr drmModeGetConnector(int, uint32_t); void drmModeFreeConnector(drmModeConnectorPtr);
drmModeConnectorPtr drmModeGetConnectorCurrent(int, uint32_t);
drmModeEncoderPtr drmModeGetEncoder(int, uint32_t); void drmModeFreeEncoder(drmModeEncoderPtr);
drmModeCrtcPtr drmModeGetCrtc(int, uint32_t); void drmModeFreeCrtc(drmModeCrtcPtr);
int drmModeSetCrtc(int, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t*, int, drmModeModeInfoPtr);
drmModePlaneResPtr drmModeGetPlaneResources(int); void drmModeFreePlaneResources(drmModePlaneResPtr);
drmModePlanePtr drmModeGetPlane(int, uint32_t); void drmModeFreePlane(drmModePlanePtr);
drmModeObjectPropertiesPtr drmModeObjectGetProperties(int, uint32_t, uint32_t);
void drmModeFreeObjectProperties(drmModeObjectPropertiesPtr);
drmModePropertyPtr drmModeGetProperty(int, uint32_t); void drmModeFreeProperty(drmModePropertyPtr);
"""

cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
if not cc:
    sys.exit("no C compiler")
with tempfile.TemporaryDirectory() as folder:
    folder = Path(folder)
    (folder/"scaler.c").write_text(SCALER.replace("FUNCTIONS", functions))
    (folder/"drm_fourcc.h").write_text(FOURCC)
    (folder/"xf86drm.h").write_text(XF86DRM)
    (folder/"xf86drmMode.h").write_text(XF86DRMMODE)
    flags = ["-std=gnu11", "-O2", "-g", "-Wall", "-Wextra", "-Werror", f"-I{folder}", f"-I{SYSTEM}"]
    subprocess.run([cc, *flags, str(folder/"scaler.c"), "-o", str(folder/"scaler")], check=True)
    sanitizer_flags = ["-fsanitize=address,undefined", "-fno-sanitize-recover=all"]
    subprocess.run([cc, *flags, *sanitizer_flags, str(SYSTEM/"check-plane.c"),
                    "-o", str(folder/"plane")], check=True)
    # Only a clean control can establish a LeakSanitizer facility limitation.
    # Do not downgrade a failure in the actual display test.
    control = folder/"sanitizer-control"
    subprocess.run([cc, *sanitizer_flags, "-x", "c", "-", "-o", control],
                   input="int main(void) { return 0; }\n", text=True, check=True)
    sanitizer_env = dict(os.environ)
    leak_unavailable = False
    probe = subprocess.run([control], env=sanitizer_env, capture_output=True, text=True)
    if probe.returncode:
        if (probe.returncode == 1
                and "LeakSanitizer has encountered a fatal error" in probe.stderr
                and "LeakSanitizer does not work under ptrace" in probe.stderr
                and "ERROR: AddressSanitizer" not in probe.stderr
                and "runtime error:" not in probe.stderr):
            leak_unavailable = True
            sanitizer_env["ASAN_OPTIONS"] = (
                sanitizer_env.get("ASAN_OPTIONS", "") + ":detect_leaks=0").lstrip(":")
        else:
            sys.stderr.write(probe.stderr)
            probe.check_returncode()
    subprocess.run([str(folder/"scaler")], check=True)
    subprocess.run([str(folder/"plane")], env=sanitizer_env, check=True)
print("plane display: ok")
if leak_unavailable:
    print("SKIP: LeakSanitizer control cannot inspect processes on this host")
    sys.exit(77)
