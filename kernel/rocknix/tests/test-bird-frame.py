#!/usr/bin/env python3
"""A frame and a screen effect on a display plane (docs/PICTURE_FRAMES.md).

check-frame.c runs bird-frame.h on a pretend display. bird-frame.patch is
checked for where the frame is drawn from and when it is taken away.
"""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
SYSTEM = ROOT/"tools/system"

patch = (SYSTEM/"bird-frame.patch").read_text()
assert {l[6:] for l in patch.splitlines() if l.startswith("+++ b/")} == {
    "gfx/drivers/gl2.c", "gfx/drivers/gl3.c", "gfx/drivers_context/drm_ctx.c", "gfx/video_driver.c"}
# Gone before the menu's picture comes back, also on the quick way out.
close = patch.index("+   bird_frame_close();")
assert "gfx_ctx_drm_wait_flip(drm, true);" in patch[close - 300:close]
assert "bird_frame_step(&gl->vp, frame_width, frame_height, menu_is_alive);" in patch
assert "|| bird_frame_whole()" in patch

if sys.platform != "linux":
    print("SKIP: the pretend display needs Linux")
    sys.exit(77)

# Just enough of libdrm's headers, so no host needs the package.
HEADERS = {"drm_fourcc.h": r"""
#define fourcc_code(a, b, c, d) ((uint32_t)(a) | (uint32_t)(b) << 8 | (uint32_t)(c) << 16 | (uint32_t)(d) << 24)
#define DRM_FORMAT_XRGB8888 fourcc_code('X', 'R', '2', '4')
#define DRM_FORMAT_RGBA4444 fourcc_code('R', 'A', '1', '2')
""", "xf86drm.h": r"""
#pragma once
#include <fcntl.h>
#include <stdint.h>
#include <unistd.h>
enum { DRM_CLIENT_CAP_UNIVERSAL_PLANES = 2 };
enum { DRM_IOCTL_MODE_CREATE_DUMB = 0xb2, DRM_IOCTL_MODE_MAP_DUMB, DRM_IOCTL_MODE_DESTROY_DUMB };
enum { DRM_CLOEXEC = O_CLOEXEC, DRM_RDWR = O_RDWR };
int drmPrimeHandleToFD(int, uint32_t, uint32_t, int*);
struct drm_mode_create_dumb { uint32_t height, width, bpp, flags, handle, pitch; uint64_t size; };
struct drm_mode_map_dumb { uint32_t handle, pad; uint64_t offset; };
struct drm_mode_destroy_dumb { uint32_t handle; };
int drmIoctl(int, unsigned long, void*);
int drmSetClientCap(int, uint64_t, uint64_t);
""", "xf86drmMode.h": r"""
#pragma once
#include <stdint.h>
#include "xf86drm.h"
enum { DRM_PLANE_TYPE_OVERLAY, DRM_PLANE_TYPE_PRIMARY, DRM_MODE_OBJECT_PLANE = 0xeeeeeeee };
typedef struct { int count_crtcs; uint32_t *crtcs; } drmModeRes;
typedef struct { uint32_t count_planes; uint32_t *planes; } drmModePlaneRes;
typedef struct { uint32_t plane_id, possible_crtcs, fb_id, count_formats; uint32_t *formats; } drmModePlane;
typedef struct { uint32_t count_props; uint32_t *props; uint64_t *prop_values; } drmModeObjectProperties;
typedef struct { uint32_t prop_id; char name[32]; } drmModePropertyRes;
drmModeRes *drmModeGetResources(int); void drmModeFreeResources(drmModeRes*);
drmModePlaneRes *drmModeGetPlaneResources(int); void drmModeFreePlaneResources(drmModePlaneRes*);
drmModePlane *drmModeGetPlane(int, uint32_t); void drmModeFreePlane(drmModePlane*);
drmModeObjectProperties *drmModeObjectGetProperties(int, uint32_t, uint32_t);
void drmModeFreeObjectProperties(drmModeObjectProperties*);
drmModePropertyRes *drmModeGetProperty(int, uint32_t); void drmModeFreeProperty(drmModePropertyRes*);
int drmModeAddFB2(int, uint32_t, uint32_t, uint32_t, const uint32_t[4], const uint32_t[4],
    const uint32_t[4], uint32_t*, uint32_t);
int drmModeRmFB(int, uint32_t);
int drmModeSetPlane(int, uint32_t, uint32_t, uint32_t, uint32_t, int32_t, int32_t, uint32_t, uint32_t,
    uint32_t, uint32_t, uint32_t, uint32_t);
"""}

cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang")
if not cc:
    print("SKIP: no C compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-frame-") as temporary:
    folder = Path(temporary)
    for name, text in HEADERS.items():
        (folder/name).write_text(text)
    program = folder/"check-frame"
    subprocess.run([cc, "-std=gnu11", "-O1", "-g", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
                    "-fsanitize=address,undefined", "-fno-sanitize-recover=all", f"-I{folder}",
                    f"-I{SYSTEM}", str(SYSTEM/"check-frame.c"), "-o", str(program), "-lm"], check=True)
    shots = os.environ.get("SHOTS")
    subprocess.run([str(program), *([shots] if shots else [])], check=True)
