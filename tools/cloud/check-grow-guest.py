#!/usr/bin/env python3
"""First start on disposable virtual SD cards, with cuts at bird-grow writes.

Uses the real layout-A growable image assembler and production AArch64
bird-grow and bird-card-mode.sh on retry. An instrumented *scratch copy*
of bird-grow stops before or after each pwrite syscall; the host SIGKILLs
QEMU on the serial marker. This is a guest/kernel write-boundary test,
not a model of controller caches or torn physical sectors.
"""
import argparse
import errno
import hashlib
import os
from pathlib import Path
import selectors
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "kernel/rocknix/provision"))
from image import assemble_files, empty_data
from layout import geometry, MIB

RUN = ROOT / "kernel/rocknix/build-bird-local-binary.sh"
SOURCE = ROOT / "launcher/bird-grow.c"
CARD_MODE = ROOT / "kernel/rocknix/stock-root/bird-card-mode.sh"

INIT = r"""#!/bin/busybox sh
set -e
b=/bin/busybox
$b --install -s /bin
export PATH=/bin
mount -t devtmpfs dev /dev
mount -t proc proc /proc
mount -t sysfs sys /sys
mount -t tmpfs tmp /run
i=0
until [ -b /dev/mmcblk0p2 ]; do
    i=$((i+1)); [ "$i" -lt 100 ] || { echo GROW_NO_CARD; poweroff -f; }
    usleep 100000
done
stage=normal cut=-1
for a in $(cat /proc/cmdline); do
    case "$a" in stage=*) stage=${a#*=};; cut=*) cut=${a#*=};; esac
done
mount -t vfat -o ro /dev/mmcblk0p1 /flash
if [ "$stage" = probe ] || [ "$stage" = cut ]; then
    /grow-traced /dev/mmcblk0 /dev/mmcblk0p2 "$cut"
else
    BIRD_CARD_BUSYBOX=$b /bin/sh /bird-card-mode.sh grow
    [ ! -e /flash/bird-grow ] || { echo GROW_NOT_CONSUMED; exit 1; }
fi
echo "PARTITION $(cat /sys/class/block/mmcblk0p2/size)"
mount -t exfat -o ro /dev/mmcblk0p2 /data
(cd /data; find . -type f -exec sha256sum {} +) | sed 's/^/DATA /'
umount /data
umount /flash
echo GROW_OK
sync
poweroff -f
"""


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def sparse_copy(src, dst, offset, size):
    """Copy allocated extents only; never allocate the virtual card's holes."""
    with src.open("rb") as f, dst.open("wb") as out:
        out.truncate(size)
        at = offset
        end = min(src.stat().st_size, offset + size)
        while at < end:
            try:
                at = os.lseek(f.fileno(), at, os.SEEK_DATA)
            except OSError as exc:
                if exc.errno == errno.ENXIO:
                    break
                raise
            stop = min(end, os.lseek(f.fileno(), at, os.SEEK_HOLE))
            while at < stop:
                chunk = os.pread(f.fileno(), min(1 << 20, stop-at), at)
                if not chunk:
                    raise IOError("short sparse extent read")
                if os.pwrite(out.fileno(), chunk, at-offset) != len(chunk):
                    raise IOError("short sparse extent write")
                at += len(chunk)


def build_traced(work):
    # Instrument only the production syscall wrapper in a disposable copy.
    # Keep open_data (BLKPG_RESIZE_PARTITION), flush and the algorithm intact.
    src = SOURCE.read_text()
    old = """static long write_at(int fd, const void *from, u64 size, u64 at) {
    return call(68, fd, (long)from, (long)size, (long)at);
}"""
    new = """static int boundary, stop_at = -1;
static void checkpoint(void) {
    static const char step[] = "GROW_STEP\\n", cut[] = "GROW_CUT\\n";
    if (boundary++ == stop_at) {
        call(64, 1, (long)cut, sizeof(cut)-1, 0);
        for (;;) call(124, 0, 0, 0, 0);
    }
    call(64, 1, (long)step, sizeof(step)-1, 0);
}
static long write_at(int fd, const void *from, u64 size, u64 at) {
    checkpoint();
    long result = call(68, fd, (long)from, (long)size, (long)at);
    checkpoint();
    return result;
}"""
    old_start = 'int status = stack[0] == 3 ? grow((const char *)stack[2], (const char *)stack[3]) : 1;'
    # Linux initial SP contains argc at stack[0] and argv starts at stack[1].
    new_start = """if (stack[0] == 4) {
        const char *s = (const char *)stack[4];
        if (*s != '-') {
            stop_at = 0;
            while (*s >= '0' && *s <= '9') stop_at = stop_at * 10 + *s++ - '0';
        }
    }
    int status = stack[0] == 4 ? grow((const char *)stack[2], (const char *)stack[3]) : 1;"""
    assert src.count(old) == src.count(old_start) == 1, "grow syscall wrapper changed; review trace"
    traced = work / "grow-traced.c"
    traced.write_text(src.replace(old, new).replace(old_start, new_start))
    run("clang", "--target=aarch64-linux-gnu", "-mcpu=cortex-a53", "-Os",
        "-ffreestanding", "-fno-builtin", "-fno-stack-protector",
        "-fno-unwind-tables", "-fno-asynchronous-unwind-tables", "-nostdlib",
        "-Wall", "-Wextra", "-Werror", "-static", "-fuse-ld=lld",
        "-Wl,--build-id=none,-e,_start", traced, "-o", work / "grow-traced")


def initrd(work, busybox):
    root = work / "root"
    for name in ("bin", "dev", "proc", "sys", "run", "flash", "data"):
        (root / name).mkdir(parents=True)
    shutil.copy(busybox, root / "bin/busybox")
    shutil.copy(CARD_MODE, root / "bird-card-mode.sh")
    shutil.copy(work / "grow-traced", root / "grow-traced")
    (root / "init").write_text(INIT)
    (root / "init").chmod(0o755)
    names = run("find", ".", "-print0", cwd=root, capture_output=True).stdout
    with (work / "initrd").open("wb") as out:
        run("cpio", "-0o", "-H", "newc", "--quiet", cwd=root, input=names, stdout=out)


def boot(kernel, work, card, stage, cut=-1, *, initrd="initrd",
         extra="", cut_marker=b"GROW_CUT", ok_marker="GROW_OK"):
    args = ["qemu-system-aarch64", "-M", "virt", "-cpu", "cortex-a53",
            "-m", "512", "-nographic", "-no-reboot", "-net", "none",
            "-kernel", str(kernel), "-initrd", str(work / initrd),
            "-append", f"console=ttyAMA0 quiet panic=-1 stage={stage} cut={cut} {extra}",
            "-device", "sdhci-pci", "-drive", f"if=none,id=card,format=raw,file={card}",
            "-device", "sd-card,drive=card"]
    if os.environ.get("QEMU_DATA"):
        args[1:1] = ["-L", os.environ["QEMU_DATA"]]
    proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT)
    data = bytearray()
    deadline = time.monotonic() + 90
    try:
        with selectors.DefaultSelector() as reader:
            reader.register(proc.stdout, selectors.EVENT_READ)
            while time.monotonic() < deadline:
                if not reader.select(max(0, deadline-time.monotonic())):
                    break
                block = os.read(proc.stdout.fileno(), 65536)
                if not block:
                    break
                data.extend(block)
                if stage == "cut" and cut_marker in data:
                    proc.kill()
                    proc.wait(timeout=5)
                    return data.decode(errors="replace")
        assert proc.poll() is not None or time.monotonic() < deadline, (stage, cut, data[-3000:])
        assert proc.wait(timeout=5) == 0, (stage, cut, data[-3000:])
        text = data.decode(errors="replace").replace("\r", "")
        assert stage != "cut" and ok_marker in text, text[-3000:]
        return text
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()


def verify(text, card, expected, size, start):
    got = {}
    for line in text.splitlines():
        if line.startswith("DATA "):
            sha, name = line[5:].split("  ", 1)
            got[name.removeprefix("./")] = sha
    assert got == expected, (set(got) ^ set(expected), got == expected)
    assert f"PARTITION {(size-start)//512}" in text, text[-3000:]
    volume = card.with_suffix(".data")
    sparse_copy(card, volume, start, size-start)
    try:
        result = run("fsck.exfat", "-n", volume, capture_output=True, text=True)
        assert "clean" in result.stdout, result.stdout
    finally:
        volume.unlink(missing_ok=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("kernel", type=Path)
    p.add_argument("busybox", type=Path)
    p.add_argument("--work-parent", type=Path, default=ROOT / "kernel/work",
                   help="directory for the sparse disposable images")
    p.add_argument("--sizes", nargs="+", type=int, default=[8, 16, 32, 64, 128, 256])
    p.add_argument("--max-cuts", type=int, help="limit boundaries for a partial smoke run")
    a = p.parse_args()
    if not all(x in (8, 16, 32, 64, 128, 256) for x in a.sizes):
        p.error("sizes must be 8, 16, 32, 64, 128 or 256 GiB")
    if a.max_cuts is not None and a.max_cuts < 0:
        p.error("--max-cuts must be nonnegative")
    a.work_parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="grow-guest.", dir=a.work_parent) as d:
        work = Path(d)
        (work / "boot").mkdir()
        env = dict(os.environ, CLANG=shutil.which("clang"), LLD=shutil.which("ld.lld"),
                   READELF=shutil.which("llvm-readelf"))
        run("sh", RUN, "--build", "bird-grow", "--object", work / "grow.o",
            "--output", work / "boot/bird-grow", env=env)
        build_traced(work)
        initrd(work, a.busybox)
        (work / "uboot.bin").write_bytes(b"disposable guest fixture, not a loader\n")
        tree = empty_data(work, "A")
        for name, bytes_ in {
            "ROMS/GBA/guest-game.gba": 131_852,
            "Saves/guest-save.sav": 18_001,
            "Bird/choices.txt": 4096,
            "Bird/state/user-setting": 77,
        }.items():
            path = tree / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(hashlib.shake_128(name.encode()).digest(bytes_))
        expected = {str(f.relative_to(tree)): digest(f) for f in tree.rglob("*") if f.is_file()}
        parts = geometry("A", (144 + 2048) * MIB)
        start = parts["DATA"].start * 512
        original = work / "original.img"
        assemble_files(work, parts, original, host_fs=True, grow=True)
        card = work / "trial.img"
        for gib in a.sizes:
            size = gib << 30
            sparse_copy(original, card, 0, size)
            text = boot(a.kernel, work, card, "normal")
            verify(text, card, expected, size, start)
            sparse_copy(original, card, 0, size)
            probe = boot(a.kernel, work, card, "probe")
            verify(probe, card, expected, size, start)
            steps = probe.count("GROW_STEP")
            assert steps >= 2 and steps % 2 == 0, steps
            limit = min(steps, a.max_cuts) if a.max_cuts is not None else steps
            for stop in range(limit):
                sparse_copy(original, card, 0, size)
                cut = boot(a.kernel, work, card, "cut", stop)
                assert "GROW_CUT" in cut
                recovered = boot(a.kernel, work, card, "normal")
                verify(recovered, card, expected, size, start)
            print(f"guest {gib} GiB: normal + traced, {limit}/{steps} write boundaries restored; "
                  f"{len(expected)} files match, fsck.exfat clean", flush=True)
        print("PASS guest write boundaries" if a.max_cuts is None else "PARTIAL guest boundary smoke", flush=True)


if __name__ == "__main__":
    main()
