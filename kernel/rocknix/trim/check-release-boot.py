#!/usr/bin/env python3
"""Boot a packaged Tier 1 release through its real verification and bind steps."""

import argparse
import gzip
import hashlib
from importlib import import_module
from pathlib import Path
import re
import runpy
import struct
import subprocess
import sys
import tempfile

extract = runpy.run_path(str(Path(__file__).parents[1] / "dev-release-tool.py"))["extract_newc_member"]
record = runpy.run_path(str(Path(__file__).with_name("test-lean-initramfs.py")))["record"]


def fat32_prefix(label, *, cluster=1, offset=0):
    """Empty BIRD volume through its root cluster. The guest adds the sparse tail."""
    # Preserve the release fixture. The partition I/O guest also uses the
    # two-sector clusters and table sizes of the 128 MiB card volume.
    sectors, reserved, fat_sectors = 262144, 32, {1: 2048, 2: 1016}[cluster]
    root = reserved + 2 * fat_sectors
    data = bytearray((root + cluster) * 512)
    data[:11] = b"\xeb\x58\x90MSDOS5.0"
    struct.pack_into("<HBHBHHBHHHII", data, 11, 512, cluster, reserved, 2, 0, 0, 0xf8, 0, 63, 255, offset, sectors)
    struct.pack_into("<IHHIHH", data, 36, fat_sectors, 0, 0, 2, 1, 6)
    label = label.ljust(11, b" ")
    struct.pack_into("<BBBI11s8s", data, 64, 0x80, 0, 0x29, 123, label, b"FAT32   ")
    data[510:512] = b"\x55\xaa"
    struct.pack_into("<I", data, 512, 0x41615252)
    struct.pack_into("<III", data, 512 + 484, 0x61417272, (sectors - root) // cluster - 1, 3)
    data[1022:1024] = b"\x55\xaa"
    data[6 * 512:8 * 512] = data[:1024]
    for sector in (reserved, reserved + fat_sectors):
        struct.pack_into("<III", data, sector * 512, 0x0ffffff8, 0xffffffff, 0x0fffffff)
    data[root * 512:root * 512 + 12] = label + b"\x08"
    return data


# The guest uses two disposable FAT loop devices. Only the exFAT data
# partition and its two images are placeholders. Never pass host disks
# through to QEMU. Only power off after checking success and failure.
CHECK = b"""
set -e
B=/usr/bin/busybox
[ "$boot" = LABEL=BIRD ]
[ "$disk" = FILE=BIRD-STORAGE ]
[ "$QUIET" = yes ]
[ "$RUN_FSCK" = yes ]
[ "$RUN_FSCK_DISKS" = " LABEL=BIRD" ]
# Populate the second device. The first is an unrelated volume that
# resolving the fixed BIRD partition should never read.
for image in /other.img /test.img; do
    "$B" dd if=/dev/zero of="$image" bs=512 count=1 seek=262143 conv=notrunc
done
"$B" losetup /dev/loop0 /other.img
"$B" losetup /dev/loop1 /test.img
"$B" ln -s /dev/loop1 /dev/mmcblk0p1
"$B" mkdir /tmp/seed
"$B" mount -t vfat /dev/loop1 /tmp/seed
"$B" cp -r /seed/. /tmp/seed/
if [ -x /lib/ld-musl-aarch64.so.1 ]; then
    # The source repair wrapper must skip an already mounted alias.
    /usr/sbin/fsck -T -M -y /dev/mmcblk0p1 >/tmp/skip 2>&1
    [ ! -s /tmp/skip ]
fi
"$B" umount /tmp/seed
if [ -x /opt/bird/bird-wait-tf1 ]; then
    # Exercise the helper both sides of the watch setup race. Unrelated
    # events alone must not signal readiness or keep the helper alive.
    /opt/bird/bird-wait-tf1
    "$B" rm /dev/mmcblk0p1
    if /opt/bird/bird-wait-tf1; then exit 1; fi
    (
        "$B" usleep 2000
        : >/dev/unrelated
        "$B" usleep 3000
        "$B" ln -s /dev/loop1 /dev/mmcblk0p1
    ) &
fi
read -r _ _ before _ </sys/block/loop1/stat
check_disks
[ "$FSCK_RET" = 0 ]
"$B" grep -Fq 'fsck.fat' /dev/fsck.log
if [ "$DIRECT_FAT" = yes ]; then
    # The fixture has two 2048-sector tables. The dispatcher reads
    # another ~2100 sectors. Catch an accidental fallback on clean boots.
    read -r _ _ after _ </sys/block/loop1/stat
    [ "$((after - before))" -ge 4096 ]
    [ "$((after - before))" -lt 5120 ]
fi
if [ -x /lib/ld-musl-aarch64.so.1 ]; then
    # Exercise the fallback separately from the direct-path I/O check.
    /usr/sbin/fsck -T -M -n LABEL=BIRD >/tmp/check 2>&1
    "$B" grep -q fsck.fat /tmp/check
    /usr/sbin/fsck -T -M -p -a LABEL=BIRD >/tmp/repair 2>&1
    "$B" grep -q fsck.fat /tmp/repair
fi
# Check what this BusyBox actually mounted, including the systemd handoff
# flags. Linux omits strictatime from /proc/mounts and prints the size in KiB.
"$B" grep -q '^devtmpfs /dev devtmpfs rw,relatime,' /proc/mounts
"$B" grep -qx 'proc /proc proc rw,relatime 0 0' /proc/mounts
"$B" grep -qx 'sysfs /sys sysfs rw,relatime 0 0' /proc/mounts
"$B" grep -qx 'tmpfs /run tmpfs rw,nosuid,nodev,size=[0-9]*k,nr_inodes=819200,mode=755 0 0' /proc/mounts
for dir in /tmp /update /sysroot /storage /flash; do [ -d "$dir" ]; done
[ -p /run/bird/bird-storage-ready ]
# This embedded BusyBox supports stat -t, not stat -c. Hex mode 1180
# identifies a FIFO with just owner read/write permission.
(set -- $(stat -t /run/bird/bird-storage-ready); [ "$4" = 1180 ])
[ -s /run/bird/boot-watchdog.pid ]
read -r boot_id </proc/sys/kernel/random/boot_id
"$B" grep -Fxq "boot_id=$boot_id" "/run/bird/boot-watchdog-$boot_id.log"
[ -s /run/bird/initramfs-launcher.pid ]
[ "$(cat /test-panel/brightness)" = 250 ]
[ "$(cat /test-panel/bl_power)" = 0 ]
# Wait for the stand-in launcher to confirm that its signal FIFO already
# existed at dispatch. A failed assertion in PID 1 must time out the VM.
while [ ! -s /run/bird/started ]; do "$B" usleep 1000; done
[ "$(cat /run/bird/started)" = "$(cat /run/bird/initramfs-launcher.pid)" ]
mount() {
    case "$*" in
        '-t exfat '*' /dev/mmcblk0p6 /birddata') return 0 ;;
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
"$B" mountpoint -q /flash
"$B" grep -q ' /flash vfat ro,' /proc/mounts
if [ "$FIXED" = yes ]; then
    [ "$boot" = /dev/mmcblk0p1 ]
    read -r reads rest </sys/class/block/loop0/stat
    [ "$reads" = 0 ]
fi
if [ -x /lib/ld-musl-aarch64.so.1 ]; then
    # Only now may the guest touch the unrelated FAT volume.
    "$B" rm /dev/mmcblk0p1
    "$B" ln -s /dev/loop0 /dev/mmcblk0p1
    status=0
    /usr/sbin/fsck -T -M -p -a LABEL=BIRD >/tmp/wrong 2>&1 || status=$?
    [ "$status" = 8 ] && [ ! -s /tmp/wrong ] || exit 1
    "$B" rm /dev/mmcblk0p1
    "$B" ln -s /dev/loop1 /dev/mmcblk0p1
fi
[ -s /flash/bird/bird-launcher ]
if [ -x /opt/bird/bird-sha256 ]; then
    # Exercise the actual guest kernel socket, including repeated empty
    # messages, a partial block, an exact buffer boundary and a short tail.
    : >/tmp/empty
    printf abc >/tmp/abc
    "$B" dd if=/dev/zero of=/tmp/block bs=32768 count=2
    printf x >/tmp/tail
    "$B" cat /tmp/block >>/tmp/tail
    (
        set -- /tmp/empty /tmp/abc /tmp/block /tmp/tail /tmp/empty /tmp/empty
        expected=$("$B" sha256sum "$@" | "$B" awk '{print $1}')
        actual=$(/opt/bird/bird-sha256 "$@")
        [ "$actual" = "$expected" ]
        if /opt/bird/bird-sha256 /tmp/abc /tmp/missing; then exit 1; fi
        if /opt/bird/bird-sha256 /tmp; then exit 1; fi
    )
fi
[ -s /flash/mount-storage.sh ]
[ -s /flash/SYSTEM ]
[ ! -f /flash/bird-loader-failure.txt ]
if [ -e /check-storage ]; then
    # Exercise first setup and the already-configured path.
    # Only the physical mount operations are stubbed here.
    (
        mount_part() { :; }
        mount() { :; }
        mkdir -p /storage/.config/system/configs
        echo test=keep >/storage/.config/system/configs/system.cfg
        for pass in first configured; do
            . /check-storage
            [ -s /storage/.config/swap.conf ]
            [ -s /storage/.config/sleep.conf.d/sleep.conf ]
            [ -s /storage/.config/retroarch/retroarch.cfg ]
            "$B" grep -qx 'system.suspendmode=off' /storage/.config/system/configs/system.cfg
            [ -z "${LD_LIBRARY_PATH:-}" ]
            if [ -x /flash/bird/bird-policy-check ]; then
                /flash/bird/bird-policy-check /flash/bird/bird-sleep.conf /storage/.config/sleep.conf.d/sleep.conf
                /flash/bird/bird-policy-check /flash/bird/bird-swap.conf /storage/.config/swap.conf
                if [ "$pass" = first ]; then
                    # A configured boot must work without loading the SYSTEM
                    # executable or its libraries. Check the target ABI too.
                    "$B" ln -s /storage/.config/swap.conf /tmp/swap-link
                    if /flash/bird/bird-policy-check /flash/bird/bird-swap.conf /tmp/swap-link; then exit 1; fi
                    "$B" rm /sysroot/usr/bin/busybox
                fi
            fi
        done
    )
fi
umount /flash/SYSTEM
umount /flash/mount-storage.sh
umount /flash/bird
# Replace the first byte with NUL without changing the file length.
mount -o remount,rw /flash
$B dd if=/dev/zero of="$BIRD_LOADER_ROOT/bird/bird-device-contract.tsv" bs=1 count=1 conv=notrunc
mount -o remount,ro /flash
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
if command -v bird_console >/dev/null; then
    [ ! -d /dev/.progress ]
    bird_console StartProgress countdown check 0 done
    [ -d /dev/.progress ]
    [ ! -e /dev/.progress/run ]
    : >/dev/.progress/keep
    bird_console showcursor
    [ -f /dev/.progress/keep ]
fi
exec "$B" poweroff -f
"""


def make_overlay(root, *, zstd=False, system_root=None, handoff=None):
    card = root / "card"
    manifest = (root / "deploy-manifest.tsv").read_bytes()
    release, = re.findall(rb"^release\t([A-Za-z0-9._-]+)$", manifest, re.M)
    release = release.decode()
    base = f"seed/bird-releases/{release}"
    files = {
        "seed/SYSTEM": b"", "seed/mount-storage.sh": b"",
        f"birddata/Bird/runtime/{release}/ROCKNIX-SYSTEM": b"image",
        "birddata/MUOS/runtime/ROCKNIX-STORAGE": b"",
        f"{base}/deploy-manifest.tsv": manifest,
        f"{base}/.complete": hashlib.sha256(manifest).hexdigest().encode() + b"\n",
    }
    for path in [card / "post-flash.sh", card / "mount-storage.sh", *(card / "bird").rglob("*")]:
        if path.is_file():
            files[f"{base}/{path.relative_to(card)}"] = path.read_bytes()
    if system_root:
        # SYSTEM's BusyBox runs before switch_root. Keep its libraries
        # under /sysroot so the guest really uses the initramfs loader.
        policy, _ = (card / "mount-storage.sh").read_bytes().split(b"# The manifest-bound hermetic SYSTEM")
        files["check-storage"] = policy
        files["birddata/Bird/namespace-v1.tsv"] = b"revision\tbird-canonical-namespace-v1\nstate\tcommitted\n"
        for name in ("usr/bin/busybox", "usr/lib/libm.so.6", "usr/lib/libc.so.6"):
            files["sysroot/" + name] = (system_root / name).read_bytes()
        for name in ("retroarch-core-options.cfg", "retroarch.cfg"):
            files["sysroot/usr/config/retroarch/" + name] = b"test configuration\n"
    contract = (card / "bird/bird-device-contract.tsv").read_bytes().splitlines()
    if b"storage.root_device\tstring\t/birddata/Bird/runtime/storage.ext4" in contract:
        files["birddata/Bird/runtime/storage.ext4"] = files.pop("birddata/MUOS/runtime/ROCKNIX-STORAGE")
    dirs = {"seed/bird"} | {str(p) for name in files for p in Path(name).parents if p != Path(".")}
    overlay = card / "bird-initramfs.cpio.gz"
    # Run the packaged PID 1 code through command-line parsing. Stop before
    # recovery and disk operations that require the physical SD controller.
    # QEMU lacks the panel and gamepad. Substitute their sysfs paths only.
    prefix, _ = extract(overlay, "init").split(b"# main boot sequence\n")
    # Keep older releases testable, but fail if a new release silently
    # takes the slower fstab fallback under normal guest conditions.
    prefix = prefix.replace(b"\nunset BIRD_FRESH_FIFO\n",
                            b'\n[ "$BIRD_FRESH_FIFO" = yes ] || exit 1\nunset BIRD_FRESH_FIFO\n')
    early = extract(overlay, "bird-early.sh").replace(
        b"/sys/class/backlight/backlight", b"/test-panel").replace(
        b"/sys/bus/platform/drivers/rocknix-singleadc-joypad", b"/test-pad")
    launcher = b"""#!/usr/bin/sh
[ -p /run/bird/bird-storage-ready ] || exit 1
[ -s /run/bird/boot-watchdog.pid ] || exit 1
echo "$$" >/run/bird/started
"""
    # Give Linux the compressed overlay, followed by an independent test
    # archive. The release loader and card-mode scripts come only from the
    # first archive. An experiment must never mutate a packaged release.
    data = bytearray(overlay.read_bytes())
    if zstd:
        raw = gzip.decompress(data)
        packed = subprocess.check_output(
            ["zstd", "-q", "-T1", "-19", f"--stream-size={len(raw)}", "-c"], input=raw)
        if subprocess.check_output(["zstd", "-qd", "-c"], input=packed) != raw:
            raise ValueError("zstd overlay round trip failed")
        print(f"overlay bytes: gzip {len(data)}, zstd {len(packed)}")
        data = bytearray(packed)
    data.extend(bytes(-len(data) % 512))
    for directory in sorted(dirs):
        data.extend(record(directory, mode=0o040755))
    for name, payload in files.items():
        data.extend(record(name, payload, 0o100755 if name == "sysroot/usr/bin/busybox" else 0o100644))
    data.extend(record("test.img", fat32_prefix(b"BIRD")))
    data.extend(record("other.img", fat32_prefix(b"OTHER")))
    data.extend(record("test-panel", mode=0o040755))
    data.extend(record("test-pad", mode=0o040755))
    data.extend(record("test-panel/max_brightness", b"2499\n"))
    data.extend(record("test-panel/brightness", b"0\n"))
    data.extend(record("test-panel/bl_power", b"4\n"))
    if handoff is not None:
        # A timeout must never masquerade as the final success poweroff.
        if early.count(b"$BUSYBOX poweroff -f") != 1:
            raise ValueError("unexpected watchdog shutdown path")
        early = early.replace(b"$BUSYBOX poweroff -f", b"exit 1")
        launcher += b"""read -r signal </run/bird/bird-storage-ready
[ "$signal" = ready ] || exit 1
echo ready >/run/bird/bird-storage-anchor-ready
"""
    data.extend(record("bird-early.sh", early, 0o100755))
    data.extend(record("opt/bird/bird-launcher", launcher, 0o100755))
    fixed = b"FIXED=yes\n" if b"BIRD_BOOT_TYPE=" in prefix else b"FIXED=no\n"
    fixed += b"DIRECT_FAT=yes\n" if b"/usr/sbin/fsck.vfat -p -a " in prefix else b"DIRECT_FAT=no\n"
    check = CHECK
    if handoff is not None:
        # A source-root integration guest shares the release loader and
        # disposable FAT setup. It continues into PID 1 in a separate run
        # from the destructive checks on the synthetic FAT contents.
        start = check.index(b"mount() {")
        end = check.index(b"mount_flash\n", start)
        finish = check.index(b'if [ -x /opt/bird/bird-sha256 ]', end)
        prepare, enter = handoff
        check = check[:start] + prepare + check[end:finish] + enter
    if b"storage.content_device\tstring\t/dev/mmcblk0p2" in contract:
        check = check.replace(b"/dev/mmcblk0p6", b"/dev/mmcblk0p2")
    data.extend(record("bird-check", prefix + fixed + check, 0o100755))
    data.extend(record("TRAILER!!!"))
    data.extend(bytes(-len(data) % 512))
    return release, data


PROFILE_FIT_SHA = "7bc57410f8d0bae0edf1d6906bf3c000b46ce7b9d1cb3ba6e7c2eabbaa19652f"
PROFILE_GUEST_SHA = "03be4128c4771e7edaa6535ce397a327c3eb72e54dbabf15a1d4ff360d96a998"


def check_profile_fit(itb, entry):
    # This diagnostic has no installable image or update contract. Keep its
    # linked guest and FIT together and outside headroom.DIGESTS.
    if hashlib.sha256(itb).hexdigest() != PROFILE_FIT_SHA:
        raise ValueError("unexpected counter FIT")
    if hashlib.sha256(entry).hexdigest() != PROFILE_GUEST_SHA:
        raise ValueError("unexpected counter guest")


def direct_loaders(build, image, work, *, inline=False, trial=None):
    """Stage the actual linked U-Boot code and a reference for the guest."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "uboot-fast"))
    direct = import_module("assemble-direct")
    frame = image.with_name("KERNEL.lz4").read_bytes()
    variant = trial or ("inline" if inline else "direct")
    itb = (build / f"{variant}.itb").read_bytes()
    entry = build / f"test-{variant}.bin"
    if trial:
        import headroom
        if trial == "ticks":
            check_profile_fit(itb, entry.read_bytes())
        elif trial in ("timed", "early"):
            import inline_profile
            inline_profile.verify(build, early=trial == "early")
        else:
            firmware = headroom.assemble(build, (build/"control.bin").read_bytes(), trial)
            if (build/f"{trial}.bin").read_bytes() != firmware:
                raise ValueError(f"bootloader differs from the verified {variant} build")
        limit = direct.BOUND if trial in ("control", "ticks") else headroom.WINDOW
        if not 0 < len(frame) <= limit:
            raise ValueError("frame exceeds trial limit")
        decoded = direct.one.lz4.parse_lz4_frame(frame, output_limit=headroom.WINDOW).output
        direct.one.validate_image(decoded, direct.STAGING)
        size = len(decoded)
    else:
        control = (build / "bird-uboot-one-copy-dram.bin").read_bytes()
        firmware, size = direct.assemble(control, itb, frame, inline=inline)
        path = build/f"bird-uboot-{variant}-lz4.bin"
        if path.read_bytes() != firmware:
            raise ValueError(f"bootloader differs from the verified {variant} build")
    proper = direct.fit.parse_fit(itb)["/images/uboot"]["data"]
    reference = image.read_bytes()
    if len(reference) != size:
        raise ValueError("unexpected reference Image length")
    loaders = []
    for name, address, data in (
        ("proper", 0x4a000000, proper),
        ("frame", direct.one.lz4.parse_environment(proper)["kernel_addr_r"], frame),
        ("reference", 0x56000000, struct.pack("<Q", size) + reference),
    ):
        path = work / name
        path.write_bytes(data)
        loaders.extend(["-device", f"loader,file={path},addr={address:#x},force-raw=on"])
    return entry, loaders


def decoder_instructions(output, *, placement=False):
    """One virtual ns per guest instruction, rounded to the guest timer tick."""
    name = b"bird-placement" if placement else b"bird-lz4"
    samples = re.findall(rb"^" + name + rb" ([0-9a-f]{16}) ([0-9a-f]{16})\r?$", output, re.M)
    if len(samples) != 1:
        raise ValueError(f"expected one {name.decode()} counter from the QEMU entry stub")
    ticks, rate = (int(word, 16) for word in samples[0])
    if not ticks or not rate:
        raise ValueError(f"invalid {name.decode()} counter")
    return round(ticks * 1_000_000_000 / rate)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path, help="uncompressed kernel Image")
    parser.add_argument("root", type=Path, help="build containing card/ and deploy-manifest.tsv")
    parser.add_argument("--system-root", type=Path, help="exercise storage setup with the extracted SYSTEM BusyBox and libraries")
    parser.add_argument("--zstd", action="store_true", help="test a temporary zstd overlay in the guest")
    decoder = parser.add_mutually_exclusive_group()
    decoder.add_argument("--direct-lz4", type=Path, metavar="BUILD",
                         help="run the direct U-Boot decoder and Image placement test using Image's sibling KERNEL.lz4")
    decoder.add_argument("--inline-lz4", type=Path, metavar="BUILD",
                         help="run the same test with the inline decoder build")
    decoder.add_argument("--headroom", type=Path, metavar="BUILD")
    parser.add_argument("--trial", choices=("control", "wide", "direct", "inline", "ticks", "timed", "early"))
    parser.add_argument("--ram-mib", type=int, choices=(512, 1024, 2048), default=512)
    parser.add_argument("--count-lz4", action="store_true",
                        help="use QEMU's instruction clock to measure the linked decoder in the test guest")
    args = parser.parse_args()
    build = args.direct_lz4 or args.inline_lz4 or args.headroom
    if bool(args.headroom) != bool(args.trial):
        parser.error("--headroom and --trial must be used together")
    if args.count_lz4 and not build:
        parser.error("--count-lz4 requires a decoder build")
    release, data = make_overlay(args.root, zstd=args.zstd, system_root=args.system_root)
    with tempfile.TemporaryDirectory() as tmp:
        overlay = Path(tmp) / "release.cpio"
        overlay.write_bytes(data)
        entry, loaders = args.image, []
        if build:
            entry, loaders = direct_loaders(build, args.image, Path(tmp), inline=bool(args.inline_lz4), trial=args.trial)
        counters = ["-icount", "shift=0", "-serial", "stdio"] if args.count_lz4 else []
        guest = subprocess.run(
            ["qemu-system-aarch64", "-machine", "virt,gic-version=3", "-cpu", "cortex-a53",
             "-m", str(args.ram_mib), "-smp", "2", "-nodefaults", "-nographic", *counters,
             "-nic", "none", "-kernel", str(entry), "-initrd", str(overlay), *loaders,
             "-append", "rdinit=/bird-check panic=0 boot=LABEL=BIRD disk=FILE=BIRD-STORAGE "
                        f"quiet bird_release={release}"],
            check=True, timeout=45 if args.headroom else 15, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
        if args.count_lz4:
            print(f"QEMU LZ4 decoder instructions (approximate): {decoder_instructions(guest.stdout)}")
            if b"bird-placement " in guest.stdout:
                print("QEMU post-decode placement instructions (approximate):",
                      decoder_instructions(guest.stdout, placement=True))
    if args.system_root:
        print("ok - first and configured storage policies ran with SYSTEM BusyBox before switch_root")
    print(f"ok - {release} dispatched the launcher, checked and mounted FAT, bound the verified runtime "
          "and rejected same-size damage in QEMU")
