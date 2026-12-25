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

    def image(name="SYSTEM", magic=b"hsqs", version=4, used=278_000_000, lists=277_750_000, root=0, last=0, cut=96):
        head = bytearray(96)
        head[0:4] = magic
        struct.pack_into("<HH", head, 28, version, 0)
        struct.pack_into("<Q", head, 32, root << 16 | 40)
        struct.pack_into("<Q", head, 40, used)
        struct.pack_into("<Q", head, 64, lists)
        struct.pack_into("<Q", head, 80, last)
        (tmp / name).write_bytes(head[:cut])
        return tmp / name

    rest = ["idle", "277750000", "250000"]
    # First what the mount reads, like any other read: the last tables, then the root's block.
    assert ask(image(root=100_000, last=277_970_000)) == (0, ["277970000", "30000", "277850000", "8194", *rest])
    assert ask(image(root=249_000, last=277_999_999)) == (0, ["277999999", "1", "277999000", "1000", *rest])
    # Places outside the lists are left out, the lists still come.
    for wrong in (dict(), dict(last=277_750_000), dict(last=278_000_000), dict(last=(1 << 64) - 1),
                  dict(root=250_000, last=277_970_000), dict(root=(1 << 48) - 1, last=277_970_000)):
        assert ask(image(**wrong)) == (0, rest), wrong
    # Past 4 GB, and the largest lists it still takes.
    assert ask(image(used=(5 << 30) + (1 << 20), lists=5 << 30)) == (0, ["idle", str(5 << 30), str(1 << 20)])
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
        status, (last, tail, root, block, _, start, size) = ask(tmp / "real")
        data = (tmp / "real").read_bytes()
        assert status == 0 and int(start) + int(size) == struct.unpack_from("<Q", data, 40)[0]
        # Every list the format names lies inside, only file contents lie before.
        places = [p for p in struct.unpack_from("<6Q", data, 48) if p != (1 << 64) - 1]
        assert min(places) == int(start)
        # The mount reads the lists' own indexes, all from the fragments' on.
        assert sorted(p for p in places if p >= int(last)) == sorted(places)[2:] and int(last) + int(tail) == int(start) + int(size)
        header = struct.unpack_from("<H", data, int(root))[0] & 0x7FFF
        assert int(start) <= int(root) and header + 2 <= int(block) and int(root) + int(block) <= len(data)
    else:
        print("skip - no mksquashfs for a real image")

recipe = (ROOT / "tools/system/early.sh").read_text()
assert "\nearly_tables=0\n" in recipe and recipe.count("early-tables.c") == 1
print("ok - SYSTEM's folder lists in one read, opt-in")
