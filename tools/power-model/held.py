#!/usr/bin/env python3
"""Is a button that was held while the lid closed still held after the wake, or a stick, and does the game's menu open?

usage: held.py --kernel IMAGE   any arm64 kernel with evdev and uinput built in, such as Ubuntu's (unpacked)

Starts it in QEMU with held.c, the real bird-fixed-controls and the real grab of bird-standby. About 20 seconds.
"""
# SPDX-License-Identifier: GPL-2.0-or-later
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CC = ["aarch64-linux-gnu-gcc", "-static", "-O1", "-w", "-I", str(ROOT/"launcher")]
WANT = ["menu tapped ready game", "menu lid ready no", "game right down", "game stick 1800", "game menu down", "game menu up", "game right up",
        "game stick 0", "game select down", "game start down"]


def main():
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--kernel", required=True)
    kernel = ask.parse_args().kernel
    with tempfile.TemporaryDirectory() as folder:
        top = Path(folder)
        root = top/"root"
        for name in ("usr/bin", "flash/bird", "dev", "sys", "proc", "run/bird"):
            (root/name).mkdir(parents=True)
        source = (ROOT/"tools/system/bird-standby.c").read_text()
        (top/"standby.h").write_text(source[source.index("static bool wake_input"):source.index("/* Watch before the first read.")])
        subprocess.run([*CC, "-I", folder, "-o", root/"init", HERE/"held.c"], check=True)
        subprocess.run([*CC, "-ffreestanding", "-fno-stack-protector", "-nostdlib", "-o", root/"controls",
                        ROOT/"kernel/rocknix/stock-root/bird-fixed-controls.c"], check=True)
        for name in ("usr/bin/bird-scope", "flash/bird/bird-emergency-recover.sh", "flash/bird/bird-fixed-control-exit.sh"):
            shutil.copy2(root/"init", root/name)
        names = "\n".join(str(p.relative_to(root)) for p in root.rglob("*"))
        with open(top/"initrd", "wb") as out:
            subprocess.run(["cpio", "-o", "-H", "newc", "--quiet"], cwd=root, input=names.encode(), stdout=out, check=True)
        said = subprocess.run(["qemu-system-aarch64", "-M", "virt", "-cpu", "cortex-a53", "-m", "512", "-nographic",
                               "-kernel", kernel, "-initrd", top/"initrd", "-no-reboot",
                               "-append", "console=ttyAMA0 quiet panic=-1"],
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300).stdout
    got = [line.split("HELD ", 1)[1].strip() for line in said.splitlines() if "HELD " in line]
    print("\n".join(got) or said[-2000:])
    good = [g for g in got if not g.startswith("runs")] == WANT and [g for g in got if g.startswith("runs")] == ["runs bird-scope exit"]
    print("nothing stays held" if good else "FAULT: a button stays held after the wake, or the menu opens")
    return not good


if __name__ == "__main__":
    sys.exit(main())
