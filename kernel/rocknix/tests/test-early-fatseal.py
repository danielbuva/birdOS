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


def check(image, *args):
    """Run the gate as /init does. Returns (status, full checks run, output)."""
    calls.unlink(missing_ok=True)
    done = subprocess.run([*GATE, *(args or ("-p", "-a")), image], env=ENV, capture_output=True, text=True)
    ran = len(calls.read_text().splitlines()) if calls.exists() else 0
    return done.returncode, ran, done.stdout


def layout(image):
    boot = image.read_bytes()[:512]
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
    return image.read_bytes()[(reserved - 1) * 512:reserved * 512]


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
    before = image.read_bytes()
    status, ran, out = check(image)
    ok("unchanged volume skips the check", (status, ran) == (0, 0) and "fsck.fat skipped" in out)
    ok("a skip writes nothing", image.read_bytes() == before)

status, ran, _ = check(image, "-n")
ok("other argument lists go to fsck.fat", (status, ran) == (0, 1))
status, ran, _ = check(image, "-a")
ok("-a alone goes to fsck.fat", (status, ran) == (0, 1))


def changed(what, change, clean=True):
    """After any change the full check runs once, then the new state is sealed."""
    ok(f"{what}: sealed before", check(image)[1] == 0)
    change()
    status, ran, _ = check(image)
    ok(f"{what}: full check runs", ran == 1)
    if clean:
        ok(f"{what}: clean", status == 0)
    else:
        # A repair that restores the sealed bytes exactly needs no second check.
        ok(f"{what}: status passed on", status == 1)
        check(image)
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


def cut_update():
    """A file whose table entries were written and whose folder entry was not."""
    at = reserved * 512 + 4 * 120000
    with image.open("r+b") as f:
        f.seek(at)
        f.write(struct.pack("<II", 120001, 0x0fffffff))


changed("power cut between table and folder", cut_update, clean=False)

# Any one bit in the reserved sectors, the first table or a folder.
data = (reserved + 2 * fat_sectors) * 512
covered = [(0, (reserved - 1) * 512), (reserved * 512, fat_sectors * 512), (data, cluster)]
random.seed(20261222)
missed = 0
ok("sealed before the bit flips", check(image)[1] == 0)
pristine = image.read_bytes()
for n in range(120):
    start, length = covered[n % 3]
    offset, bit = start + random.randrange(length), 1 << random.randrange(8)
    flip(image, offset, bit)
    missed += check(image, "-n")[1] != 1 or check(image)[1] != 1
    image.write_bytes(pristine)
ok("120 single-bit changes each ran the full check", missed == 0)
ok("restored volume is skipped", check(image)[:2] == (0, 0))

# A damaged or foreign seal is never trusted. A foreign one is never replaced.
seal_at = (reserved - 1) * 512
flip(image, seal_at + 20)
ok("damaged seal: full check", check(image)[:2] == (0, 1))
ok("damaged seal: replaced", check(image)[:2] == (0, 0))
with image.open("r+b") as f:
    f.seek(seal_at)
    f.write(b"someone else's sector".ljust(512, b"\x07"))
foreign = image.read_bytes()
for _ in range(2):
    ok("foreign sector: always the full check", check(image)[:2] == (0, 1))
ok("foreign sector: left alone", image.read_bytes() == foreign)

# The checker's verdict is passed on and only a clean one is sealed.
image = volume("bird.img")
for code in (1, 4, 8):
    checker_fail = tmp / "checker-fail"
    checker_fail.write_text(f'#!/bin/sh\necho "$*" >>{calls}\nexit {code}\n')
    checker_fail.chmod(0o755)
    ENV["EARLY_FATSEAL_FSCK"] = str(checker_fail)
    ok(f"status {code} passed on", check(image)[:2] == (code, 1))
    ok(f"status {code} is not sealed", not any(sealed(image)))
ENV["EARLY_FATSEAL_FSCK"] = str(tmp / "missing")
ok("missing checker fails closed", check(image)[0] == 8)
ENV["EARLY_FATSEAL_FSCK"] = str(checker)

# A layout this program does not know always gets the full check and no seal.
other = volume("fat16.img", "-c", "8")
before = other.read_bytes()
for _ in range(2):
    ok("FAT16: always the full check", check(other)[:2] == (0, 1))
ok("FAT16: never written", other.read_bytes() == before)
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
if cross and user:
    subprocess.run([cross, *FLAGS, f'-DEARLY_FATSEAL_FSCK="{checker}"',
                    str(ROOT / "tools/system/early-fatseal.c"), "-o", str(tmp / "device")], check=True)
    GATE = [user, str(tmp / "device")]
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
    ok("device build: status passed on", check(image)[:2] == (1, 1))
    ok("device build: other arguments go to fsck.fat", check(image, "-n")[:2] == (0, 1))
else:
    print("skip - device build (needs aarch64-linux-gnu-gcc and qemu-aarch64)")

shutil.rmtree(tmp)
print(f"PASS: {passed} checks")
