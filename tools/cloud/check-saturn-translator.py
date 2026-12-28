#!/usr/bin/env python3
"""Does our SH-2 translator for the Saturn core (saturn-sh2.patch) do what the core's own does?

    check-saturn-translator.py BUILT_TREE [--programs N] [--first SEED] [--consoles N] [--jobs N]
        [--cc aarch64-linux-gnu-gcc] [--cxx aarch64-linux-gnu-g++] [--runner "qemu-aarch64 -L /usr/aarch64-linux-gnu"]

BUILT_TREE is the core's source with the recipe's patches, built for ARM64 (its .o files are used).
First random SH-2 programs, on both processors, in time slices as long as the console's and one
block at a time: registers, cycles, memory and the order of every access to a device must be the
same after every slice. A program that jumps to an odd address in the middle of a slice may differ: a
real processor stops there. Then the whole console with check-saturn.py's generated ROMs, with a saved
state from the middle: sound, sound chip, memory and the state must be the same after every frame.
At the end it names the instructions that no program had translated. Everything is ours and temporary."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import runpy
import shlex
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
FLAGS = ("-w -DAARCH64 -DDYNAREC_DEVMIYAX=1 -DIMPROVED_SAVESTATES -DARCH_IS_LINUX=1 -DHAVE_MUSASHI=1 -DHAVE_SYS_PARAM_H -DHAVE_STDINT_H=1 "
         "-DHAVE_C99_VARIADIC_MACROS=1 -DNO_CLI -D__LIBRETRO__ -D_OGLES3_ -DHAVE_OPENGLES -DHAVE_OPENGLES3 -DHAVE_GLSYM_PRIVATE "
         "-DHAVE_BUILTIN_BSWAP16=1 -DHAVE_BUILTIN_BSWAP32=1 -DHAVE_LROUND -DHAVE_FLOORF=1 -DHAVE_GETTIMEOFDAY=1 -DHAVE_SYS_TIME_H=1 -DVERSION=\"3.4.2\"").split()
WRAP = "-Wl," + ",".join(f"--wrap={n}" for n in ("setM68kCounter", "setM68kDoneCounter", "ScspClock", "YabThreadStart"))
FIXED = ("sleep", "ldc r%d, vbr", "ldc.l @r%d+, vbr")      # to the old one, or the same code as gbr's


def build(tree, work, cc, cxx):
    src = Path(tree) / "yabause/src"
    include = [f"-I{src}/libretro", f"-I{src}", f"-I{src}/libretro/libretro-common/include"]
    translator = src / "sh2_dynarec_devmiyax/DynarecSh2.cpp"
    objects = [o for o in map(str, src.rglob("*.o")) if not o.endswith(("libretro.c.o", "libretro/libretro.o", "DynarecSh2.cpp.o", "DynarecSh2.o"))]
    if len(objects) < 50:
        raise SystemExit("no built core there")
    run = lambda *a: subprocess.run([str(x) for x in a], check=True)
    run(cxx, "-O2", "-std=gnu++11", "-ffast-math", "-DNDEBUG", *FLAGS, "-DBIRD_SH2_CHECK", *include, "-c", translator, "-o", work / "translator.o")
    run(cxx, "-O1", "-std=gnu++11", *FLAGS, *include, "-c", ROOT / "tools/cloud/saturn-translator-host.cpp", "-o", work / "host.o")
    run(cc, "-O2", "-std=gnu11", *FLAGS, *include, "-c", ROOT / "tools/system/check-saturn.c", "-o", work / "console.o")
    last = ["-lm", "-lpthread", "-Wl,--unresolved-symbols=ignore-all"]      # OpenGL: nothing is drawn
    run(cxx, work / "host.o", work / "translator.o", *objects, *last, "-o", work / "host")
    run(cxx, work / "console.o", work / "translator.o", *objects, WRAP, *last, "-o", work / "console")


def both(argv, **extra):
    """What the old translator printed, the new one, and the new one's counts"""
    env = {k: v for k, v in os.environ.items() if k not in ("BIRD_SH2_OLD", "BLOCKS")} | extra
    answers = []
    for more in ({"BIRD_SH2_OLD": "1"}, {}):
        try:
            p = subprocess.run(argv, env=env | more, capture_output=True, timeout=600)
            answers.append((p.returncode, p.stdout.decode(), p.stderr.decode(errors="replace")))
        except subprocess.TimeoutExpired:
            answers.append(("time", "", ""))
    return answers


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("tree"); p.add_argument("--programs", type=int, default=120); p.add_argument("--first", type=int, default=1)
    p.add_argument("--consoles", type=int, default=4); p.add_argument("--frames", type=int, default=200); p.add_argument("--jobs", type=int, default=os.cpu_count())
    p.add_argument("--cc", default="aarch64-linux-gnu-gcc"); p.add_argument("--cxx", default="aarch64-linux-gnu-g++")
    p.add_argument("--runner", default="qemu-aarch64 -L /usr/aarch64-linux-gnu")
    a = p.parse_args()
    runner = shlex.split(a.runner); bad = 0; seen = {}; blocks = [0, 0]; slices = whole = 0
    with tempfile.TemporaryDirectory(prefix="bird-sh2-") as folder, ThreadPoolExecutor(a.jobs) as pool:
        work = Path(folder)
        build(a.tree, work, a.cc, a.cxx)

        def one(job):
            seed, short = job
            return job, both([*runner, str(work / "host"), str(seed), "5120" if short else "1280"], **({"BLOCKS": "1"} if short else {}))
        jobs = [(s, short) for s in range(a.first, a.first + a.programs) for short in (False, True)]
        for (seed, short), (old, new) in pool.map(one, jobs):
            if old[0] != 0 or new[0] != 0 or old[1] != new[1]:
                bad += 1
                print(f"program {seed}{', block by block' if short else ''}: DIFFERENT (old ended with {old[0]}, new with {new[0]})")
            whole += "ended" not in new[1]
            slices += 64 * new[1].count("\n")
            for n, lent in re.findall(r"^blocks (\d+) ours (\d+) old", new[2], re.M):
                blocks[0] += int(n); blocks[1] += int(lent)
            for name, n in re.findall(r"^op \d+ (.*): (\d+), in a slot", new[2], re.M):
                seen[name] = seen.get(name, 0) + int(n)
        print(f"{len(jobs)} runs, {whole} of them to the end, about {slices} slices on each processor, {blocks[0]} blocks by ours and {blocks[1]} by the old one")
        never = [n for n, c in seen.items() if c == 0 and n not in FIXED]
        if never or not seen:
            bad += 1
            print("never translated:", ", ".join(never) or "nothing was counted")

        rom = runpy.run_path(str(ROOT / "tools/system/check-saturn.py"))["rom"]

        def console(k):
            image = work / f"{k}.bin"; image.write_bytes(rom("all", k)); answers = []
            for name, extra in (("old", {"BIRD_SH2_OLD": "1"}), ("new", {})):
                state = work / f"{k}.{name}"
                r = subprocess.run([*runner, str(work / "console"), str(image), "step", str(a.frames), "save", str(a.frames // 2), str(state)],
                                   env=os.environ | extra, capture_output=True)
                answers.append((r.returncode, r.stdout, state.read_bytes() if state.exists() else None))
            return k, answers
        for k, (old, new) in pool.map(console, range(a.first, a.first + a.consoles)):
            same = old == new and old[0] == 0 and old[2] is not None and old[1].count(b"\n") == a.frames
            bad += not same
            print(f"console {k}: {'the same' if same else 'DIFFERENT'}, {a.frames} frames and a saved state")
    print("not the same" if bad else "the same everywhere")
    return bad != 0


if __name__ == "__main__":
    sys.exit(main())
