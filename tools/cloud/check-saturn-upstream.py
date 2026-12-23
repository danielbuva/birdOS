#!/usr/bin/env python3
"""Independent pinned Saturn patch host oracles. Never applies to the recipe.

Prepare the known source and two selected state/sound patches in a temporary
folder, then test each additional patch separately. Software GLES texture
checks, the actual dirty-list methods with fixture insertion, and the exact
SCSP counter wait with authored inputs are not full game/device acceptance.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[2]
LOCKED_SHA = "56aa4dc17f1c9e61e60274a66c71b33371786688df001ac0ca56569d94cc8b3b"
PATCHES = {"atlas": "saturn-nuub-atlas.patch", "dirty": "saturn-nuub-dirty-bitmap.patch",
           "idle": "saturn-nuub-scsp-idle.patch"}


def run(args, **kwargs):
    return subprocess.run([str(a) for a in args], check=True, **kwargs)


def patch(tree, name):
    with (ROOT / "tools/system" / name).open("rb") as source:
        run(["patch", "-p1", "--fuzz=0"], cwd=tree, stdin=source, stdout=subprocess.DEVNULL)


def prepare(archive, base):
    with archive.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != LOCKED_SHA:
            raise ValueError("not the locked YabaSanshiro source archive")
    with tarfile.open(archive, "r:gz") as tar:
        # The oracles need source only, not external app bundles from the
        # archive. Select the actual yabause source subtree, with safe paths.
        members = []
        for m in tar.getmembers():
            parts = Path(m.name).parts
            if len(parts) >= 2 and parts[1] == "yabause":
                m.name = str(Path(*parts[1:]))
                members.append(m)
        if not members:
            raise ValueError("missing source tree")
        tar.extractall(base, members=members, filter="data")
    p = base / "yabause/src/yabause.c"
    p.write_bytes(p.read_bytes().replace(b"\r\n", b"\n"))
    patch(base, "saturn-sound.patch")
    patch(base, "saturn-state.patch")


def extracted(tree, work, mode):
    src = tree / "yabause/src"
    if mode == "atlas":
        text = (src / "ygles.c").read_text()
        a, b = "YglTextureManager * YglTMInit(", "void YglTMAllocate("
        start = text.index(a)
        (work / "atlas-functions.inc").write_text(text[start:text.index(b, start)])
    if mode == "idle":
        if "#define SCSP_FRACTIONAL_BITS 20" not in (src / "yabause.h").read_text():
            raise ValueError("SCSP counter format changed")
        text = (src / "scsp.c").read_text()
        fn = text.index("void ScspAsynMainCpuTime( void * p )")
        a, b = "    u64 m68k_cycle = 0;", "    } while (m68k_cycle == 0);"
        start = text.index(a, fn)
        (work / "scsp-wait.inc").write_text(text[start:text.index(b, start)+len(b)] + "\n")
    return src


def oracle(tree, work, mode, candidate, cc, cxx, includes):
    src = extracted(tree, work, mode)
    out = work / "oracle"
    inc = ["-I", work, "-I", src, *[arg for path in includes for arg in ("-I", path)]]
    flag = ["-DBIRD_CANDIDATE"] if candidate else []
    if mode == "atlas":
        run([cc, "-std=gnu11", "-O2", *inc, ROOT / "tools/cloud/saturn-atlas-check.c",
             "-l:libEGL.so.1", "-l:libGLESv2.so.2", "-o", out])
        env = dict(os.environ, EGL_PLATFORM="surfaceless", LIBGL_ALWAYS_SOFTWARE="1",
                   LP_NUM_THREADS="1", MESA_SHADER_CACHE_DISABLE="true")
    elif mode == "dirty":
        run([cxx, "-std=gnu++17", "-O2", "-DHAVE_STDINT_H", "-DARCH_IS_LINUX", *flag,
             *inc, ROOT / "tools/cloud/saturn-dirty-check.cpp", "-o", out])
        env = None
    else:
        run([cc, "-std=c11", "-O2", *flag, *inc, ROOT / "tools/cloud/saturn-scsp-wait-check.c", "-o", out])
        env = None
    result = subprocess.run([str(out)], env=env, capture_output=True, text=True, timeout=30)
    if result.returncode == 77:
        print("SKIP: surfaceless software EGL unavailable")
        raise SystemExit(77)
    if result.returncode:
        raise RuntimeError(result.stdout + result.stderr)
    print(result.stdout, end="", flush=True)
    return result.stdout


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("--candidate", choices=[*PATCHES, "all"], default="all")
    p.add_argument("--cc", default="cc")
    p.add_argument("--cxx", default="c++")
    p.add_argument("--include", action="append", type=Path, default=[])
    p.add_argument("--work-parent", type=Path)
    args = p.parse_args()
    modes = list(PATCHES) if args.candidate == "all" else [args.candidate]
    with tempfile.TemporaryDirectory(prefix="bird-saturn-upstream-", dir=args.work_parent) as d:
        work = Path(d)
        base = work / "control"
        base.mkdir()
        prepare(args.archive, base)
        for mode in modes:
            trial = work / "trial"
            shutil.copytree(base, trial)
            patch(trial, PATCHES[mode])
            a, b = work / "a", work / "b"
            a.mkdir(); b.mkdir()
            print(f"== {mode}: control ==", flush=True)
            control = oracle(base, a, mode, False, args.cc, args.cxx, args.include)
            print(f"== {mode}: candidate ==", flush=True)
            candidate = oracle(trial, b, mode, True, args.cc, args.cxx, args.include)
            if mode == "dirty" and control != candidate:
                raise RuntimeError("dirty-list effects differ")
            if mode == "idle":
                # Sleep requests deliberately differ, all other timeline
                # fields are identical in the deterministic fixture.
                trim = lambda data: [line.split(" sleep_requests=")[0] for line in data.splitlines()]
                if trim(control) != trim(candidate):
                    raise RuntimeError("SCSP timeline differs")
            for x in (trial, a, b):
                shutil.rmtree(x)


if __name__ == "__main__":
    main()
