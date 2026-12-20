#!/bin/sh
# The TF1 wait and early volume tools, with a simulated clock and FAT32 images.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../../.." && pwd)
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-early-volume.XXXXXX")
trap 'rm -rf "$TMP"' EXIT HUP INT TERM
"${CC:-clang}" -Wall -Wextra -Werror -O2 -o "$TMP/wait" "$ROOT/kernel/rocknix/tests/wait-tf1.c"
"$TMP/wait"
"${CC:-clang}" -DBIRD_HOST -Wall -Wextra -Werror -O1 -o "$TMP/blkid" "$ROOT/tools/system/early-blkid.c"
python3 - "$TMP" "$ROOT/tools/system/early-fsck.sh" <<'PY'
import struct, subprocess, sys
TMP, FSCK = sys.argv[1:]
USE = ["-p", "-n", "vfat", "-s", "LABEL", "-o", "value"]


def volume(entries=(), boot=b"BIRD       ", chain=1, loop=False, **bad):
    reserved, fat, spc = 32, 600, 2
    data = (reserved + 2 * fat) * 512
    d = bytearray(data + 200 * 512)
    struct.pack_into("<HBHB", d, 11, 512, spc, reserved, 2)
    struct.pack_into("<I", d, 36, fat)
    struct.pack_into("<I", d, 44, 2)
    d[66] = 0x29
    d[71:82] = boot
    d[510:512] = b"\x55\xaa"
    for c in range(chain):
        struct.pack_into("<I", d, reserved * 512 + 4 * (2 + c),
                         (2 if loop else 0x0FFFFFFF) if c == chain - 1 else 3 + c)
        # Earlier clusters are full of deleted entries.
        if c < chain - 1:
            d[data + c * spc * 512:data + (c + 1) * spc * 512] = (b"\xe5" + bytes(31)) * (spc * 16)
    at = data + (chain - 1) * spc * 512
    for name, attr in entries:
        d[at:at + 11], d[at + 11] = name, attr
        at += 32
    if loop:
        d[at:data + chain * spc * 512] = (b"\xe5" + bytes(31)) * ((data + chain * spc * 512 - at) // 32)
    for key, value in bad.items():
        d[int(key[1:])] = value
    return d


def ask(image, args=USE):
    open(TMP + "/v", "wb").write(image)
    r = subprocess.run([TMP + "/blkid", *args, TMP + "/v"], capture_output=True, timeout=10)
    return r.returncode, r.stdout


ROOT = [(b"OTHER      ", 0x08)]
assert ask(volume()) == (0, b"BIRD\n")
for bad_label in (b"BIRD\n      ", b"BI\0RD      "):
    assert ask(volume([(bad_label, 0x08)])) == (2, b"")
    assert ask(volume(boot=bad_label)) == (2, b"")
assert ask(volume(ROOT)) == (0, b"OTHER\n"), "the root entry wins"
assert ask(volume([(b"B\0I\0R\0D\0\0\0\0", 0x0F), (b"GAMES      ", 0x10), (b"\xe5LD        ", 0x08), (b"MY CARD    ", 0x28)])) == (0, b"MY CARD\n")
assert ask(volume(ROOT, chain=3)) == (0, b"OTHER\n"), "a label past the first cluster"
assert ask(volume(boot=b"NO NAME    "))[0] == 2
assert ask(volume(loop=True, chain=2)) == (0, b"BIRD\n"), "a looped chain ends"
for bad in (dict(b510=0), dict(b13=0), dict(b13=3), dict(b12=4), dict(b16=0), dict(b22=1), dict(b39=0xFF)):
    assert ask(volume(**bad)) == (2, b""), bad
assert ask(b"")[0] == ask(bytes(512))[0] == 2
assert ask(volume(), ["-o", "value"])[0] == 4
assert ask(volume(), [*USE[:-1], "full"])[0] == 4

# Exercise both /init fallbacks with the real label probe. A synthetic
# block identity lets the host cover aliases without any real devices.
text = open(FSCK).read()
for a, b in (("run=/dev/mmcblk0p1", f"run={TMP}/dev"), ('[ -b "$run" ]', '[ -e "$run" ]'),
             ("/proc/self/mountinfo", TMP + "/mounts"), ("/usr/sbin/blkid", TMP + "/blkid"),
             ("/usr/sbin/fsck.fat", TMP + "/check"),
             ('stat -Lt "$run"', 'echo "d 0 0 0 0 0 0 0 0 b3 1 0"')):
    assert text.count(a) == 1, a
    text = text.replace(a, b)
open(TMP + "/fsck", "w").write(text)
open(TMP + "/check", "w").write('#!/bin/sh\necho "$*"\nexit 4\n')
subprocess.run(["chmod", "755", TMP + "/check"], check=True)


def fsck(*args):
    r = subprocess.run(["sh", TMP + "/fsck", "-T", "-M", *args], capture_output=True, text=True)
    return r.returncode, r.stdout.strip()


boot = ("-p", "-a", "LABEL=BIRD")
open(TMP + "/mounts", "w").write("1 0 0:1 / / rw - rootfs rootfs rw\n")
assert fsck(*boot) == (8, ""), "no device yet, so /init retries"
for bad in (b"", volume(ROOT), volume(boot=b"NO NAME    "), volume([(b"BIRD\n      ", 8)])):
    open(TMP + "/dev", "wb").write(bad)
    assert fsck(*boot) == fsck("-y", "LABEL=BIRD") == (8, "")
open(TMP + "/dev", "wb").write(volume())
assert fsck(*boot) == (4, f"-p -a {TMP}/dev")
assert fsck("-y", "/dev/mmcblk0p1") == (4, f"-y {TMP}/dev")
assert fsck("-n", "LABEL=BIRD") == (4, f"-n {TMP}/dev")
for args in (("-p", "-a", "LABEL=OTHER"), ("-p",), ("-y", "-w", "LABEL=BIRD"),
             (*boot, "LABEL=BIRD"), ("-y", "/dev/mmcblk0p2")):
    assert fsck(*args) == (8, "")
open(TMP + "/mounts", "a").write("2 1 179:1 / /flash ro - vfat /dev/other-name ro\n")
assert fsck(*boot) == fsck("-y", "/dev/mmcblk0p1") == (0, ""), "never a mounted volume"
open(TMP + "/mounts", "w").close()
assert fsck(*boot) == (8, ""), "cannot verify mounts"
PY
echo 'ok - early volume label and check'

python3 -B - "$ROOT/kernel/uboot-fast/check/partition-io.py" <<'PY'
import runpy, sys

guest = runpy.run_path(sys.argv[1])
for populated in (False, True):
    files, script = guest["volumes"](populated)
    assert b"BIRD       FAT32" in files and b"EXFAT   " in files
    assert b"seek=4096 " in script and b"seek=36864 " in script and b"seek=123473919 " in script

def marker(selected=40, checked=4144, written=0, disk=4157):
    return (f"bird-early-io /dev/mmcblk0p1 no 0 0 0 0 0 0 1 8 0 "
            f"2 {selected} 0 0 0 0 3 48 0 8 {checked} 0 0 0 0 9 4152 0 "
            f"13 4149 {written} 0 0 0 14 {disk} 0 verified").encode()

counts = guest["counts"]
assert counts(marker(), False)["scan"] == {"reads": 1, "sectors": 8}
assert counts(marker() * 2, False)["check"]["p1"] == {"reads": 6, "sectors": 4104}
assert counts(marker(), False)["mount"]["disk"] == {"reads": 5, "sectors": 5}
for bad in (b"", marker()[:-1], marker(written=1), marker(disk=4156), marker(checked=1000), marker(checked=5000),
            marker() + marker(selected=32), marker().replace(b"no ", b"yes ")):
    try:
        counts(bad, False)
    except ValueError:
        continue
    raise AssertionError(bad)
PY
echo 'ok - guest partition fixtures and I/O counters'
