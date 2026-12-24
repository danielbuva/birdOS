#!/usr/bin/env python3
"""The early reader of SYSTEM's folder lists asks for exactly those lists, once, and leaves
every file alone that isn't a SquashFS of the kind we build."""
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CC = shutil.which("cc")
if not CC:
    print("SKIP: no C compiler")
    sys.exit(77)
SOURCE = ROOT / "tools/system/early-tables.c"
with tempfile.TemporaryDirectory() as directory:
    tmp = Path(directory)
    subprocess.run([CC, "-DBIRD_HOST", "-O1", "-Wall", "-Wextra", "-Werror", SOURCE, "-o", tmp / "tables"], check=True)

    def ask(*files):
        done = subprocess.run([tmp / "tables", *files], capture_output=True, text=True)
        return done.returncode, done.stdout.split()

    def image(name="SYSTEM", magic=b"hsqs", version=4, used=278_000_000, lists=277_750_000, cut=96):
        head = bytearray(96)
        head[0:4] = magic
        struct.pack_into("<HH", head, 28, version, 0)
        struct.pack_into("<Q", head, 40, used)
        struct.pack_into("<Q", head, 64, lists)
        (tmp / name).write_bytes(head[:cut])
        return tmp / name

    assert ask(image()) == (0, ["277750000", "250000"])
    # Past 4 GB, and the largest lists it still takes.
    assert ask(image(used=(5 << 30) + (1 << 20), lists=5 << 30)) == (0, [str(5 << 30), str(1 << 20)])
    for wrong in (dict(magic=b"sqsh"), dict(version=3), dict(cut=95), dict(cut=0), dict(lists=0), dict(lists=95),
                  dict(lists=278_000_000), dict(lists=1 << 63), dict(used=0), dict(used=(1 << 64) - 1),
                  dict(lists=278_000_000 - (1 << 20) - 1)):
        assert ask(image(**wrong)) == (1, []), wrong
    assert ask(tmp / "missing") == (1, []) == ask() == ask(image(), image())

    if shutil.which("mksquashfs"):
        tree = tmp / "tree"
        for n in range(200):
            (tree / f"folder{n % 9}").mkdir(parents=True, exist_ok=True)
            (tree / f"folder{n % 9}" / f"file{n}").write_text(f"{n}\n" * 50)
        subprocess.run(["mksquashfs", tree, tmp / "real", "-no-progress", "-quiet"], check=True,
                       stdout=subprocess.DEVNULL)
        status, (start, size) = ask(tmp / "real")
        data = (tmp / "real").read_bytes()
        assert status == 0 and int(start) + int(size) == struct.unpack_from("<Q", data, 40)[0]
        # Every list the format names lies inside, only file contents lie before.
        places = [p for p in struct.unpack_from("<6Q", data, 48) if p != (1 << 64) - 1]
        assert min(places) == int(start)
    else:
        print("skip - no mksquashfs for a real image")

recipe = (ROOT / "tools/system/early.sh").read_text()
assert "\nearly_tables=0\n" in recipe and recipe.count("early-tables.c") == 1
print("ok - SYSTEM's folder lists in one read, opt-in")
