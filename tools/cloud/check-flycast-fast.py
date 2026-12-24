#!/usr/bin/env python3
"""The sound channels and display lists of flycast-voices.patch and flycast-lists.patch
against the code before them: the same samples, saved states and list memory for random
programs, with registers set at any moment. Builds for AArch64 and runs under qemu.

    check-flycast-fast.py SOURCE    the core's source as cores.sh prepares it, without the two
"""
import argparse
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFINES = """TARGET_LINUX_ARMv8 HOST_CPU=0x20000006 __LIBRETRO__ HAVE_GLSYM_PRIVATE NO_VERIFY LOW_END LOW_RES
NDEBUG HAVE_OPENGLES HAVE_OPENGLES2 HAVE_STDINT_H HAVE_STDLIB_H""".split()
FILES = {"voices": ["core/hw/aica/sgc_if.cpp"], "lists": ["core/hw/pvr/ta.cpp", "core/hw/pvr/ta_ctx.h", "core/hw/pvr/pvr_mem.cpp"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", type=Path)
    parser.add_argument("--cxx", default="aarch64-linux-gnu-g++")
    parser.add_argument("--qemu", default="qemu-aarch64")
    parser.add_argument("--rounds", type=int, default=6)
    a = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        for tree in ("old", "new"):
            shutil.copytree(a.source / "core", work / tree / "core", ignore=shutil.ignore_patterns("*.o", "*.so"))
        for name in FILES:
            subprocess.run(["patch", "-s", "-p1", "--fuzz=0", "-i", ROOT / f"tools/system/flycast-{name}.patch"], cwd=work / "new", check=True)
        # The table of vertex types, without the rest of ta_vtx.cpp
        text = (work / "old/core/hw/pvr/ta_vtx.cpp").read_text()
        first = text.index("	static u32 poly_data_type_id(PCW pcw)")
        last = re.compile(r"^	}\n", re.M).search(text, text.index("	static u32 poly_header_type_size(PCW pcw)")).end()
        table = text[text.index("TaTypeLut::TaTypeLut()"):]
        (work / "lut.h").write_text("const u32 SZ32 = 1, SZ64 = 2;\nstruct FifoSplitter {\n" + text[first:last] + "};\n" + table[:table.index("\n}\n") + 3])
        for name, files in FILES.items():
            programs = []
            for tree in ("old", "new"):
                core = work / tree / "core"
                programs.append(work / f"{name}-{tree}")
                subprocess.run([a.cxx, "-static", "-fPIC", "-w", "-O3", "-mcpu=cortex-a53", "-ffast-math", "-fno-strict-aliasing", "-fpermissive",
                                "-fno-rtti", "-fno-operator-names", *(f"-D{d}" for d in DEFINES), f"-DOLD={int(tree == 'old')}",
                                f'-D{name.upper()}="{work / tree / files[0]}"',
                                *(f"-I{core / d}" for d in ("libretro", ".", "deps", "libretro-common/include", "hw/aica", "hw/pvr")), f"-I{work}",
                                ROOT / f"tools/cloud/flycast-{name}-check.cpp", "-o", programs[-1]], check=True)
            runs = [["play", "20000" if name == "voices" else "20"]]
            runs += [["fuzz", str(n), *(["1000000"] if name == "voices" else [])] for n in range(1, (a.rounds if name == "voices" else 3) + 1)]
            for run in runs:
                old, new = (subprocess.run([a.qemu, p, *run], capture_output=True, text=True, check=True).stdout for p in programs)
                if not old.strip() or old != new:
                    raise SystemExit(f"{name}: another result after {' '.join(run)}: {old.strip()} and {new.strip()}")
            print(f"ok - {name}: the same results in {len(runs)} runs")


if __name__ == "__main__":
    main()
