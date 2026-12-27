#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check which emulated picture first shows a change in the A button."""
import argparse
import csv
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

from compare import MODES

LAB = Path(__file__).resolve().parent
PROGRAMS = LAB.parent / "programs"
sys.path.insert(0, str(PROGRAMS))
from pack import pack

# Long holds on each colour followed by isolated presses and releases.
BUTTONS = bytes(map(int, "0" * 12 + "1111111100000010110010100101010101100111000110011001000001111010010101" + "0" * 8))
# Frame hashes on the state-arrays control, indexed by A released/pressed.
TOP = ("eb9960a318100383", "b15bb0f069d06783")
BOTTOM = ("5bb0aeb3da020383", "f5f0bd4afc660383")


def compile_arm(folder, cc, cpu, source):
    target = "arm946e-s" if cpu == 9 else "arm7tdmi"
    out = folder / f"arm{cpu}.bin"
    subprocess.run([cc, "--target=arm-none-eabi", f"-mcpu={target}", "-marm", "-ffreestanding",
                    "-Os", "-Wall", "-Wextra", "-nostdlib", "-I", PROGRAMS, "-fuse-ld=lld",
                    f"-Wl,-T,{PROGRAMS}/link{cpu}.ld", "-Wl,--oformat=binary",
                    PROGRAMS / f"start{cpu}.S", source, "-o", out], check=True)
    return out.read_bytes()


def check(file):
    with file.open() as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    if len(rows) != len(BUTTONS):
        raise SystemExit(f"got {len(rows)} pictures instead of {len(BUTTONS)}")
    for i, row in enumerate(rows):
        if int(row["frame"]) != i or int(row["faults7"]) or int(row["faults9"]):
            raise SystemExit(f"missing picture or CPU fault at {i}")
        if i < 2:
            continue
        if int(row["polys"]) != 2:
            raise SystemExit(f"expected two 3D polygons in picture {i}")
        # The palette changes on this picture, the submitted geometry
        # goes through the next swap. Check both releases and presses.
        if row["bot"] != BOTTOM[BUTTONS[i]] or row["top"] != TOP[BUTTONS[i - 1]]:
            raise SystemExit(f"unexpected picture {i}, 2D {row['bot']} 3D {row['top']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("builds", nargs="+", type=Path, help="CMake build directories with dsperate-headless")
    parser.add_argument("--clang", default="clang")
    parser.add_argument("--qemu")
    parser.add_argument("--modes", nargs="+", choices=list(MODES), default=["whole", "pool3"])
    parser.add_argument("--negative", action="store_true", help="test the older line 0 boundary, expect failure")
    args = parser.parse_args()
    runner = [args.qemu] if args.qemu else []
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        arm9 = compile_arm(folder, args.clang, 9, LAB / "response.c")
        arm7 = compile_arm(folder, args.clang, 7, PROGRAMS / "idle7.c")
        rom, log = folder / "response.nds", folder / "buttons.dsin"
        rom.write_bytes(pack("response", arm9, arm7))
        log.write_bytes(struct.pack("<4sIII", b"DSIN", 1, len(BUTTONS), 0)
                        + b"".join(struct.pack("<H6x", b) for b in BUTTONS))
        for build in args.builds:
            exe = (build / "src/frontend/headless/dsperate-headless").resolve()
            for mode in args.modes:
                env = {k: v for k, v in os.environ.items() if not k.startswith("DS_")}
                env.update({k: str(v) for k, v in MODES[mode].items()})
                env["DS_STOP"] = "line0" if args.negative else "vblank"
                for core in ("jit", "interp"):
                    print(build, mode, core, flush=True)
                    sweep = folder / "sweep"
                    cmd = [*runner, exe, "--direct", rom, "--replay", log, "--sweep-log", sweep]
                    if core == "interp":
                        cmd.append("--interp")
                    run = subprocess.run(cmd, cwd=folder, env=env, capture_output=True)
                    if run.returncode:
                        raise SystemExit(run.stderr.decode(errors="replace"))
                    check(sweep)
                    print(f"{len(BUTTONS)} pictures, 2D on press, 3D after one swap", flush=True)


if __name__ == "__main__":
    main()
