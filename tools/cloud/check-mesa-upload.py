#!/usr/bin/env python3
"""Does mesa-upload.patch store pictures in the right order? Mesa 24.0.9's own tiling file, no GPU.

    check-mesa-upload.py MESA_ARCHIVE [--runs N] [--cc aarch64-linux-gnu-gcc]
        [--runner "qemu-aarch64 -L /usr/aarch64-linux-gnu"]

Compiles src/panfrost/shared/pan_tiling.c without and with the patch and stores random parts of random pictures:
8 to 128 bits a pixel, blocks of 4x4, every edge, sources that end where readable memory ends.
Every byte of the buffer must be as the documented order says. A planted fault must be found.
The rest of the patch, the way without a copy, needs the driver: mesa-upload-unit.c on a handheld."""
import argparse
from pathlib import Path
import runpy
import shlex
import subprocess
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OLD = runpy.run_path(str(HERE / "check-mesa-index-diag.py"))
FILES = ("src/panfrost/shared/pan_tiling.c", "src/panfrost/shared/pan_tiling.h", "src/gallium/drivers/panfrost/pan_resource.c")
STUBS = {
    "util/bitscan.h": "#define util_is_power_of_two_nonzero(x) (((x) & ((x) - 1)) == 0)\n",
    "util/macros.h": """#include <assert.h>
#define ALWAYS_INLINE inline __attribute__((always_inline))
#define DIV_ROUND_UP(a, b) (((a) + (b) - 1) / (b))
#define MIN2(a, b) ((a) < (b) ? (a) : (b))
""",
    "util/format/u_format.h": """#include <stdint.h>
#include <stddef.h>
enum pipe_format { none };
struct util_format_description { struct { unsigned width, height, bits; } block; };
static inline const struct util_format_description *util_format_description(enum pipe_format f)
{ static struct util_format_description d; unsigned b = (unsigned)f; d.block.width = d.block.height = b > 1000 ? 4 : 1; d.block.bits = b % 1000; return &d; }
"""}
FAULT = ("{12, 13, 8, 9}", "{12, 13, 9, 8}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("mesa", type=Path); p.add_argument("--runs", type=int, default=60000)
    p.add_argument("--cc", default="aarch64-linux-gnu-gcc"); p.add_argument("--runner", default="qemu-aarch64 -L /usr/aarch64-linux-gnu")
    a = p.parse_args()
    OLD["verify"](a.mesa, OLD["MESAHASH"])
    with tempfile.TemporaryDirectory(prefix="bird-mesa-upload-") as td:
        work = Path(td)
        with tarfile.open(a.mesa, "r:xz") as f:
            for name in FILES:
                path = work / name; path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(f.extractfile("mesa-24.0.9/" + name).read())
        for name, text in STUBS.items():
            path = work / "stub" / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_text(text)
        tiling = work / FILES[0]

        def stores(name):
            """Do all pictures come out right?"""
            exe = work / name
            subprocess.run([a.cc, "-std=gnu11", "-O2", "-mcpu=cortex-a53", f"-I{work}/stub", f"-I{tiling.parent}", tiling, HERE / "mesa-upload-check.c", "-o", exe], check=True)
            r = subprocess.run([*shlex.split(a.runner), str(exe), str(a.runs)], capture_output=True, text=True, timeout=1800)
            print(f"{name}: {(r.stdout.strip() or f'stopped with {r.returncode}')}")
            return r.returncode == 0

        good = stores("before")
        with (ROOT / "tools/system/mesa-upload.patch").open("rb") as patch:
            subprocess.run(["patch", "-p1", "--fuzz=0"], cwd=work, stdin=patch, check=True)
        good &= stores("after")
        text = tiling.read_text(); assert text.count(FAULT[0]) == 1
        tiling.write_text(text.replace(*FAULT))
        good &= not stores("planted fault")
    raise SystemExit(0 if good else "not right")


if __name__ == "__main__":
    main()
