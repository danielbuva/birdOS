#!/usr/bin/env python3
"""Complete starts of a finished build through one exact loader file, from the card up to ready applications.

usage: check-loader-build.py [--keep DIR] [--starts N] QEMU KERNEL BUSYBOX BUILD STORAGE LOADER...
       check-loader-build.py --card CARD --release RELEASE [--keep DIR] [--starts N] QEMU LOADER...

For the last look before a build or a loader goes onto a handheld. Every LOADER is written
to its own copy of the card at sector 16, as on a handheld. bird-boot is taken out
of that file and started from there. It reads the build's own Linux, early archive,
device tree and command line from the card. Nothing is added or changed, so unlike
check-first-press.py no button is pressed. What the start came to is read from the
handheld's memory at the end: the shell has taken over the menu, and
applications are ready. The board has no boot ROM, runs neither the file's first stage nor its
BL31, and has no GPU.

The inputs are those of check-first-press.py, which makes the card. --card takes a
card made earlier; it is copied and not changed. One line PASS or FAIL for each start.
loader-build-docker.sh runs all of it in a container.
"""
import argparse
import hashlib
import mmap
import os
from pathlib import Path
import re
import runpy
import socket
import struct
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
FRONT = 40960   # The first stage's place in the file. The FIT with the rest follows.
TAKEN = rb"bird (?:adopted persistent initramfs launcher pid=\d+ uptime=[\d.]+|accepted completed initramfs action[^\n\0]{0,80})"
READY = rb"published_uptime=[\d.]+"
CARD_FAILURE = (b"bird-loader-failure.txt", b"bird-watchdog-failure.txt")


def lines(path):
    """The two lines wherever a file holds them. Logs of earlier starts lie on the card and get into memory too."""
    with path.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as body:
        return [{found[0] for found in re.finditer(what, body)} for what in (TAKEN, READY)]


def run(*args, **more):
    return subprocess.run([str(a) for a in args], check=True, **more)


def parts(loader, work):
    """bird-boot and its device tree, from the FIT of this very file."""
    body = loader.read_bytes()
    if body[4:12] != b"eGON.BT0" or body[FRONT:FRONT+4] != b"\xd0\x0d\xfe\xed":
        raise SystemExit(f"not a loader file: {loader}")
    size, = struct.unpack_from(">I", body, FRONT+4)
    fit = work/"fit"
    fit.write_bytes(body[FRONT:FRONT+size])

    def value(image, name):
        return int(run("fdtget", "-t", "x", fit, f"/images/{image}", name, capture_output=True, text=True).stdout, 16)

    def data(image):
        at = FRONT+(size+3 & ~3)+value(image, "data-offset")
        return body[at:at+value(image, "data-size")]
    if value("uboot", "load") != 0x4a000000:
        raise SystemExit("bird-boot belongs at 0x4a000000")
    sram = bytearray(body[:FRONT])
    struct.pack_into("<I", sram, 0x24, 2048)  # The memory's size, which the first stage leaves there.
    return body, bytes(sram), data("uboot")+data("fdt-1")


def start(options, work, name, card, sram, boot, stage, release):
    console, memory, talk = (work/f"{name}.{end}" for end in ("console", "memory", "socket"))
    for path in (console, memory, talk):
        path.unlink(missing_ok=True)
    (work/"sram").write_bytes(sram)
    (work/"bird-boot").write_bytes(boot)
    before = lines(card)
    guest = subprocess.Popen([str(x) for x in (
        options.qemu, "-M", "h700", "-m", "2G", "-display", "none", "-serial", f"file:{console}",
        "-monitor", f"unix:{talk},server,nowait", "-no-reboot", "-drive", f"if=sd,index=0,format=raw,file={card}",
        "-device", f"loader,file={work/'sram'},addr=0x20000,force-raw=on",
        "-device", f"loader,file={work/'bird-boot'},addr=0x4a000000,force-raw=on",
        "-device", f"loader,file={stage},cpu-num=0")],
        env={**os.environ, "H700_PANEL": "/dev/null"}, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        end = time.monotonic()+options.limit
        # The controls come up beside the shell. Then it gets time for the applications.
        while guest.poll() is None and time.monotonic() < end:
            time.sleep(1)
            if console.exists() and b"bird-fixed-controls: lid-ready" in console.read_bytes():
                end = min(end, time.monotonic()+options.settle)
                break
        while guest.poll() is None and time.monotonic() < end:
            time.sleep(1)
        if guest.poll() is not None:
            return ["the handheld restarted or switched off"], ""
        with socket.socket(socket.AF_UNIX) as ask:
            ask.connect(str(talk))
            ask.settimeout(600)
            ask.sendall(f'stop\npmemsave 0x40000000 0x80000000 "{memory}"\ninfo status\n'.encode())
            said = b""
            while b"VM status" not in said:
                said += ask.recv(4096)
    finally:
        guest.kill()
        guest.wait()
    said = console.read_text(errors="replace").replace("\r", "")
    held = lines(memory)
    with memory.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as body:
        right = body.find(f"bird_release={release} ".encode()) >= 0
    memory.unlink()
    problems = [f"the console says: {line}" for line in said.splitlines() if re.search(r"Kernel panic|\bOops\b|fatal", line)]
    if "bird-init step=done" not in said:
        problems.append("the early start never finished")
    if not right:
        problems.append(f"it is not {release}")
    taken, ready = (max(now-old, default=b"") for now, old in zip(held, before))
    if not taken:
        problems.append("the shell never took the menu over")
    if not ready:
        problems.append("applications never became ready")
    listing = run("mdir", "-b", "-i", f"{card}@@{16 << 20}", "::", capture_output=True,
                  env={**os.environ, "MTOOLS_SKIP_CHECK": "1"}).stdout
    problems += [f"on the card: {name.decode()}" for name in CARD_FAILURE if name in listing]
    return problems, ", ".join(found.decode(errors="replace") for found in (taken, ready) if found)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--keep", type=Path, metavar="DIR", help="work there, and leave the cards and consoles")
    parser.add_argument("--card", type=Path)
    parser.add_argument("--release")
    parser.add_argument("--starts", type=int, default=2)
    parser.add_argument("--limit", type=int, default=600, help="seconds until the controls have to be there")
    parser.add_argument("--settle", type=int, default=90, help="seconds from there to the look at the memory")
    parser.add_argument("--fill-qemu", default="qemu-system-aarch64")
    parser.add_argument("inputs", nargs="+", type=lambda x: Path(x).resolve())
    options = parser.parse_args()
    if bool(options.card) != bool(options.release) or len(options.inputs) < (2 if options.card else 6):
        parser.error("inputs missing")
    options.qemu = options.inputs[0]
    failed = False
    with tempfile.TemporaryDirectory(prefix="loader-build-") as temp:
        work = options.keep.resolve() if options.keep else Path(temp)
        work.mkdir(exist_ok=True)
        if options.card:
            card, release, loaders = options.card.resolve(), options.release, options.inputs[1:]
        else:
            options.kernel, options.busybox, options.build, options.storage = options.inputs[1:5]
            loaders = options.inputs[5:]
            for path in sorted((options.build/"boot").iterdir()):
                if path.is_file():
                    print("file", hashlib.sha256(path.read_bytes()).hexdigest(), path.name, flush=True)
            # The bench only makes the card. The files it would add in memory are not used.
            bench = runpy.run_path(str(ROOT/"tools/cloud/check-first-press.py"))["Bench"](options, work)
            card, release = work/"card-new", bench.release
        stage = work/"stage"
        run("aarch64-linux-gnu-gcc", "-O2", "-ffreestanding", "-nostdlib", "-static", "-mgeneral-regs-only",
            "-fno-stack-protector", "-Wl,-e,begin", "-Wl,-Ttext=0x4c000000", "-Wl,--build-id=none",
            ROOT/"kernel/bird-boot/check/first-stage.c", "-o", stage)
        for loader in loaders:
            body, sram, boot = parts(loader, work)
            name = hashlib.sha256(body).hexdigest()[:8]
            copy = work/f"card-{name}"
            run("cp", "--sparse=always", card, copy)
            with copy.open("r+b") as f:
                f.truncate(4 << 30)  # bird-boot knows cards above 2 GB, which count in blocks.
                f.seek(16*512)
                f.write(body)
            for n in range(1, options.starts+1):
                problems, found = start(options, work, f"{name}-{n}", copy, sram, boot, stage, release)
                failed |= bool(problems)
                print(f"{'FAIL' if problems else 'PASS'} {release} through {name}, start {n}: {'; '.join(problems) or found}", flush=True)
            if not options.keep:
                copy.unlink()
    print("FAIL" if failed else "PASS", flush=True)
    raise SystemExit(failed)


if __name__ == "__main__":
    main()
