#!/usr/bin/env python3
"""Normal filesystem lifecycle on disposable QEMU SD images, never a card.

Uses the existing checked C fixture, normal mount/unmount, and strict
read-only host checks. No interruption cases or filesystem repair.
"""
import argparse
import hashlib
import importlib
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SIZE = 64 << 20
FILESYSTEMS = {
    "exfat": (("mkfs.exfat",), ("fsck.exfat", "-n")),
    "vfat": (("mkfs.vfat", "-F", "32"), ("fsck.vfat", "-n")),
}

INIT = r"""#!/bin/busybox sh
set -eu
fail() {
    echo "BIRD_NORMAL_GUEST_FAIL $1"
    /bin/busybox poweroff -f
    while :; do /bin/busybox sleep 1; done
}
/bin/busybox --install -s /bin || fail busybox
export PATH=/bin
mount -t devtmpfs dev /dev || fail devtmpfs
mount -t proc proc /proc || fail proc
mount -t sysfs sys /sys || fail sysfs
i=0
until [ -b /dev/mmcblk0 ]; do
    i=$((i+1)); [ "$i" -lt 100 ] || fail missing-card
    usleep 100000
done
[ "$(cat /sys/class/block/mmcblk0/size)" = 131072 ] || fail card-size
fs=
for arg in $(cat /proc/cmdline); do
    case "$arg" in fs=*) fs=${arg#*=};; esac
done
date -u -s '2026-12-22 00:00:00' >/dev/null || fail fixture-clock
case "$fs" in
    exfat) mount -t exfat -o rw,noatime /dev/mmcblk0 /data ;;
    vfat) mount -t vfat -o rw,utf8=1,noatime /dev/mmcblk0 /data ;;
    *) fail unsupported-fs ;;
esac || fail mount
BIRD_TEST_DISPOSABLE=1 /normal-lifecycle || fail lifecycle
umount /data || fail unmount
sync || fail sync
echo BIRD_NORMAL_GUEST_OK
poweroff -f
"""


def verify_guest(log):
    rows = log.replace("\r", "").splitlines()
    lifecycle, complete = "BIRD_EXFAT_READY", "BIRD_NORMAL_GUEST_OK"
    assert rows.count(lifecycle) == rows.count(complete) == 1, "missing/duplicate guest terminal"
    assert rows.index(lifecycle) < rows.index(complete), "guest did not finish after lifecycle"
    assert not any(re.search(r"^BIRD_(EXFAT|NORMAL_GUEST)_FAIL(?: |$)|"
                             r"[Kk]ernel panic|(?:^|\s)[Pp]anic:", row) for row in rows), (
        "guest reported failure")


def strict_fsck(fs, card, phase):
    """A nonzero read-only check is a hard failure, before or after the guest."""
    result = subprocess.run([*FILESYSTEMS[fs][1], str(card)], capture_output=True, text=True)
    print(f"{fs} {phase} read-only filesystem check exit={result.returncode}", flush=True)
    assert result.returncode == 0, f"{fs} {phase}: filesystem check failed"


class Guest:
    def __init__(self, work, kernel, busybox):
        self.grow = importlib.import_module("check-grow-guest")
        rescue = importlib.import_module("check-rescue-guest")
        self.work, self.kernel, self.root = work, kernel, work / "root"
        for folder in ("bin", "dev", "proc", "sys", "data"):
            (self.root / folder).mkdir(parents=True)
        shutil.copy(busybox, self.root / "bin/busybox")
        (self.root / "init").write_text(INIT)
        (self.root / "init").chmod(0o755)
        self.grow.run("aarch64-linux-gnu-gcc", "-static", "-std=gnu11", "-DBIRD_NORMAL_GUEST",
                      "-Wall", "-Wextra", "-Werror", ROOT / "tools/cloud/check-exfat-rename.c",
                      "-o", self.root / "normal-lifecycle")
        rescue.Guest.archive(self)

    def run(self, fs):
        card = self.work / f"normal-{fs}.img"
        with card.open("xb") as stream:
            stream.truncate(SIZE)
        try:
            self.grow.run(*FILESYSTEMS[fs][0], card)
            strict_fsck(fs, card, "fresh")
            serial = self.grow.boot(self.kernel, self.work, card, "ordinary",
                                    extra=f"fs={fs}", ok_marker="BIRD_NORMAL_GUEST_OK")
            verify_guest(serial)
            strict_fsck(fs, card, "after clean unmount")
            print(f"{fs}: normal lifecycle passed", flush=True)
        finally:
            card.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kernel", type=Path)
    parser.add_argument("busybox", type=Path)
    parser.add_argument("--kernel-sha256", required=True, help="expected disposable guest Image SHA-256")
    parser.add_argument("--work-parent", type=Path, default=ROOT / "kernel/work")
    parser.add_argument("--filesystems", nargs="+", choices=FILESYSTEMS,
                        default=list(FILESYSTEMS))
    args = parser.parse_args()
    kernel, busybox = args.kernel.resolve(strict=True), args.busybox.resolve(strict=True)
    if not re.fullmatch(r"[0-9a-f]{64}", args.kernel_sha256):
        parser.error("expected lowercase SHA-256")
    with kernel.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != args.kernel_sha256:
        parser.error("guest Image digest does not match")
    with busybox.open("rb") as stream:
        busybox_digest = hashlib.file_digest(stream, "sha256").hexdigest()
    print(f"guest Image sha256={digest}; BusyBox sha256={busybox_digest}", flush=True)
    args.work_parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="normal-filesystem-", dir=args.work_parent) as folder:
        guest = Guest(Path(folder), kernel, busybox)
        for fs in dict.fromkeys(args.filesystems):
            guest.run(fs)
    print("PASS selected normal guest filesystems; no cut tests")


if __name__ == "__main__":
    main()
