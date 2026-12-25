#!/usr/bin/env python3
"""Are GLideN64's picture copies (parallel-pixels.patch) and the depth it draws itself (parallel-nearer.patch) the same many
pixels at a time as one by one? No game, no GPU.

    check-n64-pixels.py TREE [--runs N] [--cc aarch64-linux-gnu-gcc] [--runner "qemu-aarch64 -L /usr/aarch64-linux-gnu"]

TREE is ParaLLEl N64 with our patches (tools/system/cores.sh). What the graphics chip drew goes into the console's
memory and comes back from there: random pictures, widths and first pixels, empty pixels that must stay, and the end of
the memory. The depth: random triangles, cut at random edges. Both ways must leave the same bytes. Planted faults must be
found."""
import argparse
from pathlib import Path
import shlex
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
FILES = ("RdramWrite.c", "RdramToColor.c", "DepthBufferRender/DepthBufferRender.c")
NAMES = ("gli_rdram_write_rgba32", "gli_rdram_write_rgba16", "gli_rdram_write_r8", "gli_rdram_write_depth", "gli_rdram_write_white",
         "gli_depth_to_n64", "gli_r2c_marks_init", "gli_r2c_marks_clear", "gli_r2c_mark", "gli_r2c_copy_image", "gli_r2c_copy_marked",
         "gli_r2c_to_float", "gli_r2c_to_565", "gli_Rasterize", "gli_rdram_marks_take",
         "gli_rdram_marks_keep", "gli_rdram_marks_restore", "gli_rdram_marks_before", "gli_rdram_marks_after")
FAULTS = (("RdramWrite.c", "vzip2q_u8(a, a)), 15)", "vzip1q_u8(a, a)), 15)"), ("RdramToColor.c", "vshrn_n_u16(lo, 3), hi, 3)", "vshrn_n_u16(lo, 3), hi, 4)"),
          ("DepthBufferRender/DepthBufferRender.c", "vminq_u16(ones, vdupq_n_u16(7))", "vminq_u16(ones, vdupq_n_u16(6))"),
          ("DepthBufferRender/DepthBufferRender.c", "z += dzdx * 8;", "z += dzdx * 7;"))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("tree", type=Path); p.add_argument("--runs", type=int, default=4000)
    p.add_argument("--cc", default="aarch64-linux-gnu-gcc"); p.add_argument("--runner", default="qemu-aarch64 -L /usr/aarch64-linux-gnu")
    a = p.parse_args()
    source = a.tree / "mupen64plus-video-gliden64/src"
    flags = ["-O2", "-mcpu=cortex-a53", f"-I{a.tree}/libretro-common/include", f"-I{source}", f"-I{source}/inc",
             f"-I{source}/DepthBufferRender"]
    with tempfile.TemporaryDirectory(prefix="bird-n64-pixels-") as td:
        work = Path(td)

        def compile(path, name, *more):
            subprocess.run([a.cc, *flags, *more, "-c", path, "-o", work / name], check=True)

        def same(name, files, runs):
            """Do both ways leave the same bytes?"""
            subprocess.run([a.cc, *(work / f for f in ("check.o", *one, *files)), "-o", work / "check", "-lm"], check=True)
            r = subprocess.run([*shlex.split(a.runner), str(work / "check"), str(runs)], capture_output=True, text=True, timeout=1800)
            print(f"{name}: {r.stdout.strip() or f'stopped with {r.returncode}'}")
            return r.returncode == 0

        compile(HERE / "n64-pixels-check.c", "check.o")
        one = ["one-" + Path(f).name + ".o" for f in FILES]; many = [Path(f).name + ".o" for f in FILES]
        for f in FILES:
            assert "GLI_PIXEL_BY_PIXEL" in (source / f).read_text(), "without our patches there is nothing to compare"
            compile(source / f, "one-" + Path(f).name + ".o", "-DGLI_PIXEL_BY_PIXEL", *(f"-D{n}=one_{n}" for n in NAMES))
            compile(source / f, Path(f).name + ".o")
        good = same("as it is", many, a.runs)
        for i, (f, right, wrong) in enumerate(FAULTS):
            text = (source / f).read_text(); assert text.count(right) == 1, right
            (work / Path(f).name).write_text(text.replace(right, wrong)); compile(work / Path(f).name, f"fault{i}.o")
            good &= not same(f"planted fault in {f}", [f"fault{i}.o" if f == x else Path(x).name + ".o" for x in FILES], 200)
    raise SystemExit(0 if good else "not right")


if __name__ == "__main__":
    main()
