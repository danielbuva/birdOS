#!/usr/bin/env python3
"""Add real packages on an emulated ARM64 machine, open them, press buttons and take pictures.

usage: run-apps-guest.py IMAGE ROOT SYSTEM PACKAGES KEY.pub OUT [ID[/KEYS]...]

PACKAGES is what tools/apps/release.sh wrote, KEY.pub the public half of its
key. OUT gets ID-N.png for each picture and ID.log. Each app has a machine of
its own: it is copied onto the card, added in the store with A, opened from
there with A, used, and left. What check-apps-guest.py says about IMAGE, ROOT
and the machine holds here too, and it lends its parts.

SYSTEM stands for birdOS's libraries: arm64 packages of Ubuntu 24.04
unpacked over each other (README.md). So a package that runs here needs
nothing that birdOS lacks only as far as its SYSTEM holds the same libraries,
which this can't say. Kerf, LittleGPTracker, SunVox and Brattoi get an X
server in place of bird-kiosk and a silent sound device.

The word store/KEYS opens the store with everything in PACKAGES offered over the network, and
only presses KEYS: a new owner's way through it.

KEYS, one letter each: u d l r a b x y  L R (shoulders)  s select  t start
m menu  1 to 9 that many seconds  P picture  E ends it as Menu + Start does.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import http.server
import importlib.util
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("guest", HERE/"check-apps-guest.py")
G = importlib.util.module_from_spec(spec)
spec.loader.exec_module(G)
W, H = 720, 480
# The line for this pad in ROCKNIX's list, which birdOS carries.
PAD_LINE = ("1900f6a24b480000df14000000010000,H700 Gamepad,platform:Linux,x:b3,a:b1,b:b0,y:b2,back:b8,guide:b10,start:b9,"
            "dpleft:b15,dpdown:b14,dpright:b16,dpup:b13,leftshoulder:b4,lefttrigger:b6,rightshoulder:b5,righttrigger:b7,"
            "leftstick:b11,rightstick:b12,leftx:a0,lefty:a1,rightx:a2,righty:a3,\n")

# What to press in each, and whether it must close by itself with B.
PLANS = {
    "backup": "9PaP5Pbbbbb", "battery": "4PdPrP3bb", "brattoi": "9PdPaa9PE", "calculator": "4P" + "rau" "ada" "P" "bb",
    "clock": "4PrPRPaP2bbb", "cloud": "9PaP5Pbbbbb", "file-transfer": "5PaP4Pbbb", "files": "4PaPxPbbyPbbb",
    "games": "5PaP3Pbbb", "kerf": "9Pa3PLPtPbRPE", "lgpt": "9PdaPrPa3PddP3E", "moonlight": "5PaP4Pbbb",
    "patches": "4PaP3Pbbb", "photos": "6PaP3PrPbbb", "picture": "4PdPaPbbb", "playtime": "4PRPRPRPbb", "radio": "5PdPaP3Pbbb",
    "remote-access": "9PaP5Pbbbb", "romm": "9PaP5Pbbbbb", "scraper": "5PaP4Pbbb", "screen": "4PdrPdrrPbbb",
    "shortcuts": "4PdaPbPbbb", "sunvox": "9Pa9PbPdtPE", "syncthing": "4PaP4Pbbb", "tailscale": "4PaP4Pbbb",
    "terminal": "4PaPrraPt2PbbbE", "warbler-deck": "5PaP3PdaPbbb",
    "achievements": "4PaP3Pbbb", "browser": "9PaPE",
}

MENU = r"""#!/bin/bash
read -r line </proc/cmdline
plan=${line##*plan=} plan=${plan%% *} n=0
[ ! -r /run/menus ] || read -r n </run/menus
echo $((n + 1)) >/run/menus
: >/run/bird/bird-first-frame-ready
exec >/dev/console 2>&1
if [ $n -gt 0 ]; then
    sed 's/^/GUEST says /' /var/log/exec.log 2>/dev/null | tail -30
    grep -h "Bird" /storage/bird-data/Bird/log/stock-root-supervisor.log 2>/dev/null | tail -12 | sed "s/^/GUEST log /"
    echo "GUEST menu again"; sleep 1; exit 11
fi
echo "GUEST menu $plan"
echo store >/run/bird/bird-launch-request
mkdir -p /storage/shots /var/run/0-runtime-dir /var/log
(
    until pidof bird-store >/dev/null; do usleep 50000; done
    sleep 2
    press() { echo "$1" >/run/pad; usleep 900000; }
    if grep -q "package=[a-z]" /proc/cmdline; then
    press a; usleep 500000
    old=$(cat /storage/bird-data/Bird/apps/installed.tsv 2>/dev/null | md5sum)
    press a
    t=0; while [ "$(cat /storage/bird-data/Bird/apps/installed.tsv 2>/dev/null | md5sum)" = "$old" ] && [ $((t++)) -lt 600 ]; do usleep 100000; done
    sed 's/^/GUEST list /' /storage/bird-data/Bird/apps/installed.tsv
    sleep 1; press a
    t=0; while [ ! -s /run/bird/content-session.pid ] && [ $((t++)) -lt 200 ]; do usleep 100000; done
    [ ! -s /run/bird/content-session.pid ] || echo "GUEST open $(sed -n 's/^unit=//p' /run/bird/content-session.pid)"
    fi
    i=0 shot=0 left=
    while [ $i -lt ${#plan} ]; do
        key=${plan:i:1} i=$((i + 1))
        case $key in
        [1-9]) sleep $key ;;
        P)  shot=$((shot + 1)) screen=/dev/fb0
            [ ! -s /run/x/Xvfb_screen0 ] || screen=/run/x/Xvfb_screen0
            cp $screen /storage/shots/$shot ;;
        E)  unit=$(sed -n 's/^unit=//p' /run/bird/content-session.pid) id=$(sed -n 's/^invocation_id=//p' /run/bird/content-session.pid)
            echo "GUEST exit $(bird-scope stop $unit $id 2>&1)" ;;
        *)  echo $key >/run/pad; usleep 800000 ;;
        esac
        if [ -z "$left" ] && [ "$(cat /run/menus)" -gt 1 ]; then left=1; echo "GUEST left after ${plan:0:i}"; fi
    done
    sleep 1
    [ "$(cat /run/menus)" -gt 1 ] || { echo "GUEST STAYS OPEN"; sed 's/^/GUEST says /' /var/log/exec.log | tail -30; ps | grep -v '\['; poweroff -f; }
) &
exit 23
"""

KIOSK = r"""#!/bin/bash
# In place of bird-kiosk: its lock and its socket's place in time, and an X server for the picture.
mkdir -p /run/x /tmp/.X11-unix
Xvfb :0 -screen 0 720x480x24 -fbdir /run/x -nolisten tcp -ac >/run/x.log 2>&1 &
x=$!
trap 'kill $x; rm -rf /run/x; exit 0' TERM
until [ -S /tmp/.X11-unix/X0 ]; do kill -0 $x || { sed 's/^/GUEST X says /' /run/x.log >/dev/console; exit 1; }; usleep 100000; done
echo ready >/run/bird/kiosk.tmp; mv /run/bird/kiosk.tmp /run/bird/kiosk-ready
wait
"""


def png(raw, out):
    """fb0 as it is, or Xvfb's xwd file."""
    data = raw.read_bytes()
    if len(data) != W*H*4:
        head = struct.unpack(">I", data[:4])[0]
        colours = struct.unpack(">I", data[76:80])[0]
        data = data[head + 12*colours:][:W*H*4]
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr0", "-s", f"{W}x{H}",
                    "-i", "-", "-pix_fmt", "rgb24", out], input=data, check=True)


def card(folder):
    """What a person's games drive may hold. All of it made here."""
    def film(path, *options):
        path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *options, path], check=True)
    photos = folder/"MEDIA/PHOTOS"
    photos.mkdir(parents=True)
    for name in ("halcyon", "skylark", "turnstone", "owlet", "gannet", "nightingale", "roadrunner", "finch"):
        shutil.copy(G.HERE_LOOKS/f"{name}.jpg", photos)
    for i, name in enumerate(("Morning", "Afternoon", "Evening")):
        film(folder/f"MEDIA/LISTEN/Test Tones/{i+1} {name}.mp3", "-f", "lavfi", "-i", f"sine=f={220*(i+2)}:d=40",
             "-metadata", f"title={name}", "-metadata", "artist=birdOS", "-metadata", "album=Test Tones", "-b:a", "64k")
    for name in ("GBC/Little Garden.gbc", "GBA/Paper Boat.gba", "NES/Moon Post.nes"):
        (folder/"ROMS"/name).parent.mkdir(parents=True, exist_ok=True)
        (folder/"ROMS"/name).write_bytes(os.urandom(40000))
    (folder/"Saves/GBC").mkdir(parents=True)
    (folder/"Saves/GBC/Little Garden.srm").write_bytes(os.urandom(8192))
    state = folder/"Bird/state"
    state.mkdir(parents=True)
    (state/"recent.txt").write_text("")
    (folder/"Bird/library").mkdir()
    (folder/"Bird/library/patches.tsv").write_text(
        "ROMS/GBC\tLittle Garden (French).ips\tmade\tLittle Garden (French).gbc\tMade from Little Garden.gbc\n"
        "ROMS/NES\tMoon Post (Hard).bps\trefused\t\tThis patch is for another version of the game\n")
    # Four weeks of evenings, as the menu writes them (launcher/bird-playlog.h).
    log, now = "", 1798137000  # 2026-12-24 18:30
    for day in range(28, 0, -1):
        name, minutes = (("GBC/Little Garden.gbc", 45), ("GBA/Paper Boat.gba", 70), ("NES/Moon Post.nes", 20))[day % 3]
        start, seconds = now - day*86400, 60*(minutes + 7*day % 30)
        boot = f"{day:08x}"
        log += f"\ng {boot} 60 {start} /storage/roms/{name}\n\ne {boot} {60 + seconds} {start + seconds} 0\n"
    (state/"play-log").write_text(log)


def build(work, root, system, key, packages, port=1):
    G.HERE_LOOKS = G.ROOT/"site/looks"
    G.PHONE = G.PHONE.replace("10.0.2.15 open", "10.0.2.15 locked")
    G.MENU = MENU
    G.PAD = (G.PAD.replace("{ 'u', BTN_DPAD_UP }", "{ 'l', BTN_DPAD_LEFT }, { 'r', BTN_DPAD_RIGHT }, { 'L', BTN_TL }, "
                           "{ 'R', BTN_TR }, { 's', BTN_SELECT }, { 't', BTN_START }, { 'm', BTN_MODE }, { 'u', BTN_DPAD_UP }")
             # SDL finds the letters by these numbers, and takes only a pad with sticks for a pad.
             .replace("{ 25, 1, 1, 1 }", "{ 25, 0x484b, 0x14df, 0x100 }")
             .replace("if (ioctl(fd, UI_DEV_SETUP", """for (int key = BTN_TL2; key <= BTN_THUMBR; key++)
        ioctl(fd, UI_SET_KEYBIT, key);
    ioctl(fd, UI_SET_EVBIT, EV_ABS);
    for (int axis = ABS_X; axis <= ABS_RY; axis++) {
        struct uinput_abs_setup a = { .code = axis, .absinfo = { .minimum = -32768, .maximum = 32767 } };
        if (axis != ABS_Z)
            ioctl(fd, UI_ABS_SETUP, &a);
    }
    if (ioctl(fd, UI_DEV_SETUP"""))
    G.INIT = G.INIT.replace("mkfifo /run/pad;", """mkdir -p /big /var/run/0-runtime-dir; mount -t squashfs /dev/vdc /big || echo "GUEST no system"
cp -r /big/card/. /storage/bird-data/
for a in $(cat /proc/cmdline); do case $a in package=?*) cp "/big/packages/${a#*=}" /storage/bird-data/ || echo "GUEST no package" ;; esac; done
ln -s /big/usr/share/X11 /usr/share/X11
mkdir -p /var/log /storage/.config/system/configs
date -s "2026-12-24 18:30" >/dev/null
cp /usr/config/system/configs/system.cfg /storage/.config/system/configs/
mkdir -p /storage/.config/SDL-GameControllerDB
cp /usr/config/gamecontrollerdb.txt /storage/.config/SDL-GameControllerDB/
mkfifo /run/pad;""")
    # The profile names the kiosk's socket; here the display is the X server's.
    tools = work/"tools"
    shutil.copytree(G.ROOT/"tools/system", tools, ignore=shutil.ignore_patterns("*.py"))
    run = (tools/"bird-run.h").read_text()
    changed = (run.replace('"SDL_VIDEODRIVER=wayland", "SDL_AUDIODRIVER=pulseaudio"',
                           '"SDL_VIDEODRIVER=x11", "DISPLAY=:0", "SDL_AUDIODRIVER=dummy", "SDL_RENDER_DRIVER=software"')
               .replace("if (ready)\n            return true;", "return true;"))
    assert changed.count("DISPLAY=:0") == 1
    (tools/"bird-run.h").write_text(changed)
    launcher = G.ROOT/"launcher"

    class Here(type(G.ROOT)):  # tools/system comes from the copy, all else from the checkout
        def __truediv__(self, more):
            more = str(more)
            return Path(tools)/more[len("tools/system"):].lstrip("/") if more.startswith("tools/system") else Path(str(self))/more
    G.ROOT = Here(G.ROOT)
    (work/"launcher").symlink_to(launcher)
    G.build(work, root, port)
    out = work/"root"
    (out/"flash/bird-releases/v1/update/apps.pubs").write_bytes(key.read_bytes())
    for old in (out/"seed").iterdir():
        old.unlink()
    for name, text in (("flash/bird/bird-kiosk", KIOSK),):
        (out/name).write_text(text)
        (out/name).chmod(0o755)
    for name in "ps head date sort uniq find mv ln touch stat basename dirname killall tee awk seq env id uname hostname ping ip base64 chmod du".split():
        if not (out/"usr/bin"/name).exists():
            (out/"usr/bin"/name).symlink_to("busybox")
    (out/"usr/share").mkdir(exist_ok=True)
    (out/"usr/config/system/configs").mkdir(parents=True)
    (out/"usr/config/gamecontrollerdb.txt").write_text(PAD_LINE)
    (out/"usr/config/system/configs/system.cfg").write_text("global.smooth=0\nglobal.ratio=auto\n")
    libraries = system/"usr/lib/aarch64-linux-gnu"
    for lib in libraries.iterdir():
        to = out/"usr/lib/aarch64-linux-gnu"/lib.name
        if not to.exists():
            to.symlink_to(f"/big/usr/lib/aarch64-linux-gnu/{lib.name}")
    (out/"usr/lib/python3.12").symlink_to("/big/usr/lib/python3.12")
    for name, to in (("python3", "python3.12"), ("Xvfb", "Xvfb"), ("xkbcomp", "xkbcomp"), ("mpv", "mpv")):
        (out/"usr/bin"/name).symlink_to(f"/big/usr/bin/{to}")
    initrd = work/"initrd"
    initrd.unlink()
    subprocess.run("find . -print0 | cpio -0 -o -H newc --quiet --owner=0:0 >" + str(initrd), shell=True, cwd=out, check=True)
    card(work/"card")
    (work/"packages").mkdir()
    for package in packages:
        os.link(package, work/"packages"/package.name) if package.stat().st_dev == work.stat().st_dev else shutil.copy(package, work/"packages")
    subprocess.run(["mksquashfs", system.resolve()/"usr", work/"card", work/"packages", work/"big.sqsh", "-quiet", "-no-progress", "-comp", "lz4",
                    "-no-xattrs", "-e", "usr/lib/python3.12/sitecustomize.py", "share/doc", "share/icons", "share/fonts"], check=True, stdout=subprocess.DEVNULL)
    return initrd


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("image", "root", "system", "packages", "key", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("ids", nargs="*")
    parser.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    parser.add_argument("--card", type=int, help="its size in MiB")
    parser.add_argument("--more", default="", help="words for the kernel's command line, such as offline")
    options = parser.parse_args()
    packages = {re.sub(r"-\d+$", "", p.stem): p for p in sorted(options.packages.glob("*.birdapp"))}
    options.out.mkdir(parents=True, exist_ok=True)
    failed = 0
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), G.Server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        G.Server.folder = work/"web"
        G.Server.folder.mkdir()
        for package in packages.values():
            shutil.copy(package, G.Server.folder)
        G.A.catalogue(G.Server.folder, f"http://10.0.2.2:{server.server_port}", G.Server.folder/"apps.tsv")
        initrd = build(work, options.root.resolve(), options.system.resolve(), options.key, packages.values(), server.server_port)

        started = []

        def one(word):
            name, _, keys = word.partition("/")
            keys = keys or PLANS[name]
            package = packages.get(name)
            machine = f"{name}-{len(started)}"
            started.append(word)
            m = G.Machine(work, machine, options.image.resolve(), initrd,
                          size=options.card or max(256, 3*package.stat().st_size // G.MIB + 128 if package else 0))
            m.storage.unlink()
            with m.storage.open("wb") as f:
                f.truncate(96*G.MIB)
            subprocess.run(["mkfs.ext4", "-qF", m.storage], check=True)
            m.drives = [(work/"big.sqsh", "system")]
            m.limit = 240
            try:
                m.boot(keys, f"package={package.name if package else ''} {options.more}")
            finally:
                shutil.copy(m.folder/"log", options.out/f"{name}.log")
                for shot in range(1, keys.count("P") + 1):
                    raw = m.folder/"shot"
                    raw.unlink(missing_ok=True)
                    subprocess.run(["debugfs", "-R", f"dump /shots/{shot} {raw}", m.storage], capture_output=True)
                    if raw.exists() and raw.stat().st_size >= W*H*4:
                        png(raw, options.out/f"{name}-{shot}.png")
                shutil.rmtree(m.folder)
            m.need(package is None or not any("STAYS OPEN" in x for x in m.said), "it stays open")
            if not package:
                return "-"
            m.need(any(f"\t{name}\t" in x for x in m.said if x.startswith("GUEST list app")), "it was not added")
            m.need(any(x.startswith("GUEST open") for x in m.said), "it never opened")
            left = [x for x in m.said if "GUEST left after" in x]
            return left[0].split()[-1] if left else "?"
        with ThreadPoolExecutor(options.jobs) as pool:
            jobs = [(w, pool.submit(one, w)) for w in (options.ids or [i for i in packages if i in PLANS])]
            for word, job in jobs:
                try:
                    print(f"ok {word.split('/')[0]}, left after {job.result()}", flush=True)
                except AssertionError as error:
                    failed = 1
                    print(f"FAIL {error}", flush=True)
    sys.exit(failed)


if __name__ == "__main__":
    main()
