#!/usr/bin/env python3
"""Complete starts of a finished build through one exact loader file, from the card up to ready applications.

usage: check-loader-build.py [--keep DIR] [--starts N] [--start START] QEMU KERNEL BUSYBOX BUILD STORAGE LOADER...
       check-loader-build.py --card CARD --release RELEASE [--keep DIR] [--starts N] [--start START] QEMU LOADER...

For the last look before a build or a loader goes onto a handheld. Every LOADER is written
to its own copy of the card at sector 16, as on a handheld. bird-boot is taken out
of that file and started from there. It reads the build's own Linux, early archive,
device tree and command line from the card. Nothing is added or changed, so unlike
check-first-press.py no button is pressed. What the start came to is read from the
handheld's memory while it runs: the shell has taken over the menu, and
applications are ready. The board has no boot ROM, runs neither the file's first stage nor its
BL31, and has no GPU.

A loader in two parts needs a START beside the build's KERNEL. Builds from 23 on bring
theirs, and --start puts one there for an older one. Without any, U-Boot starts the build,
and the check wants exactly that. A loader with a second copy at sector 512 is also started from that
copy alone, with sectors 16 to 511 empty.
With --ram 1024 the card must have an RG35XX SP START. Check its Linux tree
and the jump to U-Boot when SPL's RAM report is missing or wrong.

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
COPY = 496*512  # A second copy of the loader, counted from the first one.
# What bird-boot writes into the tree it hands to Linux, and U-Boot does not.
OURS = re.compile(rb"\0\0\0\x03\0\0\0\x0c....bird-boot 1\0", re.S)
TAKEN = rb"bird (?:adopted persistent initramfs launcher pid=\d+ uptime=[\d.]+|accepted completed initramfs action[^\n\0]{0,80})"
READY = rb"published_uptime=[\d.]+"
CARD_FAILURE = (b"bird-loader-failure.txt", b"bird-watchdog-failure.txt")


def lines(path):
    """The two lines wherever a file holds them. Logs of earlier starts lie on the card and get into memory too."""
    with path.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as body:
        return [{found[0] for found in re.finditer(what, body)} for what in (TAKEN, READY)]


def run(*args, **more):
    return subprocess.run([str(a) for a in args], check=True, **more)


def spl_header(spl, ram):
    """sunxi_spl_store_dram_size promotes the eGON header to version 0.3."""
    sram = bytearray(spl)
    if len(sram) < 0x28 or sram[4:12] != b"eGON.BT0" or sram[0x14:0x17] != b"SPL" or sram[0x17] < 2:
        raise SystemExit("no eGON SPL header with room for dram_size")
    sram[0x17] = max(sram[0x17], 3)
    struct.pack_into("<I", sram, 0x24, ram)
    return sram


def parts(body, work, ram=2048):
    """bird-boot and its device tree, from the FIT of this very file."""
    length, = struct.unpack_from("<I", body, 16)
    front = max(length, 32768)      # the first stage. The FIT with the rest follows (rom-length.py).
    if body[4:12] != b"eGON.BT0" or body[front:front+4] != b"\xd0\x0d\xfe\xed":
        raise SystemExit("not a loader file")
    size, = struct.unpack_from(">I", body, front+4)
    fit = work/"fit"
    fit.write_bytes(body[front:front+size])

    def value(image, name):
        return int(run("fdtget", "-t", "x", fit, f"/images/{image}", name, capture_output=True, text=True).stdout, 16)

    def data(image):
        if run("fdtget", "-p", fit, f"/images/{image}", capture_output=True, text=True).stdout.split().count("data"):
            return run("fdtget", "-t", "r", fit, f"/images/{image}", "data", capture_output=True).stdout[:-1]  # an older loader has them inside
        at = front+(size+3 & ~3)+value(image, "data-offset")
        return body[at:at+value(image, "data-size")]
    if value("uboot", "load") != 0x4a000000:
        raise SystemExit("bird-boot belongs at 0x4a000000")
    sram = spl_header(body[:length], ram)
    return bytes(sram), data("uboot")+data("fdt-1")


def check_fallback(qemu, work, card, boot, sram, stage):
    # U-Boot itself uses dram_size to relocate. Check entry, before asking it to trust a false size.
    # Without a reset, only copying U-Boot over the lock can lead from leave() back to BASE.
    expected = [0x4a000000, 0x4a100040, 0x4bff0000, 0x4a000000]
    trace = work/"fallback.trace"
    for case, offset, data in (("missing header", 0, bytes(96)), ("bad magic", 11, b"1"),
                               *((f"{size} MiB", 0x24, struct.pack("<I", size)) for size in (0, 512, 2048))):
        bad = bytearray(sram)
        bad[offset:offset+len(data)] = data
        (work/"bad-sram").write_bytes(bad)
        with trace.open("wb") as log:
            guest = subprocess.Popen(
                [qemu, "-M", "h700", "-m", "1024M", "-display", "none", "-serial", "none",
                 "-no-reboot", "-drive", f"if=sd,index=0,format=raw,snapshot=on,file={card}",
                 "-device", f"loader,file={work/'bad-sram'},addr=0x20000,force-raw=on",
                 "-device", f"loader,file={boot},addr=0x4a000000,force-raw=on", "-device", f"loader,file={stage},cpu-num=0",
                 "-d", "exec,nochain", "-dfilter", "0x4a000000+4,0x4a100040+4,0x4bff0000+4,0x40200000+4"],
                env={**os.environ, "H700_PANEL": "/dev/null"}, stderr=log)
            try:
                end = time.monotonic()+30
                while True:
                    pcs = [int(pc, 16) for pc in re.findall(rb"Trace 0: .*?\[\w+/(\w+)/", trace.read_bytes())]
                    if len(pcs) >= 4 or guest.poll() is not None or time.monotonic() >= end:
                        break
                    time.sleep(0.05)
            finally:
                guest.kill()
                guest.wait()
        if pcs[:4] != expected:
            raise SystemExit(f"FAIL {case}, expected START then U-Boot, saw {list(map(hex, pcs[:4]))}")
        print(f"PASS {case}, START returned to U-Boot", flush=True)


def sp_tree(work, body):
    """Read both properties from the same tree at TREE (boot.h), inside the RAM dump."""
    at = 0x4fa00000 - 0x40000000
    tree = work/"handoff.dtb"
    tree.write_bytes(body[at:at+0x80000])
    result = subprocess.run(["fdtget", "-t", "bx", tree, "/chosen", "bird,boot-loader", "/memory", "reg"], capture_output=True)
    return result.returncode == 0 and [bytes(int(x, 16) for x in line.split()) for line in result.stdout.splitlines()] == [
        b"bird-boot 1\0", struct.pack(">QQ", 0x40000000, 1024 << 20)]


def start(options, work, name, card, sram, boot, stage, release, ours):
    console, memory, talk = (work/f"{name}.{end}" for end in ("console", "memory", "socket"))
    for path in (console, memory, talk):
        path.unlink(missing_ok=True)
    (work/"sram").write_bytes(sram)
    (work/"bird-boot").write_bytes(boot)
    before = lines(card)
    guest = subprocess.Popen([str(x) for x in (
        options.qemu, "-M", "h700", "-m", f"{options.ram}M", "-display", "none", "-serial", f"file:{console}",
        "-monitor", f"unix:{talk},server,nowait", "-no-reboot", "-drive", f"if=sd,index=0,format=raw,file={card}",
        "-device", f"loader,file={work/'sram'},addr=0x20000,force-raw=on",
        "-device", f"loader,file={work/'bird-boot'},addr=0x4a000000,force-raw=on",
        "-device", f"loader,file={stage},cpu-num=0")],
        env={**os.environ, "H700_PANEL": "/dev/null"}, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    taken = ready = b""
    right = by = False
    try:
        # A real build is quiet on the console, so only the memory shows how far it is.
        end = time.monotonic()+options.limit
        while not (taken and ready) and time.monotonic() < end:
            time.sleep(15)
            if guest.poll() is not None:
                return ["the handheld restarted or switched off"], ""
            with socket.socket(socket.AF_UNIX) as ask:
                ask.connect(str(talk))
                ask.settimeout(600)
                screen = f'pmemsave 0x1000000 0x400000 "{options.memory}.display"\n' if options.memory else ""  # the display engine's registers
                ask.sendall(f'stop\npmemsave 0x40000000 {options.ram << 20:#x} "{memory}"\n{screen}cont\ninfo status\n'.encode())
                said = b""
                while b"VM status" not in said:
                    said += ask.recv(4096)
            taken, ready = (max(now-old, default=b"") for now, old in zip(lines(memory), before))
            with memory.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as body:
                right = right or body.find(f"bird_release={release} ".encode()) >= 0
                by = by or (sp_tree(work, body) if options.ram == 1024 else bool(OURS.search(body)))
        time.sleep(options.settle)
        if guest.poll() is not None:
            return ["the handheld restarted or switched off once applications were ready"], ""
    finally:
        guest.kill()
        guest.wait()
        if options.memory and memory.exists():
            memory.replace(options.memory)
        memory.unlink(missing_ok=True)
    said = console.read_text(errors="replace").replace("\r", "")
    problems = [f"the console says: {line}" for line in said.splitlines() if re.search(r"Kernel panic|\bOops\b|fatal", line)]
    if not right:
        problems.append(f"it is not {release}")
    if options.ram == 1024 and not by:
        problems.append("expected bird,boot-loader and 1 GiB at 0x40000000 in START's tree")
    elif by != ours:
        problems.append(f"{'bird-boot' if by else 'U-Boot'} started it")
    if not taken:
        problems.append("the shell never took the menu over")
    if not ready:
        problems.append("applications never became ready")
    listing = run("mdir", "-b", "-i", f"{card}@@{16 << 20}", "::", capture_output=True,
                  env={**os.environ, "MTOOLS_SKIP_CHECK": "1"}).stdout
    problems += [f"on the card: {name.decode()}" for name in CARD_FAILURE if name in listing]
    return problems, ", ".join(found.decode(errors="replace") for found in (taken, ready) if found)+(", by bird-boot" if by else ", by U-Boot")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--keep", type=Path, metavar="DIR", help="work there, and leave the cards and consoles")
    parser.add_argument("--card", type=Path)
    parser.add_argument("--release")
    parser.add_argument("--starts", type=int, default=2)
    parser.add_argument("--start", type=lambda x: Path(x).resolve())
    parser.add_argument("--limit", type=int, default=600, help="seconds until applications have to be ready")
    parser.add_argument("--settle", type=int, default=20, help="seconds it has to stay up after that")
    parser.add_argument("--ram", type=int, default=2048, help="the handheld's memory in MiB")
    parser.add_argument("--memory", type=lambda x: Path(x).resolve(), help="keep the last copy of the memory here, and the display's registers beside it")
    parser.add_argument("--fill-qemu", default="qemu-system-aarch64")
    parser.add_argument("inputs", nargs="+", type=lambda x: Path(x).resolve())
    options = parser.parse_args()
    if options.starts < 1:
        parser.error("--starts must be positive")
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
        lists = [(ROOT/name).read_text() for name in ("kernel/rocknix/provision/offline.py", "tools/system/bird-loaders.h")]
        for loader in loaders:
            body = loader.read_bytes()
            if not all(hashlib.sha256(body).hexdigest() in text for text in lists):
                failed = True
                print(f"FAIL {loader.name} is not in LOADERS of offline.py and in bird-loaders.h: updates would refuse its card", flush=True)
            name = hashlib.sha256(body).hexdigest()[:8]
            copy = work/f"card-{name}"
            run("cp", "--sparse=always", card, copy)
            with copy.open("r+b") as f:
                f.truncate(4 << 30)  # bird-boot knows cards above 2 GB, which count in blocks.
                f.seek(16*512)
                f.write(body)
            if options.start:
                run("mcopy", "-o", "-i", f"{copy}@@{16 << 20}", options.start, f"::/bird-releases/{release}/START",
                    env={**os.environ, "MTOOLS_SKIP_CHECK": "1"})
            has_start = b"/START" in run("mdir", "-b", "-i", f"{copy}@@{16 << 20}", f"::/bird-releases/{release}", capture_output=True,
                                         env={**os.environ, "MTOOLS_SKIP_CHECK": "1"}).stdout
            for at in (0, COPY) if body[COPY+4:COPY+12] == b"eGON.BT0" else (0,):
                sram, boot = parts(body[at:], work, options.ram)
                ours = b"bird-boot 1\0" in boot or has_start and b"bird.start=1" in boot  # U-Boot alone passes over START
                if at:
                    with copy.open("r+b") as f:
                        f.seek(16*512)
                        f.write(bytes(at))
                if options.ram == 1024:
                    if not (has_start and ours):
                        raise SystemExit("FAIL --ram 1024 needs a loader in two parts and an SP START")
                    (work/"bird-boot").write_bytes(boot)
                    check_fallback(options.qemu, work, copy, work/"bird-boot", sram, stage)
                for n in range(1, options.starts+1):
                    kind = f"{name}{'-copy' if at else ''}"
                    problems, found = start(options, work, f"{kind}-{n}", copy, sram, boot, stage, release, ours)
                    failed |= bool(problems)
                    print(f"{'FAIL' if problems else 'PASS'} {release} through {kind}, start {n}: {'; '.join(problems) or found}", flush=True)
            if not options.keep:
                copy.unlink()
    print("FAIL" if failed else "PASS", flush=True)
    raise SystemExit(failed)


if __name__ == "__main__":
    main()
