#!/usr/bin/env python3
"""A frame and a screen effect on a display plane (docs/PICTURE_FRAMES.md).

check-frame.c runs bird-frame.h on a pretend display. bird-frame.patch is
checked for where the frame is drawn from and when it is taken away.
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
