#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""tools/bench/folder-first.c finds folders on an exFAT volume by itself, stops at a name that isn't
there, and no build contains it."""
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CC = shutil.which("cc")
if not CC or sys.platform != "linux":
    print("SKIP: no C compiler or not Linux")
    sys.exit(77)
SIZE, HEAP = 128 << 10, 59731           # as on a card: the heap doesn't begin on a page
where = lambda cluster: HEAP*512 + (cluster-2)*SIZE


def entry(name, cluster, folder=True):
    names = [name[i:i+15] for i in range(0, len(name), 15)]
    out = struct.pack("<BBHH26x", 0x85, 1+len(names), 0, 0x10 if folder else 0x20)
    out += struct.pack("<BBBBHHQIIQ", 0xc0, 3, 0, len(name), 0, 0, SIZE, 0, cluster, SIZE)
    return out + b"".join(b"\xc1\0" + n.encode("utf-16le").ljust(30, b"\0") for n in names)


with tempfile.TemporaryDirectory() as directory:
    tmp = Path(directory)
    subprocess.run([CC, "-DBIRD_HOST", "-O1", "-Wall", "-Wextra", "-Werror", ROOT/"tools/bench/folder-first.c",
                    "-o", tmp/"first"], check=True)
    with open(tmp/"card", "wb") as f:
        boot = bytearray(512)
        boot[3:11] = b"EXFAT   "
        struct.pack_into("<5I", boot, 80, 128, 59603, HEAP, 100, 11)
        boot[108:110] = b"\x09\x08"
        f.write(boot)
        for cluster, entries in {
                11: [b"\x81".ljust(32, b"\0"), b"\x05".ljust(32, b"\0"), entry("Bird", 12), entry("ROMS", 20, False)],
                12: [entry("runtimes", 30), entry("runtime", 13)],
                13: [entry("v0.1.0-alpha.1-i4c5c0d5", 14)], 14: [entry("SYSTEM", 15, False)]}.items():
            f.seek(where(cluster))
            f.write(b"".join(entries).ljust(4096, b"\0"))
        f.truncate(where(40))

    def first(*args):
        run = subprocess.run([tmp/"first", *args], cwd=tmp, text=True, stdout=subprocess.PIPE)
        return run.returncode, run.stdout.split("\n")[:-1]

    assert first("card", "Bird/runtime/v0.1.0-alpha.1-i4c5c0d5", "bird", "") == (0, [
        f"Bird/runtime/v0.1.0-alpha.1-i4c5c0d5 {where(14)}", f"bird {where(12)}", f" {where(11)}"])
    assert first("card", "ROMS", "Bird/no/deeper", "Bir") == (0, [])
    assert first("card")[0] == first("nothing", "Bird")[0] == 1
    (tmp/"other").write_bytes(bytes(4096))
    assert first("other", "Bird")[0] == 2

for script in ("early.sh", "console.sh", "compose.sh"):
    assert "folder-first" not in (ROOT/"tools/system"/script).read_text()
print("ok - folders are found on a volume like the card's")
