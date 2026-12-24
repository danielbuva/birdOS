#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""bird-play on a whole emulated machine, with a real kernel's display, sound and input.

    run.py --kernel DIR --cores DIR [--libs DIR] [--keep DIR] CORE...

DIR of the kernel: an unpacked Debian or Ubuntu arm64 kernel (linux-image, linux-modules
and linux-modules-extra), with boot/ and lib/modules/. The display is vkms at 60 Hz and
1024x768, the sound card snd-dummy, both paced by real timers. The game is the counting
one of save-count/rom.py, whose empty picture has the count as its color on the consoles
that can: so every refresh says which picture it showed.

The emulated processor is several times slower than the handheld's and shares its host.
Times from here say nothing about the handheld. The order of things does."""
import argparse
import gzip
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "tools/system/save-count"))
import rom  # noqa: E402

GAMES = {"gambatte": ("gb", "gb", "GB"), "mgba": ("gba", "gba", "GBA"), "nestopia": ("famicom", "nes", "FC"),
         "snes9x": ("snes", "sfc", "SNES"), "gearsystem": ("mastersystem", "sms", "MS")}
MODULES = (("sound/soundcore",), ("sound/core/snd",), ("sound/core/snd-timer",), ("sound/core/snd-pcm",),
           ("sound/drivers/snd-dummy", "hrtimer=1"), ("drivers/gpu/drm/vkms/vkms", "enable_overlay=1"))
CC = "aarch64-linux-gnu-gcc"


def count(core, color):
    """What the game had counted when it made this color, as far as a color can say it."""
    r, g, b = color >> 16 & 255, color >> 8 & 255, color & 255
    if core in ("snes9x", "mgba"):
        return (r >> 3 | g >> 3 << 5 | b >> 3 << 10), 1 << 15
    if core == "gearsystem":
        return (r >> 6 | g >> 6 << 2 | b >> 6 << 4), 64
    return None


def judge(core, line):
    # The player writes to the same console, now and then in the middle of this line.
    seen = [(int(s), int(c, 16)) for s, c in re.findall(r" (\d+):([0-9a-f]{6})", line)]
    again = skipped = back = 0
    colors = set()
    for (s0, c0), (s1, c1) in zip(seen, seen[1:]):
        colors.add(c1)
        if s1 - s0 != 1:
            continue        # the camera missed one
        if count(core, c0):
            (a, wrap), (b, _) = count(core, c0), count(core, c1)
            step = (b - a) % wrap
            again += step == 0
            skipped += 1 < step < wrap // 2
            back += step >= wrap // 2
        else:
            again += c0 == c1
    if not colors - {seen[0][1]}:
        return "this game's picture never changes: its order can't be filmed"
    return f"{len(seen)} refreshes filmed, {len(colors)} colors: {again} showed the picture before again, " \
           f"{skipped} left one out, {back} went back"


def guest(core, ask, tmp):
    platform, ending, folder = GAMES[core]
    root = tmp / core
    for d in ("dev proc sys run tmp usr/bin lib modules storage/roms/bios storage/bird-data/Bird/dev "
              "storage/.config/retroarch/config storage/.config/system/configs card/Saves/game card/States/game cores").split():
        (root / d).mkdir(parents=True)
    (root / "card" / folder).mkdir()
    game = f"/card/{folder}/{rom.NAME}.{ending}"
    (root / game[1:]).write_bytes(getattr(rom, ending)())
    config = root / "storage/.config"
    (config / "system/configs/system.cfg").write_text(
        "system.autohotkeys=1\nglobal.autosave=1\nglobal.incrementalsavestates=0\nglobal.analogue=1\n")
    (config / "retroarch/retroarch.cfg").write_text(
        'savestate_file_compression = "true"\nsave_file_compression = "false"\naspect_ratio_index = "22"\n')
    shutil.copy(ask.cores / f"{core}_libretro.so", root / "cores")
    (root / "args").write_text("\n".join((
        "/usr/bin/bird-play", "--bird-session", platform, core, game, "/card/Saves/game", "/card/States/game",
        "PATH=/usr/bin", "HOME=/storage", "BIRD_PROVIDER_DIR=/cores", f"BIRD_PROVIDER_CORE={core}",
        "BIRD_PROVIDER_ID=" + "0" * 64 + "_" + "0" * 64, "BIRD_PROVIDER_SAVES=/card/Saves/game",
        "BIRD_PROVIDER_STATES=/card/States/game", f"STEM={rom.NAME}", "ROW=" + ("0" if core == "mgba" else "1"), "BIRD_SAVE_WRITER=1", "")))
    libs = Path(subprocess.run([CC, "-print-file-name=libc.so.6"], capture_output=True, text=True).stdout.strip()).parent
    for lib in ("ld-linux-aarch64.so.1", "libc.so.6", "libm.so.6", "libdl.so.2", "libpthread.so.0", "libgcc_s.so.1", "libstdc++.so.6"):
        shutil.copy(libs / lib, root / "lib")
    if ask.libs:
        shutil.copy(ask.libs / "lib/aarch64-linux-gnu/libz.so.1", root / "lib")
    shutil.copy(tmp / "bird-play", root / "usr/bin")
    for name in ("init", "usr/bin/retroarch", "usr/bin/bird-game-menu"):
        shutil.copy(tmp / "init", root / name)
    kernel = next((ask.kernel / "lib/modules").iterdir()) / "kernel"
    lines = []
    for i, (name, *options) in enumerate(MODULES):
        shutil.copy(kernel / f"{name}.ko.zst", root / f"modules/{i}")
        lines.append(" ".join((f"/modules/{i}", *options)))
    (root / "modules/list").write_text("\n".join(lines) + "\n")
    names = "\n".join(str(p.relative_to(root)) for p in sorted(root.rglob("*")))
    pack = subprocess.run(["cpio", "-o", "-H", "newc", "--quiet"], input=names.encode(), cwd=root, capture_output=True, check=True).stdout
    (tmp / f"{core}.cpio.gz").write_bytes(gzip.compress(pack, 1))
    image = next((ask.kernel / "boot").glob("vmlinuz-*"))
    data = image.read_bytes()
    (tmp / f"{core}.image").write_bytes(gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data)
    log = tmp / f"{core}.log"
    with open(log, "wb") as out:
        try:
            subprocess.run(["qemu-system-aarch64", "-M", "virt", "-cpu", "cortex-a53", "-smp", "2", "-m", "1024", "-nographic",
                            "-no-reboot", "-net", "none", "-kernel", tmp / f"{core}.image", "-initrd", tmp / f"{core}.cpio.gz",
                            "-append", "console=ttyAMA0 quiet loglevel=3 panic=-1 mitigations=off"],
                           stdin=subprocess.DEVNULL, stdout=out, timeout=ask.seconds)
        except subprocess.TimeoutExpired:
            out.write(b"\nNOT finished in time\n")
    return log.read_text(errors="replace")


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--kernel", type=Path, required=True)
    a.add_argument("--cores", type=Path, required=True)
    a.add_argument("--libs", type=Path, help="usr/ of an arm64 system with zlib.h and libz")
    a.add_argument("--keep", type=Path)
    a.add_argument("--seconds", type=int, default=240)
    a.add_argument("core", nargs="*", default=list(GAMES))
    ask = a.parse_args()
    tmp = Path(ask.keep or tempfile.mkdtemp())
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    extra = [f"-isystem{ask.libs}/include", f"-L{ask.libs}/lib/aarch64-linux-gnu"] if ask.libs else []
    subprocess.run(["sh", HERE.parent / "build.sh", tmp / "bird-play", CC, "-O2", "-g", "-U_FORTIFY_SOURCE", "-DPLAY_GUEST",
                    '-DPLAY_CARD="/dev/dri/card0"', *extra], check=True)
    subprocess.run([CC, "-O2", "-Wall", "-Werror", "-static", "-o", tmp / "init", HERE / "init.c"], check=True)
    bad = False
    with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) // 2)) as pool:
        for core, log in zip(ask.core, pool.map(lambda c: guest(c, ask, tmp), ask.core)):
            print(core)
            for line in log.replace("\r", "").splitlines():
                if line.startswith("film"):
                    line = judge(core, line)
                if re.match(r"(ok|NOT|stuck|display|start|end|game's|menu|bird-play|said|sound break|late picture|RetroArch|done|this game|\d+ refreshes|/)", line) or "bird-play" in line:
                    print("  " + line)
            bad |= "\nNOT" in log.replace("\r", "") or "done" not in log
    if not ask.keep:
        shutil.rmtree(tmp)
    sys.exit(bad)


if __name__ == "__main__":
    main()
