#!/usr/bin/env python3
"""The early FAT check may be skipped only for a BIRD that the last clean check already read.

Builds tools/system/early-fatseal.c for the host and runs it on volumes made
the way provision/image.py makes BIRD, with the real fsck.fat behind it.
"""
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for tool in ("cc", "mformat", "mcopy", "mmd", "mdel", "mren", "fsck.fat"):
    if not shutil.which(tool):
        print(f"SKIP: {tool} is not installed")
        sys.exit(77)

tmp = Path(tempfile.mkdtemp(prefix="bird-fatseal."))
gate = tmp / "fsck.vfat"
subprocess.run(["cc", "-O2", "-Wall", "-Wextra", "-Werror", "-DEARLY_FATSEAL_HOST",
                str(ROOT / "tools/system/early-fatseal.c"), "-o", str(gate)], check=True)
batch = tmp / "batch"
subprocess.run(["cc", "-Os", "-Wall", "-Wextra", "-Werror", "-DEARLY_FATSEAL_HOST", "-DBIRD_SEAL_READS=1",
                str(ROOT / "tools/system/early-fatseal.c"), "-o", str(batch)], check=True)
GATE = [gate]
calls = tmp / "calls"
checker = tmp / "checker"
checker.write_text(f'#!/bin/sh\necho "$*" >>{calls}\nexec {shutil.which("fsck.fat")} "$@"\n')
checker.chmod(0o755)
ENV = dict(os.environ, EARLY_FATSEAL_FSCK=str(checker), MTOOLS_SKIP_CHECK="1")
SECTORS = 262144  # 128 MiB, 1 KiB clusters: C's BIRD
passed = 0


def ok(what, condition=True):
    global passed
    if not condition:
        raise SystemExit(f"FAIL: {what}")
    passed += 1


def tool(*args):
    subprocess.run(args, check=True, env=ENV, stdout=subprocess.DEVNULL)


def volume(name, *format_args):
    image = tmp / name
    image.unlink(missing_ok=True)
    tool("mformat", "-i", image, "-C", "-T", str(SECTORS), *(format_args or ("-F", "-c", "2")), "-v", "BIRD", "::")
    (tmp / "a").write_bytes(os.urandom(300000))
    (tmp / "b").write_bytes(os.urandom(5000))
    tool("mmd", "-i", image, "::bird", "::bird/deep", "::extlinux")
    tool("mcopy", "-i", image, tmp / "a", "::KERNEL")
    tool("mcopy", "-i", image, tmp / "b", "::extlinux/extlinux.conf")
    tool("mcopy", "-i", image, tmp / "b", "::bird/deep/A-long-name-for-the-check.bin")
    return image


CHUNK = 1 << 16


def parts(image):
    """The whole volume: its length and every piece that is not empty, by place."""
    found = {}
    with image.open("rb") as f:
        length = f.seek(0, os.SEEK_END)
        at = 0
        while at < length:
            try:
                at = f.seek(at, os.SEEK_DATA) // CHUNK * CHUNK
            except OSError:  # nothing but holes from here
                break
            f.seek(at)
            body = f.read(CHUNK)
            if body.count(0) != len(body):
                found[at] = body
            at += len(body)
    return length, found


def restore(image, whole):
    """The same bytes as when parts() read them. The empty ones cost no writing."""
    length, found = whole
    with image.open("r+b") as f:
        f.truncate(0)
        f.truncate(length)
        for at, body in found.items():
            f.seek(at)
            f.write(body)


def check(image, *args):
    """Run the gate as /init does. Returns (status, full checks run, output)."""
    calls.unlink(missing_ok=True)
    done = subprocess.run([*GATE, *(args or ("-p", "-a")), image], env=ENV, capture_output=True, text=True)
    ran = len(calls.read_text().splitlines()) if calls.exists() else 0
    return done.returncode, ran, done.stdout


def piece(image, at, length):
    with image.open("rb") as f:
        f.seek(at)
        return f.read(length)


def layout(image):
    boot = piece(image, 0, 512)
    reserved, = struct.unpack_from("<H", boot, 14)
    fat_sectors, = struct.unpack_from("<I", boot, 36)
    return reserved, fat_sectors, boot[13] * 512


def flip(image, offset, bit=1):
    with image.open("r+b") as f:
        f.seek(offset)
        byte = f.read(1)[0]
        f.seek(offset)
        f.write(bytes([byte ^ bit]))


def sealed(image):
    reserved = layout(image)[0]
    return piece(image, (reserved - 1) * 512, 512)


# Feed identical bytes to both checkers. Compare the decision, the actual
# fsck calls and the whole resulting image, including any new seal.
for extra in ((), ("-F", "-c", "1", "-R", "16"), ("-F", "-c", "2", "-R", "64")):
    image = volume("batch.img", *extra)
    count = layout(image)[0]
    for step, at in (("new", None), ("sealed", None), ("reserved", 512*3+91),
                     ("last before seal", 512*(count-1)-1), ("seal", 512*(count-1)+19),
                     ("root", (count + 2*layout(image)[1])*512 + 13)):
        if at is not None:
            flip(image, at)
        original = parts(image)
        GATE = [gate]
        decision, after = check(image)[:2], parts(image)
        restore(image, original)
        GATE = [batch]
        ok(f"batch {count} {step}", check(image)[:2] == decision and parts(image) == after)
GATE = [gate]
image.unlink()

image = volume("bird.img")
reserved, fat_sectors, cluster = layout(image)
ok("fixture layout", reserved == 32 and cluster == 1024)
ok("no seal before the first check", not any(sealed(image)))

status, ran, out = check(image)
ok("first start runs the full check", (status, ran) == (0, 1) and "fsck.fat" in out)
ok("a clean check is sealed", sealed(image).startswith(b"BIRDFATSEAL\x01"))
tool("fsck.fat", "-n", image)
tool("mcopy", "-n", "-i", image, "::KERNEL", tmp / "back")
ok("files unharmed by the seal", (tmp / "back").read_bytes() == (tmp / "a").read_bytes())

for _ in range(3):
    before = parts(image)
    status, ran, out = check(image)
    ok("unchanged volume skips the check", (status, ran) == (0, 0) and "fsck.fat skipped" in out)
    ok("a skip writes nothing", parts(image) == before)

status, ran, _ = check(image, "-n")
ok("other argument lists go to fsck.fat", (status, ran) == (0, 1))
status, ran, _ = check(image, "-a")
ok("-a alone goes to fsck.fat", (status, ran) == (0, 1))


def changed(what, change, clean=True):
    """After any change the full check runs once, then the new state is sealed."""
    ok(f"{what}: sealed before", check(image)[1] == 0)
    change()
    status, ran, _ = check(image)
    if clean:
        ok(f"{what}: full check runs, clean", (status, ran) == (0, 1))
    else:
        ok(f"{what}: repaired, checked again, status passed on", (status, ran) == (1, 2))
        tool("fsck.fat", "-n", image)
    ok(f"{what}: skipped again once clean", check(image)[:2] == (0, 0))


(tmp / "c").write_bytes(os.urandom(70000))
changed("new file (an update)", lambda: tool("mcopy", "-i", image, tmp / "c", "::bird/new.bin"))
changed("file replaced by another size", lambda: tool("mcopy", "-o", "-i", image, tmp / "b", "::KERNEL"))
changed("file removed", lambda: tool("mdel", "-i", image, "::bird/new.bin"))
changed("file renamed", lambda: tool("mren", "-i", image, "::KERNEL", "::KERNEL.OLD"))
changed("new folder", lambda: tool("mmd", "-i", image, "::bird/deep/er"))
changed("file in a deep folder", lambda: tool("mcopy", "-i", image, tmp / "c", "::bird/deep/er/x.bin"))
# What Linux leaves in the boot sector while BIRD is mounted for writing,
# so a power cut during an update or card mode. fsck.fat clears it: status 1.
changed("unclean stop while writable", lambda: flip(image, 65), clean=False)


def lost_chain(cluster=120000):
    """A file whose table entries were written and whose folder entry was not."""
    at = reserved * 512 + 4 * cluster
    with image.open("r+b") as f:
        f.seek(at)
        f.write(struct.pack("<II", cluster + 1, 0x0fffffff))


def cut_update():
    """The same with the mark Linux sets before it writes to BIRD."""
    lost_chain()
    flip(image, 65)


changed("power cut between table and folder", cut_update, clean=False)



def cut_rmdir():
    """Linux freed a removed folder's cluster and did not get to its name."""
    tool("mmd", "-i", image, "::long folder name")
    body = image.read_bytes()
    entry = body.index(b"LONGFO~1", (reserved + 2 * fat_sectors) * 512)
    first = struct.unpack_from("<H", body, entry + 26)[0] | struct.unpack_from("<H", body, entry + 20)[0] << 16
    with image.open("r+b") as f:
        for table in (reserved, reserved + fat_sectors):
            f.seek(table * 512 + 4 * first)
            f.write(bytes(4))


ok("folder without a cluster: sealed before", check(image)[1] == 0)
cut_rmdir()
once = tmp / "once.img"
shutil.copy(image, once)
subprocess.run(["fsck.fat", "-p", "-a", once], stdout=subprocess.DEVNULL)
ok("folder without a cluster: one pass leaves it", b"LONGFO~1" in once.read_bytes())
ok("folder without a cluster: gone at the first start", check(image)[:2] == (1, 4) and b"LONGFO~1" not in image.read_bytes())
tool("fsck.fat", "-n", image)
ok("folder without a cluster: skipped at the next", check(image)[:2] == (0, 0))

# Known limit, stated in the source: the chain alone, where the table was empty.
whole = parts(image)
lost_chain(80000)
ok("lost chain in a free part of the table: not seen (documented)", check(image)[:2] == (0, 0))
restore(image, whole)


def table_pages():
    """4 KiB pages of the first table that hold an entry, from the image itself."""
    table = piece(image, reserved * 512, fat_sectors * 512)
    return [n for n in range(-(-len(table) // 4096)) if any(table[n * 4096:n * 4096 + 4096])]


pages = table_pages()
bits = int.from_bytes(sealed(image)[64:192], "little")
ok("the seal maps exactly the used pages", [n for n in range(1024) if bits >> n & 1] == pages)


def reach_out(target):
    """Lead a file's chain into a free part of the table."""
    def change():
        with image.open("r+b") as f:
            entry = reserved * 512 + 4 * 10
            f.seek(entry)
            f.write(struct.pack("<I", target))
            f.seek(reserved * 512 + 4 * target)
            f.write(struct.pack("<I", 0x0fffffff))
    return change


for target in (60000, 100000):
    ok("free part of the table", target * 4 // 4096 not in table_pages())
    reach_out(target)()
    ok("a chain that leaves the used part runs the full check", check(image, "-n")[1] == 1 and check(image)[1] >= 1)
    restore(image, whole)
ok("restored", check(image)[:2] == (0, 0))

# Files far up the partition, as after several updates.
big = tmp / "big"
big.write_bytes(os.urandom(9 << 20))
changed("large file", lambda: tool("mcopy", "-i", image, big, "::bird/big.bin"))
changed("large file replaced", lambda: tool("mcopy", "-o", "-i", image, big, "::bird/big.bin"))
pages = table_pages()

# Any one bit in the reserved sectors, the used part of the first table or a folder.
data = (reserved + 2 * fat_sectors) * 512
covered = [lambda: (0, (reserved - 1) * 512), lambda: (reserved * 512 + 4096 * random.choice(pages[:-1]), 4096),
           lambda: (data, cluster)]
random.seed(20261222)
missed = 0
ok("sealed before the bit flips", check(image)[1] == 0)
pristine = parts(image)
for n in range(120):
    start, length = covered[n % 3]()
    offset, bit = start + random.randrange(length), 1 << random.randrange(8)
    flip(image, offset, bit)
    missed += check(image, "-n")[1] != 1 or not check(image)[1]
    restore(image, pristine)
ok("120 single-bit changes each ran the full check", missed == 0)
ok("restored volume is skipped", check(image)[:2] == (0, 0))

# A seal of a build without the map, and the way back to such a build.
with image.open("r+b") as f:
    f.seek((reserved - 1) * 512 + 64)
    f.write(bytes(128))
ok("a seal without a map: full check", check(image)[:2] == (0, 1))
ok("a seal without a map: replaced", check(image)[:2] == (0, 0))

# A damaged or foreign seal is never trusted. A foreign one is never replaced.
seal_at = (reserved - 1) * 512
flip(image, seal_at + 20)
ok("damaged seal: full check", check(image)[:2] == (0, 1))
ok("damaged seal: replaced", check(image)[:2] == (0, 0))
with image.open("r+b") as f:
    f.seek(seal_at)
    f.write(b"someone else's sector".ljust(512, b"\x07"))
foreign = parts(image)
for _ in range(2):
    ok("foreign sector: always the full check", check(image)[:2] == (0, 1))
ok("foreign sector: left alone", parts(image) == foreign)

# The checker's verdict is passed on and only a clean one is sealed.
image = volume("bird.img")
for code in (1, 4, 8):
    checker_fail = tmp / "checker-fail"
    checker_fail.write_text(f'#!/bin/sh\necho "$*" >>{calls}\nexit {code}\n')
    checker_fail.chmod(0o755)
    ENV["EARLY_FATSEAL_FSCK"] = str(checker_fail)
    # A repair that never ends stops after four passes.
    ok(f"status {code} passed on", check(image)[:2] == (code, 4 if code == 1 else 1))
    ok(f"status {code} is not sealed", not any(sealed(image)))
ENV["EARLY_FATSEAL_FSCK"] = str(tmp / "missing")
ok("missing checker fails closed", check(image)[0] == 8)
ENV["EARLY_FATSEAL_FSCK"] = str(checker)

# A layout this program does not know always gets the full check and no seal.
other = volume("fat16.img", "-c", "8")
before = parts(other)
for _ in range(2):
    ok("FAT16: always the full check", check(other)[:2] == (0, 1))
ok("FAT16: never written", parts(other) == before)
ok("missing device: checker decides", check(tmp / "nothing")[1] == 1)

# Known limit, stated in the source: the second table alone is not watched.
image = volume("bird.img")
check(image)
flip(image, (reserved + fat_sectors) * 512 + 4 * 90000)
ok("second table only: not seen (documented)", check(image)[:2] == (0, 0))

# The program as the early archive carries it: no C library, its own system calls.
FLAGS = ("-Os -ffreestanding -fno-builtin -fno-stack-protector -fno-asynchronous-unwind-tables -fno-pic -no-pie "
         "-static -nostdlib -Wall -Wextra -Werror -Wl,--build-id=none,-z,noexecstack,-e,_start").split()
cross, user = shutil.which("aarch64-linux-gnu-gcc"), shutil.which("qemu-aarch64")
native = sys.platform == "linux" and os.uname().machine == "aarch64"
if cross and (native or user):
    runner = [] if native else [user]
    for reads in (0, 1):
        subprocess.run([cross, *FLAGS, f"-DBIRD_SEAL_READS={reads}", f'-DEARLY_FATSEAL_FSCK="{checker}"',
                        str(ROOT / "tools/system/early-fatseal.c"), "-o", str(tmp / "device")], check=True)
        GATE = [*runner, str(tmp / "device")]
        image = volume("bird.img")
        ok("device build: first start runs the full check", check(image)[:2] == (0, 1))
        ok("device build: sealed", sealed(image).startswith(b"BIRDFATSEAL\x01"))
        host = [gate]
        GATE, device = host, GATE
        ok("device build: same seal as the host build", check(image)[:2] == (0, 0))
        GATE = device
        status, ran, out = check(image)
        ok("device build: unchanged volume skips the check", (status, ran) == (0, 0) and "fsck.fat skipped" in out)
        tool("mcopy", "-i", image, tmp / "c", "::bird/new.bin")
        ok("device build: a change runs the full check", check(image)[:2] == (0, 1))
        ok("device build: skipped again", check(image)[:2] == (0, 0))
        flip(image, 65)
        ok("device build: repaired and checked again, status passed on", check(image)[:2] == (1, 2))
        ok("device build: other arguments go to fsck.fat", check(image, "-n")[:2] == (0, 1))
else:
    print("skip - device build (needs aarch64-linux-gnu-gcc and either Linux arm64 or qemu-aarch64)")

shutil.rmtree(tmp)
print(f"PASS: {passed} checks")
