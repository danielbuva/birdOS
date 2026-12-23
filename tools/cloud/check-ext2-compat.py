#!/usr/bin/env python3
"""Compare ordinary ext2 data/ACL semantics in disposable ARM64 virt guests.

Only regular files created in a temporary directory become guest disks.
Both kernels must use the same additional virt-only options; this is not an
H700 boot, timing or device-number test.
"""
import argparse
import gzip
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
record = runpy.run_path(str(ROOT / "kernel/rocknix/trim/test-lean-initramfs.py"))["record"]

COMMON = r'''
#!/bin/sh
set -e
B=/bin/busybox
fail() {
    echo "ext2 guest FAIL"
    $B poweroff -f
    while :; do $B sleep 1; done
}
trap fail EXIT
$B mount -t devtmpfs devtmpfs /dev
$B mount -t proc proc /proc
$B mount -t sysfs sysfs /sys
for i in 1 2 3 4 5 6 7 8 9 10; do
    [ -b /dev/vda ] && break
    $B sleep 1
done
[ -b /dev/vda ]
verify() {
    [ "$($B cat /data/untouched)" = "untouched" ]
    [ "$($B cat /data/new-name)" = "bird-data" ]
    [ "$($B cat /data/hardlink)" = "bird-data" ]
    [ "$($B readlink /data/symlink)" = "new-name" ]
    /probe verify
}
'''
CREATE = r'''
$B mount -t ext2 -o rw,noatime,user_xattr,acl,errors=remount-ro /dev/vda /data
$B grep -q '^/dev/vda /data ext2 ' /proc/mounts
echo untouched >/data/untouched
echo bird-data >/data/old-name
$B mv /data/old-name /data/new-name
$B ln /data/new-name /data/hardlink
$B ln -s new-name /data/symlink
/probe create
$B sync
$B umount /data
$B mount -t ext2 -o ro,user_xattr,acl /dev/vda /data
verify
$B umount /data
# Do not infer equivalence from acceptance: ext4 can ignore old options.
for opt in oldalloc orlov reservation noreservation nobh xip dax nouser_xattr noacl; do
    if $B mount -t ext2 -o ro,"$opt" /dev/vda /data; then
        echo "OPTION $opt accepted"
        $B umount /data
    else
        echo "OPTION $opt refused"
    fi
done
$B dmesg | $B grep -Ei 'EXT[24]-fs.*(removed|deprecated|unsupported|unknown|ext2|option)' || :
'''
VERIFY = r'''
$B mount -t ext2 -o ro,user_xattr,acl /dev/vda /data
$B grep -q '^/dev/vda /data ext2 ' /proc/mounts
verify
$B umount /data
'''
FINISH = r'''
echo "ext2 guest PASS"
trap - EXIT
$B poweroff -f
while :; do $B sleep 1; done
'''


def archive(busybox, probe, create):
    dirs = ("bin", "dev", "proc", "sys", "data")
    data = b"".join(record(p, mode=0o040755) for p in dirs)
    data += record("bin/busybox", busybox.read_bytes(), 0o100755)
    data += record("bin/sh", b"busybox", 0o120777)
    data += record("probe", probe.read_bytes(), 0o100755)
    data += record("init", (COMMON.lstrip() + (CREATE if create else VERIFY) + FINISH).encode(), 0o100755)
    data += record("TRAILER!!!")
    return gzip.compress(data + bytes(-len(data) % 512), mtime=0)


def features(disk):
    result = subprocess.run(["dumpe2fs", "-h", disk], check=True,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    vals = next(line.split(":", 1)[1].split() for line in result.stdout.splitlines()
                if line.startswith("Filesystem features:"))
    if "extent" in vals or "has_journal" in vals:
        raise ValueError("not an ordinary ext2 filesystem")
    return vals


def check(disk):
    subprocess.run(["e2fsck", "-fn", disk], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def guest(args, kernel, disk, create, name, temp):
    ram = temp / "guest.cpio.gz"
    ram.write_bytes(archive(args.busybox, args.probe, create))
    command = [args.qemu, "-machine", "virt", "-cpu", "cortex-a53",
               "-accel", "tcg", "-m", "512", "-smp", "2", "-nodefaults",
               "-display", "none", "-serial", "stdio", "-nic", "none", "-no-reboot",
               "-kernel", str(kernel), "-initrd", str(ram),
               "-append", "console=ttyAMA0 rdinit=/init panic=0",
               "-drive", f"if=none,id=oldcard,format=raw,file={disk}",
               "-device", "virtio-blk-device,drive=oldcard"]
    if args.bios_dir:
        command.extend(["-L", str(args.bios_dir)])
    try:
        result = subprocess.run(command, check=False, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, timeout=60)
    except subprocess.TimeoutExpired as error:
        print((error.stdout or b"")[-8000:].decode(errors="replace"))
        raise
    serial = result.stdout.decode(errors="replace")
    if result.returncode or "ext2 guest PASS" not in serial:
        print(serial[-8000:])
        raise SystemExit(f"guest {name} failed ({result.returncode})")
    print(f"PASS {name}", flush=True)
    for line in serial.splitlines():
        if line.startswith("OPTION ") or ("EXT4-fs" in line and
                                         ("ext2" in line or "removed" in line)):
            print(line, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("baseline", "trial", "busybox", "probe"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--qemu", default="qemu-system-aarch64")
    parser.add_argument("--bios-dir", type=Path)
    parser.add_argument("--block-size", type=int, choices=(1024, 4096), help="repeat only one old-card format")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="bird-ext2-compat-") as tmp:
        tmp = Path(tmp)
        for size, inode in ((1024, 128), (4096, 256)):
            if args.block_size is not None and size != args.block_size:
                continue
            seed = tmp / f"seed-{size}.img"
            with seed.open("wb") as f:
                f.truncate(64 * 1024 * 1024)
            subprocess.run(["mke2fs", "-t", "ext2", "-F", "-b", str(size),
                            "-I", str(inode), seed], check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            before = features(seed)
            check(seed)
            for name, kernel, other in (("baseline", args.baseline, args.trial),
                                        ("trial", args.trial, args.baseline)):
                disk = tmp / f"{name}-{size}.img"
                shutil.copyfile(seed, disk)
                guest(args, kernel, disk, True, f"{name}/{size} create+remount", tmp)
                check(disk)
                if features(disk) != before:
                    raise ValueError("ext2 features changed")
                guest(args, other, disk, False, f"{name}/{size} other reader", tmp)
                check(disk)
                if features(disk) != before:
                    raise ValueError("ext2 features changed after other reader")
                disk.unlink()
            seed.unlink()


if __name__ == "__main__":
    main()
