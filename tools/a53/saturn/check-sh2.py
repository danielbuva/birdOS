#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run directed checks on an already built AArch64 Saturn core.

    python3 check-sh2.py control/core
    python3 check-sh2.py trial/core --fault decode

Use only faults for changes applied in NEW_TREE. Each faulty copy must
compile and then fail its own assertion. A signal or timeout is a failure
of the check itself. The source tree and original objects stay untouched.
"""
import argparse
import os
from pathlib import Path
import runpy
import shlex
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parents[1]
COMMON = runpy.run_path(str(TOOLS / "cloud/check-saturn-translator.py"))
FLAGS = COMMON["FLAGS"]

# name, source file, starting point, change and the first assertion it should trip
FAULTS = {
    "decode": ("DynarecSh2.cpp", "void CompileBlocks::BuildInstructionList()", "dsh2_instructions[bits | part] = (u8)i;",
               "dsh2_instructions[bits | part] = (u8)(i + 1);", "decode"),
    "bases": ("DynarecSh2.cpp", "void DynarecSh2::ResetCPU()", "m_pDynaSh2->high = HighWram;",
              "m_pDynaSh2->high = LowWram;", "store and neighbors"),
    "high": ("bird_sh2.h", "static void high_offset(", "ror(value, value, 16);",
             "ror(value, value, 8);", "signed load"),
    "dirty": ("bird_sh2.h", "static void write(", "rrr(0x2a400000 | 20 << 10, 1, 1, 2);",
              "rrr(0x2a400000 | 20 << 10, 1, ZR, 2);", "new translation"),
    "ram": ("bird_sh2.h", "static void ram_read(", "addi(1, 1, 2);", "addi(1, 1, 3);", "load charge"),
    "owner": ("bird_sh2.h", "static void ram_read(", "Fix nested = jump(NE);",
              "Fix nested = jump(EQ);", "nested load"),
    "round": ("bird_sh2.h", "static u32 wait_rounds(", "left / round + 1;", "left / round + 2;", "waiting loop"),
    "charge": ("bird_sh2.h", "static u32 wait_rounds(", "* (rounds - 1);", "* rounds;", "waiting loop"),
}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("tree", type=Path)
    p.add_argument("--fault", nargs="+", choices=FAULTS, default=[])
    p.add_argument("--cc", default="gcc")
    p.add_argument("--cxx", default="g++")
    p.add_argument("--runner", default="")
    a = p.parse_args()
    src = a.tree.resolve() / "yabause/src"
    dyn = src / "sh2_dynarec_devmiyax"
    objects = [o for o in sorted(src.rglob("*.o"))
               if o.name not in ("libretro.c.o", "libretro.o", "DynarecSh2.cpp.o", "DynarecSh2.o")]
    if len(objects) < 50:
        p.error("build the AArch64 core in this tree first")
    actual, = [o for o in dyn.rglob("*.o") if o.name in ("DynarecSh2.cpp.o", "DynarecSh2.o")]
    compiler = [a.cxx, "-std=gnu++11", *FLAGS, f"-I{src}/libretro", f"-I{src}",
                f"-I{src}/libretro/libretro-common/include", f"-I{dyn}"]
    env = {k: v for k, v in os.environ.items() if k != "BIRD_SH2_OLD"}
    with tempfile.TemporaryDirectory(prefix="bird-sh2-edges-") as folder:
        work = Path(folder)
        subprocess.run([*compiler, "-O1", "-c", HERE / "saturn-sh2-edges.cpp", "-o", work / "host.o"], check=True)
        subprocess.run([a.cc, "-O2", "-std=gnu11", *compiler[2:], "-Dmain=unused_main",
                        "-DSH2CoreList=unused_processors", "-c", TOOLS / "system/check-saturn.c",
                        "-o", work / "console.o"], check=True)
        # Link the actual core first. A second pass checks that rebuilding
        # just its translator for the fault tests still gives the same result.
        for fault in [None, "", *a.fault]:
            source = {name: (dyn / name).read_text() for name in ("DynarecSh2.cpp", "bird_sh2.h")}
            if fault:
                name, anchor, old, new, assertion = FAULTS[fault]
                before, found, rest = source[name].partition(anchor)
                if not found or old not in rest:
                    p.error(f"could not insert {fault} fault, check which changes are applied")
                source[name] = before + found + rest.replace(old, new, 1)
            for name, data in source.items():
                (work / name).write_text(data)
            translator = actual
            if fault is not None:
                translator = work / "translator.o"
                subprocess.run([*compiler, "-O3", "-ffast-math", "-DNDEBUG", "-fPIC",
                                "-fno-tree-tail-merge", "-mcpu=cortex-a53", "-c", work / "DynarecSh2.cpp",
                                "-o", translator], check=True)
            subprocess.run([a.cxx, work / "host.o", translator, *objects, work / "console.o",
                            COMMON["WRAP"], "-lm", "-lpthread", "-lGLESv2", "-o", work / "edges"], check=True)
            r = subprocess.run([*shlex.split(a.runner), work / "edges"], capture_output=True, text=True, env=env, timeout=60)
            if not fault and r.returncode == 0 and r.stdout.strip() == "84872 SH-2 checks passed":
                print("original object" if fault is None else "rebuilt object", r.stdout.strip())
            elif fault and r.returncode == 1 and f"{assertion} got " in r.stderr:
                print(f"caught {fault} at {assertion}")
            else:
                raise SystemExit(f"{fault or 'normal'} run failed, exit {r.returncode}\n{r.stdout}{r.stderr}")


if __name__ == "__main__":
    main()
