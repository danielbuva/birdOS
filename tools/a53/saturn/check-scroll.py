#!/usr/bin/env python3
"""Check a VDP2 scroll change using the baseline sources and a built candidate.

    check-scroll.py BEFORE AFTER

Both tests link the ordinary core objects without libretro.c. The baseline
and fault cases replace only vdp2.cpp.o. The executable calls HBlank with
three video core IDs and never needs a graphics context.
"""
import argparse
from pathlib import Path
import runpy
import shlex
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("before", type=Path)
    p.add_argument("after", type=Path)
    p.add_argument("--root", default=HERE.parents[2], type=Path, help="birdOS checkout")
    p.add_argument("--cc", default="gcc")
    p.add_argument("--cxx", default="g++")
    p.add_argument("--runner", default="")
    args = p.parse_args()
    common = runpy.run_path(str(args.root / "tools/cloud/check-saturn-translator.py"))
    src = args.after.resolve() / "yabause/src"
    before = (args.before / "yabause/src/vdp2.cpp").read_text()
    after = (src / "vdp2.cpp").read_text()
    guard = "VIDCore->id != VIDCORE_OGL"
    if guard in before or after.count(guard) != 1:
        raise SystemExit("Expected one OpenGL guard in the second tree only.")
    flags = [*common["FLAGS"], "-O3", "-mcpu=cortex-a53", "-DNDEBUG", "-fPIC", "-DHAVE_LIBGL",
             f"-I{src}", f"-I{src}/libretro", f"-I{src}/libretro/libretro-common/include"]
    objects = [o for o in sorted(src.rglob("*.o"))
               if o not in (src / "libretro/libretro.c.o", src / "libretro/libretro.o")]
    target = [o for o in (src / "vdp2.cpp.o", src / "vdp2.o") if o in objects]
    if len(objects) < 50 or len(target) != 1:
        raise SystemExit("The second tree needs a built core.")
    with tempfile.TemporaryDirectory(prefix="bird-scroll-") as tmp:
        work = Path(tmp)
        subprocess.run([args.cc, *flags, "-std=gnu11", "-Dmain=saturn_console_main", "-c",
                        args.root / "tools/system/check-saturn.c", "-o", work / "console.o"], check=True)
        subprocess.run([args.cxx, *flags, "-std=gnu++11", "-c", HERE / "hblank.cpp", "-o", work / "check.o"],
                       check=True)

        def observe(mode, replace=None, fault=None):
            files = objects.copy()
            if replace is not None:
                (work / "vdp2.cpp").write_text(replace)
                subprocess.run([args.cxx, *flags, "-std=gnu++11", "-c", work / "vdp2.cpp",
                                "-o", work / "swap.o"], check=True)
                files[files.index(target[0])] = work / "swap.o"
            subprocess.run([args.cxx, work / "console.o", work / "check.o", *files,
                            common["WRAP"], "-lm", "-lpthread", "-lGLESv2",
                            "-o", work / "test"], check=True)
            out = subprocess.run([*shlex.split(args.runner), work / "test", mode], capture_output=True, timeout=120)
            if fault:
                if out.returncode != 1 or f"HBlank difference in {fault}".encode() not in out.stderr:
                    raise SystemExit(f"Fault was not caught for {fault}, exit {out.returncode}, {out.stderr!r}")
                print(f"Caught a fault in {fault}.")
            elif out.returncode:
                raise SystemExit(f"HBlank check exited {out.returncode}, {out.stderr!r}")
            return out.stdout

        old = observe("before", before)
        if not old or old != observe("after"):
            raise SystemExit("Different VDP2 state after HBlank.")
        print("3240 HBlank snapshots matched across software, OpenGL and the console test.")
        observe("after", after.replace(guard, "VIDCore->id != VIDCORE_SOFT"), "software scroll table")
        observe("after", after.replace(guard, "true"), "OpenGL scratch")


if __name__ == "__main__":
    main()
