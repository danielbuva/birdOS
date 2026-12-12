#!/usr/bin/env python3
"""Boot a packaged Tier 1 release through its real verification and bind steps."""

import argparse
import gzip
import hashlib
from pathlib import Path
import re
import runpy
import subprocess
import tempfile

extract = runpy.run_path(str(Path(__file__).parents[1] / "dev-release-tool.py"))["extract_newc_member"]
record = runpy.run_path(str(Path(__file__).with_name("test-lean-initramfs.py")))["record"]

# QEMU virt has no H700 SD controller. Provide the already mounted file
# trees, including placeholders for both images. Run real bind mounts and
# BusyBox applets. Only power off after checking successful and failed boots.
CHECK = b"""
set -e
B=/usr/bin/busybox
[ "$boot" = LABEL=BIRD ]
[ "$disk" = FILE=BIRD-STORAGE ]
[ "$QUIET" = yes ]
[ "$RUN_FSCK" = yes ]
[ "$RUN_FSCK_DISKS" = " LABEL=BIRD" ]
mount_part() {
    [ "$*" = "LABEL=BIRD /flash ro,noatime" ] || exit 1
    : >/tmp/flash-requested
}
for point in /dev /proc /sys /run; do
    "$B" mountpoint -q "$point"
done
for dir in /tmp /update /sysroot /storage /flash; do [ -d "$dir" ]; done
[ -p /run/bird/bird-storage-ready ]
[ -s /run/bird/boot-watchdog.pid ]
[ -s /run/bird/initramfs-launcher.pid ]
[ "$(cat /test-panel/brightness)" = 250 ]
[ "$(cat /test-panel/bl_power)" = 0 ]
# Wait for the stand-in launcher to confirm that its signal FIFO already
# existed at dispatch. A failed assertion in PID 1 must time out the VM.
while [ ! -s /run/bird/started ]; do "$B" usleep 1000; done
[ "$(cat /run/bird/started)" = "$(cat /run/bird/initramfs-launcher.pid)" ]
mount() {
    case "$*" in
        '-t exfat '*' /dev/mmcblk0p6 /birddata'|'-o remount,rw /flash'|'-o remount,ro /flash') return 0 ;;
        *) "$B" mount "$@" ;;
    esac
}
umount() {
    if [ "$1" = /birddata ]; then
        : >/tmp/unwound
    else
        "$B" umount "$@"
    fi
}
error() { return 1; }
mount_flash
[ -f /tmp/flash-requested ]
[ -s /flash/bird/bird-launcher ]
[ -s /flash/mount-storage.sh ]
[ -s /flash/SYSTEM ]
[ ! -f /flash/bird-loader-failure.txt ]
umount /flash/SYSTEM
umount /flash/mount-storage.sh
umount /flash/bird
# Replace the first byte with NUL without changing the file length.
$B dd if=/dev/zero of="$BIRD_LOADER_ROOT/bird/bird-device-contract.tsv" bs=1 count=1 conv=notrunc
set +e
. /bird-release-loader.sh
result=$?
set -e
[ "$result" -eq 1 ]
[ -f /tmp/unwound ]
[ ! -e /flash/bird/bird-launcher ]
[ ! -s /flash/mount-storage.sh ]
[ ! -s /flash/SYSTEM ]
$B grep -Fq 'runtime checksum mismatch: bird/bird-device-contract.tsv' /flash/bird-loader-failure.txt
exec "$B" poweroff -f
"""


def make_overlay(root):
    card = root / "card"
    manifest = (root / "deploy-manifest.tsv").read_bytes()
    release, = re.findall(rb"^release\t([A-Za-z0-9._-]+)$", manifest, re.M)
    release = release.decode()
    base = f"flash/bird-releases/{release}"
    files = {
        "flash/SYSTEM": b"", "flash/mount-storage.sh": b"",
        f"birddata/Bird/runtime/{release}/ROCKNIX-SYSTEM": b"image",
        "birddata/MUOS/runtime/ROCKNIX-STORAGE": b"",
        f"{base}/deploy-manifest.tsv": manifest,
        f"{base}/.complete": hashlib.sha256(manifest).hexdigest().encode() + b"\n",
    }
    for path in [card / "post-flash.sh", card / "mount-storage.sh", *(card / "bird").rglob("*")]:
        if path.is_file():
            files[f"{base}/{path.relative_to(card)}"] = path.read_bytes()
    dirs = {"flash/bird"} | {str(p) for name in files for p in Path(name).parents if p != Path(".")}
    overlay = card / "bird-initramfs.cpio.gz"
    # Run the packaged PID 1 code through command-line parsing. Stop before
    # recovery and disk operations that require the physical SD controller.
    # QEMU lacks the panel and gamepad. Substitute their sysfs paths only.
    prefix, _ = extract(overlay, "init").split(b"# main boot sequence\n")
    early = extract(overlay, "bird-early.sh").replace(
        b"/sys/class/backlight/backlight", b"/test-panel").replace(
        b"/sys/bus/platform/drivers/rocknix-singleadc-joypad", b"/test-pad")
    launcher = b"""#!/usr/bin/sh
[ -p /run/bird/bird-storage-ready ] || exit 1
echo "$$" >/run/bird/started
"""
    data = bytearray(gzip.decompress(overlay.read_bytes()))
    data.extend(bytes(-len(data) % 512))
    for directory in sorted(dirs):
        data.extend(record(directory, mode=0o040755))
    for name, payload in files.items():
        data.extend(record(name, payload))
    data.extend(record("test-panel", mode=0o040755))
    data.extend(record("test-pad", mode=0o040755))
    data.extend(record("test-panel/max_brightness", b"2499\n"))
    data.extend(record("test-panel/brightness", b"0\n"))
    data.extend(record("test-panel/bl_power", b"4\n"))
    data.extend(record("bird-early.sh", early, 0o100755))
    data.extend(record("opt/bird/bird-launcher", launcher, 0o100755))
    data.extend(record("bird-check", prefix + CHECK, 0o100755))
    data.extend(record("TRAILER!!!"))
    data.extend(bytes(-len(data) % 512))
    return release, data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path, help="uncompressed kernel Image")
    parser.add_argument("root", type=Path, help="build containing card/ and deploy-manifest.tsv")
    args = parser.parse_args()
    release, data = make_overlay(args.root)
    with tempfile.TemporaryDirectory() as tmp:
        overlay = Path(tmp) / "release.cpio"
        overlay.write_bytes(data)
        subprocess.run(["qemu-system-aarch64", "-machine", "virt,gic-version=3", "-cpu", "cortex-a53",
                        "-m", "512", "-smp", "2", "-nodefaults", "-nographic",
                        "-nic", "none", "-kernel", str(args.image), "-initrd", str(overlay),
                        "-append", "rdinit=/bird-check panic=0 boot=LABEL=BIRD disk=FILE=BIRD-STORAGE "
                                   f"quiet bird_release={release}"],
                       check=True, timeout=15, stdin=subprocess.DEVNULL)
    print(f"ok - {release} dispatched the launcher, bound the verified runtime and rejected same-size damage in QEMU")
