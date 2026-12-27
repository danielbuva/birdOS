#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare the SCU on two AArch64 builds.

    check-scu.py transfer BEFORE AFTER
    check-scu.py rest BEFORE AFTER

Uses the same platform definitions as check-saturn-translator.py. All injected
faults and executables live in a temporary directory. No games or saves.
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
    p.add_argument("kind", choices=["transfer", "rest"])
    p.add_argument("before", type=Path)
    p.add_argument("after", type=Path)
    p.add_argument("--root", default=HERE.parents[2], type=Path, help="birdOS checkout")
    p.add_argument("--cc", default="gcc")
    p.add_argument("--cxx", default="g++")
    p.add_argument("--runner", default="")
    args = p.parse_args()
    common = runpy.run_path(str(args.root / "tools/cloud/check-saturn-translator.py"))
    src = args.after.resolve() / "yabause/src"
    original = (args.before / "yabause/src/scu.c").read_text()
    flags = [*common["FLAGS"], "-O3", "-mcpu=cortex-a53", "-DNDEBUG", "-fPIC",
             f"-I{src}", f"-I{src}/libretro", f"-I{src}/libretro/libretro-common/include",
             f"-I{src}/musashi", f"-I{src}/libchdr/include"]
    objects = [o for o in sorted(src.rglob("*.o"))
               if o not in (src / "libretro/libretro.c.o", src / "libretro/libretro.o")]
    if len(objects) < 50:
        raise SystemExit("The second tree needs a built core.")
    with tempfile.TemporaryDirectory(prefix="bird-scu-") as tmp:
        work = Path(tmp)

        def compile_c(file, out, *extra):
            subprocess.run([args.cc, *flags, "-std=gnu11", *extra, "-c", file, "-o", out], check=True)

        def run(change="", text=None, fault=""):
            files = objects.copy()
            if change:
                target = [o for o in (src / (change + ".o"), src / (change[:-2] + ".o")) if o in files]
                if len(target) != 1:
                    raise SystemExit(f"Cannot identify {change} in the candidate build.")
                (work / change).write_text(text)
                compile_c(work / change, work / "swap.o")
                files[files.index(target[0])] = work / "swap.o"
            subprocess.run([args.cxx, *files, *wrap, "-lm", "-lpthread", "-lGLESv2",
                            "-o", work / "test"], check=True)
            result = subprocess.run([*shlex.split(args.runner), work / "test"], capture_output=True, timeout=120)
            if fault:
                expected = f"SCU difference in {fault}".encode()
                if result.returncode != 1 or expected not in result.stderr:
                    raise SystemExit(f"Fault was not caught as expected for {fault}, "
                                     f"exit {result.returncode}, {result.stderr!r}")
                print(f"Caught a fault in {fault}.")
            elif result.returncode:
                raise SystemExit(f"SCU check exited {result.returncode}, {result.stderr!r}")
            return result.stdout

        def mutate(source, old, new, fault):
            text = (src / source).read_text()
            if text.count(old) != 1:
                raise SystemExit(f"Cannot find one fault site in {source} for {fault}.")
            run(source, text.replace(old, new), fault)

        compile_c(args.root / "tools/system/check-saturn.c", work / "console.o", "-Dmain=saturn_console_main")
        objects.extend([work / "console.o", work / "check.o"])
        wrap = [common["WRAP"]]
        extra = []
        if args.kind == "transfer":
            test = "transfers.cpp"
            begin = original.index("void SucDmaExec(")
            end = original.index("void SucDmaCheck(", begin)
            old = original[begin:end]
            if "MappedMemoryVideoCopy" in old:
                raise SystemExit("The first tree already has the transfer change.")
            (work / "before.c").write_text('#include "scu.h"\n#include "sh2core.h"\n' +
                                          old.replace("void SucDmaExec(", "void BeforeDmaExec("))
            compile_c(work / "before.c", work / "before.o")
            objects.append(work / "before.o")
            extra.append("-DCHECK_TRANSFER")
            wrap.append("-Wl,--wrap=MappedMemoryVideoCopy")
        else:
            test = "scu-rest.cpp"
        subprocess.run([args.cxx, *flags, *extra, "-std=gnu++11", "-c", HERE / test,
                        "-o", work / "check.o"], check=True)
        if args.kind == "transfer":
            print(run().decode(), end="")
            mutate("memory.c", "T1WriteWord(to, i, T2ReadWord(from, i));",
                   "T1WriteWord(to, i, T2ReadWord(from, i) ^ 1);", "video RAM")
            mutate("memory.c", "write(dst + bytes - 2, T2ReadWord(from, bytes - 2));",
                   "T1WriteWord(to, bytes - 2, T2ReadWord(from, bytes - 2));", "slice, clock, banks or callbacks")
            mutate("scu.c", "*time -= (int)words;", "*time -= (int)words - 1;", "slice, clock, banks or callbacks")
        else:
            old = run("scu.c", original)
            if not old or old != run():
                raise SystemExit("Different SCU registers during the idle and active checks.")
            print("All 4099 SCU and DSP snapshots matched.")
            mutate("scu.c", "       !ScuDsp->ProgControlPort.part.EX)\n      return;",
                   "       1)\n      return;", "active DSP")
            mutate("scu.c", "ScuRegs->dma2.TransferNumber <= 0 &&", "1 &&", "active channel")


if __name__ == "__main__":
    main()
