#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The reader ahead (tools/system/early-ahead.c) asks for what the first check and the exFAT mount read.

Runs it on a FAT volume and a small exFAT volume and compares with what the real check reads there.
It may write nothing, may not start before its mark, and has to end well on any damaged volume."""
import os
from pathlib import Path
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
for tool in ("cc", "mformat", "mcopy", "mmd", "fsck.fat"):
    if not shutil.which(tool):
        print(f"SKIP: {tool} is not installed")
        sys.exit(77)
if sys.platform != "linux":
    print("SKIP: looks into the reads with LD_PRELOAD")
    sys.exit(77)

SHIM = r"""
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
static long volume(int fd) { struct stat st; return fstat(fd, &st) ? 0 : (long)st.st_ino; }
static void say(const char *what, long a, long b, long c)
{
    char line[96];
    int n = snprintf(line, sizeof line, "%s %ld %ld %ld\n", what, a, b, c);
    if (write(2, line, (size_t)n)) {}
}
ssize_t pread(int fd, void *to, size_t n, off_t at)
{
    static ssize_t (*real)(int, void *, size_t, off_t);
    if (!real) real = dlsym(RTLD_NEXT, "pread");
    say("read", volume(fd), at, (long)n);
    return real(fd, to, n, at);
}
int posix_fadvise(int fd, off_t at, off_t n, int advice)
{
    if (advice == POSIX_FADV_WILLNEED) say("ask", volume(fd), at, n);
    return 0;
}
int open(const char *path, int flags, ...)
{
    static int (*real)(const char *, int, ...);
    va_list more;
    va_start(more, flags);
    int mode = flags & O_CREAT ? va_arg(more, int) : 0;
    va_end(more);
    if (!real) real = dlsym(RTLD_NEXT, "open");
    say(strstr(path, "mark") ? "mark" : "open", flags & (O_ACCMODE | O_CREAT), 0, 0);
    return real(path, flags, mode);
}
"""

tmp = Path(tempfile.mkdtemp(prefix="bird-ahead."))
ENV = dict(os.environ, MTOOLS_SKIP_CHECK="1", EARLY_FATSEAL_FSCK=shutil.which("fsck.fat"))


def run(*args, **more):
    return subprocess.run([str(a) for a in args], env=dict(ENV, **more.pop("env", {})), check=more.pop("check", True), **more)


(tmp / "shim.c").write_text(SHIM)
run("cc", "-shared", "-fPIC", "-O1", tmp / "shim.c", "-o", tmp / "shim.so", "-ldl")
WARN = "-O1", "-Wall", "-Wextra", "-Werror", "-DEARLY_FATSEAL_HOST"
run("cc", *WARN, ROOT / "tools/system/early-ahead.c", "-o", tmp / "ahead")
run("cc", *WARN, ROOT / "tools/system/early-fatseal.c", "-o", tmp / "fsck.vfat")
checked = tmp / "ahead-checked"
if run("cc", *WARN, "-fsanitize=address,undefined", "-fno-sanitize-recover=all", ROOT / "tools/system/early-ahead.c", "-o", checked,
       check=False, capture_output=True).returncode:
    checked = tmp / "ahead"
    print("skip - no address sanitizer here, damaged volumes run without it")

# BIRD as the image makes it, sealed by the first check.
bird = tmp / "bird"
run("mformat", "-i", bird, "-C", "-T", 262144, "-F", "-c", "2", "-v", "BIRD", "::", stdout=subprocess.DEVNULL)
(tmp / "file").write_bytes(os.urandom(9000))
folders = ["::a", "::a/b", "::a/b/c", "::d", "::bird-releases"] + [f"::d/{i}" for i in range(20)]
run("mmd", "-i", bird, *folders)
run("mcopy", "-i", bird, tmp / "file", "::a/b/c/a-long-name.bin")
run(tmp / "fsck.vfat", "-p", "-a", bird, stdout=subprocess.DEVNULL)

# exFAT with what the way to SYSTEM needs. Clusters of 4 KiB, 1,000 of them.
CLUSTER, COUNT, TABLE, HEAP = 4096, 1000, 128, 256


def entries(name, first, size, folder):
    units = name.encode("utf-16-le")
    parts = [units[i:i+30].ljust(30, b"\0") for i in range(0, len(units), 30)]
    return (struct.pack("<BBHH26x", 0x85, 1+len(parts), 0, 0x10 if folder else 0x20) +
            struct.pack("<BBxB4xQ4xIQ", 0xc0, 3, len(name), size, first, size) +
            b"".join(b"\xc1\0" + x for x in parts))


def exfat(root=5):
    body = bytearray(HEAP*512 + COUNT*CLUSTER)
    boot = bytearray(512)
    boot[:11] = b"\xeb\x76\x90EXFAT   "
    struct.pack_into("<QQIIIIII", boot, 64, 0, len(body)//512, TABLE, 128, HEAP, COUNT, root, 0x1234)
    boot[108:112] = bytes((9, 3, 1, 0x80))
    boot[510:] = b"\x55\xaa"
    body[:512] = boot

    def put(cluster, data):
        at = HEAP*512 + (cluster-2)*CLUSTER
        body[at:at+len(data)] = data

    put(root, struct.pack("<BB18xIQ", 0x81, 0, 2, 125) + struct.pack("<BB18xIQ", 0x82, 0, 3, 5836) + b"\x83\4B\0I\0R\0D\0".ljust(32, b"\0") +
        entries("ROMS", 20, CLUSTER, True) + entries("a-file", 21, 99, False) + entries("bird", 22, CLUSTER, True))
    put(22, entries("state", 30, CLUSTER, True) + entries("Runtime", 31, CLUSTER, True) + entries("namespace-v1.tsv", 32, 53, False))
    put(31, entries("v0.1.0-a-release-with-a-long-name", 40, CLUSTER, True))
    put(40, entries("ROCKNIX-SYSTEM", 50, 400000, False))
    return bytes(body)


data = tmp / "data"
data.write_bytes(exfat())


def watch(*command, status=0):
    done = run(*command, env={"LD_PRELOAD": str(tmp / "shim.so")}, check=False, capture_output=True, text=True, timeout=20)
    assert done.returncode == status, (command, done)
    return [(w, int(a), int(b), int(c)) for w, a, b, c in (x.split() for x in done.stderr.splitlines())]


before = bird.read_bytes(), data.read_bytes()
real = watch(tmp / "fsck.vfat", "-p", "-a", bird)
seen = watch(tmp / "ahead", tmp / "mark1", bird, tmp / "nothing", data)
assert (bird.read_bytes(), data.read_bytes()) == before and (tmp / "mark1").read_bytes() == b""
# Opened for reading only, and the mark comes before the first byte.
assert [x[1] for x in seen if x[0] == "open"] == [os.O_RDONLY]*3
assert [x[0] for x in seen][:4] == ["open", "open", "open", "mark"] and sum(x[0] == "mark" for x in seen) == 1
one, two = bird.stat().st_ino, data.stat().st_ino
# BIRD: what the check reads, in its order. The check itself then compares the seal once more.
same = [x for x in seen if x[1] == one and x[0] in ("read", "ask")]
check = [x for x in real if x[1] == one and x[0] in ("read", "ask")]
assert len(same) > 60 and check[:len(same)] == same and len(check) - len(same) == 1, (len(same), len(check))
# Every folder was asked for before it was read, but the root folder.
asked, unasked = set(), []
for what, _, where, size in same:
    if what == "ask":
        asked.add(where)
    elif where >= (32 + 2*struct.unpack_from("<I", before[0], 36)[0])*512 and where not in asked:
        unasked.append(where)
assert len(asked) == len(folders) and len(unasked) == 1
# The data partition: all that the mount and the way to SYSTEM read.
got = [(where, where+size) for what, inode, where, size in seen if inode == two]


def heap(cluster):
    return HEAP*512 + (cluster-2)*CLUSTER


need = [(0, 12*512), (TABLE*512, TABLE*512 + 512), (heap(5), heap(5) + 512), (heap(2), heap(2) + 125), (heap(3), heap(3) + 5836)] + \
    [(heap(x), heap(x) + CLUSTER) for x in (20, 22, 30, 31, 40)]
for a, b in need:
    assert any(x <= a and b <= y for x, y in got), (a, b, got)
assert not any(x < heap(50) + 1 and y > heap(50) or y > heap(41) for x, y in got)       # no file, nothing else
print(f"ok - {len(same)} reads and requests like the check's own, {len(got)} for the exFAT mount, nothing written")

# Without a card it gives up soon, without a mark, and /init goes on alone.
for args in ((bird,), (tmp / "nothing", data), (bird, tmp / "nothing")):
    assert not [x for x in watch(tmp / "ahead", tmp / "mark2", *args, status=1) if x[0] == "mark"]
assert not (tmp / "mark2").exists()

# Another file system on the second partition: a look at its start, no more.
(tmp / "other").write_bytes(os.urandom(1 << 20))
other = [x for x in watch(tmp / "ahead", tmp / "mark3", bird, tmp / "other") if x[1] == (tmp / "other").stat().st_ino]
assert [x[0] for x in other] == ["ask", "read"] and all(where + size <= 12*512 for _, _, where, size in other)

rng = random.Random(20261226)
fat = struct.unpack_from("<I", before[0], 36)[0]
front = before[0][:(32 + 2*fat)*512 + (1 << 20)]
for turn in range(150):
    pair = [bytearray(front), bytearray(before[1])]
    for _ in range(rng.choice((1, 3, 30))):
        pair[0][rng.choice((rng.randrange(90), rng.randrange(32*512, 32*512 + 400), (32 + 2*fat)*512 + rng.randrange(30000)))] = rng.randrange(256)
        pair[1][rng.choice((rng.randrange(80, 112), heap(5) + rng.randrange(600), heap(22) + rng.randrange(300), heap(31) + rng.randrange(200)))] = \
            rng.randrange(256)
    if turn % 10 == 0:
        del pair[turn // 10 % 2][rng.randrange(1, 200000):]
    for body, name in zip(pair, ("bad1", "bad2")):
        (tmp / name).write_bytes(body)
    done = run(checked, tmp / "mark4", tmp / "bad1", tmp / "bad2", check=False, capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, (turn, done.stderr[-2000:])
    assert (tmp / "bad1").read_bytes() == pair[0] and (tmp / "bad2").read_bytes() == pair[1]
print("ok - 150 damaged pairs of volumes, none changed")

# The size of the blocks is set before the mark and before any read, on both.
source = (ROOT / "tools/system/early-ahead.c").read_text()
body = source[source.index("static int ahead(int argc"):]
assert body.index("small_blocks(bird)") < body.index("small_blocks(data)") < body.index("mark(argv[1])") < \
    body.index("measure(bird") < body.index("exfat(data)") < body.index("stay()")
recipe = (ROOT / "tools/system/early.sh").read_text()
assert re.search(r"^early_ahead=[01]$", recipe, re.M) and recipe.count("early-ahead.c") == 1
shutil.rmtree(tmp)
print("ok - it asks only after its mark")
