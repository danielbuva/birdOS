#!/usr/bin/env python3
"""Check the exact Mesa 24.0.9 texture-copy review patch and dispatch.

Host only: the actual adapted function runs against authored mock resource
and blitter calls. It does not execute the Panfrost GPU or prove pixels.
"""
import argparse
from pathlib import Path
import re
import runpy
import subprocess
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OLD = runpy.run_path(str(HERE / "check-mesa-index-diag.py"))
DIR = "src/gallium/drivers/panfrost/"
FILES = [DIR + f for f in ("pan_blit.c", "pan_resource.c", "pan_resource.h")]


def verify_nonoverlap(text, name):
    touched = set(re.findall(r"^(?:---|\+\+\+) [ab]/([^\t\n ]+)", text, re.M))
    if touched.intersection(FILES):
        raise ValueError("input source changed by prior patch: "+name)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mesa", type=Path)
    p.add_argument("buildroot", type=Path)
    p.add_argument("--cc", default="cc")
    a = p.parse_args()
    OLD["verify"](a.mesa, OLD["MESAHASH"])
    OLD["verify"](a.buildroot, OLD["BRHASH"])
    with tarfile.open(a.buildroot, "r:xz") as f:
        names = sorted(n for n in f.getnames()
                       if n.startswith("buildroot-2025.02.20/package/mesa3d/") and n.endswith(".patch"))
        if len(names) != 10:
            raise ValueError("Buildroot Mesa patches changed")
        for name in names:
            verify_nonoverlap(f.extractfile(name).read().decode(), name)
    if "package/mesa3d/" in (ROOT / "tools/system/buildroot.patch").read_text():
        raise ValueError("Mesa package changed; review")
    for name in ("mesa-builtins.patch", "mesa-readpixels.patch"):
        verify_nonoverlap((ROOT / "tools/system" / name).read_text(), name)
    with tempfile.TemporaryDirectory(prefix="bird-mesa-copy-") as td:
        work = Path(td)
        with tarfile.open(a.mesa, "r:xz") as f:
            for name in FILES:
                path = work / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(f.extractfile("mesa-24.0.9/" + name).read())
        with (ROOT / "tools/system/mesa-gpu-copy.patch").open("rb") as patch:
            subprocess.run(["patch","-p1","--fuzz=0"],cwd=work,stdin=patch,check=True)
        text = (work/FILES[0]).read_text()
        anchor = "void\npanfrost_resource_copy_region"
        if text.count(anchor) != 1:
            raise ValueError("unexpected dispatch implementation")
        (work/"copy-function.inc").write_text(text[text.index(anchor):])
        if (work/FILES[1]).read_text().count("pctx->resource_copy_region = panfrost_resource_copy_region;") != 1:
            raise ValueError("missing resource callback")
        if (work/FILES[2]).read_text().count("void panfrost_resource_copy_region(") != 1:
            raise ValueError("missing declaration")
        exe = work/"oracle"
        subprocess.run([a.cc,"-std=c11","-O2","-Wall","-Wextra","-Werror",
                        "-I",str(work),str(HERE/"mesa-gpu-copy-check.c"),"-o",str(exe)],check=True)
        subprocess.run([str(exe)],check=True,timeout=30)


if __name__ == "__main__":
    main()
