#!/usr/bin/env python3
"""Task 37: real guest FAT favorite syncs and queued-menu-input wait.

A disposable SDHCI image from the rescue guest helper, sparse cloned for each
sample. The guest-only launcher test seam renders into memory and forwards
real FAT syscalls; an independent FIFO sender queues a navigation record at
file fsync. QEMU write-I/O throttling is a controlled comparison, not a card
controller or a measurement of RG34XX-SP latency.
"""
import argparse
import gzip
import importlib
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
rescue = importlib.import_module("check-rescue-guest")
grow = importlib.import_module("check-grow-guest")
run = rescue.run

INIT = r"""#!/bin/busybox sh
b=/bin/busybox
$b --install -s /bin
export PATH=/bin
fail() {
    echo "GUEST favorites: $*"
    sync
    poweroff -f
    while :; do sleep 1; done
}
mount -t devtmpfs dev /dev || fail devtmpfs
mount -t proc proc /proc || fail proc
mount -t sysfs sys /sys || fail sysfs
mkdir -p /run /storage/bird-data
mount -t tmpfs tmpfs /run || fail tmpfs
mkdir -p /run/bird
i=0
until [ -b /dev/mmcblk0p2 ]; do
    i=$((i+1)); [ "$i" -lt 100 ] || fail missing-card
    usleep 100000
done
stage= fs=
for arg in $(cat /proc/cmdline); do
    case "$arg" in stage=*) stage=${arg#*=};; fs=*) fs=${arg#*=};; esac
done
# FAT cannot represent a pre-1980 wall clock; the stopwatch uses BOOTTIME.
date -u -s '2026-12-22 00:00:00' >/dev/null || fail fixture-clock
# Production favorites live on exFAT DATA; VFAT is an additional qualifier.
case "$fs" in
    vfat) mount -t vfat -o utf8=1,noatime /dev/mmcblk0p1 /storage/bird-data ;;
    exfat) mount -t exfat -o noatime /dev/mmcblk0p2 /storage/bird-data ;;
    *) fail unsupported-fs ;;
esac || fail mount
if [ "$stage" = prepare ]; then
    mkdir -p /storage/bird-data/Bird/state
    cp /seed/library.catalog /seed/favorites.txt /storage/bird-data/Bird/state/ || fail seed
    sync
    echo PREPARED
else
    mkfifo /run/bird/favorites-input /run/bird/favorites-fsync || fail fifo
    /favorites-wait send &
    sender=$!
    if ! /favorites-wait measure >/dev/null; then
        kill "$sender" 2>/dev/null || :
        wait "$sender" 2>/dev/null || :
        fail measure
    fi
    wait "$sender" || fail sender
    cmp /seed/expected.txt /storage/bird-data/Bird/state/favorites.txt || fail favorite-bytes
    [ ! -e /storage/bird-data/Bird/state/favorites.tmp ] || fail temp-remains
    echo FAVORITES_READBACK_OK
fi
sync
umount /storage/bird-data || fail unmount
poweroff -f
"""


def fixture(work, entries, unresolved):
    """Use the real generator on legal synthetic filenames, not a second format."""
    roms = work / "ROMS/GB"
    roms.mkdir(parents=True)
    for i in range(entries):
        (roms / f"Game-{i:04d}.gb").touch()
    seed = work / "seed"
    seed.mkdir()
    inventory = work / "inventory.tsv"
    run("python3", ROOT / "generate-launcher-catalog.py", roms.parent,
        "--output", work / "catalog.h", "--inventory-output", inventory,
        "--binary-output", seed / "library.catalog", stdout=subprocess.DEVNULL)
    paths = [
        "/storage/roms/" + row.split("\t")[3].removeprefix("ROMS/")
        for row in inventory.read_text().splitlines()[1:]
        if row.startswith("PLAY\t")
    ]
    assert len(paths) == entries and len(set(paths)) == entries
    absent = ["/storage/roms/GB/Absent.gb"] if unresolved else []
    assert not set(absent) & set(paths)
    (seed / "favorites.txt").write_text("\n".join(paths[1:] + absent) + "\n")
    # First visible row is newly added; missing-but-valid old entries retained.
    (seed / "expected.txt").write_text("\n".join(paths + absent) + "\n")
    return seed


class Guest(rescue.Guest):
    def __init__(self, work, kernel, busybox, seed, filesystem):
        self.work, self.filesystem, self.rate = work, filesystem, 0
        self.kernel = work / "Image"
        raw = kernel.read_bytes()
        self.kernel.write_bytes(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)
        self.root = work / "root"
        for name in ("bin", "dev", "proc", "sys", "run", "storage"):
            (self.root / name).mkdir(parents=True)
        shutil.copy(busybox, self.root / "bin/busybox")
        shutil.copytree(seed, self.root / "seed")
        (self.root / "init").write_text(INIT)
        (self.root / "init").chmod(0o755)
        run("clang", "--target=aarch64-linux-gnu", "-mcpu=cortex-a53",
            "-O2", "-ffreestanding", "-ffunction-sections", "-fdata-sections",
            "-fno-builtin", "-fno-stack-protector", "-fno-unwind-tables",
            "-fno-asynchronous-unwind-tables", "-fno-ident",
            "-fvisibility=hidden", "-nostdlib", "-Wall", "-Wextra", "-Werror",
            "-Wno-unused-function", "-Wno-unused-variable", "-static", "-fuse-ld=lld",
            "-Wl,--gc-sections,--build-id=none,-e,_start",
            ROOT / "tools/cloud/launcher-favorites-wait.c",
            "-o", self.root / "favorites-wait")
        self.archive()

    def boot(self, card, stage, initrd="initrd", at="", release="v1"):
        # Same SDHCI card as the other guest tools. Deliberately retain
        # writeback+flush semantics; never use cache=unsafe. Limit the write
        # I/O rate on the whole scratch card only for a measurement boot.
        drive = f"if=none,id=card,format=raw,cache=writeback,file={card}"
        if stage != "prepare" and self.rate:
            drive += f",iops_wr={self.rate},iops_size=4096"
        args = ["qemu-system-aarch64", "-M", "virt", "-cpu", "cortex-a53",
                "-smp", "2", "-m", "512", "-nographic", "-no-reboot",
                "-net", "none", "-kernel", self.kernel, "-initrd", self.work / initrd,
                "-append", f"console=ttyAMA0 quiet panic=-1 stage={stage} fs={self.filesystem}",
                "-device", "sdhci-pci", "-drive", drive, "-device", "sd-card,drive=card"]
        if os.environ.get("QEMU_DATA"):
            args[1:1] = ["-L", os.environ["QEMU_DATA"]]
        p = subprocess.run([str(a) for a in args], stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True, timeout=120)
        text = p.stdout.replace("\r", "")
        assert p.returncode == 0 and "GUEST favorites:" not in text, text[-3000:]
        assert "FAVORITES_GUEST_FAIL" not in text and "Kernel panic" not in text, text[-3000:]
        return text


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("kernel", type=Path)
    p.add_argument("busybox", type=Path)
    p.add_argument("--filesystem", choices=("vfat", "exfat"), default="vfat")
    p.add_argument("--rates", nargs="+", type=int, default=[0, 20, 5],
                   help="QEMU write IOPS (0=unlimited)")
    p.add_argument("--runs", type=int, default=3)
    p.add_argument("--entries", type=int, default=256)
    p.add_argument("--unresolved", action="store_true")
    p.add_argument("--work-parent", type=Path, default=ROOT / "kernel/work")
    a = p.parse_args()
    if not 2 <= a.entries <= 10000 or not 1 <= a.runs <= 30 or any(r < 0 for r in a.rates):
        p.error("entries 2..10000, runs 1..30 and nonnegative rates required")
    a.work_parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="favorite-wait.", dir=a.work_parent) as d:
        work = Path(d)
        seed = fixture(work, a.entries, a.unresolved)
        guest = Guest(work, a.kernel.resolve(), a.busybox.resolve(), seed, a.filesystem)
        empty = work / "empty"
        empty.mkdir()
        # Base card prepare boot mounts and fills the chosen real filesystem.
        # Guest.card/Guest.archive supply the shared disposable SD image.
        base = guest.card("base.img", empty)
        guest.check_volumes(base)
        for rate in a.rates:
            samples = []
            guest.rate = rate
            for i in range(a.runs):
                trial = work / "trial.img"
                try:
                    grow.sparse_copy(base, trial, 0, base.stat().st_size)
                    log = guest.boot(trial, "measure")
                    lines = [line for line in log.splitlines() if line.startswith("FAVORITES_GUEST_SAMPLE ")]
                    assert len(lines) == 1 and "FAVORITES_READBACK_OK" in log, log[-3000:]
                    sample = {key: int(value) for key, value in
                              (part.split("=") for part in lines[0].split()[1:])}
                    assert sample["entries"] == sample["favorites"] == a.entries, sample
                    assert sample["unresolved"] == int(a.unresolved), sample
                    samples.append(sample)
                    guest.check_volumes(trial)
                    print(f"{a.filesystem} iops_wr={rate} run={i+1}: " +
                          lines[0], flush=True)
                finally:
                    trial.unlink(missing_ok=True)
            overlap = sum(s["next_queued_before_return"] for s in samples)
            print(f"{a.filesystem} iops_wr={rate} n={len(samples)} "
                  f"queued_before_return={overlap}; median [range] ms", flush=True)
            for key in ("feedback_before_create_ns", "framebuffer_probe_ns",
                        "temp_create_ns", "temp_writes_ns", "file_sync_ns",
                        "file_close_ns", "rename_ns", "dir_sync_ns", "create_to_dir_sync_ns",
                        "favorite_handle_ns", "next_send_to_read_ns", "next_send_to_batch_return_ns"):
                values = [s[key] / 1e6 for s in samples]
                print(f"  {key.removesuffix('_ns')}: {statistics.median(values):.3f} "
                      f"[{min(values):.3f}, {max(values):.3f}]")
            # Throttling need not delay a flush or short write enough to overlap
            # an independently scheduled input. Never mistake a requested IOPS
            # setting without observed overlap for a successful wait measurement.
            if rate and not overlap:
                raise AssertionError(f"write throttle {rate} produced no queued-before-return samples")
        if 0 in a.rates and any(a.rates):
            print("PASS guest favorite save and input-queue timing (not panel latency)")
        else:
            print("PARTIAL timing: need both unlimited and throttled samples")


if __name__ == "__main__":
    main()
