#!/usr/bin/env python3
"""Does a menu keep the frontend contract (docs/FRONTENDS.md)? Runs it in an emulated handheld.

usage: check.py KERNEL MODULES EARLY LATER OUT PLAN... [--with FILE]... [--theme FILE]... [--card FILE:PLACE]... [--app ID:PLACE:LABEL]...

KERNEL   an arm64 kernel with ext4, virtio-blk and uinput. Ubuntu 24.04's generic one works
MODULES  the folder of its virtio_dma_buf.ko and virtio-gpu.ko, unpacked
EARLY    the program for the early start, LATER the one for after a game
OUT      gets log.txt and a PNG of each step
PLAN     KEYS=STATUS: from the first screen these keys must end the menu with that status, such
         as aaaa=10 for a game. u d l r a b x y, m is Menu, s Start, e Select, L and R
--with   a file the early program needs beside it in /opt/bird
--theme  a file it needs in /opt/bird/theme, where an added theme's early files are
--card   FILE:PLACE, a file on the card, with its place under bird-data/Bird

Times come from an emulator and say nothing about a handheld."""
import argparse
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SHOT = 720 * 480 * 4


def make_card(card, apps):
    state = card / "bird-data/Bird/state"
    for folder in (state, card / "roms/GBA", card / "roms/Ports", card / "media"):
        folder.mkdir(parents=True)
    for name in ("roms/GBA/Apple.gba", "roms/GBA/Banana.gba", "roms/GBA/Cherry.gba"):
        (card / name).write_bytes(b"\0" * 512)
    # The indexer sees the card as it is before the folders get their other names.
    for name, target in (("ROMS", "../roms"), ("MEDIA", "../media")):
        (card / "bird-data" / name).symlink_to(target)
    subprocess.run([sys.executable, "-B", ROOT / "bird-library-index.py", "--no-normalize", card / "bird-data"],
                   check=True, stdout=subprocess.DEVNULL)
    if not (state / "library.catalog").is_file():
        sys.exit("no library on the card")
    if apps:
        (card / "bird-data/Bird/apps").mkdir()
        rows = "bird-apps 1\n" + "".join("row\t%s\t%s\t%s\n" % tuple(app.split(":")) for app in apps)
        (card / "bird-data/Bird/apps/installed.tsv").write_text(rows + f"end\t{len(apps)}\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("kernel", "modules", "early", "later", "out"):
        parser.add_argument(name, type=pathlib.Path)
    parser.add_argument("plan", nargs="+")
    parser.add_argument("--with", dest="files", action="append", default=[], type=pathlib.Path)
    parser.add_argument("--theme", action="append", default=[], type=pathlib.Path)
    parser.add_argument("--card", action="append", default=[])
    parser.add_argument("--app", action="append", default=[])
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        root, card = tmp / "root", tmp / "card"
        for folder in ("m", "opt/bird", "later", "proc", "sys", "dev", "run", "sysroot/storage"):
            (root / folder).mkdir(parents=True)
        subprocess.run(["aarch64-linux-gnu-gcc", "-O2", "-Wall", "-Wextra", "-static", "-o", root / "init", HERE / "guest.c"], check=True)
        for name in ("virtio_dma_buf.ko", "virtio-gpu.ko"):
            shutil.copy(args.modules / name, root / "m")
        for source, target in ((args.early, "opt/bird"), (args.later, "later")):
            shutil.copy(source, root / target / "bird-launcher")
            (root / target / "bird-launcher").chmod(0o755)
        for file in args.files:
            shutil.copy(file, root / "opt/bird")
        for file in args.theme:
            (root / "opt/bird/theme").mkdir(exist_ok=True)
            shutil.copy(file, root / "opt/bird/theme")
        (root / "plans").write_text("\n".join(args.plan) + "\n")
        names = b"\0".join(str(p.relative_to(root)).encode() for p in sorted(root.rglob("*")))
        with open(tmp / "initrd", "wb") as file:
            subprocess.run(["cpio", "-0", "-o", "-H", "newc", "--quiet"], input=names, stdout=file, cwd=root, check=True)
        make_card(card, args.app)
        for file, _, place in (each.partition(":") for each in args.card):
            target = card / "bird-data/Bird" / place
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(file, target)
        for name, size in (("card.img", "64M"), ("shots", str(200 * SHOT))):
            subprocess.run(["truncate", "-s", size, tmp / name], check=True)
        subprocess.run(["mke2fs", "-q", "-F", "-t", "ext4", "-d", card, tmp / "card.img"], check=True)
        run = subprocess.run(
            ["timeout", "300", "qemu-system-aarch64", "-M", "virt", "-cpu", "cortex-a53", "-smp", "4", "-m", "1G",
             "-display", "none", "-serial", "stdio", "-monitor", "none", "-no-reboot",
             "-kernel", args.kernel, "-initrd", tmp / "initrd", "-append", "console=ttyAMA0 quiet rdinit=/init",
             "-device", "virtio-gpu-pci,xres=720,yres=480",
             "-drive", f"file={tmp}/shots,if=none,id=s,format=raw", "-device", "virtio-blk-pci,drive=s,addr=6",
             "-drive", f"file={tmp}/card.img,if=none,id=c,format=raw", "-device", "virtio-blk-pci,drive=c,addr=5"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        log = run.stdout.decode(errors="replace").replace("\r", "")
        (args.out / "log.txt").write_text(log)
        try:
            from PIL import Image
        except ImportError:
            Image = None
            print("no pictures: Python's Pillow is missing")
        with open(tmp / "shots", "rb") as file:
            for number, name in re.findall(r"GUEST shot (\d+) (.*)", log) if Image else ():
                file.seek(int(number) * SHOT)
                Image.frombuffer("RGB", (720, 480), file.read(SHOT), "raw", "BGRX", 0, 1).save(
                    args.out / f"{int(number):02} {name}.png")
    lines = [line[6:] for line in log.splitlines() if line.startswith("GUEST ")]
    print("\n".join(line for line in lines if not line.startswith("shot ")))
    if "done" not in lines:
        print(log[-2000:])
    if "done" not in lines or any("WRONG" in line for line in lines):
        sys.exit("FAIL")
    print("ok")


if __name__ == "__main__":
    main()
