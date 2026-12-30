#!/usr/bin/env python3
"""Q6c: ordinary exact requested-file selection after real scan/sort."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
KIT = ROOT / "apps/kit"
CC = shutil.which("clang") or shutil.which("gcc")
if not CC or sys.platform != "linux":
    print("SKIP: native file browser needs Linux and compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-files-select-work-") as tmp:
    temp = Path(tmp)
    card = temp / "card"
    directory = card / "Downloads"
    directory.mkdir(parents=True)
    for i in range(20000):
        (directory / f"Example{i:05d}.txt").touch()
    other = directory / "example10000.txt"
    other.touch()
    if len(list(directory.iterdir())) != 20001:
        print("SKIP: this filesystem does not distinguish case")
        sys.exit(77)
    exe = temp / "files"
    subprocess.run([CC, "-std=gnu11", "-O2", "-ffunction-sections",
                    "-fdata-sections", "-Wl,--gc-sections", "-I", KIT, "-I", ROOT / "tools/phone",
                    "-o", exe, Path(__file__).with_name("files-select-work-host.c"),
                    KIT / "bird-kit.c", KIT / "qrcodegen.c"], check=True)
    subprocess.run([exe, card], check=True, timeout=30)
