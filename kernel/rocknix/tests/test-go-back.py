#!/usr/bin/env python3
"""Go back to any second (docs/GO_BACK.md): every moment offered is the one played.

check-back.c drives bird-back.h with a small core of its own: battery memory that
no state holds, a clock, repeated pictures, breaks, little room, and once a core
that forgets something. With real cores and games it is run by hand.
"""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
SYSTEM = ROOT/"tools/system"

# A study: no recipe takes it yet.
for recipe in ("apps.sh", "cores.sh"):
    text = (SYSTEM/recipe).read_text()
    assert "bird-back" not in text and "mgba-rest" not in text, recipe

compiler = shutil.which("gcc") or shutil.which("clang")
if sys.platform != "linux" or not compiler:
    print("SKIP: needs Linux and a C compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-back.") as tmp:
    tmp = Path(tmp)
    # The few words of libretro.h that the recorder and its own core use.
    (tmp/"libretro.h").write_text("""
#define RETRO_DEVICE_MASK 0xff
#define RETRO_DEVICE_JOYPAD 1
#define RETRO_DEVICE_ID_JOYPAD_MASK 256
struct retro_game_geometry { unsigned base_width, base_height, max_width, max_height; float aspect_ratio; };
""")
    if subprocess.run([compiler, "-xc", "-", "-lz", "-o", tmp/"zlib"], input=b"#include <zlib.h>\nint main(void){return !zlibVersion();}",
                      stderr=subprocess.DEVNULL).returncode:
        print("SKIP: no zlib to build with")
        sys.exit(77)
    checked = ["-fsanitize=address,undefined"]
    flags = ["-std=gnu11", "-O2", "-g", "-Wall", "-Wextra", "-Werror", "-DBACK_TOY", "-DBACK_ROOM=1000000", "-DLONG=4", "-I", tmp]
    for extra in (checked, []):
        built = subprocess.run([compiler, *flags, *extra, SYSTEM/"check-back.c", "-o", tmp/"back", "-lz", "-pthread"],
                               capture_output=True, text=True)
        if built.returncode and extra and "error:" not in built.stderr:
            continue    # no sanitizers here
        assert not built.returncode, built.stderr
        subprocess.run([tmp/"back"], check=True, timeout=300)
print("ok")
