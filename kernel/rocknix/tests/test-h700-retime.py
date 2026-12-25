#!/usr/bin/env python3
"""h700-retime.patch: which mode changes become a retime, built from the patch.

sun4i_tcon0_can_retime is taken from the patch text and built against stub
DRM types. Every record panel-timing.py would add must qualify against the
panel's mode 0, and anything that needs the clock, the syncs, the back
porches, the size or another output to change must not.
"""
from fractions import Fraction
from pathlib import Path
import os
import runpy
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
patch = (ROOT/"tools/system/h700-retime.patch").read_text()
kernel = (ROOT/"tools/system/kernel.sh").read_text()
assert 'recipe_patch "$recipe/h700-retime.patch" -p1 --fuzz=0' in kernel
assert {l for l in patch.splitlines() if l.startswith("+++ ")} == {
    "+++ b/drivers/gpu/drm/sun4i/sun4i_crtc.c", "+++ b/drivers/gpu/drm/sun4i/sun4i_tcon.c",
    "+++ b/drivers/gpu/drm/sun4i/sun4i_crtc.h",
    "+++ b/drivers/gpu/drm/sun4i/sun4i_tcon.h"}

added = [l[1:] for l in patch.splitlines() if l.startswith("+") and not l.startswith("+++")]
start = added.index("bool sun4i_tcon0_can_retime(const struct drm_encoder *encoder,")
end = start + added[start:].index("}") + 1
function = "\n".join(added[start:end])
text = "\n".join(added)
# The CRTC clears mode_changed only for an active CRTC with the same outputs,
# and hands the new totals to the interrupt handler instead of a modeset.
for needle in ("crtc_state->mode_changed = false;", "!crtc_state->active_changed",
               "!crtc_state->connectors_changed", "old_state->active",
               "!drm_atomic_crtc_needs_modeset(crtc->state)",
               "scrtc->retime_mode = crtc->state->adjusted_mode;", "scrtc->retime = true;",
               "sun4i_tcon_apply_retime(drm, scrtc);", "if (drm_crtc_vblank_get(crtc) == 0) {"):
    assert needle in text, needle
# No task waits for a blank and then writes: it could be preempted between.
assert "wait_one_vblank" not in text and "clk_set_rate" not in text
# A full modeset drops a pending write, and every reference taken is given back.
assert text.count("drm_crtc_vblank_put(") == 2
assert patch.index("+\tsun4i_tcon_apply_retime(drm, scrtc);") < patch.index("drm_crtc_handle_vblank(&scrtc->crtc);")

HARNESS = r"""
#include <stdbool.h>
#include <stdio.h>

enum { DRM_MODE_ENCODER_NONE = 0, DRM_MODE_ENCODER_TMDS = 2, DRM_MODE_ENCODER_LVDS = 3,
       DRM_MODE_ENCODER_DSI = 6 };
#define DRM_MODE_FLAG_PHSYNC (1 << 0)
#define DRM_MODE_FLAG_NHSYNC (1 << 1)
#define DRM_MODE_FLAG_NVSYNC (1 << 3)
#define DRM_MODE_FLAG_INTERLACE (1 << 4)
#define DRM_MODE_FLAG_DBLSCAN (1 << 5)
struct drm_encoder { int encoder_type; };
struct drm_display_mode { int clock, hdisplay, hsync_start, hsync_end, htotal,
                          vdisplay, vsync_start, vsync_end, vtotal; unsigned flags; };

FUNCTION

static struct drm_display_mode m(int khz, int hfp, int vfp)
{   /* RG34XX-SP records: H 720/hfp/4/42, V 480/vfp/4/16, flags 0x0a */
    struct drm_display_mode x = { khz, 720, 720 + hfp, 724 + hfp, 766 + hfp,
                                  480, 480 + vfp, 484 + vfp, 500 + vfp,
                                  DRM_MODE_FLAG_NHSYNC | DRM_MODE_FLAG_NVSYNC };
    return x;
}

#define CHECK(c) do { if (!(c)) { fprintf(stderr, "line %d: %s\n", __LINE__, #c); return 1; } } while (0)

int main(void)
{
    struct drm_encoder rgb = { DRM_MODE_ENCODER_NONE }, tv = { DRM_MODE_ENCODER_TMDS },
                       lvds = { DRM_MODE_ENCODER_LVDS }, dsi = { DRM_MODE_ENCODER_DSI };
    struct drm_display_mode base = m(26000, 47, 33), x;
    static const int records[][2] = { RECORDS };
    for (unsigned i = 0; i < sizeof(records) / sizeof(*records); i++) {
        x = m(26000, records[i][0], records[i][1]);
        CHECK(sun4i_tcon0_can_retime(&rgb, &base, &x));
        CHECK(sun4i_tcon0_can_retime(&rgb, &x, &base));     /* and back to 60 Hz */
        CHECK(!sun4i_tcon0_can_retime(&tv, &base, &x));
        CHECK(!sun4i_tcon0_can_retime(&lvds, &base, &x));
        CHECK(!sun4i_tcon0_can_retime(&dsi, &base, &x));
    }
    CHECK(sun4i_tcon0_can_retime(&rgb, &base, &base));
    CHECK(!sun4i_tcon0_can_retime(NULL, &base, &base));
    x = m(52000, 47, 33); CHECK(!sun4i_tcon0_can_retime(&rgb, &base, &x));   /* 120 Hz record */
    x = m(26200, 57, 33); CHECK(!sun4i_tcon0_can_retime(&rgb, &base, &x));   /* another clock */
    x = base; x.hsync_end++; x.htotal++; CHECK(!sun4i_tcon0_can_retime(&rgb, &base, &x));
    x = base; x.vsync_end++; x.vtotal++; CHECK(!sun4i_tcon0_can_retime(&rgb, &base, &x));
    x = base; x.htotal++; CHECK(!sun4i_tcon0_can_retime(&rgb, &base, &x));   /* back porch */
    x = base; x.vtotal++; CHECK(!sun4i_tcon0_can_retime(&rgb, &base, &x));
    x = base; x.hdisplay = 640; CHECK(!sun4i_tcon0_can_retime(&rgb, &base, &x));
    x = base; x.vdisplay = 360; CHECK(!sun4i_tcon0_can_retime(&rgb, &base, &x));
    x = base; x.flags = DRM_MODE_FLAG_PHSYNC | DRM_MODE_FLAG_NVSYNC;
    CHECK(!sun4i_tcon0_can_retime(&rgb, &base, &x));
    x = base; x.flags |= DRM_MODE_FLAG_INTERLACE; CHECK(!sun4i_tcon0_can_retime(&rgb, &x, &x));
    x = base; x.flags |= DRM_MODE_FLAG_DBLSCAN; CHECK(!sun4i_tcon0_can_retime(&rgb, &x, &x));
    puts("ok");
    return 0;
}
"""

tool = runpy.run_path(str(ROOT/"tools/system/panel-timing.py"))
stock = dict(hactive=720, hfp=47, hslen=4, hbp=42, vactive=480, vfp=33, vslen=4, vbp=16,
             khz=26_000, flags=0x0a)
targets = kernel.split("for hz in ", 1)[1].split("; do", 1)[0].replace("\\", " ").split()
assert len(targets) == 6, targets
records = []
for target in targets:
    ppm, t, *_ = tool["pick"](stock, Fraction(target))
    assert ppm <= 50 and t["khz"] == 26_000
    records.append("{%d, %d}" % (t["hfp"], t["vfp"]))

cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
if not cc:
    print("SKIP: no C compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp)/"retime.c"
    src.write_text(HARNESS.replace("FUNCTION", function).replace("RECORDS", ", ".join(records)))
    exe = Path(tmp)/"retime"
    subprocess.run([cc, "-std=c99", "-Wall", "-Wextra", "-Werror", "-o", str(exe), str(src)], check=True)
    run = subprocess.run([str(exe)], capture_output=True, text=True)
    assert run.returncode == 0 and run.stdout == "ok\n", run.stdout + run.stderr
print("h700-retime: retime choice ok for", len(records), "records")
