#!/usr/bin/env python3
"""Narrow ARM64 slow-block guest comparison; NOT a complete birdOS boot.

Uses authored fixture files, a disposable SquashFS inside ext4, the real
candidate bird-init readahead mode and the current dd baseline. QEMU's
bandwidth throttle approximates card bandwidth only, not the SD command
model or physical latency. No device, production build or game inputs.
"""
import argparse
import hashlib
import os
from pathlib import Path
import random
import re
import shlex
import subprocess
import tempfile

REPO = Path(__file__).resolve().parents[2]
WRAPPER = r"""
#define _GNU_SOURCE
#include <errno.h>
#include <stdio.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <unistd.h>
int main(int argc, char **argv) {
    if (argc < 2 || setpriority(PRIO_PROCESS,0,19) ||
        syscall(SYS_ioprio_set,1,0,3<<13)) { perror("priority"); return 2; }
    execv(argv[1], argv+1);
    perror("exec"); return 2;
}
"""
INIT = r"""#!/bin/busybox sh
set -eu
export PATH=/bin
b=/bin/busybox
fail() { echo "P1_FAIL $*" >/dev/console; $b poweroff -f; exit 1; }
mark() { read -r u i </proc/uptime; echo "P1 $1 $u" >/dev/console; }
$b mount -t devtmpfs dev /dev || fail dev
$b mount -t proc proc /proc || fail proc
$b mount -t sysfs sysfs /sys || fail sys
$b mkdir -p /flash /system /run/bird
read -r args </proc/cmdline
case " $args " in *" variant=early-dd "*) variant=early-dd;; *" variant=early "*) variant=early;; *" variant=late "*) variant=late;; *) fail variant;; esac
case " $args " in *" delay=0.5 "*) delay=0.5;; *" delay=0 "*) delay=0;; *) fail delay;; esac
# The disk is a read-only disposable image. No journal replay.
$b mount -t ext4 -o ro,noload /dev/vda /flash || fail card
$b mount -t squashfs -o ro,loop /flash/SYSTEM /system || fail system
if $b grep -qw mq-deadline /sys/block/vda/queue/scheduler; then
    echo mq-deadline >/sys/block/vda/queue/scheduler || fail scheduler
fi
echo "P1_SCHED $($b cat /sys/block/vda/queue/scheduler)"
echo 128 >/sys/block/vda/queue/read_ahead_kb
mark ready
if [ "$variant" = early ]; then
    /bin/idle /bin/bird-init --readahead-system >/run/readahead.log 2>&1 &
    warm=$!
elif [ "$variant" = early-dd ]; then
    /bin/idle /bin/busybox dd if=/flash/SYSTEM of=/dev/null bs=256k count=80 status=none >/run/readahead.log 2>&1 &
    warm=$!
fi
$b sha256sum -c /boot.sha >/dev/null || fail boot-sha
mark boot_files
if [ "$variant" = late ]; then
    /bin/idle /bin/busybox dd if=/flash/SYSTEM of=/dev/null bs=256k count=80 status=none >/run/readahead.log 2>&1 &
    warm=$!
fi
if [ "$delay" != 0 ]; then $b sleep "$delay"; fi
: >/run/bird/bird-launch-request
mark request
$b sha256sum -c /game.sha >/dev/null || fail game-sha
mark provider_files
wait "$warm" || fail warming
$b cat /run/readahead.log >/dev/console
echo "P1_DONE original fixture hashes match" >/dev/console
$b poweroff -f
"""


def cmd(args, **kwargs):
    return subprocess.run([str(a) for a in args], check=True, **kwargs)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def executable_file(path):
    if not path.is_file():
        raise ValueError(f"expected regular input: {path}")
    return path.resolve()


def make_fixture(work, busybox, cc):
    source, cardroot, initroot = (work / n for n in ("source", "card", "init"))
    for p in (source, cardroot, initroot):
        p.mkdir()
    # Incompressible authored content keeps the layout and bandwidth
    # comparison honest; deterministic seed is not a game or SYSTEM artifact.
    rng = random.Random(256)
    order = []
    for group, count, size in (("boot", 4, 2), ("game", 4, 2), ("other", 4, 5)):
        for i in range(count):
            name = f"{group}{i}"
            p = source / name
            p.write_bytes(rng.randbytes(size << 20))
            order.append((name, digest(p)))
    # Boot and provider groups occupy the first 16 MiB of sorted file data.
    sort = work / "sort"
    sort.write_text("".join(f"{name} {100-i}\n" for i, (name, _) in enumerate(order)))
    system = cardroot / "SYSTEM"
    cmd(["mksquashfs", source, system, "-noappend", "-comp", "zstd", "-b", "131072",
         "-sort", sort, "-processors", "2", "-no-progress", "-all-root", "-mkfs-time", "0",
         "-all-time", "0"], stdout=subprocess.DEVNULL)
    image = work / "card.img"
    with image.open("wb") as f:
        f.truncate(64 << 20)
    cmd(["mkfs.ext4", "-q", "-F", "-d", cardroot, image])
    for name in ("bin", "proc", "sys", "dev", "flash", "system", "run"):
        (initroot / name).mkdir()
    import shutil
    shutil.copy2(busybox, initroot / "bin/busybox")
    (initroot / "bin/sh").symlink_to("busybox")
    (initroot / "init").write_text(INIT)
    (initroot / "init").chmod(0o755)
    for group in ("boot", "game"):
        (initroot / f"{group}.sha").write_text("".join(
            f"{sha}  /system/{name}\n" for name, sha in order if name.startswith(group)))
    wrapper = work / "idle.c"
    wrapper.write_text(WRAPPER)
    flags = ["-static", "-O2", "-Wall", "-Wextra", "-Werror"]
    cmd([*cc, *flags, wrapper, "-o", initroot / "bin/idle"])
    cmd([*cc, *flags, "-Wno-missing-field-initializers", REPO / "tools/system/bird-init.c",
         "-o", initroot / "bin/bird-init"])
    # Explicit root only; generated archive owns no host state.
    archive = work / "initrd"
    with archive.open("wb") as f:
        names = b"\0".join(str(p.relative_to(initroot)).encode() for p in sorted(initroot.rglob("*"))) + b"\0"
        cmd(["cpio", "--null", "-o", "-H", "newc", "--owner=0:0"], cwd=initroot,
            input=names, stdout=f, stderr=subprocess.DEVNULL)
    return image, archive


def run_guest(qemu, data, kernel, image, archive, variant, delay, timeout):
    args = [qemu, "-machine", "virt,gic-version=3", "-accel", "tcg", "-cpu", "cortex-a53",
            "-smp", "2", "-m", "256", "-nodefaults", "-nographic", "-serial", "stdio",
            "-nic", "none", "-no-reboot", "-kernel", str(kernel), "-initrd", str(archive),
            "-append", f"rdinit=/init console=ttyAMA0 quiet panic=0 variant={variant} delay={delay}",
            "-drive", f"file={image},format=raw,if=none,id=card,cache=none,readonly=on,bps=23800000",
            "-device", "virtio-blk-device,drive=card"]
    if data:
        args[1:1] = ["-L", data]
    result = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    serial = result.stdout.replace("\r", "")
    if result.returncode or "P1_DONE original fixture hashes match" not in serial or "P1_FAIL" in serial:
        raise RuntimeError(f"guest failed ({result.returncode}):\n{serial[-8000:]}\n{result.stderr[-4000:]}")
    if variant == "early" and not re.search(r"bird-readahead status=(complete|cancelled) bytes=\d+", serial):
        raise RuntimeError(f"candidate worker did not execute with required priority:\n{serial[-4000:]}")
    m = dict(re.findall(r"^P1 (ready|boot_files|request|provider_files) ([0-9]+\.[0-9]{2})$", serial, re.M))
    if len(m) != 4:
        raise RuntimeError(f"incomplete endpoints:\n{serial[-4000:]}")
    ms = {k: round(float(v) * 1000) for k, v in m.items()}
    if list(ms.values()) != sorted(ms.values()):
        raise RuntimeError(f"out-of-order endpoints: {ms}")
    state = re.search(r"bird-readahead status=(\w+) bytes=(\d+)", serial)
    return {"variant": variant, "delay": delay, **ms, "boot_read_ms": ms["boot_files"]-ms["ready"],
            "provider_read_ms": ms["provider_files"]-ms["request"],
            "total_ms": ms["provider_files"]-ms["ready"],
            "warming": state.group(1) if state else "baseline-dd", "warm_bytes": int(state.group(2)) if state else None}


def main():
    import json
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("kernel", type=Path)
    p.add_argument("busybox", type=Path)
    p.add_argument("--runs", type=int, default=3, help="matched pairs per delay cohort")
    p.add_argument("--candidate", choices=("early", "early-dd"), default="early",
                   help="cancel-on-launch worker or existing dd started early")
    p.add_argument("--work-parent", type=Path)
    p.add_argument("--timeout", type=int, default=60)
    a = p.parse_args()
    if not 1 <= a.runs <= 10:
        p.error("runs must be 1..10")
    kernel, busybox = map(executable_file, (a.kernel, a.busybox))
    cc = shlex.split(os.environ.get("CC", "aarch64-linux-gnu-gcc"))
    with tempfile.TemporaryDirectory(prefix="bird-first-read-", dir=a.work_parent) as d:
        work = Path(d)
        image, archive = make_fixture(work, busybox, cc)
        original = digest(image)
        for delay in ("0", "0.5"):
            for i in range(a.runs):
                for variant in (("late", a.candidate) if i % 2 == 0 else (a.candidate, "late")):
                    row = run_guest(os.environ.get("QEMU_AARCH64", "qemu-system-aarch64"),
                                    os.environ.get("QEMU_DATA"), kernel, image, archive,
                                    variant, delay, a.timeout)
                    if digest(image) != original:
                        raise RuntimeError("read-only card fixture changed")
                    print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
