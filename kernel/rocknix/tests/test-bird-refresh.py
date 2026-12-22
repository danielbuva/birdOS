#!/usr/bin/env python3
"""RetroArch's content mode choice (bird-refresh.patch), compiled from the patch.

The function is taken from the patch text and built against stubs for libdrm
and RetroArch's video state, so this checks the exact lines the build applies.
"""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
patch = (ROOT/"tools/system/bird-refresh.patch").read_text()
assert "apps_patch_frontend /recipe /contract" in (ROOT/"tools/system/apps.sh").read_text()
apps = (ROOT/"tools/system/apps.sh").read_text()
assert 'recipe_git_apply "$recipe/bird-refresh.patch"' in apps
assert apps.index("bird-load-box.patch") < apps.index("bird-refresh.patch")
assert set(l[:3] for l in patch.splitlines() if l.startswith(("--- ", "+++ "))) == {"---", "+++"}
assert {l for l in patch.splitlines() if l.startswith("+++ ")} == {"+++ b/gfx/drivers_context/drm_ctx.c"}

added = [l[1:] for l in patch.splitlines() if l.startswith("+") and not l.startswith("+++")]
start = added.index("static drmModeModeInfo *bird_content_mode(unsigned black_frame_insertion, bool doubled)")
end = start + added[start:].index("}") + 1
function = "\n".join(added[start:end])
# The quiet refresh update must stay in the patch and must not show a notice.
assert any("configuration_set_float(settings, settings->floats.video_refresh_rate, hz);" in l
           for l in added)
# The GL drivers replace an automatic size with the lit one before they call,
# so the choice must hang on the settings, not on 0 x 0 arriving.
assert any("&& !settings->uints.video_fullscreen_x" in l for l in added)
assert any("width  == g_drm_connector->modes[0].hdisplay" in l for l in added)
assert any("settings->uints.video_swap_interval == 0);" in l for l in added)
assert not any("video_monitor_set_refresh_rate" in l or "runloop_msg_queue_push" in l for l in added)

HARNESS = r"""
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

typedef struct { uint32_t clock; uint16_t hdisplay, htotal, vdisplay, vtotal, vscan;
                 uint32_t flags; } drmModeModeInfo;
typedef struct { int count_modes; drmModeModeInfo *modes; } drmModeConnector_t;
typedef struct { int connection; } drmModeConnector;
typedef struct { int count_connectors; uint32_t *connectors; } drmModeRes;
enum { DRM_MODE_CONNECTED = 1, DRM_MODE_DISCONNECTED = 2, DRM_MODE_UNKNOWNCONNECTION = 3 };
struct av { struct { double fps; } timing; };
typedef struct { struct av av_info; } video_driver_state_t;

static video_driver_state_t video;
static video_driver_state_t *video_state_get_ptr(void) { return &video; }
static drmModeConnector_t panel;
static drmModeConnector_t *g_drm_connector = &panel;
static int g_drm_fd = 3;
static uint32_t g_connector_id = 1;
static uint32_t ids[2] = { 1, 2 };
static int connectors = 1, tv_state = DRM_MODE_DISCONNECTED, tv_fails, res_fails, freed;
static drmModeConnector tv;
static drmModeRes res;

static float drm_calc_refresh_rate(drmModeModeInfo *mode)
{   /* drm_common.c, progressive modes */
    return mode->clock * 1000.0f / (mode->htotal * mode->vtotal);
}
static drmModeRes *drmModeGetResources(int fd)
{
    if (fd != 3 || res_fails) return NULL;
    res.count_connectors = connectors; res.connectors = ids; return &res;
}
static void drmModeFreeResources(drmModeRes *r) { (void)r; freed++; }
static drmModeConnector *drmModeGetConnectorCurrent(int fd, uint32_t id)
{
    if (fd != 3 || id != 2) abort();
    if (tv_fails) return NULL;
    tv.connection = tv_state; return &tv;
}
static void drmModeFreeConnector(drmModeConnector *c) { (void)c; freed++; }

FUNCTION

static drmModeModeInfo m(uint32_t khz, uint16_t hfp, uint16_t w, uint16_t h)
{
    drmModeModeInfo x = { khz, w, (uint16_t)(w + hfp + 4 + 42), h, (uint16_t)(h + 33 + 4 + 16), 0, 0xa };
    return x;
}

static bool doubled;
static int pick(double fps, unsigned bfi, drmModeModeInfo *modes, int n)
{
    panel.modes = modes; panel.count_modes = n; video.av_info.timing.fps = fps;
    return (int)(bird_content_mode(bfi, doubled) - modes);
}

#define CHECK(c) do { if (!(c)) { fprintf(stderr, "line %d: %s\n", __LINE__, #c); return 1; } } while (0)

int main(void)
{
    const double GBA = 16777216.0 / 280896.0, GB = 4194304.0 / 70224.0;
    /* v1: preferred 60.0006, 120.0012, then the appended 59.727488. */
    drmModeModeInfo v1[] = { m(26000, 47, 720, 480), m(52000, 47, 720, 480), m(26200, 57, 720, 480) };
    drmModeModeInfo v2[] = { m(26000, 47, 720, 480), m(26200, 57, 720, 480) };
    drmModeModeInfo stock[] = { m(26000, 47, 720, 480), m(52000, 47, 720, 480) };
    drmModeModeInfo other[] = { m(26000, 47, 720, 480), m(26200, 57, 640, 480) };
    drmModeModeInfo near[] = { m(26000, 47, 720, 480), m(26150, 57, 720, 480) };
    /* All the console records kernel.sh can add (panel-timing.py pick):
     * 26 MHz, only the front porches moved. */
    drmModeModeInfo all[] = { m(26000, 47, 720, 480), m(52000, 47, 720, 480), m(26000, 60, 720, 480),
        m(26000, 58, 720, 480), m(26000, 45, 720, 480), m(26000, 54, 720, 480), m(26000, 62, 720, 480),
        m(26000, 63, 720, 480) };
    all[2].vtotal = 527; all[3].vtotal = 525; all[4].vtotal = 535; all[5].vtotal = 530;
    all[6].vtotal = 628; all[7].vtotal = 631;

    CHECK(pick(GBA, 0, v1, 3) == 2);
    CHECK(pick(GB, 0, v1, 3) == 2);
    CHECK(pick(GBA, 0, v2, 2) == 1);
    CHECK(fabs(drm_calc_refresh_rate(&v1[2]) / GBA - 1.0) < 1e-6);
    /* Everything else keeps mode 0 exactly as before. */
    CHECK(pick(GBA, 0, stock, 2) == 0);           /* panel without the record */
    CHECK(pick(60.0988, 0, v1, 3) == 0);          /* NES */
    CHECK(pick(59.922743, 0, v1, 3) == 0);        /* Mega Drive */
    CHECK(pick(59.826, 0, v1, 3) == 0);           /* PC Engine: 1647 ppm away */
    CHECK(pick(120.0012, 0, v1, 3) == 0);         /* never the 120 Hz record */
    CHECK(pick(50.0, 0, v1, 3) == 0);
    CHECK(pick(0.0, 0, v1, 3) == 0);              /* no content */
    CHECK(pick(GBA, 1, v1, 3) == 0);              /* black frame insertion */
    CHECK(pick(GBA, 0, other, 2) == 0);           /* another size */
    CHECK(pick(GBA, 0, near, 2) == 0);            /* 59.613 Hz is past 500 ppm */
    v1[2].flags = 0; CHECK(pick(GBA, 0, v1, 3) == 0); v1[2].flags = 0xa;
    CHECK(pick(GBA, 0, v1, 1) == 0);              /* only mode 0 listed */
    /* Every console rate finds its own record, and nothing else moves. */
    CHECK(pick(GBA, 0, all, 8) == 2);
    CHECK(pick(21477272.0 / 357366.0, 0, all, 8) == 3);     /* SNES */
    CHECK(pick(53693175.0 / 896040.0, 0, all, 8) == 4);     /* Mega Drive */
    CHECK(pick(33513982.0 / 560190.0, 0, all, 8) == 5);     /* DS */
    CHECK(pick(59.82, 0, all, 8) == 5);                     /* PC Engine core */
    CHECK(pick(50.0, 0, all, 8) == 6);                      /* Nestopia, PCSX PAL */
    CHECK(pick(21281370.0 / 425568.0, 0, all, 8) == 6);     /* SNES PAL */
    CHECK(pick(53203424.0 / 1070460.0, 0, all, 8) == 7);    /* Mega Drive PAL */
    CHECK(pick(60.0, 0, all, 8) == 0);                      /* Nestopia, PCSX NTSC */
    CHECK(pick(120.0012, 0, all, 8) == 0);
    CHECK(pick(49.7514, 0, all, 8) == 0);                   /* PCSX fractional PAL */
    CHECK(pick(40.0, 0, all, 8) == 0);
    /* A second output, lit or unknown, keeps the panel's PLL alone. */
    connectors = 2;
    tv_state = DRM_MODE_DISCONNECTED; CHECK(pick(GBA, 0, v1, 3) == 2);
    tv_state = DRM_MODE_CONNECTED; CHECK(pick(GBA, 0, v1, 3) == 0);
    tv_state = DRM_MODE_UNKNOWNCONNECTION; CHECK(pick(GBA, 0, v1, 3) == 0);
    tv_state = DRM_MODE_DISCONNECTED; tv_fails = 1; CHECK(pick(GBA, 0, v1, 3) == 0); tv_fails = 0;
    res_fails = 1; CHECK(pick(GBA, 0, v1, 3) == 0); res_fails = 0;
    /* Twice the rate, when asked for: the game never runs further off its own
     * speed than without it. */
    drmModeModeInfo twice[] = { all[0], all[1], all[2], all[2], all[6], all[6] };
    twice[3].clock = twice[5].clock = 52000;          /* 119.457 and 100.003 Hz */
    CHECK(pick(60.0, 0, stock, 2) == 0);
    doubled = true;
    CHECK(pick(60.0, 0, stock, 2) == 1);
    CHECK(pick(GBA, 0, stock, 2) == 1);           /* 0.46% fast, as at 60 Hz */
    CHECK(pick(GBA, 0, all, 8) == 2);             /* its own 60 Hz record is truer */
    CHECK(pick(GBA, 0, twice, 6) == 3);
    CHECK(pick(50.0, 0, twice, 6) == 5);
    CHECK(pick(50.0, 0, stock, 2) == 0);
    CHECK(pick(30.0, 0, stock, 2) == 0);
    CHECK(pick(60.0, 0, v2, 2) == 0);             /* the revised panel has no such mode */
    CHECK(pick(60.0, 1, stock, 2) == 0);
    connectors = 2;
    tv_state = DRM_MODE_CONNECTED; CHECK(pick(60.0, 0, stock, 2) == 0);
    tv_state = DRM_MODE_DISCONNECTED; CHECK(pick(60.0, 0, stock, 2) == 1);
    doubled = false;
    /* Each lookup frees what it took. */
    freed = 0; CHECK(pick(GBA, 0, v1, 3) == 2 && freed == 2);
    freed = 0; CHECK(pick(60.0988, 0, v1, 3) == 0 && freed == 0);
    puts("ok");
    return 0;
}
"""

cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
if not cc:
    print("SKIP: no C compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp)/"refresh.c"
    src.write_text(HARNESS.replace("FUNCTION", function))
    exe = Path(tmp)/"refresh"
    subprocess.run([cc, "-std=c99", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function",
                    "-o", str(exe), str(src), "-lm"], check=True)
    run = subprocess.run([str(exe)], capture_output=True, text=True)
    assert run.returncode == 0 and run.stdout == "ok\n", run.stdout + run.stderr
print("bird-refresh: content mode choice ok")
