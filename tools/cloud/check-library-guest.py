#!/usr/bin/env python3
"""Replay the real indexer over Linux-mounted VFAT and exFAT in QEMU.

Usage: check-library-guest.py KERNEL PYTHON_ROOT BUSYBOX [MODULE.ko ...]

KERNEL: uncompressed/gzip AArch64 Image with SDHCI, VFAT (UTF-8 NLS),
exFAT and initramfs, or modules in load order. PYTHON_ROOT: an unpacked
AArch64 Debian Python sysroot with usr/bin/python3.X and usr/lib (including
the loader, stdlib and dependent libraries). BUSYBOX: static AArch64 binary.
Also uses existing rescue guest helper (QEMU, cpio, mkfs/fsck FAT and exFAT),
mcopy, and a host C compiler. No sudo, Docker, real card, or signing key.
"""
from __future__ import annotations

import gzip
import importlib
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
rescue_guest = importlib.import_module("check-rescue-guest")
run = rescue_guest.run

# Reuse the actual test methods instead of staging another version of the
# same filenames. The export hooks produce the exact bytes from each mount.
TESTS = (
    "test_tester_card_metadata_and_unplaced_files",
    "test_case_insensitive_duplicate_refuses_overwrite",
    "test_case_normalization_then_alias_uses_current_destination",
    "test_other_layouts_are_converted",
    "test_conversion_never_overwrites",
    "test_ten_thousand_games_and_unchanged_reuse",
    "test_empty_card_gets_folders_and_empty_catalogue",
    "test_unchanged_library_reuses_every_folder",
    "test_deleted_root_invalidates_reuse_without_a_relist",
)

INIT = r"""#!/bin/busybox sh
b=/bin/busybox
$b --install -s /bin
export PATH=/bin:/usr/bin
fail() { echo "GUEST library: $*"; sync; poweroff -f; while :; do sleep 1; done; }
mount -t devtmpfs dev /dev || fail devtmpfs
mount -t proc proc /proc || fail proc
mount -t sysfs sys /sys || fail sysfs
mkdir -p /mnt/f /mnt/d /tmp
for m in /modules/*; do [ ! -e "$m" ] || insmod "$m" || fail "insmod $m"; done
i=0; until [ -b /dev/mmcblk0p2 ]; do i=$((i+1)); [ $i -lt 100 ] || fail "no card"; usleep 100000; done
case " $(cat /proc/cmdline) " in
  *" stage=prepare "*) echo PREPARED; sync; poweroff -f; while :; do sleep 1; done ;;
esac
# A tiny guest config may omit RTC: keep all fixture mtimes in FAT's valid
# range. The stopwatch uses monotonic time, not this guest-only wall clock.
date -u -s '2026-12-22 00:00:00' >/dev/null || fail "set fixture clock"
mount -t vfat -o utf8=1,noatime /dev/mmcblk0p1 /mnt/f || fail "mount vfat"
mount -t exfat -o noatime /dev/mmcblk0p2 /mnt/d || fail "mount exfat"
for fs in vfat exfat; do
    case "$fs" in vfat) parent=/mnt/f ;; exfat) parent=/mnt/d ;; esac
    BIRD_LIBRARY_TEST_PARENT="$parent" BIRD_LIBRARY_TEST_EXPORT="/mnt/f/results/$fs" \
      python3 -B /bird/kernel/rocknix/tests/test-bird-library-index.py @TESTS@ \
      || fail "index tests $fs"
    echo "INDEX_PASS $fs"
done
sync
umount /mnt/d || fail "unmount exfat"
umount /mnt/f || fail "unmount vfat"
poweroff -f
while :; do sleep 1; done
"""


class Guest(rescue_guest.Guest):
    """Same SD image, initramfs, boot and filesystem-check helpers as rescue."""
    def __init__(self, work, kernel, python, busybox, modules):
        self.work = work
        self.root = work / "root"
        self.kernel = work / "Image"
        raw = kernel.read_bytes()
        self.kernel.write_bytes(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)
        for name in ("bin", "dev", "proc", "sys", "mnt", "modules", "usr/bin"):
            (self.root / name).mkdir(parents=True)
        (self.root / "lib").symlink_to("usr/lib")
        candidates = [p for p in (python / "usr/bin").glob("python3.*")
                      if re.fullmatch(r"python3\.\d+", p.name) and p.is_file()]
        if len(candidates) != 1:
            raise ValueError("PYTHON_ROOT must contain one versioned python3 executable")
        shutil.copy(candidates[0], self.root / "usr/bin/python3")
        shutil.copytree(python / "usr/lib", self.root / "usr/lib", symlinks=True)
        shutil.copy(busybox, self.root / "bin/busybox")
        for i, module in enumerate(modules):
            shutil.copy(module, self.root / f"modules/{i:02}.ko")
        for name in ("bird-library-index.py", "generate-launcher-catalog.py",
                     "kernel/rocknix/tests/test-bird-library-index.py"):
            dest = self.root / "bird" / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / name, dest)
        (self.root / "init").write_text(INIT.replace(
            "@TESTS@", " ".join("IndexerTests." + t for t in TESTS)))
        for name in ("init", "bin/busybox", "usr/bin/python3"):
            (self.root / name).chmod(0o755)
        self.archive()


def main(kernel, python, busybox, *modules):
    with tempfile.TemporaryDirectory(prefix="bird-library-guest-") as temp:
        work = Path(temp)
        guest = Guest(work, kernel, python, busybox, modules)
        empty = work / "empty"
        empty.mkdir()
        card = guest.card("card.img", empty)
        result = guest.boot(card, "index")
        print(result)
        for fs in ("vfat", "exfat"):
            assert f"INDEX_PASS {fs}" in result, f"missing {fs} completion"
        assert "skipped=" not in result, "mounted-only assertions were skipped"
        guest.check_volumes(card)
        reader = work / "library-catalog-host"
        run(os.environ.get("CC", "clang"), "-std=c11", "-O1", "-Wall",
            "-Wextra", "-Werror", "-Wno-unused-function", "-Wno-unused-variable",
            ROOT / "tools/cloud/library-catalog-host.c", "-o", reader)
        for fs in ("vfat", "exfat"):
            target = work / fs
            target.mkdir()
            for name in ("metadata.catalog", "metadata.paths", "bulk.catalog",
                         "bulk.paths", "bulk.measurements.txt"):
                run("mcopy", "-i", f"{card}@@{rescue_guest.FAT_AT}",
                    f"::/results/{fs}/{name}", target / name)
            print(f"{fs} scan metrics:")
            print((target / "bulk.measurements.txt").read_text())
            for fixture in ("metadata", "bulk"):
                run(reader, target / f"{fixture}.catalog", target / f"{fixture}.paths")
        print("PASS: mounted VFAT/exFAT fixtures, fsck, and real launcher catalog reads")


if __name__ == "__main__":
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    main(*(Path(a).resolve() for a in sys.argv[1:]))
