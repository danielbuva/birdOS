#!/usr/bin/env python3
"""The early reader of SYSTEM's folder lists asks for the part a start reads, once, and leaves
every file alone that isn't a SquashFS of the kind we build. check-start-lists.py finds what a
start reads in a real one."""
from pathlib import Path
import re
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
        return done.returncode, [tuple(map(int, line.split())) for line in done.stdout.splitlines()]

    def image(name="SYSTEM", magic=b"hsqs", version=4, used=278_000_000, lists=277_750_000, names=277_860_000, last=277_990_000, cut=96):
        head = bytearray(96)
        head[0:4] = magic
        struct.pack_into("<HH", head, 28, version, 0)
        struct.pack_into("<Q", head, 40, used)
        struct.pack_into("<3Q", head, 64, lists, names, last)
        (tmp / name).write_bytes(head[:cut])
        return tmp / name

    # Around the place where the names begin, the first inodes, and the end with the last tables.
    KB = 1024
    around, first, end = (277_860_000 - 36*KB, 100*KB), (277_750_000, 4*KB), (277_990_000 - 16*KB, 16*KB + 10_000)
    assert ask(image()) == (0, [around, first, end])
    # Shorter lists: nothing is asked for twice, and nothing outside them.
    assert ask(image(lists=277_850_000)) == (0, [(277_850_000, 10_000 + 64*KB), end])
    assert ask(image(last=277_930_000)) == (0, [around, first, (277_860_000 + 64*KB, 140_000 - 64*KB)])
    assert ask(image(lists=277_859_999, last=277_860_001)) == (0, [(277_859_999, 2), (277_860_001, 139_999)])
    # Past 4 GB, and the largest lists it still takes.
    big = 5 << 30
    assert ask(image(used=big + (1 << 20), lists=big, names=big + 200*KB, last=big + 1000*KB)) == \
        (0, [(big + 164*KB, 100*KB), (big, 4*KB), (big + 984*KB, 40*KB)])
    for wrong in (dict(magic=b"sqsh"), dict(version=3), dict(cut=95), dict(cut=0), dict(lists=0), dict(lists=95),
                  dict(lists=277_860_000), dict(lists=278_000_000), dict(lists=1 << 63), dict(used=0), dict(used=(1 << 64) - 1),
                  dict(lists=278_000_000 - (1 << 20) - 1), dict(names=277_990_000), dict(names=0), dict(names=(1 << 64) - 1),
                  dict(last=278_000_000), dict(last=(1 << 64) - 1), dict(last=0)):
        assert ask(image(**wrong)) == (1, []), wrong
    assert ask(tmp / "missing") == (1, []) == ask() == ask(image(), image())

    if shutil.which("mksquashfs") and shutil.which("zstd"):
        # As large as SYSTEM's lists: 5,000 files, with the paths a start looks at among them.
        tree = tmp / "tree"
        for n in range(5000):
            file = tree / f"usr/share/folder{n % 97}" / f"a file with a name {n * 7919 % 5000}"
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(f"{n}\n")
        for path in ("usr/bin/bash", "usr/lib/systemd/systemd", "usr/lib/libc.so.6", "etc/passwd", "flash/x", "storage/x"):
            (tree / path).parent.mkdir(parents=True, exist_ok=True)
            (tree / path).write_text(path)
        subprocess.run(["mksquashfs", tree, tmp / "real", "-comp", "zstd", "-no-progress", "-quiet"], check=True, stdout=subprocess.DEVNULL)
        status, asked = ask(tmp / "real")
        data = (tmp / "real").read_bytes()
        used, = struct.unpack_from("<Q", data, 40)
        lists, = struct.unpack_from("<Q", data, 64)
        assert status == 0 and all(lists <= at and at + size <= used for at, size in asked) and sum(asked[-1]) == used
        check = [sys.executable, "-B", ROOT / "tools/system/check-start-lists.py"]
        done = subprocess.run([*check, tmp / "real"], capture_output=True, text=True)
        assert done.returncode == 0 and "left out" not in done.stdout and re.match(r"a start reads \d+ pieces", done.stdout), done
        # And it says so when they don't hold everything.
        few = tmp / "few"
        few.mkdir()
        shutil.copy(ROOT / "tools/system/check-start-lists.py", few)
        shutil.copy(ROOT / "tools/system/early-warm.c", few)
        (few / "early-tables.c").write_text(re.sub(r"(#define (?:BEFORE|BEHIND) )\(\d+ ", r"\1(0 ", SOURCE.read_text()))
        done = subprocess.run([sys.executable, "-B", few / "check-start-lists.py", tmp / "real"], capture_output=True, text=True)
        assert done.returncode == 1 and "left out" in done.stdout, done
    else:
        print("skip - no mksquashfs or zstd for a real image")

recipe = (ROOT / "tools/system/early.sh").read_text()
assert "\nearly_tables=0\n" in recipe and recipe.count("early-tables.c") == 1
print("ok - the part of SYSTEM's folder lists that a start reads, opt-in")
