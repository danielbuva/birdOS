#!/usr/bin/env python3
"""The performance display over a game (docs/PERFORMANCE_DISPLAY.md).

check-stats.c runs bird-stats.h on a pretend display and a pretend /sys.
bird-stats.patch is checked for where it is stepped, counted and taken away.
"""
from pathlib import Path
from frame_headers import HEADERS
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
SYSTEM = ROOT/"tools/system"

patch = (SYSTEM/"bird-stats.patch").read_text()
assert {l[6:] for l in patch.splitlines() if l.startswith("+++ b/")} == {
    "gfx/drivers/gl2.c", "gfx/drivers/gl3.c", "gfx/drivers_context/drm_ctx.c"}
# Gone before the menu's picture comes back, and stepped before the frame's own
# early return, so it works without a frame.
assert "+   bird_stats_hide();" in patch
assert patch.index("bird_stats_step_at(") < patch.index("if (bird_frame.chosen <= 0)")
assert "bird_stats_flip(frame, " in patch
assert patch.count("bird_stats_new_picture(frame != NULL);") == 2

if sys.platform != "linux":
    print("SKIP: the pretend display needs Linux")
    sys.exit(77)

# Just enough of libdrm's headers, so no host needs the package.
from drm_host_headers import HEADERS

cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang")
if not cc:
    print("SKIP: no C compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-stats-") as temporary:
    folder = Path(temporary)
    for name, text in HEADERS.items():
        (folder/name).write_text(text)
    if sys.platform == "darwin":
        # macOS offers relative waits instead of a monotonic condattr.
        (folder / "sys").mkdir()
        (folder / "sys/prctl.h").write_text("""
#include <errno.h>
#include <sys/resource.h>
#define prctl(...) ((void)0)
#define setpriority(...) ((void)0)
#define pthread_condattr_setclock(...) ((void)0)
static int wait_until(pthread_cond_t *cond, pthread_mutex_t *lock, const struct timespec *end)
{
    struct timespec left;
    clock_gettime(CLOCK_MONOTONIC, &left);
    left.tv_sec = end->tv_sec - left.tv_sec;
    left.tv_nsec = end->tv_nsec - left.tv_nsec;
    if (left.tv_nsec < 0) {
        left.tv_nsec += 1000000000;
        left.tv_sec--;
    }
    return left.tv_sec < 0 ? ETIMEDOUT : pthread_cond_timedwait_relative_np(cond, lock, &left);
}
#define pthread_cond_timedwait wait_until
""")
    for width in (720, 640):
        flags = [] if width == 720 else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"']
        program = folder / f"check-stats-{width}"
        subprocess.run([cc, "-std=gnu11", "-O1", "-g", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
                        "-fsanitize=address,undefined", "-fno-sanitize-recover=all", f"-I{folder}",
                        f"-I{ROOT}/launcher", *flags, f"-DEXPECTED_WIDTH={width}",
                        SYSTEM / "check-stats.c", "-o", str(program), "-lm", "-lpthread"], check=True)
        shots = os.environ.get("SHOTS") if width == 720 else None
        subprocess.run([str(program), *([shots] if shots else [])], check=True,
                       env=dict(os.environ, TMPDIR=temporary))
