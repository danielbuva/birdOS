#!/usr/bin/env python3
"""The early reader of SYSTEM's folder lists asks for the part a start reads, once, and leaves
every file alone that isn't a SquashFS of the kind we build. check-start-lists.py finds what a
start reads in a real one. With -DBIRD_STORAGE_TOO=1 or 2 it asks for the same on /storage: every block that
the way to each path of early-warm.c takes, as debugfs names them, nothing beside them but
the inodes next to them, and it leaves a damaged file system alone."""
from pathlib import Path
import random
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
    prefix = 0, 64*KB
    assert ask(image()) == (0, [around, first, end, prefix])
    # A small synthetic image must not read across the data boundary.
    assert prefix not in ask(image(used=65000, lists=4096, names=4500, last=61000))[1]
    # Shorter lists: nothing is asked for twice, and nothing outside them.
    assert ask(image(lists=277_850_000)) == (0, [(277_850_000, 10_000 + 64*KB), end, prefix])
    assert ask(image(last=277_930_000)) == (0, [around, first, (277_860_000 + 64*KB, 140_000 - 64*KB), prefix])
    assert ask(image(lists=277_859_999, last=277_860_001)) == (0, [(277_859_999, 2), (277_860_001, 139_999), prefix])
    # Past 4 GB, and the largest lists it still takes.
    big = 5 << 30
    assert ask(image(used=big + (1 << 20), lists=big, names=big + 200*KB, last=big + 1000*KB)) == \
        (0, [(big + 164*KB, 100*KB), (big, 4*KB), (big + 984*KB, 40*KB), prefix])
    for wrong in (dict(magic=b"sqsh"), dict(version=3), dict(cut=95), dict(cut=0), dict(lists=0), dict(lists=95),
                  dict(lists=277_860_000), dict(lists=278_000_000), dict(lists=1 << 63), dict(used=0), dict(used=(1 << 64) - 1),
                  dict(lists=278_000_000 - (1 << 20) - 1), dict(names=277_990_000), dict(names=0), dict(names=(1 << 64) - 1),
                  dict(last=278_000_000), dict(last=(1 << 64) - 1), dict(last=0)):
        assert ask(image(**wrong)) == (1, []), wrong
    assert ask(tmp / "missing") == (1, []) == ask() == ask(image(), image(), image())
    assert ask(image(), tmp / "missing") == ask(image())    # the program without /storage leaves its name alone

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

    if shutil.which("mke2fs") and shutil.which("debugfs"):
        BLOCK, volume, tree = 4096, tmp / "STORAGE.img", tmp / "storage"
        text = (ROOT / "tools/system/early-warm.c").read_text()

        def names(table):
            body = re.search(rf"\b{table}\[\] = \{{(.*?)\}};", text, re.S)[1]
            body = body.replace("PROFILE ", '".config/profile.d/" ').replace("CONFIG ", '".config/" ')
            return ["".join(re.findall(r'"([^"]*)"', x)) for x in body.split(",") if '"' in x]

        opened = names("next_storage") + [".update"] + names("next_folders")
        files, looked = names("next_files") + names("read_files"), names("next_looks") + names("looked_at")
        assert len(files) >= 15 and len(looked) >= 24
        for path in opened + looked:
            (tree / path).mkdir(parents=True, exist_ok=True)
        for n, path in enumerate(files + [f".config/more/{i % 7}/file {i}" for i in range(900)]):
            (tree / path).parent.mkdir(parents=True, exist_ok=True)
            (tree / path).write_text("x" * (n * 7001 % 90000 if n < 40 else 9))
        gone = [files.pop(3), looked.pop(2)]
        (tree / gone[0]).unlink()
        shutil.rmtree(tree / gone[1])
        # Count successful reads and failed attempts alike, including repeats.
        wrapper = tmp / "count.c"
        wrapper.write_text(r"""
#include <stdio.h>
#include <unistd.h>
static ssize_t counted(int fd, void *out, size_t size, off_t at) {
    printf("read %llu %zu\n", (unsigned long long)at, size);
    return pread(fd, out, size, at);
}
#define pread counted
#include "early-tables.c"
""")
        for mode in ("1", "2"):
            subprocess.run([CC, "-DBIRD_HOST", "-DBIRD_STORAGE_TOO=" + mode, "-O1", "-fsanitize=address,undefined",
                            "-fno-sanitize-recover=all", "-Wall", "-Wextra", "-Werror", "-I", SOURCE.parent, wrapper,
                            "-o", tmp / mode], check=True)

        def calls(mode):
            done = subprocess.run([tmp / mode, image(), volume], capture_output=True, text=True, timeout=20)
            assert done.returncode == 0 and not done.stderr, done
            lines = done.stdout.splitlines()
            return ([tuple(map(int, line.split())) for line in lines if not line.startswith("read ")],
                    [line for line in lines if line.startswith("read ")])

        def both(count=False):
            old, before = calls("1")
            lines, after = calls("2")
            # No larger hints or new reads. First use of every range stays in order.
            assert list(dict.fromkeys(old)) == list(dict.fromkeys(lines))
            assert list(dict.fromkeys(before)) == list(dict.fromkeys(after))
            assert len(lines) <= len(old) and len(after) <= len(before)
            if count:
                assert len(lines) * 2 < len(old) and len(after) * 2 < len(before)
                print(f"storage requests {len(old)-4} to {len(lines)-4}, reads {len(before)-1} to {len(after)-1}")
            assert lines[:4] == [around, first, end, prefix]
            assert all(at % BLOCK == size % BLOCK == 0 < size for at, size in lines[4:])
            return {b for at, size in lines[4:] for b in range(at // BLOCK, (at + size) // BLOCK)}

        assert both() == set()      # no /storage
        for options in ("metadata_csum_seed", "^metadata_csum,^64bit"):
            volume.unlink(missing_ok=True)
            subprocess.run(["mke2fs", "-q", "-t", "ext4", "-b", "4096", "-I", "256", "-O", options, "-N", "16384", "-d", tree, volume, "64M"], stdout=subprocess.DEVNULL,
                           check=True)

            def tell(command):
                return subprocess.run(["debugfs", "-R", command, volume], check=True, capture_output=True, text=True).stdout

            want, near = set(), set()
            for path in ["<8>"] + opened + looked + files + gone:
                for part in [path] if path == "<8>" else ["/"] + ["/".join(path.split("/")[:i + 1]) for i in range(path.count("/") + 1)]:
                    if part in gone:
                        continue
                    place_of = int(re.search(r"located at block (\d+)", tell(f'imap "{part}"'))[1])
                    want.add(place_of)
                    near |= set(range(place_of - 32, place_of + 33))
                    blocks = list(map(int, tell(f'blocks "{part}"').split()))
                    want |= set(blocks[:1] if part == "<8>" else blocks[:16] if part in files else [] if part in looked else blocks[:8])
            asked = both(count=True)
            assert want <= asked and asked - want <= near, (options, want - asked, asked - want - near)
        # Whatever is damaged, it ends.
        whole = volume.read_bytes()
        chance = random.Random(5)
        for n in range(150):
            data = bytearray(whole)
            blocks = [0, 0, 1, *want]
            for _ in range(chance.choice((1, 4, 60))):
                at = chance.choice(blocks) * BLOCK
                at += 1024 + chance.randrange(300) if at == 0 else chance.randrange(BLOCK)
                data[at] = chance.choice((0, 1, 255, chance.randrange(256)))
            volume.write_bytes(data[:chance.choice((len(data),) * 5 + (5000, 9000))])
            both()
    else:
        print("skip - no mke2fs or debugfs for /storage")

recipe = (ROOT / "tools/system/early.sh").read_text()
assert re.search("^early_tables=[123]$", recipe, re.M) and recipe.count("early-tables.c") == 1
assert '-DBIRD_STORAGE_TOO="$((early_tables - 1))"' in recipe
# The card's tools rename the storage file in the hooks, so its place comes from there. A name in the program would find nothing.
hook = (ROOT / "kernel/rocknix/stock-root/post-flash.sh").read_text()
assert '/usr/sbin/bird-tables "$SYSTEM_SOURCE" "$STORAGE_SOURCE" || :\n' in hook and "ROCKNIX-STORAGE" not in SOURCE.read_text()
print("ok - the part of SYSTEM's folder lists that a start reads")
