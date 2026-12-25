#!/usr/bin/env python3
"""Lose power after every card write of the app store, and look for names on freed blocks.

usage: check-store-writes.py [--source DIR] [--keep DIR] IMAGE BUSYBOX

The shipped bird-store updates an app over what cuts left, drops a language and
the choice of it, and removes the app with its files, on real exFAT. A name that
is still on the card while its blocks are marked free is a save's end: the next
save gets the blocks, and deleting the old file later frees them again. No such
name may be there after any write, in the order Linux sent them. What a card's
own cache reorders is not looked at.

--source is another checkout, to compare. IMAGE and BUSYBOX are those of
check-update-writes.py. Needs qemu-system-aarch64, an AArch64 C compiler,
exfatprogs, mksquashfs and openssl. About ten seconds.
"""
import argparse
from collections import Counter
import importlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT/"kernel/rocknix/provision"))
writes = importlib.import_module("check-update-writes")
card_map = importlib.import_module("card_map")
apps = importlib.import_module("check-apps-guest")

INIT = r"""#!/bin/busybox sh
b=/bin/busybox
$b mount -t devtmpfs dev /dev; $b mount -t proc proc /proc; $b mount -t sysfs sys /sys
B=/storage/bird-data
while [ ! -b /dev/mmcblk0 ]; do $b usleep 10000; done  # it comes a moment after init
$b mount -t exfat /dev/mmcblk0 $B || echo GUEST no card
S=/bin/bird-store
ok() { "$@" || echo "GUEST failed: $*"; }
if $b grep -q bird=make /proc/cmdline; then
	$b mkdir -p $B/Bird/apps $B/Bird/languages $B/Bird/state
	$b cp /in/demo-1.birdapp $B/
	ok $S add $B/demo-1.birdapp
	$b mkdir -p $B/Bird/app-files/demo/sounds/more
	for n in 1 2 3; do
		$b cp /in/some $B/Bird/app-files/demo/$n
		$b cp /in/some $B/Bird/app-files/demo/sounds/more/$n
	done
	$b cp /in/some $B/Bird/languages/es.birdlang
	$b cp /in/some $B/Bird/languages/.get-es
	echo -n es >$B/Bird/state/language
	# What cuts leave.
	$b cp /in/some $B/Bird/apps/.get-demo-1.birdapp
	$b cp /in/some $B/Bird/apps/.get-demo-2.birdapp
	$b cp /in/some $B/Bird/apps/.new-installed.tsv
	$b cp /in/demo-2.birdapp $B/
else
	ok $S add $B/demo-2.birdapp
	ok $S language remove es
	ok $S remove demo settings
	$b find $B -type f | $b sed 's/^/GUEST has /'
fi
$b sync
$b umount $B
echo GUEST done
$b poweroff -f
"""


def boot(work, image, card, what, log=None):
    drive = f"driver=raw,node-name=card,file.driver=file,file.filename={card}"
    if log:
        log.write_bytes(b"")
        drive = (f"driver=blklogwrites,node-name=card,file.driver=raw,file.file.driver=file,file.file.filename={card},"
                 f"log.driver=raw,log.file.driver=file,log.file.filename={log}")
    p = subprocess.run(["qemu-system-aarch64", "-M", "virt", "-cpu", "cortex-a53", "-m", "256", "-nographic",
                        "-no-reboot", "-net", "none", "-kernel", image, "-initrd", work/"initrd", "-blockdev", drive,
                        "-device", "sdhci-pci", "-device", "sd-card,drive=card", "-append",
                        f"console=ttyAMA0 quiet panic=-1 rdinit=/init bird={what} bird_release=v1-iabc"],
                       capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL)
    said = [line[6:].strip() for line in p.stdout.splitlines() if line.startswith("GUEST ")]
    if "done" not in said or any(line.startswith(("failed", "no card")) for line in said):
        sys.exit(f"the guest broke:\n{p.stdout[-3000:]}")
    return said


def build(work, source, busybox):
    root = work/"root"
    for folder in ("bin", "dev", "proc", "sys", "in", "storage/bird-data", "flash/bird-releases/v1-iabc/update"):
        (root/folder).mkdir(parents=True)
    shutil.copy(busybox, root/"bin/busybox")
    subprocess.run(["aarch64-linux-gnu-gcc", "-static", "-Os", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                    f"-I{source}/apps/kit", f"-I{source}/launcher", "-o", root/"bin/bird-store",
                    source/"tools/system/bird-store.c", source/"apps/kit/bird-kit.c", source/"apps/kit/qrcodegen.c"], check=True)
    subprocess.run(["openssl", "genrsa", "-out", work/"key", "3072"], check=True, stderr=subprocess.DEVNULL)
    for name in ("apps.pubs", "trust.pubs"):
        subprocess.run(["openssl", "rsa", "-in", work/"key", "-pubout", "-out", root/"flash/bird-releases/v1-iabc/update"/name],
                       check=True, stderr=subprocess.DEVNULL)
    for number in (1, 2):
        shutil.move(apps.package(work, work/"key", "demo", number, 200000), root/"in")
    (root/"in/some").write_bytes(os.urandom(70000))
    (root/"init").write_text(INIT)
    (root/"init").chmod(0o755)
    names = "\n".join(str(p.relative_to(root)) for p in sorted(root.rglob("*")))
    with (work/"initrd").open("wb") as f:
        subprocess.run(["cpio", "-o", "-H", "newc", "--quiet"], cwd=root, input=names.encode(), stdout=f, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", type=Path, default=ROOT)
    parser.add_argument("--keep", type=Path)
    parser.add_argument("image", type=Path)
    parser.add_argument("busybox", type=Path)
    options = parser.parse_args()
    with tempfile.TemporaryDirectory(dir="/dev/shm") as temp:
        work = options.keep or Path(temp)
        work.mkdir(exist_ok=True)
        build(work, options.source.resolve(), options.busybox)
        before, card, log = work/"before", work/"card", work/"log"
        with before.open("wb") as f:
            f.truncate(64 << 20)
        subprocess.run(["mkfs.exfat", "-c", "32K", before], check=True, stdout=subprocess.DEVNULL)
        boot(work, options.image, before, "make")
        assert not card_map.Volume(before).faults()
        shutil.copy(before, card)
        said = boot(work, options.image, card, "go", log)
        left = sorted(line.split("/bird-data/")[1] for line in said if line.startswith("has "))
        assert left == ["Bird/apps/installed.tsv"], left
        assert not card_map.Volume(card).faults()

        wrong, first, count = Counter(), {}, 0
        with before.open("r+b", buffering=0) as now:
            for count, (at, body) in enumerate(writes.log_entries(log), 1):
                now.seek(at)
                now.write(body)
                for kind, *paths in card_map.Volume(before).faults():
                    fault = f"{kind} {' and '.join(paths)}"
                    wrong[fault] += 1
                    first.setdefault(fault, count)
        for fault, times in sorted(wrong.items()):
            print(f"  {fault}: after {times} writes, first after {first[fault]}")
        sys.exit(f"FAIL {len(wrong)} faults in {count} cuts" if wrong else print(f"PASS {count} cuts"))


if __name__ == "__main__":
    main()
