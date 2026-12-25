#!/usr/bin/env python3
"""Press to sound in the audio guest (docs/AUDIO_SESSION.md, "Press to sound").

  press_guest.py            every case, four guests at a time, about ten minutes
  press_guest.py ra sdl     only the cases whose name contains a word

Builds the pinned RetroArch with bird-pipewire.patch, SDL 2.30.12 and
tools/a53/press-sound.c for AArch64, and runs them beside birdOS's sound
process. The guest's clock counts instructions, one per nanosecond, so a busy
host changes nothing. At rest that is four cores that share a billion
instructions a second. The busy cases have one such core for the game, the sound
process, a busy loop and card writes. The card is snd-dummy.

Needs what audio_guest.py needs, plus cmake and make. Everything goes to
kernel/work/audio-guest; delete it when done.
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import urllib.request

import audio_guest as guest
from audio_guest import LIB, REPO, SYSTEM, WORK, cc, run

# Git, not archives: a commit's name checks what arrives, and it is what cloud
# VMs can reach.
RETROARCH = "https://github.com/libretro/RetroArch"
SDL = ("https://github.com/libsdl-org/SDL", "8236e01a9f758d15927624925c6043f84d8a261f")     # release-2.30.12
UDEV = ("https://ports.ubuntu.com/ubuntu-ports/pool/main/s/systemd/libudev-dev_257.4-1ubuntu3_arm64.deb",
        "70680f6a1cfd35a445e23bd8af7fa12cd769dc5ef461b80b883578c318f06df4")
PROBE = REPO / "tools/a53/press-sound.c"
# One 60 Hz picture in 600 takes a refresh longer: a missed flip every ten seconds.
MISS, WORK_US = "PRESS_SOUND_MISS=600", "PRESS_SOUND_WORK_US=3000"
CASES = {
    "ra-64": ["ra 64"], "ra-48": ["ra 48"], "ra-40": ["ra 40"], "ra-32": ["ra 32"],
    "ra-48-miss": [f"ra 48 {MISS}"], "ra-40-miss": [f"ra 40 {MISS}"], "ra-32-miss": [f"ra 32 {MISS}"],
    "ra-64-busy": ["load", f"ra 64 {WORK_US}"], "ra-48-busy": ["load", f"ra 48 {WORK_US}"],
    "ra-48-busy-miss": ["load", f"ra 48 {WORK_US} {MISS}"], "ra-40-busy": ["load", f"ra 40 {WORK_US}"],
    # Keeps the buffer of 64 ms: compare with ra-64.
    "ra-48-headset": ["headset", "ra 48"],
    "sdl-default": ["sdl 48000 0"], "sdl-2048": ["sdl 48000 2048"],
    "sdl-1024": ["sdl 48000 0 SDL_AUDIO_SAMPLES=1024"], "sdl-512": ["sdl 48000 0 SDL_AUDIO_SAMPLES=512"],
    "sdl-1024-busy": ["load", "sdl 48000 0 SDL_AUDIO_SAMPLES=1024"],
}
# Today's values and the proposed ones must not lose a sample. The others show
# what the next step down costs.
MUST_HOLD = ("ra-64", "ra-48", "sdl-default", "sdl-2048", "sdl-1024")


def checkout(url, commit, tree):
    shutil.rmtree(tree, ignore_errors=True)
    tree.mkdir()
    for command in (["init", "-q"], ["fetch", "-q", "--depth", "1", url, commit], ["checkout", "-q", "FETCH_HEAD"]):
        run("git", "-c", "advice.detachedHead=false", *command, cwd=tree)
    return tree


def build(root):
    """RetroArch without a screen or menu, SDL without a window, and the probe."""
    press = WORK / "press"
    press.mkdir(exist_ok=True)
    libs, pc, out = press / "libs", press / "pc", press / "out"
    for d in (libs, pc, out):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir()
    include = root / "usr/include"
    for name in ("pipewire-0.3", "pulse", "udev"):
        shutil.copy(next((root / LIB).glob(f"lib{name}.so.[0-9]")).resolve(), libs / f"lib{name}.so")
    url, digest = UDEV
    with urllib.request.urlopen(url) as reply:
        package = reply.read()
    if hashlib.sha256(package).hexdigest() != digest:
        raise SystemExit(f"{url}: wrong hash")
    (press / "libudev-dev.deb").write_bytes(package)
    run("dpkg-deb", "-x", press / "libudev-dev.deb", press / "udev")
    # Only these headers: the C library's belong to the compiler.
    shutil.copytree(include / "pulse", libs / "include/pulse")
    shutil.copy(press / "udev/usr/include/libudev.h", libs / "include")
    for name, version, flags in (("libpipewire-0.3", "1.2.7", f"-I{include}/pipewire-0.3 -I{include}/spa-0.2 -D_REENTRANT"),
                                 ("libspa-0.2", "0.2", f"-I{include}/spa-0.2"),
                                 ("libpulse", "17.0", f"-I{libs}/include"), ("libudev", "257", f"-I{libs}/include")):
        link = "" if "spa" in name else f"-L{libs} -l{name[3:]}"
        (pc / f"{name}.pc").write_text(f"Name: {name}\nDescription: {name}\nVersion: {version}\n"
                                       f"Cflags: {flags}\nLibs: {link}\n")
    env = dict(os.environ, PKG_CONFIG_LIBDIR=str(pc), PKG_CONFIG_PATH="", PKG_CONF_PATH="pkg-config",
               CC="aarch64-linux-gnu-gcc", CXX="aarch64-linux-gnu-g++", CFLAGS=f"-mcpu=cortex-a53 -O2 -I{libs}/include",
               LDFLAGS=f"-L{libs} -Wl,--allow-shlib-undefined")
    jobs = f"-j{os.cpu_count()}"

    commit = re.search(r" source\.tgz \S+/RetroArch/tar\.gz/(\w{40})$", (SYSTEM / "sources").read_text(), re.M)[1]
    patch = SYSTEM / "bird-pipewire.patch"
    stamp, built = press / "retroarch.stamp", press / "retroarch-bin"
    key = commit + hashlib.sha256(patch.read_bytes()).hexdigest()
    if not (built.exists() and stamp.exists() and stamp.read_text() == key):
        tree = checkout(RETROARCH, commit, press / "retroarch")
        run("patch", "-p1", "-s", "-F0", "-i", patch, cwd=tree)
        off = """x11 wayland kms egl opengl vulkan alsa oss pulse jack ffmpeg ssl networking sdl sdl2 qt freetype
                 v4l2 libusb discord cheevos 7zip chd flac langextra microphone xmb ozone materialui xdelta""".split()
        run("./configure", "--host=aarch64-linux-gnu", "--enable-udev", "--enable-pipewire", "--enable-threads",
            *("--disable-" + name for name in off), cwd=tree, env=env, stdout=subprocess.DEVNULL)
        run("make", jobs, "retroarch", cwd=tree, env=env, stdout=subprocess.DEVNULL)
        shutil.copy(tree / "retroarch", built)
        shutil.copy(tree / "libretro-common/include/libretro.h", press)
        shutil.rmtree(tree)
        stamp.write_text(key)
    shutil.copy(built, out / "retroarch")

    sdl = press / "sdl"
    if not (sdl / "build/libSDL2-2.0.so.0").exists():
        checkout(*SDL, sdl)
        off = "TEST X11 WAYLAND KMSDRM OPENGL OPENGLES VULKAN DBUS IBUS ALSA PIPEWIRE JACK SNDIO LIBSAMPLERATE STATIC"
        run("cmake", "-B", "build", "-DCMAKE_SYSTEM_NAME=Linux", "-DCMAKE_SYSTEM_PROCESSOR=aarch64",
            "-DCMAKE_BUILD_TYPE=Release",
            *(f"-DSDL_{name}=OFF" for name in off.split()), cwd=sdl, stdout=subprocess.DEVNULL,
            env={k: v for k, v in env.items() if k != "CXX"})     # only its Windows parts are C++
        run("make", "-C", "build", jobs, cwd=sdl, env=env, stdout=subprocess.DEVNULL)
    shutil.copy(sdl / "build/libSDL2-2.0.so.0", out)
    shutil.copy(libs / "libpulse.so", out)      # SDL opens it by this name

    link = ("-L", libs, "-Wl,--allow-shlib-undefined")
    cc("-D_REENTRANT", "-isystem", include / "spa-0.2", "-isystem", include / "pipewire-0.3",
       "-o", out / "press-sound", PROBE, *link, "-lpipewire-0.3")
    cc("-DPRESS_CORE", "-shared", "-fPIC", "-I", press, "-o", out / "press_sound_libretro.so", PROBE)
    cc("-DPRESS_SDL", "-I", sdl / "include", "-I", sdl / "build/include-config-release/SDL2", "-I", sdl / "build/include/SDL2",
       "-I", sdl / "build/include", "-o", out / "press-sdl", PROBE, *link, "-L", sdl / "build", "-lSDL2-2.0")
    return out


def boot(name, image, check, out):
    lines = CASES[name]
    busy = "load" in lines
    folder = WORK / "press" / ("case-" + name)
    shutil.rmtree(folder, ignore_errors=True)
    shutil.copytree(check, folder)
    shutil.copytree(out, folder, dirs_exist_ok=True)
    shutil.copy(SYSTEM / "check-press.sh", folder / "check-audio.sh")   # what the image's init runs
    (folder / "arguments").write_text("")
    (folder / "cases").write_text("".join(f"{'-' if line in ('load', 'headset') else name} {line}\n" for line in lines))
    disk = folder.with_suffix(".tar")
    run("tar", "cf", disk, "--owner=0", "--group=0", "--mtime=@0", "-C", folder, ".")
    os.truncate(disk, (disk.stat().st_size + 511) // 512 * 512)
    try:
        # A second processor that never starts: QEMU's instruction clock does
        # not get this kernel going with only one.
        result = subprocess.run(
            ["qemu-system-aarch64", "-M", "virt", "-cpu", "cortex-a53", "-icount", "shift=0,sleep=off",
             "-smp", "2" if busy else "4", "-m", "1024", "-nographic", "-no-reboot", "-nic", "none",
             "-kernel", WORK / "Image", "-append", "console=ttyAMA0 quiet loglevel=3 panic=-1 root=/dev/vdb rw "
             "init=/init" + (" maxcpus=1" if busy else ""),
             "-drive", f"file={image},if=none,id=a,format=raw,snapshot=on", "-device", "virtio-blk-device,drive=a",
             "-drive", f"file={disk},if=none,id=b,format=raw,readonly=on", "-device", "virtio-blk-device,drive=b"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600)
        text = result.stdout.decode(errors="replace").replace("\r", "")
    except subprocess.TimeoutExpired as late:
        text = (late.stdout or b"").decode(errors="replace") + "\nTIMEOUT"
    shutil.rmtree(folder)
    disk.unlink()
    found = re.search(r"^CASE \S+: (\{.*\})$", text, re.M)
    if not found:
        raise SystemExit(f"{name} gave no result:\n{text}")
    held = re.search(r"(\d+) held up", text)
    return dict(json.loads(found[1]), held_up=int(held[1]) if held else None)


def main():
    words = sys.argv[1:]
    if any(word.startswith("-") for word in words):
        raise SystemExit(__doc__)
    names = [n for n in CASES if not words or any(word in n for word in words)]
    guest.INIT = guest.INIT.replace("sleep 170", "sleep 600")
    root = guest.fetch()
    out = build(root)
    image, check = guest.compose(root)
    failed = False
    print(f"{'case':16}{'press to speaker, ms':>28}{'quantum':>9}{'gaps':>6}{'dry ms':>8}{'held up':>9}{'least left ms':>15}")
    with ThreadPoolExecutor(max(1, (os.cpu_count() or 1))) as pool:
        for name, r in zip(names, pool.map(lambda n: boot(n, image, check, out), names)):
            p = r["press_to_speaker_ms"]
            held = "" if r["held_up"] is None else r["held_up"]
            print(f"{name:16}{p['median']:>10} ({p['min']} to {p['max']})".ljust(44) + f"{r['quantum'][1]:>9}{r['gaps']:>6}"
                  f"{r['card_xrun_ms']:>8}{held:>9}{r['least_left_ms']:>15}", flush=True)
            failed |= bool(r["missed"]) or name.startswith(MUST_HOLD) and bool(r["gaps"] or r["card_xrun_ms"])
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
