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
#include <stdlib.h>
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
    const char *split = getenv("BIRD_TEST_RESERVED");
    if (split && at == 0 && n == 31*512) n = 701;
    if (split && at == 701 && !strcmp(split, "end")) return 0;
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
checked = []
for i in (0, 1, 2):
    program = tmp / f"ahead-checked-{i}"
    args = (*WARN, f"-DBIRD_SELECTED_RELEASE={i}", f"-DBIRD_SEAL_READS={int(i > 0)}")
    source = ROOT / "tools/system/early-ahead.c"
    if run("cc", *args, "-fsanitize=address,undefined", "-fno-sanitize-recover=all", source, "-o", program,
           check=False, capture_output=True).returncode:
        run("cc", *args, source, "-o", program)
        print("skip - no address sanitizer here, damaged volumes run without it")
    checked.append(program)

# BIRD as the image makes it, sealed by the first check.
bird = tmp / "bird"
run("mformat", "-i", bird, "-C", "-T", 262144, "-F", "-c", "2", "-v", "BIRD", "::", stdout=subprocess.DEVNULL)
(tmp / "file").write_bytes(os.urandom(9000))
folders = ["::a", "::a/b", "::a/b/c", "::d", "::bird-releases"] + [f"::d/{i}" for i in range(20)]
run("mmd", "-i", bird, *folders)
run("mcopy", "-i", bird, tmp / "file", "::a/b/c/a-long-name.bin")
# Files without contents take no place, so this folder's own pieces lie in one row.
(tmp / "none").mkdir()
for i in range(150):
    (tmp / "none" / f"a name that needs three entries {i}").touch()
run("mcopy", "-s", "-i", bird, tmp / "none", "::many")
folders.append("::many")
(tmp / "large").write_bytes(os.urandom(300000))
run("mcopy", "-i", bird, tmp / "large", "::LARGE")
run(tmp / "fsck.vfat", "-p", "-a", bird, stdout=subprocess.DEVNULL)

# exFAT with what the way to SYSTEM needs. Clusters of 4 KiB, 1,000 of them.
CLUSTER, COUNT, TABLE, HEAP = 4096, 1000, 128, 256


def entries(name, first, size, folder):
    units = name.encode("utf-16-le")
    parts = [units[i:i+30].ljust(30, b"\0") for i in range(0, len(units), 30)]
    return (struct.pack("<BBHH26x", 0x85, 1+len(parts), 0, 0x10 if folder else 0x20) +
            struct.pack("<BBxB4xQ4xIQ", 0xc0, 3, len(name), size, first, size) +
            b"".join(b"\xc1\0" + x for x in parts))


def exfat(root=5, release_count=1):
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
        entries("ROMS", 20, CLUSTER, True) + entries("a-file", 21, 99, False) + entries("DCIM", 33, CLUSTER, True) +
        entries("bird", 22, CLUSTER, True) + entries("MUOS", 23, CLUSTER, True))
    put(22, entries("state", 30, CLUSTER, True) + entries("Runtime", 31, CLUSTER, True) + entries("namespace-v1.tsv", 32, 53, False) +
        entries("themes", 34, CLUSTER, True) + entries("log", 35, CLUSTER, True))
    put(23, entries("PortMaster", 36, CLUSTER, True) + entries("runtime", 37, CLUSTER, True))
    releases = ["v0.1.0-a-release-with-a-long-name", "v0.0.9-older-release", "another-release"][:release_count]
    put(31, b"".join(entries(name, 40+i, CLUSTER, True) for i, name in enumerate(releases)))
    for i in range(release_count):
        put(40+i, entries("ROCKNIX-SYSTEM", 50+i, 400000, False))
    return bytes(body)


# The release's folder, as it stands on BIRD once /init has mounted it.
release = tmp / "release"
release.mkdir()
FILES = {".complete": 65, "deploy-manifest.tsv": 7944, "post-flash.sh": 15245, "mount-storage.sh": 2708, "bird.sqfs": 300001}
for name, size in dict(FILES, KERNEL=5000).items():
    (release / name).write_bytes(bytes(size))

data = tmp / "data"
data.write_bytes(exfat())


def watch(*command, status=0):
    done = run(*command, env={"LD_PRELOAD": str(tmp / "shim.so")}, check=False, capture_output=True, text=True, timeout=20)
    assert done.returncode == status, (command, done)
    return [(w, int(a), int(b), int(c)) for w, a, b, c in (x.split() for x in done.stderr.splitlines())]


before = bird.read_bytes(), data.read_bytes()
real = watch(tmp / "fsck.vfat", "-p", "-a", bird)
seen = watch(tmp / "ahead", tmp / "mark1", release, bird, tmp / "nothing", data)
assert (bird.read_bytes(), data.read_bytes()) == before and (tmp / "mark1").read_bytes() == b""
# Opened for reading only, and the mark comes before the first byte.
assert [x[1] for x in seen if x[0] == "open"] == [os.O_RDONLY]*4
assert [x[0] for x in seen][:4] == ["open", "open", "open", "mark"] and sum(x[0] == "mark" for x in seen) == 1
one, two = bird.stat().st_ino, data.stat().st_ino
# BIRD: what the check reads, in its order. The check itself then compares the seal once more.
same = [x for x in seen if x[1] == one and x[0] in ("read", "ask")]
check = [x for x in real if x[1] == one and x[0] in ("read", "ask")]
assert len(same) > 60 and check[:len(same)] == same and len(check) - len(same) == 1, (len(same), len(check))
# One contiguous read covers every reserved sector except the seal itself.
assert [(at, size) for what, _, at, size in same if what == "read" and at < 32*512] == [
    (0, 512), (0, 31*512), (31*512, 512)]
# A short read resumes at exactly the next byte. EOF must run the checker.
fallback = tmp / "full"
fallback.write_text("#!/bin/sh\nexit 4\n")
fallback.chmod(0o755)
for split, expected in (("short", 0), ("end", 4)):
    result = run(tmp / "fsck.vfat", "-p", "-a", bird, env={
        "LD_PRELOAD": str(tmp / "shim.so"), "BIRD_TEST_RESERVED": split, "EARLY_FATSEAL_FSCK": str(fallback)},
        capture_output=True, text=True, check=False, timeout=20)
    assert f"read {one} 701 {31*512-701}\n" in result.stderr
    assert result.returncode == expected and ("fsck.fat skipped" in result.stdout) == (split == "short")
    assert bird.read_bytes() == before[0]
# Every piece of a folder was asked for before it was read, one after the other in one request.
first, asked = (32 + 2*struct.unpack_from("<I", before[0], 36)[0])*512, []
for what, _, where, size in same:
    if what == "ask":
        assert size <= 65536
        asked.append((where, where+size))
    elif where >= first:
        assert any(x <= where and where+size <= y for x, y in asked), where
assert len(asked) == len(folders) + 1 and sorted(y-x for x, y in asked)[-1] > 14000
# The data partition: all that the mount and the way to SYSTEM read.
got = [(where, where+size) for what, inode, where, size in seen if inode == two]


def heap(cluster):
    return HEAP*512 + (cluster-2)*CLUSTER


need = [(0, 12*512), (TABLE*512, TABLE*512 + 512), (heap(5), heap(5) + 512), (heap(2), heap(2) + 125), (heap(3), heap(3) + 5836)] + \
    [(heap(x), heap(x) + CLUSTER) for x in (20, 22, 23, 30, 31, 35, 37, 40)]
for a, b in need:
    assert any(x <= a and b <= y for x, y in got), (a, b, got)
assert not any(x < heap(50) + 1 and y > heap(50) or y > heap(41) for x, y in got)       # no file, nothing else
# No folder that a start doesn't look into: each one is 0.75 ms in front of the release's files.
assert not any(x < heap(n) + CLUSTER and y > heap(n) for x, y in got for n in (33, 34, 36))
# The release: its files that the check reads, whole, in its order, and no other.
places = {(release / x).stat().st_ino: x for x in FILES}
wanted = [(places[x[1]], x[2], x[3]) for x in seen if x[1] in places]
assert list(dict.fromkeys(x[0] for x in wanted)) == list(FILES) and all(x[0] == "ask" for x in seen if x[1] in places)
for name, size in FILES.items():
    mine = [x[1:] for x in wanted if x[0] == name]
    assert mine[0][0] == 0 and all(a+n == b for (a, n), (b, _) in zip(mine, mine[1:])) and sum(mine[-1]) >= size
assert (release / "KERNEL").stat().st_ino not in {x[1] for x in seen}
# What a start opens later comes behind the release's files, and nothing on the way does.
last = max(i for i, x in enumerate(seen) if x[1] in places)
assert {n for n in (20, 22, 23, 30, 31, 35, 37, 40) for x in seen[last:] if x[:3] == ("ask", two, heap(n))} == {20, 30, 35}
assert not any(x[:3] == ("ask", two, heap(n)) for n in (20, 30, 35) for x in seen[:last])
# Independently runnable positive-only request counts for ordinary release directories.
# Use the same synthetic images, native binaries and existing observer above.
if sys.argv[1:] == ["--ordinary-release-counts"]:
    for count in (1, 2, 3):
        contents = exfat(release_count=count)
        data.write_bytes(contents)
        mark = tmp / f"mark-count-{count}"
        observed = watch(tmp / "ahead", mark, release, bird, data)
        actual = [(where, size) for what, inode, where, size in observed
                  if what == "ask" and inode == data.stat().st_ino and heap(40) <= where < heap(43)]
        assert actual == [(heap(n), CLUSTER) for n in range(40, 40+count)], actual
        assert mark.read_bytes() == b"" and data.read_bytes() == contents and bird.read_bytes() == before[0]
        print(f"positive releases={count}: {len(actual)} requests, {sum(size for _, size in actual)} hint bytes")
    shutil.rmtree(tmp)
    sys.exit(0)

assert [x for x in seen if x[1] in (one, two)] == [x for x in watch(tmp / "ahead", tmp / "mark5", tmp / "no-release", bird, data) if x[1] in (one, two)]
# For a kernel that reads the map of free space later: the same, without the map.
run("cc", *WARN, "-DMAP_LATER=1", ROOT / "tools/system/early-ahead.c", "-o", tmp / "ahead-later")
later = watch(tmp / "ahead-later", tmp / "mark7", release, bird, tmp / "nothing", data)
assert [x for x in seen if x[0] != "mark" and x[2:] != (heap(2), 125)] == [x for x in later if x[0] != "mark"]
print(f"ok - {len(same)} reads and requests like the check's own, {len(got)} for the exFAT mount, nothing written")

# Reading the reserved sectors together changes only those preads. The same
# bytes are read in the same order, through the sector before the seal.
run("cc", *WARN, "-DBIRD_SEAL_READS=1", ROOT / "tools/system/early-ahead.c", "-o", tmp / "batch")
batch = watch(tmp / "batch", tmp / "mark8", release, bird, tmp / "nothing", data)
header = [("read", one, n*512, 512) for n in range(31)]
assert same[1:32] == header
assert [x for x in batch if x[1] == one] == same[:1] + [("read", one, 0, 31*512)] + same[32:]
assert [x for x in batch if x[1] != one] == [x for x in seen if x[1] != one]
print("ok - reserved sectors in one read, all other reads and hints unchanged")

# A release whose name needs three entries. Other versions share a prefix,
# and an ignored directory can lie on either side of the one selected.
run("cc", *WARN, "-DMAP_LATER=1", "-DBIRD_SELECTED_RELEASE=1", ROOT / "tools/system/early-ahead.c", "-o", tmp / "selected")
run("cc", *WARN, "-DMAP_LATER=1", "-DBIRD_SELECTED_RELEASE=2", ROOT / "tools/system/early-ahead.c", "-o", tmp / "once")
for i, name in enumerate(("v0.1.0-a-release-with-a-long-name", "v0.0.9-older-release", "another-release", "missing")):
    name = name.upper() if i == 1 else name
    folder = tmp / name
    shutil.copytree(release, folder)
    contents = exfat(release_count=3)
    data.write_bytes(contents)
    mark = tmp / f"only-{i}"
    observed = watch(tmp / "selected", mark, folder, bird, data)
    keep = [(where, size) for what, inode, where, size in observed
            if what == "ask" and inode == two and heap(40) <= where < heap(43)]
    assert keep == ([(heap(40+i), CLUSTER)] if i < 3 else []), keep
    expected = [x for x in later if x[1] in (one, two) and not (x[1] == two and x[2] == heap(40))]
    assert [x for x in observed if x[1] in (one, two) and not (x[1] == two and heap(40) <= x[2] < heap(43))] == expected
    assert mark.read_bytes() == b"" and data.read_bytes() == contents and bird.read_bytes() == before[0]
    # Same order of the *first* reads and hints, including BIRD's files.
    # Only repeated work on exFAT goes away. Directory entries from
    # MUOS do not supply Bird's or the root's late hints.
    once = watch(tmp / "once", mark, folder, bird, data)
    seen_data = set()
    unique = []
    for x in observed:
        if x[1] == two:
            if x in seen_data:
                continue
            seen_data.add(x)
        unique.append(x)
    assert once == unique, (once, unique)
    assert len([x for x in observed if x[:2] == ("read", two)]) == 9
    assert len([x for x in once if x[:2] == ("read", two)]) == 5
    assert data.read_bytes() == contents and bird.read_bytes() == before[0]
print("ok - one walk of the data folders, 9 to 5 preads and no repeated hints")
print("ok - one folder for the selected release, including long and mixed case names")
data.write_bytes(before[1])

# Without a card it gives up soon, without a mark, and /init goes on alone.
for args in ((bird,), (tmp / "nothing", data), (bird, tmp / "nothing")):
    assert not [x for x in watch(tmp / "ahead", tmp / "mark2", release, *args, status=1) if x[0] == "mark"]
assert not (tmp / "mark2").exists()

# Another file system on the second partition: a look at its start, no more.
(tmp / "other").write_bytes(os.urandom(1 << 20))
other = [x for x in watch(tmp / "ahead", tmp / "mark3", release, bird, tmp / "other") if x[1] == (tmp / "other").stat().st_ino]
assert [x[0] for x in other] == ["ask", "read"]*2 and all(where + size <= 12*512 for _, _, where, size in other)

# A file's entry that says it is a folder: not the whole file is fetched for it.
wrong = bytearray(before[0])
at = wrong.index(b"LARGE      ", first)
wrong[at+11] = 0x10
(tmp / "wrong").write_bytes(wrong)
sizes = [x[3] for x in watch(tmp / "ahead", tmp / "mark6", release, tmp / "wrong", data) if x[0] == "ask" and x[1] == (tmp / "wrong").stat().st_ino]
assert max(sizes) == 65536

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
    for program in checked:
        done = run(program, tmp / "mark4", tmp / "v0.1.0-a-release-with-a-long-name", tmp / "bad1", tmp / "bad2", check=False, capture_output=True, text=True, timeout=30)
        assert done.returncode == 0, (turn, done.stderr[-2000:])
        assert (tmp / "bad1").read_bytes() == pair[0] and (tmp / "bad2").read_bytes() == pair[1]
print("ok - 150 damaged pairs of volumes, none changed")

# The size of the blocks is set before the mark and before any read, on both.
source = (ROOT / "tools/system/early-ahead.c").read_text()
body = source[source.index("static int ahead(int argc"):]
assert body.index("small_blocks(bird)") < body.index("small_blocks(data)") < body.index("mark(argv[1])") < \
    body.index("measure(bird") < body.index("exfat(data, 0)") < \
    body.index("release(argv[2])") < body.index("stay()")
recipe = (ROOT / "tools/system/early.sh").read_text()
assert re.search(r"^early_seal_reads=[01]$", recipe, re.M)
assert re.search(r"^early_ahead_events=[01]$", recipe, re.M)
assert re.search(r"^early_ahead=[0123]$", recipe, re.M) and recipe.count("early-ahead.c") == 1
switches = [re.findall(r"^map_later=([01])$", x, re.M) for x in (recipe, (ROOT / "tools/system/kernel.sh").read_text())]
assert len(switches[0]) == 1 and switches[0] == switches[1], switches
shutil.rmtree(tmp)
print("ok - it asks only after its mark")
