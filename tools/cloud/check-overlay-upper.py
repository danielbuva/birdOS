#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Overlay mounts on ext4 with overlay-known-upper.patch: right, and without a write.

    check-overlay-upper.py QEMU IMAGE DTB [--stock]

QEMU has the h700 machine (tools/cloud/README.md). IMAGE is the uncompressed
kernel. --stock only shows what a kernel without the patch writes. About 10 s.
"""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent


def main():
    stock = "--stock" in sys.argv
    if len(sys.argv) != 4 + stock:
        sys.exit(__doc__)
    qemu, image, dtb = sys.argv[1:4]
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        cc = os.environ.get("CROSS_COMPILE", "aarch64-linux-gnu-") + "gcc"
        subprocess.run([cc, "-O2", "-static", "-Wall", "-o", work / "init", HERE / "overlay-upper-init.c"], check=True)
        archive = subprocess.run(["cpio", "--quiet", "-o", "-H", "newc"], input=b"init\n", cwd=work,
                                 stdout=subprocess.PIPE, check=True).stdout
        (work / "initrd").write_bytes(archive)
        card, out = work / "card", work / "console"
        with open(card, "wb") as file:
            file.truncate(64 << 20)
        subprocess.run(["mkfs.ext4", "-q", "-F", card], check=True)
        guest = subprocess.Popen(
            [qemu, "-M", "h700", "-m", "1G", "-display", "none", "-monitor", "none", "-serial", f"file:{out}",
             "-kernel", image, "-dtb", dtb, "-initrd", work / "initrd",
             "-append", "console=ttyS0,115200 rdinit=/init quiet loglevel=4 panic=-1",
             "-drive", f"if=sd,index=0,format=raw,file={card}"], stdin=subprocess.DEVNULL)
        text, end = "", time.monotonic() + 90
        try:
            while "\nEND" not in text and time.monotonic() < end and guest.poll() is None:
                time.sleep(0.2)
                text = out.read_text(errors="replace").replace("\r", "") if out.exists() else ""
        finally:
            guest.kill()
            guest.wait()
        print(text.strip())
        subprocess.run(["e2fsck", "-fn", card], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    written = [int(n) for n in re.findall(r"(\d+) sectors written", text)]
    if "\nPASS\n" not in text or len(written) != 3 or (not stock and any(written)):
        sys.exit("FAIL")


if __name__ == "__main__":
    main()
