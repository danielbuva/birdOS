#!/usr/bin/env python3
"""Compare directory I/O in two Tier 1 kernels using disposable guest storage."""

import argparse
import mmap
from pathlib import Path
import re
import runpy
import struct
import subprocess
import tempfile

record = runpy.run_path(str(Path(__file__).with_name("test-lean-initramfs.py")))["record"]


def exfat_prefix(cluster_shift, *, sectors=32768, offset=0, fat_sectors=32, heap=256, label=""):
    """Test volume with 512-byte sectors, one bitmap cluster and one root cluster."""
    # The guest extends the image. Cluster 2 holds the bitmap, 3 the empty
    # root directory. Use the kernel's built-in case conversion table.
    fat, cluster = 24, 1 << cluster_shift
    clusters = (sectors - heap) // cluster
    if (fat + fat_sectors > heap or not 2 <= clusters <= fat_sectors * 128 - 2 or
            (clusters + 7) // 8 > cluster * 512 or len(label.encode("utf-16-le")) > 22):
        raise ValueError("test exFAT volume does not fit")
    data = bytearray((heap + 2 * cluster) * 512)
    data[:11] = b"\xeb\x76\x90EXFAT   "
    struct.pack_into("<QQIIIIIIHHBBBBB", data, 64, offset, sectors, fat, fat_sectors, heap,
                     clusters, 3, 123, 0x100, 0, 9, cluster_shift, 1, 0x80, 0xff)
    for i in range(1, 10):
        data[512 * i - 2:512 * i] = b"\x55\xaa"
    checksum = 0
    for pos, value in enumerate(data[:11 * 512]):
        if pos not in (106, 107, 112):
            checksum = (((checksum & 1) << 31) + (checksum >> 1) + value) & 0xffffffff
    data[11 * 512:12 * 512] = struct.pack("<I", checksum) * 128
    data[12 * 512:24 * 512] = data[:12 * 512]
    struct.pack_into("<IIII", data, fat * 512, 0xfffffff8, 0xffffffff, 0xffffffff, 0xffffffff)
    data[heap * 512] = 3
    struct.pack_into("<B19xIQ", data, (heap + cluster) * 512, 0x81, 2, (clusters + 7) // 8)
    if label:
        name = label.encode("utf-16-le")
        struct.pack_into("<BB22s", data, (heap + cluster) * 512 + 32, 0x83, len(name) // 2, name)
    return data


SCRIPT = b"""#!/usr/bin/sh
set -eu
B=/usr/bin/busybox
$B mount -t devtmpfs devtmpfs /dev
$B mount -t sysfs sysfs /sys
$B dd if=/dev/zero of=/volume.img bs=512 count=1 seek=32767 conv=notrunc
$B losetup /dev/loop0 /volume.img
$B mount -t exfat /dev/loop0 /data
$B mkdir -p /data/Bird/runtime/dev-current /data/MUOS/runtime /data/ROMS /data/MEDIA
echo system >/data/Bird/runtime/dev-current/ROCKNIX-SYSTEM
echo storage >/data/MUOS/runtime/ROCKNIX-STORAGE
echo game >/data/ROMS/test
echo track >/data/MEDIA/test
$B umount /data
$B losetup -d /dev/loop0
$B losetup /dev/loop0 /volume.img
echo 0 >/sys/block/loop0/queue/nomerges
$B mount -t exfat -o ro /dev/loop0 /data
read -r r0 m0 s0 rest </sys/block/loop0/stat
[ -f /data/Bird/runtime/dev-current/ROCKNIX-SYSTEM ]
[ -f /data/MUOS/runtime/ROCKNIX-STORAGE ]
$B mount --bind /data/ROMS /roms
$B mount --bind /data/MEDIA /media
read -r r m s rest </sys/block/loop0/stat
read -r system </data/Bird/runtime/dev-current/ROCKNIX-SYSTEM
read -r storage </data/MUOS/runtime/ROCKNIX-STORAGE
read -r game </roms/test
read -r track </media/test
[ "$system $storage $game $track" = 'system storage game track' ]
$B umount /media
$B umount /roms
$B umount /data
echo "bird-exfat $((r-r0)) $((m-m0)) $((s-s0)) verified" >/result
exec $B poweroff -f
"""


def measure(kernel, cluster_shift):
    with tempfile.TemporaryDirectory() as tmp:
        ram = Path(tmp) / "guest-ram"
        initrd = Path(tmp) / "test.cpio"
        data = b"".join(record(d, mode=0o040755) for d in ("sys", "data", "roms", "media"))
        data += record("volume.img", exfat_prefix(cluster_shift)) + record("check", SCRIPT, 0o100755)
        data += record("TRAILER!!!")
        initrd.write_bytes(data + bytes(-len(data) % 512))
        # Tier 1 has no PL011 console. Read the guest's result from its
        # private RAM after poweroff. No host disk is passed to the guest.
        subprocess.run(["qemu-system-aarch64", "-object",
                        f"memory-backend-file,id=ram,size=256M,mem-path={ram},share=on",
                        "-machine", "virt,gic-version=3,memory-backend=ram", "-cpu", "cortex-a53",
                        "-m", "256", "-smp", "2", "-nodefaults", "-nographic", "-nic", "none",
                        "-kernel", str(kernel), "-initrd", str(initrd),
                        "-append", "rdinit=/check panic=0"], check=True,
                       stdin=subprocess.DEVNULL, timeout=15)
        with ram.open("rb") as source, mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ) as mem:
            results = set(re.findall(rb"bird-exfat (\d+) (\d+) (\d+) verified", mem))
        if len(results) != 1:
            raise RuntimeError(f"{kernel} with cluster shift {cluster_shift}: "
                               f"expected one verified read count, got {results!r}")
        return tuple(map(int, results.pop()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("control", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    # Include clusters larger than the driver's 128 KiB read-ahead cap.
    for shift in (3, 6, 8, 9):
        before, after = measure(args.control, shift), measure(args.candidate, shift)
        print(f"{1 << (shift - 1)} KiB clusters, reads, merges, sectors: {before} -> {after}")
        if not (before[2] == after[2] == 7 * min(1 << shift, 256) and
                0 < after[0] < before[0] and after[1] > before[1]):
            raise SystemExit("directory reads did not coalesce over the same footprint")
