#!/usr/bin/env python3
"""Does a picture that GLideN64 copies into the console's memory late leave alone what the game has written there since (parallel-late.patch)? No game, no GPU.

    check-n64-late.py TREE [--pictures N] [--cc aarch64-linux-gnu-gcc] [--cxx aarch64-linux-gnu-g++] [--runner "qemu-aarch64 -L /usr/aarch64-linux-gnu"]

TREE is ParaLLEl N64 with our patches (tools/system/cores.sh). The core's own ColorBufferToRDRAM.cpp runs with a stand-in for the graphics chip that finishes one to
three pictures late. In between a made-up game writes headers and whole files into memory it has given away, draws into it before the next picture, loads positions, and
its buffers run into each other. A second memory works as the console does, where a picture is there the moment it is finished. All the game wrote must be the same in
both, and every picture must be there except in 4 KB pieces the game wrote to. Planted faults must be found; the first is the core without the repair."""
import argparse
from pathlib import Path
import shlex
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
LATE = "BufferCopy/ColorBufferToRDRAM.cpp"
FAULTS = (("without the repair", "RdramWrite.c", "		if (memcmp(sum, _m->sum[i], sizeof(sum)) == 0)\n			continue;", "		continue;"),
          ("two copies to one place", LATE, "gli_rdram_marks_after(&m_marks[i]);", ";"),
          ("changes between two copies", "RdramWrite.c", "_m->again[i] = memcmp(sum, _m->sum[i], sizeof(sum)) == 0;", "_m->again[i] = 1;"),
          ("a loaded position", "BufferCopy/DeferredReadback.h", "	void forget()\n	{\n", "	void forget()\n	{\n		return;\n"),
          ("a word that is not looked at", "RdramWrite.c", "va = vaddq_u32(va, w.val[3]);", ";"))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("tree", type=Path); p.add_argument("--pictures", type=int, default=6000)
    p.add_argument("--cc", default="aarch64-linux-gnu-gcc"); p.add_argument("--cxx", default="aarch64-linux-gnu-g++")
    p.add_argument("--runner", default="qemu-aarch64 -L /usr/aarch64-linux-gnu")
    a = p.parse_args()
    source = a.tree / "mupen64plus-video-gliden64/src"
    core = a.tree / "mupen64plus-core"
    with tempfile.TemporaryDirectory(prefix="bird-n64-late-") as td:
        work = Path(td)

        def run(name, pictures, change=None):
            """Build the three files, one of them changed or not, and play."""
            here = work / name.replace(" ", "-"); (here / "BufferCopy").mkdir(parents=True)
            for f in ("RdramWrite.c", LATE, "BufferCopy/ColorBufferToRDRAM.h", "BufferCopy/DeferredReadback.h"):
                text = (source / f).read_text(encoding="latin-1").replace("\r\n", "\n")
                if change and change[0] == f:
                    assert text.count(change[1]) == 1, change[1]
                    text = text.replace(change[1], change[2])
                (here / f).write_text(text.replace('"../', '"'), encoding="latin-1")
            flags = ["-O2", f"-I{here}", f"-I{here}/BufferCopy", f"-I{source}", f"-I{source}/inc", f"-I{core}/src", f"-I{core}/src/api", f"-I{core}/custom",
                     f"-I{a.tree}/libretro-common/include", f"-I{a.tree}/include", f"-I{a.tree}/libretro", "-DMUPENPLUSAPI", "-D__LIBRETRO__", "-DHAVE_OPENGLES", "-DHAVE_OPENGLES3", "-w"]
            objects = []
            for f, tool in (("RdramWrite.c", [a.cc]), (LATE, [a.cxx, "-std=c++11"])):
                objects.append(here / (Path(f).name + ".o")); subprocess.run([*tool, *flags, "-c", here / f, "-o", objects[-1]], check=True)
            for f, tool in ((HERE / "n64-late-check.cpp", [a.cxx, "-std=c++11", "-fno-access-control"]), (source / "Graphics/ColorBufferReader.c", [a.cc])):
                objects.append(here / (f.name + ".o")); subprocess.run([*tool, *flags, "-c", f, "-o", objects[-1]], check=True)
            subprocess.run([a.cxx, *objects, "-Wl,--unresolved-symbols=ignore-all", "-o", here / "check"], check=True)
            r = subprocess.run([*shlex.split(a.runner), str(here / "check"), str(pictures)], capture_output=True, text=True, timeout=1800)
            print(f"{name}: {r.stdout.strip() or f'stopped with {r.returncode}'}", flush=True)
            return r.returncode == 0

        good = run("as it is", a.pictures)
        for name, *change in FAULTS:
            good &= not run("planted fault, " + name, min(a.pictures, 2000), change)
    raise SystemExit(0 if good else "not right")


if __name__ == "__main__":
    main()
