#!/usr/bin/env python3
"""Complete starts of a finished build with a press right after the menu, for the early first game (B42).

usage: check-first-press.py [--keep DIR] [--only NAME,...] QEMU KERNEL BUSYBOX BUILD STORAGE

Starts a signed build's own Linux, device tree, early archive, release folder and
SYSTEM from an emulated card on the h700-qemu.patch board, up to the menu, a game
and the menu again. The buttons are pressed by early-press.c. Nothing of the build
is changed: the check adds its files behind the early archive in the emulator's
memory, and binds a stand-in over /usr/bin/retroarch, because the board has no GPU.
The stand-in counts how often its game was played, so a lost save shows.

  menu     two starts without a press, the card's first and an ordinary one, which
           says when storage and the shell are there
  without  Recent and A as soon as the shell is there, which starts the game. Exit
           chord, the menu is on the same row, A plays on with the save, exit chord,
           power off
  soon     the same as soon as storage is there. If A comes before PID 1 has come to
           bird-first-game, bird-scope starts the game, otherwise the shell
  with     a start with the note that power off in a game leaves (Resume Game): the
           menu asks for the game itself, and bird-scope starts it before the shell
           is there. Then the same, by way of Recent
  cut      with that note, and power is lost in the early game. The next start has
           the menu, the game and the save from before
  tester   from the first frame, open Input Tester and hold B to leave it.
           This case uses the actual application and the standard menu layout
  early    Recent and A before storage is there: one game or none, and the menu works

One line PASS or FAIL for each. Exit status 1 if one failed. The clock counts
instructions of all four cores together, so times show order and not the handheld's.

QEMU has h700-qemu.patch. KERNEL and BUSYBOX are the arm64 ones that
update-writes.Dockerfile makes (vfat, exfat and an SD card), only to fill the card, which takes a few minutes.
BUILD is the signed folder of release.sh: boot, runtime, build.json. STORAGE is the
/storage of a new card (console-multilib/STORAGE of the build's volume). first-press-docker.sh
runs all of it in a container.
"""
import argparse
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zlib

ROOT = Path(__file__).resolve().parents[2]
MIB = 1 << 20
BOOT_AT, BOOT_SIZE, DATA_SIZE, CARD_SIZE = 16*MIB, 128*MIB, 1900*MIB, 2048*MIB
GAME, SAVED = "Press", 3
UP, A, B, LEAVE = "544", "305", "304", "314+315"    # Three times up from the top of Home is Recent.
SMALL = "-Os -ffreestanding -fno-builtin -fno-stack-protector -fno-asynchronous-unwind-tables -fno-pic -no-pie " \
        "-static -nostdlib -Wl,--build-id=none,-z,noexecstack,-e,_start,-s"

FILL = """#!/bin/busybox sh
/bin/busybox --install -s /bin
export PATH=/bin
mount -t devtmpfs dev /dev; mount -t proc proc /proc; mkdir -p /from /to
i=0; until [ -b /dev/mmcblk0p2 ] && [ -b /dev/mmcblk1 ]; do i=$((i+1)); [ $i -lt 100 ] || poweroff -f; usleep 100000; done
mount -t vfat -o ro /dev/mmcblk1 /from && mount -t exfat /dev/mmcblk0p2 /to && cp -r /from/. /to/ && umount /to && echo FILLED
sync; poweroff -f
"""

# Watches from SYSTEM, and presses what comes after the first two.
REPORT = r"""
B=/usr/bin/busybox D=/run/bird/check LOG=/run/bird/stock-root-supervisor.log
CASE=$($B cat $D/case)
: >$D/on
say() { read -r up _ </proc/uptime; echo "CHECK $up $*" >/dev/ttyS0; }
press() { read -r up _ </proc/uptime; $D/early-press /dev/input/event4 $((${up%.*} * 1000)) "$1" || say FAIL no press; }
# wait_for SECONDS COMMAND...
wait_for() {
	n=$(($1 * 10)); shift
	until "$@"; do n=$((n - 1)); [ $n -gt 0 ] || return 1; $B usleep 100000; done
}
# Four times back: early presses may have opened two levels, and the main page goes to its first row only on one more.
recent() { for key in BACK BACK BACK BACK RISE RISE RISE PLAY; do press $key; $B sleep 1; done; }
has() { $B grep -q "$1" "$2" 2>/dev/null; }
menu() { ! playing && $B pidof bird-launcher >/dev/null && [ -e /run/bird/bird-first-frame-ready ]; }
playing() { $B pidof retroarch game >/dev/null; }
over() { ! playing; }
logs() {
	for f in $LOG /run/bird/initramfs-launcher.log /run/bird/log/* /run/bird/first-game \
		/storage/bird-data/Bird/log/stock-root-content-latest.log /storage/bird-data/Bird/log/input-tester-latest.log; do
		[ ! -f "$f" ] || $B sed "s|^|LOG ${f##*/}: |" "$f" >/dev/ttyS0
	done
	$B dmesg | $B grep -E "early-press|bird-handoff|bird-init (onward=|step=storage_done|step=release_loader_done)|exFAT|EXT4-fs e" | $B sed 's/^/LOG kernel: /' >/dev/ttyS0
}
end() { say "$@"; logs; $B sync; say END; /usr/bin/systemctl poweroff; $B sleep 60; $B poweroff -f; exit; }

wait_for 90 has 'bird adopted persistent initramfs launcher\|bird accepted completed initramfs action' $LOG || end FAIL no shell took over
wait_for 60 [ -e /run/bird/application-contract-ready ] || end FAIL applications never ready
case $CASE in
tester)
    T=/storage/bird-data/Bird/log/input-tester-latest.log
    wait_for 15 has connected $T || end FAIL no tester connection
    # The tester ignores buttons held during its 400 ms opening guard.
    $B usleep 550000
    $D/early-press /dev/input/event4 1:1320 304 || end FAIL hold
    wait_for 15 has exit-b-hold $T || end FAIL no tester exit
    wait_for 15 has 'bird input tester result=0' $LOG || end FAIL no return
    wait_for 15 menu || end FAIL no menu after tester
    end OK ;;
menu) # The list of this card's games is made behind the menu. Recent shows nothing without it.
	wait_for 120 [ -s /storage/bird-data/Bird/state/library.catalog ] || end FAIL no list of games
	menu || end FAIL no menu; end OK ;;
arm) $B sleep 5; menu || end FAIL no menu; echo /storage/roms/GB/GAME.gb >/storage/bird-data/Bird/state/resume; end OK ;;
early)
	$B sleep 8
	if playing; then say an early press started the game
	else say an early press started nothing; recent; press PLAY; fi ;;
next) $B sleep 5; menu || end FAIL no menu after the cut; recent; press PLAY ;;
esac
wait_for 60 playing || end FAIL no game
if [ $CASE = cut ]; then $B sleep 2; playing || end FAIL the game went away; logs; say CUT; $B sleep 100000; fi
$B sleep 3
press LEAVE
wait_for 60 over || end FAIL the game stayed
wait_for 60 menu || end FAIL no menu after the game
$B sleep 4
[ $CASE != with ] || recent
press PLAY
wait_for 60 playing || end FAIL not on the same row
$B sleep 3
press LEAVE
wait_for 60 over || end FAIL the game stayed the second time
wait_for 60 menu || end FAIL no menu after the second game
$B sleep 4
[ $($B pidof bird-launcher | $B wc -w) = 1 ] || end FAIL more than one menu
end OK
""".replace("BACK", B).replace("RISE", UP).replace(
    "PLAY", A).replace("press LEAVE", f"press {LEAVE}").replace("/GAME.gb", f"/{GAME}.gb")


def run(*args, **more):
    return subprocess.run([str(a) for a in args], check=True, **more)


def put(path, body, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body if isinstance(body, bytes) else body.encode())
    path.chmod(mode)


def archive(tree):
    names = run("find", ".", "-mindepth", "1", "-print0", cwd=tree, capture_output=True).stdout
    return run("cpio", "-0o", "-H", "newc", "--quiet", "--owner=0:0", cwd=tree, input=names, stdout=subprocess.PIPE).stdout


def unpack(data):
    """The files of every gzip and plain cpio that follow each other in one early archive."""
    plain = b""
    while data:
        if data[:2] == b"\x1f\x8b":
            d = zlib.decompressobj(31)
            plain += d.decompress(data)
            plain += bytes(-len(plain) % 512)
            data = d.unused_data.lstrip(b"\0")
        elif data[:6] == b"070701":
            plain, data = plain+data, b""
        else:
            raise SystemExit("the early archive is neither gzip nor cpio")
    at, found = 0, {}
    while (at := plain.find(b"070701", at)) >= 0:
        head = [int(plain[at+6+8*i:at+14+8*i], 16) for i in range(13)]
        size, long = head[6], head[11]
        name = plain[at+110:at+110+long-1].decode()
        body = at+110+long+(-(110+long) % 4)
        found[name.lstrip("./")] = plain[body:body+size]
        at = body+size
    return found


def linux(packed):
    """The Image in a build's KERNEL, which QEMU starts itself: a zstd frame, or two halves (kernel/bird-boot/pair.py)."""
    if packed[:4] == b"\x28\xb5\x2f\xfd":
        return run("zstd", "-dc", input=packed, stdout=subprocess.PIPE).stdout
    pair = runpy.run_path(str(ROOT/"kernel/bird-boot/pair.py"))
    if not packed.startswith(pair["MARK"]):
        return packed
    need(pair["known"](packed), "KERNEL is not whole")
    size, cut, *sizes = struct.unpack_from("<4I", packed, 16)
    turn, body, parts = pair["TURN"], packed[64:], [b"", b""]
    turned = min(sizes)//turn*2*turn    # the two take turns so far, then come the first one's rest and the second's
    for at in range(0, turned, turn):
        parts[at//turn % 2] += body[at:at+turn]
    rest = turned+sizes[0]-len(parts[0])
    parts = parts[0]+body[turned:rest], parts[1]+body[rest:]
    with tempfile.TemporaryDirectory() as work:
        zstd = parts[0][:4] == b"\x28\xb5\x2f\xfd"
        unpack = (pair["frames"]() if zstd else pair["encoder"](ROOT/"kernel/work/composition/boot/brotli.tgz", Path(work)))[1]
        image = unpack(parts[0], cut)+unpack(parts[1], size-cut)
    need(len(image) == size, "KERNEL's halves are not a kernel")
    return runpy.run_path(str(ROOT/"kernel/bird-boot/branch.py"))["change"](image, -1)


def apart(early):
    """A build's early archive as (the archive, the kernel's late part behind it). Linux finds that part
    from the initrd's end (tools/kernel-split/split.py), so files added here must go before it."""
    at = early.rfind(b"BIRDLATE")
    while at >= 0:
        if at+64+int.from_bytes(early[at+8:at+16], "little") == len(early):
            return early[:at], early[at:]
        at = early.rfind(b"BIRDLATE", 0, at)
    return early, b""


def together(early, added):
    """The guest's initrd: the archive, the added files and then the late part, on its page."""
    archive_, late = apart(early)
    initrd = archive_+bytes(-len(archive_) % 512)+added
    if not late:
        return initrd
    return runpy.run_path(str(ROOT/"tools/kernel-split/split.py"))["join"](initrd, late)


class Bench:
    more = {}  # further files of the new card's data partition, by path

    def __init__(self, options, work):
        self.o, self.work = options, work
        self.release = json.loads((options.build/"build.json").read_bytes())["release"]
        boot = options.build/"boot"
        with (work/"Image").open("wb") as f:
            f.write(linux((boot/"KERNEL").read_bytes()))
        self.tree()
        line, = re.findall(r"^\s*APPEND (.*)$", (boot/"extlinux/extlinux.conf").read_text(), re.M)
        self.line = line+" rdinit=/check/begin console=ttyS0,115200"
        self.early = (boot/"bird-initramfs.cpio.gz").read_bytes()
        root = work/"added"
        self.check_files = {"game": "/usr/bin/retroarch", "report": "", "early-press": "", "case": ""}
        put(root/"check/report", REPORT)
        run("aarch64-linux-gnu-gcc", *SMALL.split(), ROOT/"tools/bench/early-press.c", "-o", root/"check/early-press")
        run("aarch64-linux-gnu-gcc", "-O2", "-static", ROOT/"tools/cloud/game-switch-guest.c", "-o", root/"check/game")
        run("aarch64-linux-gnu-gcc", "-O2", "-static", "-Wall", "-Werror", ROOT/"tools/cloud/press-begin.c", "-o", root/"check/begin")
        # The filled card is never started itself, so a second run with the same --keep takes it.
        if not (work/"card-new").exists():
            self.card()

    def tree(self):
        """The device tree, with what U-Boot adds and the board can't answer."""
        dtb = self.work/"board.dtb"
        shutil.copy(self.o.build/"boot/dtb.img", dtb)
        dtb.chmod(0o644)
        run("fdtput", "-t", "x", "-p", dtb, "/chosen", "rng-seed", *(f"{x:x}" for x in struct.unpack(">16I", bytes(range(1, 65)))))
        aliases = subprocess.run(["fdtget", dtb, "/aliases", "mmc0"], capture_output=True)
        if aliases.returncode:
            for n, at in enumerate(("4020000", "4022000", "4021000")):
                run("fdtput", "-t", "s", "-p", dtb, "/aliases", f"mmc{n}", f"/soc/mmc@{at}")
        # The chip's grade is a fuse the board doesn't have: allow the fast step to it.
        for node in run("fdtget", "-l", dtb, "/", capture_output=True, text=True).stdout.split():
            if node.startswith("opp-table"):
                for step in run("fdtget", "-l", dtb, "/"+node, capture_output=True, text=True).stdout.split():
                    if step == "opp-1512000000":
                        at = f"/{node}/{step}"
                        run("fdtput", "-t", "x", dtb, at, "opp-supported-hw", "ff")
                        volts = run("fdtget", "-t", "x", dtb, at, "opp-microvolt-speed1", capture_output=True, text=True).stdout.split()
                        run("fdtput", "-t", "x", dtb, at, "opp-microvolt-speed0", *volts)
        self.dtb = dtb

    def games(self, data):
        """More of them, for another check that starts from here."""

    def card(self):
        """A new card with the build, a game, its save and one line in Recent."""
        data, boot = self.work/"data", self.work/"boot"
        for folder in ("Bird/log", "Bird/state", f"Bird/runtime/{self.release}", "ROMS/GB", "ROMS/bios", "ROMS/Ports",
                       "ROMS/savestates", "ROMS/screenshots", "Saves", "States", "MEDIA/LISTEN", "MEDIA/READ", "MEDIA/WATCH"):
            (data/folder).mkdir(parents=True)
        put(data/"Bird/namespace-v1.tsv", "revision\tbird-canonical-namespace-v1\nstate\tcommitted\n")
        put(data/"Bird/layout", "bird-layout-v1-A\n")
        put(data/"Bird/state/save-profile", "bird-saves-v1\n")
        put(data/f"ROMS/GB/{GAME}.gb", bytes(32 << 10))
        self.games(data)
        put(data/"Bird/state/recent.txt", f"/storage/roms/GB/{GAME}.gb\n")
        put(data/f"count-{GAME}", f"{SAVED}\n")
        shutil.copytree(self.o.build/"runtime", data/f"Bird/runtime/{self.release}", dirs_exist_ok=True)
        run("cp", "--sparse=always", self.o.storage, data/"Bird/runtime/storage.ext4")
        for name, body in self.more.items():
            put(data/name, body)
        # As the updater leaves BIRD (image.py stage_signed).
        shutil.copytree(self.o.build/"boot", boot/"bird-releases"/self.release)
        shutil.copytree(self.o.build/"boot/extlinux", boot/"extlinux")
        (boot/"bird").mkdir()
        for name in ("mount-storage.sh", "SYSTEM"):
            put(boot/name, "")
        for name in ("json", "sig"):
            shutil.copy(self.o.build/f"build.{name}", data/f"Bird/runtime/{self.release}.build.{name}")
        self.fresh = self.work/"card-filling"
        with self.fresh.open("wb") as f:
            f.truncate(CARD_SIZE)
            f.seek(446)
            for at, size, kind in ((BOOT_AT, BOOT_SIZE, 0x0c), (BOOT_AT+BOOT_SIZE, DATA_SIZE, 0x07)):
                f.write(struct.pack("<BBHBBHII", 0, 0xfe, 0xffff, kind, 0xfe, 0xffff, at//512, size//512))
            f.seek(510)
            f.write(b"\x55\xaa")
        run("mkfs.vfat", "-F", "32", "-n", "BIRD", "--offset", BOOT_AT//512, self.fresh, BOOT_SIZE//1024, stdout=subprocess.DEVNULL)
        run("mcopy", "-s", "-i", f"{self.fresh}@@{BOOT_AT}", *sorted(boot.iterdir()), "::", env=dict(os.environ, MTOOLS_SKIP_CHECK="1"))
        part, disk = self.work/"part", self.work/"disk"
        with part.open("wb") as f:
            f.truncate(DATA_SIZE)
        run("mkfs.exfat", "-q", "-L", "BIRD-DATA", part, stdout=subprocess.DEVNULL)
        run("dd", f"if={part}", f"of={self.fresh}", "bs=1M", f"seek={(BOOT_AT+BOOT_SIZE)//MIB}", "conv=notrunc,sparse", "status=none")
        part.unlink()
        with disk.open("wb") as f:
            f.truncate(CARD_SIZE)  # QEMU's SD card needs a power of two.
        run("mkfs.vfat", "-F", "32", "-s", "8", disk, stdout=subprocess.DEVNULL)
        run("mcopy", "-s", "-i", disk, *sorted(data.iterdir()), "::", env=dict(os.environ, MTOOLS_SKIP_CHECK="1"))
        fill = self.work/"fill"
        for name in ("dev", "proc"):
            (fill/name).mkdir(parents=True)
        put(fill/"bin/busybox", self.o.busybox.read_bytes(), 0o755)
        put(fill/"init", FILL, 0o755)
        (self.work/"fill.cpio").write_bytes(archive(fill))
        text = run(str(self.o.fill_qemu), "-M", "virt", "-cpu", "cortex-a53", "-m", "1024", "-nographic", "-no-reboot", "-net", "none",
                   "-kernel", self.o.kernel, "-initrd", self.work/"fill.cpio", "-append", "console=ttyAMA0 quiet panic=-1",
                   *(x for n, image in enumerate((self.fresh, disk)) for x in (
                       "-device", "sdhci-pci", "-drive", f"if=none,id=card{n},format=raw,file={image}", "-device", f"sd-card,drive=card{n}")),
                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, timeout=3600).stdout.decode(errors="replace")
        if "FILLED" not in text:
            raise SystemExit("could not fill the data partition:\n"+text[-2000:])
        shutil.rmtree(data)
        shutil.rmtree(boot)
        disk.unlink()
        self.fresh.rename(self.work/"card-new")

    @staticmethod
    def said(console):
        """What the start said, without the line that hides the cursor."""
        text = console.read_text(errors="replace") if console.exists() else ""
        return text.replace("\r", "").replace("\x1b[?25l", "\n")

    def start(self, name, card, case, presses=(), limit=1500):
        """One start. Returns what it said, or stops where the case asks for a cut."""
        put(self.work/"added/check/files", "".join(
            f"/check/{file} {'/sysroot'+target if target else '-'}\n" for file, target in self.check_files.items()))
        put(self.work/"added/check/case", case+"\n")
        put(self.work/"added/check/presses", " ".join(str(x) for x in presses)+"\n" if presses else "")
        initrd, console = self.work/"initrd", self.work/f"{name}.console"
        initrd.write_bytes(together(self.early, archive(self.work/"added")))
        console.unlink(missing_ok=True)
        guest = subprocess.Popen([str(x) for x in (
            self.o.qemu, "-M", "h700", "-m", "2G", "-display", "none", "-monitor", "none", "-serial", f"file:{console}",
            "-icount", "shift=0,sleep=off", "-no-reboot", "-kernel", self.work/"Image", "-initrd", initrd, "-dtb", self.dtb,
            "-append", self.line + (" printk.devkmsg=on" if case == "tester" else ""), "-drive", f"if=sd,index=0,format=raw,file={card}")],
            env={**os.environ, "H700_PANEL": "/dev/null"}, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        until, text, ended = time.monotonic()+limit, "", 0
        try:
            while guest.poll() is None and time.monotonic() < until:
                time.sleep(0.2)
                text = self.said(console)
                if re.search(r"^CHECK \S+ CUT$", text, re.M):
                    break
                if re.search(r"^CHECK \S+ END$", text, re.M):
                    ended = ended or time.monotonic()
                    if time.monotonic() > ended+120:
                        break
        finally:
            guest.kill()
            guest.wait()
        return self.said(console)

    def copy(self, source, name):
        card = self.work/f"card-{name}"
        run("cp", "--sparse=always", self.work/f"card-{source}", card)
        return card


def need(condition, what):
    if not condition:
        raise AssertionError(what)


def number(pattern, text, what):
    found = re.search(pattern, text, re.M)
    need(found, f"no {what}")
    return float(found[1])


def played(text):
    """The counts with which the game started, one for each time."""
    return [int(n) for n in re.findall(rf"^GUEST +\d+ game {GAME} played=(\d+)", text, re.M)]


def fine(text, end="END"):
    """What every start has to show."""
    bad = re.search(r"^(CHECK \S+ FAIL.*|CHECK FAIL.*|GUEST +\d+ FAIL.*|.*Kernel panic.*)$", text, re.M)
    need(not bad, bad and bad[1])
    need(re.search(rf"^CHECK \S+ {end}$", text, re.M), f"the start never said {end}")


def early_game(text, there):
    """Who started the first game, and when. THERE says whether bird-scope has to, None that either may."""
    # The supervisor log (second launch) can precede the early menu log.
    # With a press we want the first A even if bird-scope wins the race.
    if there:
        asked = number(r"^LOG initramfs-launcher\.log: launch_request boot_ms=(\d+) ", text, "first menu request")
    else:
        asked = number(rf"early-press code={re.escape(A)} at_us=(\d+)", text, "press of A")/1e3
    ran = number(rf"^GUEST +(\d+) game {GAME} ", text, "start of a game")
    need(asked <= ran, f"first action at {asked} ms after the game at {ran} ms")
    owner = re.search(r"bird first game owner=(\d+) began=([\d.]+) joined uptime=([\d.]+)", text)
    if there or there is None and owner:
        need(owner, "the shell started the game, so the note did not work or the early game left it alone")
        took, joined = float(owner[2])*1e3, float(owner[3])*1e3
        # /proc/uptime truncates the owner's time to 10 ms.
        need(asked < took + 10, f"first action at {asked} ms after the owner at {took} ms")
        action = "asked for" if there else "A"
        return f"{action} at {asked:.0f}, bird-scope took the game at {took:.0f}, the shell joined at {joined:.0f}, the game ran at {ran:.0f} ms"
    need(not owner, "an early game, though the menu asked for none before the shell was there")
    return f"A at {asked:.0f}, the shell started the game, which ran at {ran:.0f} ms"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--keep", type=Path, metavar="DIR", help="work there, and leave the cards and consoles")
    parser.add_argument("--only", default="without,soon,with,cut,early,tester")
    parser.add_argument("--fill-qemu", default="qemu-system-aarch64", help="a QEMU with the virt machine, if QEMU has none")
    for name in ("qemu", "kernel", "busybox", "build", "storage"):
        parser.add_argument(name, type=lambda x: Path(x).resolve())
    options = parser.parse_args()
    wanted, failed = options.only.split(","), []
    unknown = set(wanted) - {"menu", "without", "soon", "with", "cut", "early", "tester"}
    if unknown:
        parser.error(f"unknown first-press cases: {sorted(unknown)}")

    def case(name, check):
        try:
            print(f"PASS {name}: {check()}", flush=True)
            return True
        except AssertionError as problem:
            failed.append(name)
            print(f"FAIL {name}: {problem}", flush=True)
            for console in sorted(work.glob(f"{name}*.console")):
                print(f"--- the end of {console.name}", *console.read_text(errors="replace").splitlines()[-40:], sep="\n", flush=True)

    with tempfile.TemporaryDirectory(prefix="first-press-") as temp:
        work = options.keep.resolve() if options.keep else Path(temp)
        work.mkdir(exist_ok=True)
        shutil.rmtree(work/"added", ignore_errors=True)
        bench = Bench(options, work)
        when = {}

        def menu():
            fine(bench.start("menu-first", bench.copy("new", "without"), "menu"))
            text = bench.start("menu", bench.copy("without", "with"), "arm")
            fine(text)
            need(not played(text), "a game started by itself")
            when["storage"] = number(r"storage_ready boot_ms=(\d+)", text, "storage_ready in the menu's log")
            when["shell"] = number(r"bird adopted persistent initramfs launcher pid=\d+ uptime=([\d.]+)", text, "take-over by the shell")*1e3
            return f"storage at {when['storage']:.0f}, the shell took over at {when['shell']:.0f} ms"

        def press(at):
            return at, UP, at+30, UP, at+60, UP, at+90, A, at+130, A

        def whole(name, there):
            if there is None:
                bench.copy("without", name)
            text = bench.start(name, work/f"card-{name}", name,
                               () if there else press(int(when["storage" if there is None else "shell"])+10))
            fine(text)
            found = early_game(text, there)
            need(played(text) == [SAVED, SAVED+1], f"the game started with the saves {played(text)}, not {[SAVED, SAVED+1]}")
            return found+", back on the same row, save kept"

        def cut():
            card = bench.copy("with", "cut")
            text = bench.start("cut", card, "cut")
            fine(text, "CUT")
            early_game(text, True)
            text = bench.start("cut-next", card, "next")
            fine(text)
            need(played(text) == [SAVED, SAVED+1], f"after the cut the game started with the saves {played(text)}, not {[SAVED, SAVED+1]}")
            return "the next start has the menu, the game and the save from before"

        def early():
            text = bench.start("early", bench.copy("without", "early"), "early", press(max(1, int(when["storage"])-100)))
            fine(text)
            need(played(text) == [SAVED, SAVED+1], f"the game started with the saves {played(text)}, not {[SAVED, SAVED+1]}")
            return re.search(r"^CHECK \S+ (an early press .*)$", text, re.M)[1]+", and the menu and the game work"

        def tester():
            # Settings, Controls, Input Tester. Queue the choice before the
            # application service starts, then exercise the real hold-to-exit.
            keys = [UP, UP, A] + ["545"] * 5 + [A] + ["545"] * 3 + [A]
            events = ["frame"] + [v for key in keys for v in ("1:3", key)]
            text = bench.start("tester", bench.copy("without", "tester"), "tester", events)
            fine(text)
            pressed = re.findall(r"early-press code=(\d+) at_us=(\d+)", text)
            need([key for key, _ in pressed] == keys + [B], "missing or duplicate press")
            need(text.count("bird accepted completed initramfs action=15 ") == 1, "lost or repeated menu request")
            need(text.count("bird input tester start uptime=") == 1, "Input Tester must start once")
            need(text.count("phase\texit-b-hold") == 1, "Input Tester must exit once")
            requested = number(r"exit reason=menu-manage-controls-tester boot_ms=(\d+)", text, "request for Input Tester")
            start = number(r"bird input tester start uptime=([\d.]+)", text, "opening Input Tester") * 1000
            # The launcher reports whole milliseconds. The shell reads
            # /proc/uptime, which truncates to ten milliseconds.
            need(int(pressed[-2][1]) / 1000 < requested + 1 and requested < start + 10,
                 "Input Tester started out of order")
            back = number(r"^LOG stock-root-supervisor\.log: first_frame boot_ms=(\d+) input_ready=1 ",
                          text, "interactive menu after the tester")
            need(back > int(pressed[-1][1]) / 1000, "menu before the exit press")
            return f"last A at {int(pressed[-2][1])/1000:.1f}, request at {requested:.0f}, started at {start:.0f} ms, back on hold"

        if case("menu", menu):
            # First what needs the cards untouched.
            for name, check in (("tester", tester), ("cut", cut), ("early", early), ("soon", lambda: whole("soon", None)), ("without", lambda: whole("without", False)),
                                ("with", lambda: whole("with", True))):
                if name in wanted:
                    case(name, check)
    print("FAIL" if failed else "PASS")
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
