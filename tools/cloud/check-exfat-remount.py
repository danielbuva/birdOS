#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the dirty mark and every allocation after a remount in an emulated H700.

Use check-exfat-remount.py QEMU_H700 Image BOARD.dtb STATIC_BUSYBOX.
Use the whole kernel. No device argument. Each disk is a new temporary
regular file. The process observing the volume never writes to it.
"""
import argparse
import importlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "kernel/rocknix/provision"))
import card_whole  # noqa: E402

SIZE = 128 << 20
INIT = r"""#!/bin/busybox sh
set -eu
/bin/busybox --install -s /bin
export PATH=/bin
mount -t devtmpfs dev /dev
mount -t proc proc /proc
mount -t sysfs sys /sys
i=0
until test -b /dev/mmcblk0; do
    i=$((i+1))
    test "$i" -lt 80
    usleep 50000
done
test "$(cat /sys/block/mmcblk0/size)" = 262144
test "$(cat /sys/block/mmcblk0/device/name)" = 'QEMU!'
mount -t exfat -o rw,noatime /dev/mmcblk0 /data
if dmesg | grep -q 'not properly unmounted'; then echo PREVIOUS_DIRTY; fi
mode=$(cat /case)
if test "$mode" != again; then
    echo test >/data/file
    exec 3</data/file
    sync
    rm /data/file
    case "$mode" in
        held) ;;
        busy)
            # Ordinary shutdown must finish the users of this disk first.
            if mount -o remount,ro /dev/mmcblk0 /data; then exit 1; fi
            grep -q '^/dev/mmcblk0 /data exfat rw,' /proc/mounts
            exec 3<&- ;;
        *) exec 3<&- ;;
    esac
    sync
fi
case "$mode" in
    normal|busy|again) mount -o remount,ro /dev/mmcblk0 /data ;;
    writable) mount -o remount,rw /dev/mmcblk0 /data ;;
    forced|held)
        # The emergency operation is asynchronous. Keep fd 3 open for held.
        echo u >/proc/sysrq-trigger
        i=0
        until dmesg | grep -q 'Emergency Remount complete'; do
            i=$((i+1))
            test "$i" -lt 80
            usleep 50000
        done ;;
    *) exit 2 ;;
esac
if test "$mode" = writable; then
    grep -q '^/dev/mmcblk0 /data exfat rw,' /proc/mounts
else
    grep -q '^/dev/mmcblk0 /data exfat ro,' /proc/mounts
fi
sync
echo "REMOUNT_DONE $mode"
while :; do sleep 10; done
"""


def allocation(card, extra):
    v = card_whole.Volume(card)
    if (v.faults() or v.doubts or v.lost or v.flags & ~card_whole.DIRTY
            or v.unaccounted() != extra or v.cluster != 128 << 10):
        raise ValueError(f"unexpected allocation or boot records, flags {v.flags}, "
                         f"unreachable {v.unaccounted()} (wanted {extra})")
    return v.flags


def guest(args, work, card, mode):
    tree, archive, log = work / "root", work / "initrd", work / "log"
    (tree / "case").write_text(mode + "\n")
    archive.write_bytes(importlib.import_module("check-first-press").archive(tree))
    log.write_bytes(b"")
    cmd = [args.qemu, "-M", "h700", "-m", "2G", "-display", "none",
           "-accel", "tcg,thread=single", "-no-reboot", "-monitor", "none",
           "-kernel", args.image, "-dtb", args.dtb, "-initrd", archive,
           "-serial", f"file:{log}", "-append", "rdinit=/init console=ttyS0,115200 quiet panic=1",
           "-drive", f"if=sd,index=0,format=raw,file={card}"]
    marker = f"REMOUNT_DONE {mode}"
    env = {k: v for k, v in os.environ.items() if not k.startswith("H700_")}
    env["H700_CARD"] = "sdu1"
    text = ""
    with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, env=env) as vm:
        try:
            until = time.monotonic() + 60
            while vm.poll() is None and time.monotonic() < until:
                text = log.read_text(errors="replace").replace("\r", "")
                if marker in text or "Kernel panic" in text:
                    break
                time.sleep(.05)
        finally:
            if vm.poll() is None:
                vm.kill()
            vm.wait()
    if marker not in text or any(w in text for w in ("Kernel panic", "I/O error", "BUG:")):
        raise RuntimeError(f"guest did not complete {mode}\n{text[-800:]}")
    return "PREVIOUS_DIRTY" in text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("qemu", "image", "dtb", "busybox"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    failed = []
    with tempfile.TemporaryDirectory(prefix="bird-remount-") as folder:
        work = Path(folder)
        tree = work / "root"
        for sub in ("bin", "proc", "sys", "dev", "data"):
            (tree / sub).mkdir(parents=True)
        shutil.copy(args.busybox, tree / "bin/busybox")
        (tree / "init").write_text(INIT)
        (tree / "init").chmod(0o755)
        for mode in ("normal", "busy", "forced", "held", "writable"):
            card = work / (mode + ".img")
            with card.open("xb") as f:
                f.truncate(SIZE)
            subprocess.run(["mkfs.exfat", "-c", "128K", card], check=True, stdout=subprocess.DEVNULL)
            if allocation(card, 0) or guest(args, work, card, mode):
                raise ValueError("fresh volume already marked dirty")
            extra = int(mode == "held")
            flags = allocation(card, extra)
            warning = guest(args, work, card, "again")
            after = allocation(card, extra)
            want = mode not in ("normal", "busy")
            print(f"{mode}: flags {flags} then {after}, warning {warning}, unclaimed {extra}", flush=True)
            if bool(flags) != want or flags != after or warning != want:
                failed.append(mode)
            card.unlink()
    if failed:
        raise SystemExit("wrong dirty state after " + ", ".join(failed))
    print("PASS ordinary and emergency remounts")


if __name__ == "__main__":
    main()
