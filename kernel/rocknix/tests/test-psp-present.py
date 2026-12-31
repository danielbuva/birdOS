#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the PPSSPP patch with a clock, a render queue and every combination of guards."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

root = Path(__file__).resolve().parents[3]
system = root / "tools/system"
patch = (system / "psp-present.patch").read_text()
for f in (system / "providers.sh", system / "psp-source-review.json", root / "tools/psp-cpu/prepare.sh"):
    text = f.read_text()
    assert text.count("psp-present.patch") == 1 and text.index("psp-frames.patch") < text.index("psp-present.patch")
    assert "psp-probe" not in text

head, body = patch.split("diff --git a/UI/NativeApp.cpp")
has_wait, = [x[1:] for x in head.splitlines() if x.startswith("+\tbool HasDeferredWait")]
lines = [x[1:] for x in body.splitlines() if x.startswith(("+", " ")) and not x.startswith("+++")]
start = lines.index("\tg_draw->EndFrame();")
end = lines.index("\t\tg_frameTiming.PostSubmit();", lines.index("\tg_draw->Present(g_frameTiming.PresentMode());"))
# The two hunks meet either side of one unchanged statement.
fragment = "\n".join(lines[start:end+1])
assert fragment.count("PostSubmit();") == 2 and fragment.count("g_draw->Present(") == 1
assert fragment.count("++renderCounter") == 1

stub = r"""
#include <algorithm>
#include <cassert>
#include <cstdlib>
#include <string>
static int now, queued, done;
static std::string trace;
static unsigned state;
static constexpr unsigned UISTATE_INGAME = 4;
enum class GPUBackend { OPENGL = 1, OTHER };
enum class FPSLimit { NORMAL, OTHER };
namespace ScreenRenderFlags { constexpr unsigned HANDLED_THROTTLING = 16; }
struct Params { bool fastForward; FPSLimit fpsLimit; } params;
Params &PSP_CoreParameter() { return params; }
unsigned GetUIState() { return state; }
struct { int iGPUBackend; } g_Config;
struct Context { bool separate; bool NeedsSeparateEmuThread() const { return separate; } } ctx, *graphicsContext = &ctx;

struct Timing {
    double waitUntil_;
    HAS_WAIT
    int PresentMode() const { return 27; }
    void PostSubmit() {
        trace += "W";
        now = std::max(now, int(waitUntil_));
        waitUntil_ = 0;
    }
} g_frameTiming;
struct Draw {
    void EndFrame() { trace += "E"; done = now + 3; }
    void Present(int mode) {
        assert(mode == 27);
        trace += "P";
        queued = now;
    }
} draw, *g_draw = &draw;

static void native(bool resizedThisFrame, unsigned renderFlags, int renderCounter) {
    FRAGMENT
}
int main(int argc, char **) {
    for (int n = 0; n < 512; ++n) {
        now = 10;
        trace.clear();
        g_frameTiming.waitUntil_ = (n & 1) ? 0 : 20;
        ctx.separate = !(n & 2);
        params.fastForward = n & 4;
        params.fpsLimit = n & 8 ? FPSLimit::OTHER : FPSLimit::NORMAL;
        state = n & 16 ? 0 : UISTATE_INGAME;
        g_Config.iGPUBackend = int(n & 32 ? GPUBackend::OTHER : GPUBackend::OPENGL);
        native(n & 64, n & 128 ? 0 : ScreenRenderFlags::HANDLED_THROTTLING, n & 256 ? 9 : 10);
        bool early = argc == 2 && n == 0;
        assert(trace == (early ? "EPW" : "EWP"));
        assert(!g_frameTiming.HasDeferredWait() && now == (n & 1 ? 10 : 20));
        assert(std::max(done, queued) == (early || (n & 1) ? 13 : 20));
    }
}
"""
compiler = os.environ.get("CXX") or shutil.which("c++")
if not compiler:
    print("SKIP: no C++ compiler")
    raise SystemExit(77)
with tempfile.TemporaryDirectory() as d:
    cpp = Path(d, "probe.cpp")
    exe = Path(d, "test")
    cpp.write_text(stub.replace("HAS_WAIT", has_wait).replace("FRAGMENT", fragment))
    subprocess.run([compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror", "-o", exe, cpp], check=True)
    for v in (None, "0", "", "01", "10", "1 ", "1"):
        env = os.environ.copy()
        env.pop("BIRD_PSP_EARLY_PRESENT", None)
        if v is not None:
            env["BIRD_PSP_EARLY_PRESENT"] = v
        subprocess.run([exe] + (["yes"] if v == "1" else []), check=True, env=env)
print("PSP presentation order: ok")
