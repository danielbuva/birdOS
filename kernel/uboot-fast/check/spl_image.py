# SPDX-License-Identifier: GPL-2.0-or-later
"""Bind emulator symbols to the first stage actually in a packaged loader."""
import hashlib
from importlib import import_module
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

BASE = 0x20000
SIZE = 40960
PLACES = b"BPLC" + bytes(28)      # as fixed-places.patch leaves them
ACCEPTED_SPL = "029319b059fa79b3d34406e5b83397ab67ba18dce598bfce17bbdc2bc4c0f667"


def linked(elf, base, image):
    """Accept symbols only for a byte-matching image from the same build."""
    prefix = os.getenv("CROSS_COMPILE", "llvm-" if shutil.which("llvm-objcopy") else "aarch64-linux-gnu-")
    # arch/arm/config.mk omits .hash. Proper fills section gaps with 0xff,
    # scripts/Makefile.xpl leaves them zero. mksunxiboot pads SPL to 40 KiB.
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "flat.bin"
        opts = [] if base == BASE + 96 else ["--gap-fill=0xff"]
        subprocess.run([prefix + "objcopy", "-O", "binary", "-R", ".hash", *opts, elf, out], check=True)
        data = out.read_bytes()
    if base == BASE + 96:
        data = data.ljust(len(image), b"\0")
    at = data.find(PLACES)
    if at >= 0:     # fixed-places: package.py wrote these 28 bytes after linking
        data = data[:at] + image[at:at + len(PLACES)] + data[at + len(PLACES):]
    if data != image:
        raise ValueError(f"{elf}: linked bytes differ from the loader")
    nm = subprocess.check_output([prefix + "nm", "--defined-only", elf], text=True)
    sym = {f[2]: int(f[0], 16) for f in (line.split() for line in nm.splitlines()) if len(f) == 3}
    if sym["_start"] != base:
        raise ValueError(f"{elf}: wrong link address")
    return sym


class Package:
    def __init__(self, folder):
        if not __debug__:
            raise RuntimeError("linked loader checks require Python assertions (remove -O)")
        raw = (folder / "loader.bin").read_bytes()
        length, _ = import_module("fel-image").spl_header(raw)
        if length != SIZE and not (folder / "rom-length").is_file():     # made by rom-length.py
            raise ValueError(f"{folder}: expected a {SIZE}-byte SPL")
        start = max(length, 32768)      # where sunxi-fel looks, and rom-length.py leaves the package
        if any(raw[length:start]):
            raise ValueError(f"{folder}: something lies between the first stage and its package")
        self.spl, self.fit = raw[:length], raw[start:]
        self.sector = 16 + start // 512
        self.digest = hashlib.sha256(self.spl).hexdigest()
        self.sym = linked(folder / "spl.elf", BASE + 96, self.spl[96:])
        self.used = self.sym["_end"] - BASE
        if not (self.sym["_start"] == BASE + 96 < BASE + self.used <= BASE + length
                and self.sym["__bss_start"] == 0x4ff80000
                and self.sym["__bss_end"] <= 0x50000000):
            raise ValueError(f"{folder}: unexpected SRAM or BSS layout")
