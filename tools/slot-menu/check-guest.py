#!/usr/bin/env python3
"""Run the shelf menu in an emulated handheld: 720x480 panel, H700 pad, card that arrives late.

usage: check-guest.py KERNEL MODULE_DIR BIN_DIR FIRST_DIR PACK_DIR OUT_DIR [still]
still        nobody presses anything before the card and the applications are there
KERNEL       an arm64 kernel with virtio-blk, ext4, uinput (Ubuntu's 6.8 generic works)
MODULE_DIR   virtio_dma_buf.ko and virtio-gpu.ko, unpacked
BIN_DIR      from build.sh, FIRST_DIR from split.py, PACK_DIR from bake.rs
OUT_DIR      gets log.txt and one PNG per picture taken
"""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

kernel, modules, bins, first, pack, out = map(Path, sys.argv[1:7])
here = Path(__file__).resolve().parent
out.mkdir(parents=True, exist_ok=True)
SHOT = 720 * 480 * 4
with tempfile.TemporaryDirectory() as tmp:
    t = Path(tmp)
    root, card = t / "root", t / "card"
    for d in ("m", "opt/bird", "proc", "sys", "dev", "run", "sysroot", "storage"):
        (root / d).mkdir(parents=True)
    for d in ("bird-data/Bird/themes", "bird-data/Bird/state"):
        (card / d).mkdir(parents=True)
    subprocess.run(["aarch64-linux-gnu-gcc", "-O2", "-Wall", "-static", "-o", root / "init", here / "guest-init.c"], check=True)
    for m in ("virtio_dma_buf.ko", "virtio-gpu.ko"):
        shutil.copy(modules / m, root / "m" / m)
    shutil.copy(bins / "slot-menu-early", root / "opt/bird/bird-launcher")
    shutil.copy(bins / "slot-menu-final", root / "opt/bird/bird-launcher-final")
    for f in ("slot-first.pack", "slot-carts.pack"):
        shutil.copy(first / f, root / "opt/bird" / f)
    shutil.copy(pack / "ui.pack", card / "bird-data/Bird/themes/slot-ui.pack")
    shutil.copy(pack / "carts.pack", card / "bird-data/Bird/themes/slot-carts.pack")
    names = b"\0".join(str(p.relative_to(root)).encode() for p in sorted(root.rglob("*")))
    with open(t / "initrd", "wb") as f:
        subprocess.run(["cpio", "-0", "-o", "-H", "newc", "--quiet"], input=names, stdout=f, cwd=root, check=True)
    subprocess.run(["truncate", "-s", "96M", t / "card.img"], check=True)
    subprocess.run(["mke2fs", "-q", "-F", "-t", "ext4", "-d", card, t / "card.img"], check=True)
    subprocess.run(["truncate", "-s", str(40 * SHOT), t / "shots"], check=True)
    r = subprocess.run(
        ["timeout", "90", "qemu-system-aarch64", "-M", "virt", "-cpu", "cortex-a53", "-smp", "4", "-m", "1G",
         "-display", "none", "-serial", "stdio", "-monitor", "none", "-no-reboot", "-kernel", kernel, "-initrd", t / "initrd",
         "-append", "console=ttyAMA0 quiet rdinit=/init" + (" still=1" if "still" in sys.argv[7:] else ""), "-device", "virtio-gpu-pci,xres=720,yres=480",
         "-drive", f"file={t}/shots,if=none,id=s,format=raw", "-device", "virtio-blk-pci,drive=s,addr=6",
         "-drive", f"file={t}/card.img,if=none,id=c,format=raw", "-device", "virtio-blk-pci,drive=c,addr=5"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    log = r.stdout.decode(errors="replace").replace("\r", "")
    (out / "log.txt").write_text(log)
    from PIL import Image
    data = (t / "shots").read_bytes()
    for n, name in re.findall(r"GUEST shot (\d+) (.*)", log):
        n = int(n)
        Image.frombuffer("RGB", (720, 480), data[n * SHOT:(n + 1) * SHOT], "raw", "BGRX", 0, 1).save(out / f"{n:02} {name}.png")
lines = [line[6:] for line in log.splitlines() if line.startswith("GUEST ")]
print("\n".join(lines))
if "done" not in lines or any("WRONG" in line for line in lines):
    print(log[-3000:] if "done" not in lines else "")
    sys.exit("FAIL")
print("ok")
