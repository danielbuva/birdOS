#!/usr/bin/env python3
"""Run the shipped AArch64 bird-rescue on a real FAT32 + exFAT card in QEMU.

usage: check-rescue-guest.py KERNEL BUSYBOX [MODULE.ko ...]

KERNEL is an uncompressed or gzip AArch64 Image with an SD host, vfat, exfat,
evdev, uinput and gpio-sim; pass whatever it builds as modules, in load order.
BUSYBOX is a static AArch64 one. Also needs qemu-system-aarch64,
aarch64-linux-gnu-gcc, clang, lld, dosfstools, exfatprogs and cpio. No root,
Docker, card or real key. The guest checks the kernel paths a host test can't:
mounts, FAT and exFAT writes, power cuts, buttons and the frame.
Optional QEMU_GUEST_LOG_DIR records serial/stderr and timing per boot;
QEMU_GUEST_TIMEOUT sets the per-boot timeout in seconds (default 600).
ONLY=REGEX runs the cases with such a name, for example ONLY=screens.
"""
from concurrent.futures import ThreadPoolExecutor
import gzip
import importlib
import os
from pathlib import Path
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile

from guest_diagnostics import capture, guest_jobs

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/"kernel/rocknix/tests"), str(ROOT/"kernel/rocknix/provision")]
import offline as u
import rescue

put = importlib.import_module("test-offline").put
fixture = importlib.import_module("test-offline").fixture
MIB = 1 << 20
FAT_AT, FAT_SIZE, DATA_SIZE = 16*MIB, 128*MIB, 480*MIB
CARD_SIZE = 1024*MIB  # QEMU's SD card needs a power of two.
MEMORY = 1024  # MiB
LOG = "Bird/log/rescue.txt"  # What the rescue tool did, on BIRD-DATA.

INIT = r"""#!/bin/busybox sh
b=/bin/busybox
$b --install -s /bin
export PATH=/bin
mount -t devtmpfs dev /dev; mount -t proc proc /proc; mkdir -p /run /mnt/f /mnt/d
mount -t tmpfs run /run; mkdir -p /run/bird
for m in /modules/*; do [ ! -e "$m" ] || insmod "$m" || echo "GUEST insmod $m"; done
named() { [ -b /dev/mmcblk0p2 ] || { [ -b /dev/vda2 ] && for n in "" 1 2; do mv /dev/vda$n /dev/mmcblk0${n:+p$n}; done; }; }
i=0; until named; do i=$((i+1)); [ $i -lt 100 ] || { echo "GUEST no card"; poweroff -f; }; usleep 100000; done
stage= at=
for a in $(cat /proc/cmdline); do case $a in stage=*) stage=${a#*=};; at=*) at=${a#*=};; esac; done
: >/dev/fb0
. /list.sh
case $stage in
prepare)
	both rw
	cp -r /tree/boot/. /mnt/f/; cp -r /tree/data/. /mnt/d/
	truncate -s 268435456 /mnt/d/Bird/runtime/storage.ext4
	# A full card: the 64 MB held back for saves (bird-room.h), and 1 MB left beside a person's files.
	room=/mnt/d/Bird/room-for-saves
	[ ! -e $room ] || { truncate -s 67108864 $room; set -- $(stat -f -c "%a %S" /mnt/d)
		truncate -s $(($1*$2 - 1048576)) /mnt/d/fills-the-card; echo "FULL $(stat -f -c %a /mnt/d) of $2"; }
	umount /mnt/f; umount /mnt/d; echo PREPARED ;;
repair|A|B|bring|cut|first)
	# As the early system does it: BIRD read-only at /flash, L2+R2 held, then
	# the real card mode script. Only the USB gadget is stood in for, by plain
	# files, because QEMU has no device controller.
	mkdir -p /flash /run/udc/fake /run/cfg/usb_gadget/birdcard/functions/mass_storage.0/lun.0
	mount -t vfat -o ro,noatime /dev/mmcblk0p1 /flash || echo "GUEST flash"
	echo configured >/run/udc/fake/state
	# A screen with this ID. Pin 134 floats, so the pull-up reads high, as the
	# revised screen's does. gpio-sim stands in for the real pin controller.
	case $at in screen=*)
		mkdir -p /sys/bus/spi/devices/spi0.0 /run/sim
		echo ${at#*=} >/sys/bus/spi/devices/spi0.0/panel_id
		mount -t configfs configfs /run/sim && mkdir -p /run/sim/gpio-sim/pins/bank0 &&
		echo 288 >/run/sim/gpio-sim/pins/bank0/num_lines && echo 300b000.pinctrl >/run/sim/gpio-sim/pins/bank0/label &&
		echo 1 >/run/sim/gpio-sim/pins/live || echo "GUEST no pins" ;;
	esac
	lun=/run/cfg/usb_gadget/birdcard/functions/mass_storage.0/lun.0/file
	keys=-; case $stage in A|B) keys=$stage ;; bring) keys=A ;; esac
	/press "$keys" & usleep 500000
	# On the device the gamepad is always event4. Here it is the last one made.
	for pad in /dev/input/event*; do :; done
	[ "$pad" = /dev/input/event4 ] || ln -sf "$pad" /dev/input/event4
	# The computer ejects, except for "B": that one only looks and unplugs. A
	# card handed back after a failed repair is unplugged too.
	(
		until [ -s $lun ]; do usleep 100000; done; sleep 2
		[ $stage = B ] && { echo not attached >/run/udc/fake/state; exit; }
		# The person copies the update file that the screen asks for.
		[ $stage != bring ] || { mount -t exfat /dev/mmcblk0p2 /mnt/d && mv /mnt/d/download /mnt/d/v1.birdupdate &&
			umount /mnt/d || echo "GUEST bring"; }
		: >$lun
		until [ -s $lun ]; do usleep 100000; done; sleep 2
		echo not attached >/run/udc/fake/state
	) &
	export BIRD_CARD_BUSYBOX=/early-busybox BIRD_CARD_CONFIGFS=/run/cfg BIRD_CARD_UDC_ROOT=/run/udc
	export BIRD_CARD_KEYS=/card-keys BIRD_CARD_FATCHECK=/bin/true
	if [ $stage = first ]; then
		/bird-card-mode.sh grow
		grep -q "/flash vfat ro" /proc/mounts || echo "GUEST flash stayed writable"
		umount /flash; dmesg | grep card-mode; echo GOES ON; . /list.sh; list; poweroff -f
	fi
	if [ $stage != cut ]; then exec /bird-card-mode.sh check; fi
	# Stop as soon as one file appears (+path) or goes away (-path).
	/bird-card-mode.sh check & tool=$! w=/run/bird/rescue-${at#?}
	# Looking inside a mount would block its unmount, so wait for the last one.
	# The offer to go back mounts both read-only first. The repair writes.
	until grep -q "rescue-bird vfat rw" /proc/mounts; do
		grep -q "State:.[SRDT]" /proc/$tool/status || { echo "GUEST missed $at"; poweroff -f; }
	done
	/cut "${at%"${at#?}"}$w" $tool
	echo "GUEST missed $at"; poweroff -f ;;
esac
sync; poweroff -f
"""

LIST = r"""both() { mount -t vfat -o "$1" /dev/mmcblk0p1 /mnt/f && mount -t exfat -o "$1" /dev/mmcblk0p2 /mnt/d || echo "GUEST mount"; }
list() {
	both ro
	(cd /mnt; find f d -type f ! -name storage.ext4 ! -name fills-the-card -exec sha256sum {} +) | sed 's/^/FILE /'
	echo "STORAGE $(wc -c </mnt/d/Bird/runtime/storage.ext4) $(head -c 65536 /mnt/d/Bird/runtime/storage.ext4 | sha256sum)"
	[ ! -f /mnt/d/Bird/log/rescue.txt ] || sed 's/^/LOG /' /mnt/d/Bird/log/rescue.txt
	umount /mnt/f; umount /mnt/d
}
"""

# What the script runs as BusyBox. Like the early one it has no chmod. Leaving
# the card ends the test, so report what is on it first.
EARLY = r"""#!/bin/busybox sh
case $1 in
chmod) echo "GUEST the early BusyBox has no chmod"; exit 127 ;;
reboot|poweroff)
	. /list.sh
	echo "LEAVE $1"; echo "FRAME $(wc -c </dev/fb0)"; echo "MOUNTS $(grep -c mmcblk0 /proc/mounts)"
	dmesg | grep "bird card-mode"; list; sync; exec /bin/busybox poweroff -f ;;
esac
exec /bin/busybox "$@"
"""

# Resets the machine once a file appears (+path) or goes away again (-path).
# Some files live only while they are written, too briefly for a shell loop.
CUT = r"""
#include <fcntl.h>
#include <sched.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
int main(int argc, char **argv) {
    struct sched_param first = { .sched_priority = 1 };
    int trigger = open("/proc/sysrq-trigger", O_WRONLY), seen = 0;
    char stat[64], line[512];
    snprintf(stat, sizeof(stat), "/proc/%s/stat", argv[2]);
    sched_setscheduler(0, SCHED_FIFO, &first);
    for (unsigned n = 1;; n++) {
        int there = !access(argv[1] + 1, F_OK);
        seen |= there;
        if (seen && there == (*argv[1] == '+')) { write(trigger, "b", 1); pause(); }
        if (n % 256 == 0) {  /* An exited tool stays as a zombie until waited for. */
            int fd = open(stat, O_RDONLY), size = fd < 0 ? 0 : read(fd, line, sizeof(line) - 1);
            char *state;
            close(fd);
            line[size > 0 ? size : 0] = 0;
            if (!(state = strrchr(line, ')')) || state[2] == 'Z') return 1;
        }
        usleep(2000);  /* Leaves the emulated processor to the tool. */
    }
}
"""

PRESS = r"""
#include <fcntl.h>
#include <linux/uinput.h>
#include <string.h>
#include <unistd.h>
int main(int argc, char **argv) {
    int fd = open("/dev/uinput", O_WRONLY), key = argc > 1 && *argv[1] == 'A' ? BTN_EAST : BTN_SOUTH;
    struct uinput_setup s = { .id = { 25, 18507, 5343, 256 } };
    strcpy(s.name, "H700 Gamepad");
    if (fd < 0 || ioctl(fd, UI_SET_EVBIT, EV_KEY) || ioctl(fd, UI_SET_KEYBIT, key) ||
        ioctl(fd, UI_SET_KEYBIT, BTN_TL2) || ioctl(fd, UI_SET_KEYBIT, BTN_TR2) ||
        ioctl(fd, UI_DEV_SETUP, &s) || ioctl(fd, UI_DEV_CREATE)) { write(1, "GUEST uinput\n", 13); return 1; }
    for (int code = BTN_TL2; code <= BTN_TR2; code++) {
        struct input_event e[2] = { { .type = EV_KEY, .code = code, .value = 1 }, { .type = EV_SYN } };
        write(fd, e, sizeof(e));
    }
    if (*argv[1] == '-') for (;;) pause();
    for (int i = 0; i < 3000; i++) {
        struct input_event e[2] = { { .type = EV_KEY, .code = key, .value = i & 1 }, { .type = EV_SYN } };
        write(fd, e, sizeof(e));
        usleep(100000);
    }
}
"""


def run(*args, **kwargs):
    return subprocess.run([str(a) for a in args], check=True, **kwargs)


class Guest:
    def __init__(self, work, kernel, busybox, modules, public):
        self.work = work
        self.kernel = work/"Image"
        raw = kernel.read_bytes()
        self.kernel.write_bytes(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)
        self.root = work/"root"
        for name in ("bin", "dev", "proc", "mnt", "modules"):
            (self.root/name).mkdir(parents=True)
        shutil.copy(busybox, self.root/"bin/busybox")
        for i, module in enumerate(modules):
            shutil.copy(module, self.root/f"modules/{i:02}.ko")
        (self.root/"init").write_text(INIT)
        (work/"press.c").write_text(PRESS)
        (work/"cut.c").write_text(CUT)
        for name in ("press", "cut"):
            run("aarch64-linux-gnu-gcc", "-O1", "-w", "-static", work/f"{name}.c", "-o", self.root/name)
        (self.root/"list.sh").write_text(LIST)
        (self.root/"early-busybox").write_text(EARLY)
        # The shipped script with its pinned tool, and the shipped key check.
        shutil.copy(work/"overlay/bird-card-mode.sh", self.root/"bird-card-mode.sh")
        run("sh", ROOT/"kernel/rocknix/build-bird-local-binary.sh", "--build", "bird-card-keys",
            "--object", work/"card-keys.o", "--output", self.root/"card-keys")
        for name in ("init", "press", "cut", "early-busybox", "bird-card-mode.sh", "card-keys", "bin/busybox"):
            (self.root/name).chmod(0o755)
        self.archive()

    def archive(self, tree=None, name="initrd"):
        """The plain root, or one that also carries a card's files."""
        if tree:
            shutil.copytree(tree, self.root/"tree")
        out = self.work/name
        names = subprocess.run(["find", ".", "-print0"], cwd=self.root, check=True, capture_output=True).stdout
        with out.open("wb") as f:
            run("cpio", "-0o", "-H", "newc", "--quiet", cwd=self.root, input=names, stdout=f)
        if tree:
            shutil.rmtree(self.root/"tree")
        return out

    def boot(self, card, stage, initrd="initrd", at="", release="v1", *, label=None):
        args = ["qemu-system-aarch64", "-M", "virt", "-cpu", "cortex-a53", "-m", MEMORY,
                "-nographic", "-no-reboot", "-net", "none", "-kernel", self.kernel, "-initrd", self.work/initrd,
                "-append", f"console=ttyAMA0 quiet panic=-1 bird_release={release} stage={stage} at={at}",
                "-device", "sdhci-pci", "-drive", f"if=none,id=card,format=raw,file={card}",
                "-device", "sd-card,drive=card"]
        if os.environ.get("QEMU_DATA"):
            args[1:1] = ["-L", os.environ["QEMU_DATA"]]
        p, log = capture(args, stage=stage, at=at, release=release, card=card, initrd=initrd, label=label)
        text = p.stdout.replace("\r", "")
        assert p.returncode == 0, (p.returncode, stage, at, log, text[-3000:], p.stderr[-3000:])
        assert "GUEST" not in text and "Kernel panic" not in text, (log, text[-3000:])
        return text

    def cut(self, fresh, stage, at, release="v1"):
        """Lose power at one point. A run too busy to see it cut nothing: again."""
        for tries in range(5, -1, -1):
            try:
                return self.boot(fresh(), stage, at=at, release=release)
            except AssertionError as error:
                if not tries or "GUEST missed" not in str(error):
                    raise

    def card(self, name, tree):
        path = self.work/name
        fat, data = self.work/(name+".fat"), self.work/(name+".exfat")
        for part, size in ((fat, FAT_SIZE), (data, DATA_SIZE)):
            with part.open("wb") as f:
                f.truncate(size)
        run("mkfs.vfat", "-F32", "-n", "BIRD", fat, stdout=subprocess.DEVNULL)
        run("mkfs.exfat", "-L", "BIRD-DATA", data, stdout=subprocess.DEVNULL)
        mbr = bytearray(512)
        for i, (kind, start, size) in enumerate(((12, FAT_AT, FAT_SIZE), (7, FAT_AT+FAT_SIZE, DATA_SIZE))):
            struct.pack_into("<B3xB3xII", mbr, 446+16*i, 0, kind, start//512, size//512)
        mbr[510:] = b"\x55\xaa"
        with path.open("wb") as f:
            f.write(mbr)
            f.truncate(CARD_SIZE)
        for part, at in ((fat, FAT_AT), (data, FAT_AT+FAT_SIZE)):
            run("dd", f"if={part}", f"of={path}", "bs=1M", f"seek={at//MIB}", "conv=notrunc,sparse", "status=none")
            part.unlink()
        assert "PREPARED" in self.boot(path, "prepare", self.archive(tree, name+".initrd").name)
        return path

    def punch(self, card, fits, kernel=2*MIB, room=0):
        """Fill BIRD, then free 256 KiB holes, and one that takes a kernel if asked.
        room: how much is free then, at least."""
        image, block = f"{card}@@{FAT_AT}", 256 << 10
        free = int(re.search(r"([\d ]+) bytes free", run("mdir", "-i", image, "::", stdout=subprocess.PIPE)
                             .stdout.decode())[1].replace(" ", ""))
        with tempfile.TemporaryDirectory(dir=self.work) as d:
            names = [f"{i:03}" for i in range(free//block - 1)]
            for name in names:
                (Path(d)/name).write_bytes(bytes(block))
            run("mmd", "-i", image, "::/holes")
            run("mcopy", "-i", image, *(Path(d)/n for n in names), "::/holes")
        whole = kernel//block + 1
        single = max(40, -(-room//block) - whole)
        start = max(301, 22 + 2*single)
        assert start + 2*whole <= len(names), "BIRD is too small for this"
        opened = names[20:20 + 2*single:2] + (names[start:start + whole] if fits else names[start:start + 2*whole:2])
        run("mdel", "-i", image, *("::/holes/"+n for n in opened))

    def kernel_pieces(self, card, release):
        shown = run("mshowfat", "-i", f"{card}@@{FAT_AT}", f"::/bird-releases/{release}/KERNEL",
                    stdout=subprocess.PIPE).stdout.decode()
        return len(re.findall(r"<[\d-]+>", shown))

    def check_bird(self, card):
        """What every start does before it opens BIRD: early-fatseal.c's rounds of fsck.fat."""
        part = card.with_suffix(".part")
        run("dd", f"if={card}", f"of={part}", "bs=1M", f"skip={FAT_AT//MIB}", f"count={FAT_SIZE//MIB}",
            "conv=sparse", "status=none")
        try:
            for _ in range(4):
                if not subprocess.run(["fsck.fat", "-p", "-a", str(part)], capture_output=True).returncode:
                    break
            else:
                raise AssertionError("BIRD is not clean after four checks")
            run("dd", f"if={part}", f"of={card}", "bs=1M", f"seek={FAT_AT//MIB}", "conv=notrunc", "status=none")
        finally:
            part.unlink()

    def check_volumes(self, card):
        for tool, at, size in (("fsck.vfat", FAT_AT, FAT_SIZE), ("fsck.exfat", FAT_AT+FAT_SIZE, DATA_SIZE)):
            part = card.with_suffix(".part")
            run("dd", f"if={card}", f"of={part}", "bs=1M", f"skip={at//MIB}", f"count={size//MIB}",
                "conv=sparse", "status=none")
            try:
                checked = subprocess.run([tool, "-n", str(part)], text=True,
                                         capture_output=True)
                if checked.returncode:
                    # Report the read-only check before removing the extracted
                    # partition; an unsuccessful check still fails the trial.
                    print(checked.stdout, end="", flush=True)
                    print(checked.stderr, end="", file=sys.stderr, flush=True)
                    checked.check_returncode()
            finally:
                part.unlink()


def files(text):
    """What the guest read back, without the tool's own log."""
    found = {}
    for line in text.splitlines():
        if line.startswith("FILE "):
            _, sha, name = line.split(maxsplit=2)
            if not name.startswith("f/holes/"):
                found[name] = sha
    log = found.pop("d/"+LOG, None)
    return found, log


def expected(tree):
    return {f"{short}/{name}": sha for short, name_of in (("f", "boot"), ("d", "data"))
            for name, (_, sha) in u.inventory(tree/name_of).items() if name != u.STORAGE}


def main(kernel, busybox, *modules):
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        # A release key, an offline spare of another length and a stranger's.
        keys = [work/name for name in ("release", "spare", "stranger")]
        for key, bits in zip(keys, ("3072", "4096", "3072")):
            run("openssl", "genrsa", "-out", key, bits, stderr=subprocess.DEVNULL)
            run("openssl", "pkey", "-in", key, "-pubout", "-out", f"{key}.pub")
        public = work/"trusted.pubs"
        public.write_bytes(b"".join(Path(f"{key}.pub").read_bytes() for key in keys[:2]))
        # Two builds on one tree, installed by the host updater.
        tree = work/"tree"
        flash, data = tree/"boot", tree/"data"
        noise = random.Random(1)
        (work/"overlay").mkdir()
        (work/"tool").mkdir()
        shutil.copy(ROOT/"kernel/rocknix/stock-root/bird-card-mode.sh", work/"overlay")
        listed = []
        rescue.install(public, work/"rescue", work/"tool", work/"overlay", listed)
        for number, name, folder in ((1, "v1", "v1"), (2, "v2", "v2"), (1, "v1", "both"), (1, "v1", "rgsp")):
            release = work/folder/"boot"
            fixture(release, work/folder/"runtime", name, ["music"], kernel=noise.randbytes(2*MIB),
                    system=noise.randbytes(8*MIB), panel2={"both": u.PANEL2, "rgsp": u.RG_SP}.get(folder, False))
            shutil.copy(work/"tool"/rescue.NAME, release)
            rows = release/"deploy-manifest.tsv"
            rows.write_text(rows.read_text() + "".join("\t".join(r)+"\n" for r in listed))
            (release/".complete").write_text(u.record(rows)[1]+"\n")
            u.sign_build(work/folder, keys[number-1], number, number-1)
        put(data, "Bird/layout", b"bird-layout-v1-A\n")
        put(data, "ROMS/GB/Test.sav", b"saved")
        put(data, u.STORAGE, bytes(1080)+b"\x53\xef"+bytes(3000))
        boot, runtime = u.paths(flash, data, "v1")
        shutil.copytree(work/"v1/boot", boot)
        shutil.copytree(work/"v1/runtime", runtime)
        for name in u.BUILD_MEMBERS:
            shutil.copyfile(work/"v1"/name, data/"Bird/runtime"/f"v1.{name}")
        put(flash, u.SELECTOR, (boot/u.SELECTOR).read_bytes())
        intact = expected(tree)

        damaged, updated = work/"damaged", work/"updated"
        shutil.copytree(tree, damaged)
        (damaged/"boot/bird-releases/v1/KERNEL").write_bytes(b"rot")
        (damaged/"boot/bird-releases/v1/.complete").unlink()
        (damaged/"data/Bird/runtime/v1"/u.SYSTEM).unlink()
        (damaged/"boot"/u.SELECTOR).write_bytes(b"torn")
        shutil.copytree(work/"v1", damaged/"data/Bird/incoming/v1")
        # The same damage, and no bundle: a person's update file, whole and rotten.
        file, rotten, absent = work/"with-file", work/"with-rotten", work/"with-none"
        packed = damaged/"v1.birdupdate"
        with zipfile.ZipFile(packed, "x", zipfile.ZIP_STORED) as archive:
            for path in sorted(p for p in (work/"v1").rglob("*") if p.is_file()):
                with archive.open(zipfile.ZipInfo(path.relative_to(work/"v1").as_posix()), "w", force_zip64=True) as out:
                    out.write(path.read_bytes())
        body = packed.read_bytes()
        packed.unlink()
        for card, name in ((file, "v1.birdupdate"), (rotten, "v1.birdupdate"), (absent, "download")):
            shutil.copytree(damaged, card)
            shutil.rmtree(card/"data/Bird/incoming")
            put(card/"data", name, body)
        with_file = {**intact, "d/v1.birdupdate": expected(file)["d/v1.birdupdate"]}
        at = body.index((work/"v1/boot/KERNEL").read_bytes())
        put(rotten/"data", "v1.birdupdate", body[:at] + bytes([body[at] ^ 1]) + body[at+1:])
        as_it_was = expected(rotten)
        # BIRD's copy of the tool is damaged too: the bundle's carries the repair.
        toolless = work/"toolless"
        shutil.copytree(damaged, toolless)
        (toolless/"boot/bird-releases/v1"/rescue.NAME).write_bytes(b"rot")
        foreign = work/"foreign"
        shutil.copytree(damaged, foreign)
        with (foreign/"data/Bird/incoming/v1/build.sig").open("wb") as out:
            run("openssl", "dgst", "-sha256", "-sign", keys[2], foreign/"data/Bird/incoming/v1/build.json", stdout=out)
        untouched = expected(foreign)
        # install_build checks the 256 MiB settings image; keep it sparse.
        os.truncate(data/u.STORAGE, 256*MIB)
        u.install_build(flash, data, work/"v2", public)
        shutil.copytree(tree, updated, ignore=shutil.ignore_patterns("storage.ext4"))
        put(updated/"data", u.STORAGE, bytes(1080)+b"\x53\xef"+bytes(3000))
        after_update = expected(tree)
        went_back = {**after_update, "f/"+u.SELECTOR: intact["f/"+u.SELECTOR]}

        # The same card with an added theme chosen: that is asked about first.
        with_theme = work/"with-theme"
        shutil.copytree(updated, with_theme, ignore=shutil.ignore_patterns("storage.ext4"))
        put(with_theme/"data", u.STORAGE, bytes(1080)+b"\x53\xef"+bytes(3000))
        put(with_theme/"boot", f"{u.THEMES}/v2/plain-1.cpio.gz", b"an archive")
        selector = with_theme/"boot"/u.SELECTOR
        signed = selector.read_bytes()
        selector.write_bytes(re.sub(rb"(?m)^( *INITRD) \S+$", rb"\1 /bird-menu/v2/plain-1.cpio.gz", signed))
        assert u.plain_selector(selector) == (signed, "plain-1")
        chosen = expected(with_theme)
        our_menu = {**chosen, "f/"+u.SELECTOR: after_update["f/"+u.SELECTOR]}

        # A build for both screens on a new card, which starts with the first one's tree.
        # And one for an RG SP, whose screen gives the revised one's answer.
        def new_card(name, other):
            card = work/f"new-{name}"
            for source, to in (("boot", "boot/bird-releases/v1"), ("runtime", "data/Bird/runtime/v1")):
                shutil.copytree(work/name/source, card/to)
            for member in u.BUILD_MEMBERS:
                shutil.copyfile(work/name/member, card/"data/Bird/runtime"/f"v1.{member}")
            put(card/"data", "Bird/layout", b"bird-layout-v1-A\n")
            put(card/"data", u.STORAGE, bytes(1080)+b"\x53\xef"+bytes(3000))
            put(card/"boot", u.SELECTOR, (work/name/"boot"/u.SELECTOR).read_bytes())
            original = expected(card)
            revised = {**original, "f/"+u.SELECTOR: original["f/bird-releases/v1/"+other]}
            put(card/"boot", "bird-grow", b"#!/bin/busybox sh\nexit 0\n")  # grown already
            return card, original, revised, {"f/bird-grow": expected(card)["f/bird-grow"]}

        guest = Guest(work, kernel, busybox, modules, public)
        fresh = {}
        for name, other in (("both", u.PANEL2), ("rgsp", u.RG_SP)):
            card, *wanted = new_card(name, other)
            fresh[name] = guest.card("two-"+name, card), *wanted
        broken = guest.card("broken", damaged)
        newer = guest.card("newer", updated)
        stranger = guest.card("stranger", foreign)
        no_tool = guest.card("no-tool", toolless)
        themed = guest.card("themed", with_theme)
        # Damaged, and full: the repair needs the room that is held back for saves.
        full = work/"full"
        shutil.copytree(damaged, full)
        put(full/"data", u.ROOM, b"")
        full = guest.card("full-card", full)
        filed, rot, brought = (guest.card("card-"+tree.name, tree) for tree in (file, rotten, absent))

        def screens(name):
            """One card from its first start, moved between handhelds with either screen."""
            two, original, revised, marker = fresh[name]
            card = work/f"screens-{name}"
            run("cp", "--sparse=always", two, card)
            chosen = ("reboot", "leaving: start file for this screen (reboot)")
            for stage, panel, (left, note), want in (
                    ("first", "ffffff", chosen, {**revised, **marker}),    # its marker goes last
                    ("first", "ffffff", (None, "screen: 1"), revised),     # nothing left to do
                    ("B", "ffffff", ("poweroff", "leaving: unplugged"), revised),
                    ("B", "305201", chosen, original),                     # now in a known one
                    ("B", "305201", ("poweroff", "leaving: unplugged"), original),
                    ("B", "ffffff", chosen, revised)):
                text = guest.boot(card, stage, at="screen="+panel, label=f"{name}-{stage}-{panel}")
                found, _ = files(text)
                assert found == want and note in text, (stage, panel, [
                    x for x in text.splitlines() if not x.startswith("FILE ")], found.items() ^ want.items())
                assert (f"LEAVE {left}\n" if left else "GOES ON\n") in text, text[-3000:]
                guest.check_volumes(card)
            card.unlink()
            return f"ok screens-{name}"

        def finish(name, source, stage, result, want, cut=None):
            card = work/name

            def fresh():
                run("cp", "--sparse=always", source, card)
                return card

            fresh()
            release = "v2" if stage in ("A", "B") and "file" not in name else "v1"
            if cut is not None:
                text = guest.cut(fresh, "cut", cut, release)
                assert "LEAVE" not in text, text  # Linux 7 resets before it says so.
                guest.check_bird(card)
            text = guest.boot(card, stage, release=release)
            found, log = files(text)
            if cut:  # Without its description a leftover signature is not a bundle.
                found.pop("d/Bird/incoming/v1/build.sig", None)
            problem = {k for k in found.keys() | want.keys() if found.get(k) != want.get(k)}
            left, note = result
            assert f"LEAVE {left}\n" in text and note in text and "MOUNTS 0\n" in text and not problem, (
                name, problem, [line for line in text.splitlines() if not line.startswith("FILE ")])
            assert "STORAGE 268435456 " in text, text[-3000:]
            if "holes" in name:
                assert guest.kernel_pieces(card, "v1") == 1, name
                assert cut or "LOG kernel pieces: 1" in text, [x for x in text.splitlines() if "LOG" in x]
            if cut is None:
                assert bool(log) == (stage == "repair" or stage != "B" and "file" in name), "rescue log"
                guest.check_volumes(card)
            card.unlink()
            return f"ok {name}"

        repaired = ("reboot", "card update: 0")
        jobs = [("repair", broken, "repair", repaired, intact),
                ("repair-without-tool", no_tool, "repair", repaired, intact),
                ("repair-full-card", full, "repair", repaired, intact),
                ("go-back", newer, "A", ("reboot", "gone back or repaired"), went_back),
                ("keep-new", newer, "B", ("poweroff", "leaving: unplugged"), after_update),
                ("our-menu", themed, "A", ("reboot", "gone back or repaired"), our_menu),
                ("keep-theme", themed, "B", ("poweroff", "leaving: unplugged"), chosen),
                ("file", filed, "A", ("reboot", "gone back or repaired"), with_file),
                ("file-brought", brought, "bring", repaired, with_file),
                ("file-not-wanted", rot, "B", ("poweroff", "leaving: unplugged"), as_it_was),
                ("file-rotten", rot, "A", ("poweroff", "card update: 1"), as_it_was),
                ("foreign-key", stranger, "repair", ("poweroff", "card update: 1"), untouched)]
        # One stop inside each write and after each point of no return.
        cuts = {"system-writing": "+data/Bird/runtime/v1/.bird-write", "system-renamed": f"+data/Bird/runtime/v1/{u.SYSTEM}",
                "kernel-writing": "+bird/bird-releases/v1/.bird-write", "tree-complete": "+bird/bird-releases/v1/.complete",
                "selector-writing": "+bird/extlinux/.bird-write", "cleanup": f"-data/Bird/incoming/v1/runtime/{u.SYSTEM}",
                "bundle-gone": "-data/Bird/incoming/v1/build.json"}
        jobs += [("cut-"+name, broken, "repair", repaired, intact, at) for name, at in cuts.items()]
        # The same on a BIRD nearly full of holes, where only one takes KERNEL whole.
        holed = work/"holed"
        run("cp", "--sparse=always", broken, holed)
        guest.punch(holed, True)
        jobs += [("holes-repair", holed, "repair", repaired, intact),
                 ("holes-cut-kernel-writing", holed, "repair", repaired, intact, cuts["kernel-writing"]),
                 ("holes-cut-kernel-written", holed, "repair", repaired, intact, "+bird/bird-releases/v1/dtb.img")]
        only = re.compile(os.environ.get("ONLY", ""))
        jobs = [job for job in jobs if only.search(job[0])]
        with ThreadPoolExecutor(guest_jobs()) as pool:
            others = [pool.submit(screens, name) for name in fresh if only.search(f"screens-{name}")]
            for line in pool.map(lambda job: finish(*job), jobs):
                print(line, flush=True)
            for other in others:
                print(other.result(), flush=True)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(*map(Path, sys.argv[1:]))
