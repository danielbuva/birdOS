#!/bin/sh
# The early archive's small blkid and fsck, against synthetic FAT32 volumes.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../../.." && pwd)
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-early-volume.XXXXXX")
trap 'rm -rf "$TMP"' EXIT HUP INT TERM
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

# fsck: same arguments /init passes, with the device and checker replaced.
text = open(FSCK).read()
for a, b in (("run=/dev/mmcblk0p1", f"run={TMP}/dev"), ('[ -b "$run" ]', '[ -e "$run" ]'),
             ("/proc/mounts", TMP + "/mounts"), ("/usr/sbin/fsck.fat", TMP + "/check")):
    assert text.count(a) == 1, a
    text = text.replace(a, b)
open(TMP + "/fsck", "w").write(text)
open(TMP + "/check", "w").write('#!/bin/sh\necho "$*"\nexit 4\n')
subprocess.run(["chmod", "755", TMP + "/check"], check=True)


def fsck(*args):
    r = subprocess.run(["sh", TMP + "/fsck", *args], capture_output=True, text=True)
    return r.returncode, r.stdout.strip()


open(TMP + "/mounts", "w").write("rootfs / rootfs rw 0 0\n")
assert fsck("-T", "-M", "-p", "-a", "LABEL=BIRD") == (8, ""), "no device yet, so /init retries"
open(TMP + "/dev", "w").close()
assert fsck("-T", "-M", "-p", "-a", "LABEL=BIRD") == (4, f"-p -a {TMP}/dev")
assert fsck("-T", "-M", "-y", "/dev/mmcblk0p1") == (4, f"-y {TMP}/dev")
assert fsck("-T", "-M", "-p", "-a", "LABEL=OTHER") == (8, "")
assert fsck("-T", "-M", "-p") == (8, "")
open(TMP + "/mounts", "a").write(f"{TMP}/dev /flash vfat ro 0 0\n")
assert fsck("-T", "-M", "-p", "-a", "LABEL=BIRD") == (0, ""), "never a mounted volume"
PY
echo 'ok - early volume label and check'
