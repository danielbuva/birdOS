#!/usr/bin/env python3
"""Pinned Mesa BO cache lifecycle oracle; no GEM/GPU access.

Uses actual released cache and map/free functions, real anonymous CPU
mappings and authored kmod responses. Compare one patch only.
"""
import argparse
from pathlib import Path
import runpy
import subprocess
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OLD = runpy.run_path(str(HERE / "check-mesa-index-diag.py"))
BO = "src/panfrost/lib/pan_bo.c"


def run(*args, **kwargs):
    subprocess.run([str(x) for x in args], check=True, **kwargs)


def prepare(mesa, buildroot, work):
    OLD["verify"](mesa, OLD["MESAHASH"])
    OLD["verify"](buildroot, OLD["BRHASH"])
    with tarfile.open(mesa, "r:xz") as f:
        f.extractall(work, filter="data")
    tree = work / "mesa-24.0.9"
    with tarfile.open(buildroot, "r:xz") as f:
        names = sorted(n for n in f.getnames()
                       if n.startswith("buildroot-2025.02.21/package/mesa3d/") and n.endswith(".patch"))
        if len(names) != 10:
            raise ValueError("Buildroot Mesa patch inventory changed")
        for name in names:
            run("patch", "-p1", "--fuzz=0", cwd=tree, input=f.extractfile(name).read())
    for name in ("mesa-builtins.patch", "mesa-readpixels.patch"):
        with (ROOT / "tools/system" / name).open("rb") as p:
            run("patch", "-p1", "--fuzz=0", cwd=tree, stdin=p)
    return tree


def check(tree, work, cc, candidate):
    work.mkdir()
    s = (tree / BO).read_text()
    a = s.index("static void\npanfrost_bo_free")
    if candidate:
        a = s.index("static void panfrost_bo_munmap")
    b = s.index("struct panfrost_bo *\npanfrost_bo_create")
    c = s.index("void\npanfrost_bo_reference")
    d = s.index("struct panfrost_bo *\npanfrost_bo_import")
    (work / "bo-functions.inc").write_text(s[a:b]+s[c:d])
    exe = work / "oracle"
    run(cc, "-std=gnu11", "-O2", "-pthread", "-I", work, "-I", tree/"src",
        *(["-DBIRD_CANDIDATE"] if candidate else []),
        HERE/"mesa-mapped-bo-check.c", "-o", exe)
    run(exe, timeout=30)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mesa", type=Path)
    p.add_argument("buildroot", type=Path)
    p.add_argument("--cc", default="cc")
    p.add_argument("--work-parent", type=Path)
    a = p.parse_args()
    with tempfile.TemporaryDirectory(prefix="bird-mesa-mapped-", dir=a.work_parent) as td:
        work = Path(td)
        tree = prepare(a.mesa, a.buildroot, work)
        check(tree, work/"control", a.cc, False)
        with (ROOT / "tools/system/mesa-mapped-bo.patch").open("rb") as p:
            run("patch", "-p1", "--fuzz=0", cwd=tree, stdin=p)
        check(tree, work/"candidate", a.cc, True)


if __name__ == "__main__":
    main()
