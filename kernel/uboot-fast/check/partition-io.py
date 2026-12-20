#!/usr/bin/env python3
"""Measure early FAT selection, checking and mounting on a diskless AArch64 guest."""
import argparse
import json
import mmap
from pathlib import Path
import re
import runpy
import struct
import subprocess
import tempfile

ROCKNIX = Path(__file__).resolve().parents[2] / "rocknix"
release = runpy.run_path(str(ROCKNIX / "trim/check-release-boot.py"))
exfat = runpy.run_path(str(ROCKNIX / "trim/test-exfat-readahead.py"))
layout = runpy.run_path(str(ROCKNIX / "provision/layout.py"))
record = exfat["record"]
SECTORS = 123473920


def populate(data):
    """Synthetic 120 entries using 51,926 clusters. No file contents are read."""
    root = len(data) - 1024

    def entry(parent, slot, name, first, size=None):
        at = root + (parent - 2) * 1024 + slot * 32
        if len(data) < at + 32:
            data.extend(bytes(at + 32 - len(data)))
        struct.pack_into("<11sB8xH4xHI", data, at, name.encode().ljust(11, b" "),
                         16 if size is None else 32, first >> 16, first & 65535, size or 0)

    def allocate(first, count):
        for sector in (32, 32 + 1016):
            for k in range(first, first + count):
                value = k + 1 if k + 1 < first + count else 0x0fffffff
                struct.pack_into("<I", data, sector * 512 + k * 4, value)

    # Nearby and scattered directories. Include empty files,
    # a long chain and high cluster numbers. The data clusters stay sparse.
    for i, cluster in enumerate((4, 6, 12, 18, 33, 128, 512, 11920, 12010, 13455), 1):
        allocate(cluster, 1)
        entry(2, i, f"DIR{i:04d}", cluster)
        entry(cluster, 0, ".", cluster)
        entry(cluster, 1, "..", 0)
        for j in range(10):
            entry(cluster, 2 + j, f"F{j:07d}BIN", 0, 0)
        if i == 1:
            allocate(15000, 51907)
            entry(cluster, 12, "D0000012BIN", 15000, 51907 * 1024 - 13)
        if i <= 8:
            allocate(74000 + i, 1)
            entry(cluster, 13, "D0000013BIN", 74000 + i, 1011)
    for sector in (1, 7):
        struct.pack_into("<I", data, sector * 512 + 488, 130040 - 51926)


def volumes(populated):
    # Layout A is the two-partition schema. No real drive or card image.
    parts = layout["geometry"]("A", SECTORS)
    (start, mbr), = layout["tables"](parts)
    boot, data = parts["BIRD"], parts["DATA"]
    if start or boot.length != 262144:
        raise ValueError("unexpected partition geometry")
    fat = release["fat32_prefix"](b"BIRD", cluster=2, offset=boot.start)
    if populated:
        populate(fat)
    other = exfat["exfat_prefix"](8, offset=data.start, sectors=data.length,
                                  fat_sectors=4096, heap=8192, label="BIRD-DATA")
    extra = record("card", mbr) + record("fat", fat) + record("data.img", other)
    commands = [f"$B dd if=/{name} of=/card bs=4096 seek={part.start // 8} conv=notrunc"
                for name, part in (("fat", boot), ("data.img", data))]
    commands.append(f"$B dd if=/dev/zero of=/card bs=512 count=1 seek={SECTORS - 1} conv=notrunc")
    return extra, "\n".join(commands).encode()


SETUP = br"""#!/usr/bin/sh
set -e
B=/usr/bin/busybox
trap 'exec $B poweroff -f' EXIT
retried=no
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
$B mount -t devtmpfs devtmpfs /dev
$B mkdir -p /proc /sys /run /tmp /flash
$B mount -t proc proc /proc
$B mount -t sysfs sysfs /sys
$B mount -t tmpfs tmpfs /run
boot=LABEL=BIRD
disk=FILE=BIRD-STORAGE
RUN_FSCK=yes
RUN_FSCK_DISKS=" LABEL=BIRD"
SILENT_OUT=/dev/null
publish() {
    $B losetup -P /dev/loop1 /card
    [ -b /dev/loop1p1 ] && [ -b /dev/loop1p2 ] || exit 1
    scanned=$(snapshot)
    $B ln -s /dev/loop1p1 /dev/mmcblk0p1
    $B ln -s /dev/loop1p2 /dev/mmcblk0p2
}
snapshot() {
    for path in /sys/block/loop1/loop1p1 /sys/block/loop1/loop1p2 /sys/block/loop1; do
        if [ -r "$path/stat" ]; then
            read -r r _ s _ w _ <"$path/stat"
            echo "$r $s $w"
        else
            echo "0 0 0"
        fi
    done
}
progress() {
    case "$1" in "Checking disk(s):"*) selected=$(snapshot);; esac
}
force_fsck() { exec $B poweroff -f; }
do_reboot() { exec $B poweroff -f; }
"""

# The late case makes the disk appear only after the first device-not-found
# return. Exercise the real retry without relying on host or guest speed.
LATE = br"""
usleep() {
    if [ "$1" = 500000 ] && [ ! -b /dev/loop1p1 ]; then
        publish || exit 1
        retried=yes
    fi
    $B usleep "$1"
}
"""
FINISH = br"""
set +e
check_disks
set -e
[ "$FSCK_RET" = 0 ]
$B grep -Fq 'fsck.fat' /dev/fsck.log
checked=$(snapshot)
mount_part "$boot" /flash ro,noatime "$BIRD_BOOT_TYPE"
$B grep -q ' /flash vfat ro,' /proc/mounts
mounted=$(snapshot)
$B umount /flash
echo bird-early-io "$boot" "$retried" $scanned $selected $checked $mounted verified > /run/results
exec $B poweroff -f
"""


def script(init, commands, late):
    chunks = [SETUP, commands]
    for name in (b"check_disks", b"mount_common", b"mount_part"):
        head = name + b"() {"
        if init.count(b"\n" + head) != 1:
            raise ValueError(f"expected one definition of {name!r}")
        body, _ = init.split(b"\n" + head)[1].split(b"\n}\n", 1)
        chunks.append(head + body + b"\n}")
    chunks.extend((LATE if late else b"publish", FINISH))
    return b"\n".join(chunks)


def counts(mem, late):
    target = b"LABEL=BIRD yes" if late else b"/dev/mmcblk0p1 no"
    values = set(re.findall(b"bird-early-io " + target + rb" ((?:[0-9]+ ){36})verified", mem))
    if len(values) != 1:
        raise ValueError(f"missing or ambiguous completed {target!r} trial")
    numbers = list(map(int, values.pop().split()))
    if any(numbers[2::3]):
        raise ValueError("unexpected disk write")
    prev = numbers[:9]
    if any(prev[:6]) or not prev[6] or not prev[7]:
        raise ValueError("expected initial whole-disk partition scan")
    result = dict(scan=dict(reads=prev[6], sectors=prev[7]))
    # The late trial selects by label before the loop is attached. Its
    # first real counts are the scan on retry, before the checker runs.
    if late:
        if any(numbers[9:18]):
            raise ValueError("unexpected I/O before late attachment")
        numbers[9:18] = prev
    for step, at in zip(("selection", "check", "mount"), (9, 18, 27)):
        current = numbers[at:at + 9]
        if any(new < old for new, old in zip(current, prev)):
            raise ValueError("partition counters went backwards")
        result[step] = {part: {"reads": current[i] - prev[i], "sectors": current[i+1] - prev[i+1]}
                        for part, i in (("p1", 0), ("p2", 3), ("disk", 6))}
        stats = result[step]
        if any(stats["disk"][k] < stats["p1"][k] + stats["p2"][k] for k in ("reads", "sectors")):
            raise ValueError("partition counts exceed whole disk")
        prev = current
    if result["check"]["p1"]["sectors"] < 2 * 1016 or not result["mount"]["p1"]["reads"]:
        raise ValueError("incomplete FAT check or mount")
    return result


def measure(kernel, archive, init, ram, populated, late):
    extra, commands = volumes(populated)
    extra += record("observe", script(init, commands, late), 0o100755) + record("TRAILER!!!")
    with tempfile.TemporaryDirectory() as work:
        memory = Path(work) / "ram"
        test = Path(work) / "initrd"
        test.write_bytes(archive + bytes(-len(archive) % 512) + extra + bytes(-len(extra) % 512))
        # No guest drives, network or serial console. Recover the completion
        # marker from disposable guest RAM, as in test-exfat-readahead.py.
        subprocess.run(["qemu-system-aarch64", "-object",
                        f"memory-backend-file,id=mem,size={ram}M,mem-path={memory},share=on",
                        "-machine", "virt,gic-version=3,memory-backend=mem", "-cpu", "cortex-a53",
                        "-m", str(ram), "-smp", "2", "-nodefaults", "-nographic", "-nic", "none",
                        "-icount", "shift=0", "-kernel", str(kernel), "-initrd", str(test),
                        "-append", "rdinit=/observe panic=0 boot=LABEL=BIRD disk=FILE=BIRD-STORAGE quiet"],
                       stdin=subprocess.DEVNULL, check=True, timeout=45)
        with memory.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mem:
            return counts(mem, late)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kernel", type=Path, help="uncompressed Image")
    parser.add_argument("overlay", type=Path, help="matching gzip overlay containing /init")
    parser.add_argument("--base", type=Path, help="matching external base when not built into Image")
    parser.add_argument("--ram", type=int, choices=(512, 1024, 2048), default=512)
    parser.add_argument("--populated", action="store_true", help="add scattered synthetic directories")
    args = parser.parse_args()
    init = release["extract"](args.overlay, "init")
    base = args.base.read_bytes() if args.base else b""
    archive = base + bytes(-len(base) % 512) + args.overlay.read_bytes()
    for late in (False, True):
        stats = measure(args.kernel, archive, init, args.ram, args.populated, late)
        print(json.dumps(dict(ram=args.ram, populated=args.populated, late=late, **stats)), flush=True)
