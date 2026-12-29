#!/usr/bin/env python3
"""Run Tools > Update (provision/handheld.py) on a FAT32 + exFAT card in QEMU.

usage: check-update-guest.py [--chain [--chain-parts] | --later [--since COMMIT]] KERNEL PYTHON_ROOT BUSYBOX [MODULE.ko ...]
       check-update-guest.py --link COMMIT KERNEL PYTHON_ROOT BUSYBOX [MODULE.ko ...]
       check-update-guest.py --chain-plan [--chain-parts] [--chain-step NAME]
       check-update-guest.py --chain [--chain-parts] --chain-step NAME KERNEL PYTHON_ROOT BUSYBOX [MODULE.ko ...]

KERNEL, BUSYBOX and the modules are as for check-rescue-guest.py. PYTHON_ROOT
is a directory holding an AArch64 python3 with its libraries, for example the
distribution's python3-minimal, stdlib, OpenSSL and their shared-library
dependencies unpacked with dpkg-deb to a merged /usr tree. --chain-plan checks only the host
fixture and expected inventories, without launching a guest. Also needs what check-rescue-guest.py needs. The guest checks what a
host test can't: the writable window on BIRD, FAT and exFAT writes, buttons,
and real power cuts. --chain adds ordinary update/switch-back/accept and
sequence-refusal journeys on one disposable card; an opt-in --chain-parts
uses signed optional-part inventories and card choices. The chain's host
oracle does not establish the guest results. The existing cut matrix covers one
transition; cuts on the remaining chain edges and full/fragmented volumes
still need separate guest evidence. Optional QEMU_GUEST_LOG_DIR and
QEMU_GUEST_TIMEOUT use the shared rescue guest boot diagnostics. --chain-step
prepares a separate fresh synthetic card from the signed host oracle, not
a continuation of a prior guest or an independently replayed full chain.

--later is a build that does not exist yet: another kernel number, files and
description words that today's updater has never heard of, made and signed by
tools changed in the same way (test-update-path.py). Today's updater installs
it, it goes back to today's, which installs it again, and it stays. With --since
it is the updater of COMMIT, for example a build that is already out.

--link is a card that got a newer loader after its build, whose updater is
COMMIT's and which was signed for the loaders COMMIT knows. The card holds the
first loader COMMIT does not know. With an older build beside it, its own Tools >
Update has to refuse, so bird-update.py brings the next build. Later ones come
through Tools > Update again. A build that knows only the first loader refuses
alone too, a newer one lets the next build decide. Random bytes of the real
lengths stand in for the loaders.
"""
from concurrent.futures import ThreadPoolExecutor
import argparse
import hashlib
import importlib
import json
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import types
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(Path(__file__).parent), str(ROOT/"kernel/rocknix/tests"), str(ROOT/"kernel/rocknix/provision")]
import handheld
import offline as u
from fat_cut_check import check_cut as check_disposable_cut

rescue_guest = importlib.import_module("check-rescue-guest")
put, fixture = rescue_guest.put, rescue_guest.fixture
add_update = importlib.import_module("test-handheld").add_update
start_file = importlib.import_module("test-offline-build").start_file
sys.path.insert(0, str(ROOT))
bird_update = importlib.import_module("bird-update")
run, MIB = rescue_guest.run, rescue_guest.MIB

# The real loaders are not in the repository: both sides name these instead.
REAL = dict(u.LOADERS)
LOADERS = [random.Random(2+n).randbytes(size) for n, size in enumerate(REAL.values())]
DIGESTS = [hashlib.sha256(loader).hexdigest() for loader in LOADERS]
ARCHIVING = threading.Lock()
STORAGE_SIZE = 256*MIB
STORAGE_SEED = bytes(1080)+b"\x53\xef"+bytes(3000)
CHAIN_STEPS = ("skip-v2", "install-v2", "switch-back-v1", "reinstall-v2",
               "keep-v2", "refuse-old-v1", "install-v3", "keep-v3")

INIT = r"""#!/bin/busybox sh
b=/bin/busybox
$b --install -s /bin
export PATH=/bin:/usr/bin
mount -t devtmpfs dev /dev; mount -t proc proc /proc; mount -t sysfs sys /sys
mkdir -p /run /flash /storage/bird-data /mnt/f /mnt/d
mount -t tmpfs run /run; mkdir /run/bird
for m in /modules/*; do [ ! -e "$m" ] || insmod "$m" || echo "GUEST insmod $m"; done
named() { [ -b /dev/mmcblk0p2 ] || { [ -b /dev/vda2 ] && for n in "" 1 2; do mv /dev/vda$n /dev/mmcblk0${n:+p$n}; done; }; }
i=0; until named; do i=$((i+1)); [ $i -lt 100 ] || { echo "GUEST no card"; poweroff -f; }; usleep 100000; done
stage= at= keys= link= word= from=extlinux
for a in $(cat /proc/cmdline); do case $a in stage=*) stage=${a#*=};; at=*) at=${a#*=};; keys=*) keys=${a#*=};; link=*) link=${a#*=};; word=*) word=${a#*=};; from=*) from=${a#*=};; esac; done
: >/dev/fb0
mount -t tmpfs power /sys/class/power_supply; mkdir /sys/class/power_supply/battery
echo 80 >/sys/class/power_supply/battery/capacity
list() {
	mount -t vfat -o ro /dev/mmcblk0p1 /mnt/f && mount -t exfat -o ro /dev/mmcblk0p2 /mnt/d || echo "GUEST mount"
	(cd /mnt; find f d -type f ! -name storage.ext4 -exec sha256sum {} +) | sed 's/^/FILE /'
	echo "STORAGE $(wc -c </mnt/d/Bird/runtime/storage.ext4) $(sha256sum /mnt/d/Bird/runtime/storage.ext4 | cut -d " " -f1)"
	umount /mnt/f; umount /mnt/d
}
if [ "$stage" = prepare ]; then
	mount -t vfat /dev/mmcblk0p1 /mnt/f; mount -t exfat /dev/mmcblk0p2 /mnt/d
	cp -r /tree/boot/. /mnt/f/; cp -r /tree/data/. /mnt/d/
	truncate -s 268435456 /mnt/d/Bird/runtime/storage.ext4
	umount /mnt/f; umount /mnt/d; echo PREPARED; sync; poweroff -f
fi
if [ "$stage" = offer ]; then
    # This is a test-only copy into the disposable card, as a reader would.
    mount -t exfat -o noatime /dev/mmcblk0p2 /mnt/d || { echo "GUEST offer mount"; poweroff -f; }
    rm -f /mnt/d/v1.birdupdate /mnt/d/v2.birdupdate /mnt/d/v3.birdupdate
    cp /tree/*.birdupdate /mnt/d/ || { echo "GUEST offer copy"; poweroff -f; }
    sync; umount /mnt/d || { echo "GUEST offer unmount"; poweroff -f; }
    echo OFFERED; poweroff -f
fi
if [ "$stage" = play ]; then  # New saves, in a new folder and an old one.
	mount -t exfat -o noatime /dev/mmcblk0p2 /mnt/d; mkdir -p /mnt/d/ROMS/GBA
	i=0; while [ $i -lt 60 ]; do i=$((i+1)); for g in GB GBA; do
		dd if=/dev/urandom of=/mnt/d/ROMS/$g/played$i.srm bs=32k count=1 2>/dev/null; done; done
	sync; umount /mnt/d; list; poweroff -f
fi
# As birdOS runs: BIRD read-only at /flash, running what the selector names.
mount -t vfat -o ro,noatime /dev/mmcblk0p1 /flash || echo "GUEST flash"
mount -t exfat -o noatime /dev/mmcblk0p2 /storage/bird-data || echo "GUEST data"
[ -e /flash/extlinux/$from.conf ] || from=extlinux
release=$(sed -n 's/.*bird_release=\([^ ]*\).*/\1/p' /flash/extlinux/$from.conf)
spared=; [ $from != spare ] || spared=" bird.spare=1"  # The loader started the spare.
echo "quiet bird_release=$release$spared" >/run/cmdline; mount --bind /run/cmdline /proc/cmdline
echo "RUNNING $release"
# Its small files as one, read-only and in use while the updater works (docs/BIRD_PACK.md).
pack=/flash/bird-releases/$release/bird.sqfs
packed() { find /flash/bird -type f -exec sha256sum {} + | sort | sha256sum; }
if [ -f $pack ]; then
	losetup -r /dev/loop0 $pack && mount -t squashfs -o ro,nodev,nosuid /dev/loop0 /flash/bird && losetup -d /dev/loop0 &&
		mount --bind ${pack%/*}/launcher-base.xrgb /flash/bird/launcher-base.xrgb || echo "GUEST pack"
	before=$(packed)
fi
tool="python3 -B /flash/bird-releases/$release/update/handheld.py"
# The clock chip's word of a loader that gives a build one try: 1 armed, 2 tried, 0 failed (prepare()).
head -c 4096 /dev/zero >/run/word
printf 'anbernic,rg34xx-sp\0' >/run/board
word() { dd if=/run/word bs=1 skip=284 count=4 2>/dev/null | tr -d '\0'; }
[ -z "$word" ] || printf ${word}RTB | dd of=/run/word bs=1 seek=284 conv=notrunc 2>/dev/null
settled=0
if [ -e /flash/extlinux/trial.conf ] && { ! cmp -s /flash/extlinux/extlinux.conf /flash/extlinux/trial.conf || ! grep -qw "bird_release=$release" /flash/extlinux/extlinux.conf; }; then
	$tool trial; settled=$?  # As settle_selectors in supervisor.sh.
fi
[ -z "$link" ] || tool="/bin/sh /link/run $link"
[ "$stage" != note ] || tool="$tool note"
/press "$keys" &
# A new uinput device may appear after the child starts. Do not launch the
# updater before its real input discovery can see that device.
if [ -n "$keys" ]; then
    i=0
    until grep -qx "H700 Gamepad" /sys/class/input/event*/device/name 2>/dev/null; do
        i=$((i+1)); [ "$i" -lt 100 ] || { echo "GUEST no input"; poweroff -f; }
        usleep 10000
    done
fi
if [ "$stage" = cut ]; then
	# Stop as soon as one file appears (+path) or goes away (-path).
	$tool & pid=$!
	# BIRD is writable only in the updater's own mount namespace.
	w=/proc/$pid/root/run/bird-update/flash/${at#?}
	case $at in *data/*) w=/storage/bird-data/${at#*data/} ;; esac
	/cut "${at%"${at#?}"}$w" $pid
	echo "GUEST missed $at"; poweroff -f
fi
if [ "$stage" = start ]; then echo "RESULT $settled"
elif [ "$stage" = wifi ]; then
	# Updates leaves a download for the job runner, which is not here. Do its work, then open Updates again.
	$tool; r=$?; job=/storage/.config/bird-jobs/update
	[ $r != 0 ] || [ ! -e $job ] || { { $tool fetch x || { [ -e /lied ] && $tool fetch x; }; } && rm $job && $tool; r=$?; }
	echo "RESULT $r"
else $tool; echo "RESULT $?"; fi
echo "WORD $(word)"
if [ -f $pack ]; then
	echo 3 >/proc/sys/vm/drop_caches  # From the card once more, as the updater left it.
	[ "$(packed)" = "$before" ] && umount /flash/bird/launcher-base.xrgb && umount /flash/bird &&
		[ -z "$(losetup -a)" ] && echo "PACK $release" || echo "GUEST pack changed or busy"
fi
echo "FRAME $(wc -c </dev/fb0)"
echo "FLASH $(grep " /flash " /proc/1/mounts | cut -d" " -f4 | cut -d, -f1) $(grep -c mmcblk0p1 /proc/1/mounts)"
umount /flash; umount /storage/bird-data
list
sync; poweroff -f
"""

# What bird-update.py's host half has the handheld do. The last step keeps the
# shell's process, so that a cut can look into its private view of BIRD.
LINK = """work=/run/bird-update incoming=/storage/bird-data/Bird/incoming/update
rm -rf $work/tool; mkdir -p $work/tool; cp /link/tool/* $work/tool/
if [ $1 = install ]; then
	python3 -B $work/tool/bird-update.py --device receive $work/tool/key.pub $incoming </link/bundle.tar || exit 1
fi
case $1 in old-*) exec python3 -B /link/old/bird-update.py --device ${1#old-} /link/old/key.pub $incoming ;; esac
case $1 in part-*) part=${1#part-}; exec python3 -B $work/tool/handheld.py part ${part%%-*} ${part#*-} ;; esac
case $1 in theme-*) exec python3 -B /link/theme.py ${1#theme-} ;; esac  # check-update-writes.py
exec python3 -B $work/tool/bird-update.py --device $1 $work/tool/key.pub $incoming
"""

# Answers the questions in order: a new screen moves on to the next key.
PRESS = r"""
#include <fcntl.h>
#include <linux/uinput.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
int main(int argc, char **argv) {
    int fd = open("/dev/uinput", O_WRONLY), n = -1;
    struct uinput_setup s = { .id = { 25, 18507, 5343, 256 } };
    struct stat st;
    long long seen = 0;
    strcpy(s.name, "H700 Gamepad");
    if (argc < 2 || !*argv[1]) return 0;
    if (fd < 0 || ioctl(fd, UI_SET_EVBIT, EV_KEY) || ioctl(fd, UI_SET_KEYBIT, BTN_EAST) ||
        ioctl(fd, UI_SET_KEYBIT, BTN_SOUTH) || ioctl(fd, UI_SET_KEYBIT, BTN_WEST) ||
        ioctl(fd, UI_DEV_SETUP, &s) || ioctl(fd, UI_DEV_CREATE)) { write(1, "GUEST uinput\n", 13); return 1; }
    for (int i = 0;; i++) {
        if (!stat("/dev/fb0", &st) && st.st_size == 720 * 480 * 4) {
            long long now = st.st_mtim.tv_sec * 1000000000LL + st.st_mtim.tv_nsec;
            if (now != seen) { seen = now; if (argv[1][n + 1]) n++; }
        }
        if (n >= 0) {
            struct input_event e[2] = { { .type = EV_KEY, .value = i & 1 }, { .type = EV_SYN } };
            e[0].code = argv[1][n] == 'A' ? BTN_EAST : argv[1][n] == 'X' ? BTN_WEST : BTN_SOUTH;
            write(fd, e, sizeof(e));
        }
        usleep(100000);
    }
}
"""


class Guest(rescue_guest.Guest):
    def __init__(self, work, kernel, python, busybox, modules, *, loader=LOADERS[0], link=None):
        self.work = work
        self.loader = loader
        self.kernel = work/"Image"
        raw = kernel.read_bytes()
        self.kernel.write_bytes(__import__("gzip").decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)
        self.root = work/"root"
        for name in ("bin", "dev", "proc", "sys", "mnt", "modules", "usr/bin", "usr/lib"):
            (self.root/name).mkdir(parents=True)
        (self.root/"lib").symlink_to("usr/lib")
        shutil.copy(busybox, self.root/"bin/busybox")
        # Use the Python executable matching the unpacked stdlib. The
        # signed-update verifier also invokes OpenSSL in the guest.
        versions = [p for p in (python/"usr/bin").iterdir()
                    if re.fullmatch(r"python3\.\d+", p.name) and p.is_file() and not p.is_symlink()
                    and (python/"usr/lib"/p.name).is_dir()]
        assert len(versions) == 1, "provide one guest Python and matching stdlib"
        shutil.copy(versions[0], self.root/"usr/bin/python3")
        shutil.copy(python/"usr/bin/openssl", self.root/"usr/bin/openssl")
        for name in (versions[0].name, "aarch64-linux-gnu"):
            shutil.copytree(python/"usr/lib"/name, self.root/"usr/lib"/name, symlinks=True)
        shutil.copy(python/"usr/lib/aarch64-linux-gnu/ld-linux-aarch64.so.1", self.root/"usr/lib/ld-linux-aarch64.so.1")
        for i, module in enumerate(modules):
            shutil.copy(module, self.root/f"modules/{i:02}.ko")
        (self.root/"init").write_text(INIT)
        (work/"press.c").write_text(PRESS)
        (work/"cut.c").write_text(rescue_guest.CUT)
        for name in ("press", "cut"):
            run("aarch64-linux-gnu-gcc", "-O1", "-w", "-static", work/f"{name}.c", "-o", self.root/name)
        for name in ("init", "press", "cut", "bin/busybox", "usr/bin/python3"):
            (self.root/name).chmod(0o755)
        if link:
            self.add_link(*link)
        self.archive()

    def add_link(self, bundle, public, one_try=True):
        """The files bird-update.py sends, and a build to install with it. Without
        ONE_TRY it selects at once, as the updaters of builds up to 38 do."""
        tool = self.root/"link/tool"
        tool.mkdir(parents=True)
        for name in bird_update.PARTS:
            if name == "themes.py" and not (bundle/"boot/update"/name).exists():
                # Builds up to 18 know no themes. bird-update.py asks which one is chosen.
                (tool/name).write_text("def chosen(flash):\n    return None\n")
                continue
            if name in ("wireless.py", "unlock.py") and not (bundle/"boot/update"/name).exists():
                continue  # Nor to look online, and their handheld.py does not ask for it.
            shutil.copy(bundle/"boot/update"/name, tool/name)  # They name the stand-ins.
        if not one_try:
            text = (tool/"offline.py").read_text()
            (tool/"offline.py").unlink()
            (tool/"offline.py").write_text(fallback_loaders(text, []))
        shutil.copy(ROOT/"bird-update.py", tool/"bird-update.py")
        shutil.copy(ROOT/"site/catalog.json", tool/"catalog.json")
        shutil.copy(public, tool/"key.pub")
        run("tar", "--format", "ustar", "-cf", self.root/"link/bundle.tar", "-C", bundle,
            *sorted(p.name for p in bundle.iterdir()))
        (self.root/"link/run").write_text(LINK)

    def press(self, card, keys, stage="tool", at="", *, label=None):
        return self.boot(card, f"{stage} keys={keys}", at=at, label=label)

    def offer(self, card, bundle, *, label=None):
        with tempfile.TemporaryDirectory(dir=self.work) as temp:
            tree = Path(temp)
            handheld.pack(bundle, tree/(bundle.name+handheld.SUFFIX))
            with ARCHIVING:  # Several cards at once.
                initrd = self.archive(tree, f"{tree.name}.initrd")
            try:
                assert "OFFERED" in self.boot(card, "offer", initrd.name, label=label)
            finally:
                initrd.unlink()

    def check_after_cut(self, card):
        """Observe extracted disposable volume copies; never repair the SD image."""
        with tempfile.TemporaryDirectory(prefix="update-cut-check-", dir=card.parent) as d:
            disks = []
            for name, at, size in (("boot", rescue_guest.FAT_AT, rescue_guest.FAT_SIZE),
                                   ("data", rescue_guest.FAT_AT+rescue_guest.FAT_SIZE, rescue_guest.DATA_SIZE)):
                part = Path(d)/name
                run("dd", f"if={card}", f"of={part}", "bs=1M", f"skip={at//MIB}", f"count={size//MIB}",
                    "conv=sparse", "status=none")
                disks.append(part)
            print(f"{card.name}: {check_disposable_cut(disks, allow_lost=True)}", flush=True)

    def card(self, name, tree):
        path = super().card(name, tree)
        with path.open("r+b") as f:
            f.seek(8192)
            f.write(self.loader)
        return path


def told(text):
    """What a guest said, without its list of files."""
    return [line for line in text.splitlines() if not line.startswith("FILE ")]


def expected(tree):
    return rescue_guest.expected(tree)


# Distinct signed part sets: a removed choice returns, retained parts change
# bytes, an existing feature becomes split, and a genuinely new extra waits.
CHAIN_PARTS = {
    "v1": {"books": [], "compat32": ["ports"], "ports": []},
    "v2": {"bluetooth": [], "compat32": ["ports"], "ports": [], "wifi": []},
    "v3": {"bluetooth": [], "books": [], "compat32": ["ports"], "ports": []},
}
CHAIN_EXTRAS = {"v1": (), "v2": ("bluetooth",), "v3": ("bluetooth",)}
INITIAL_CHOICES = b"bird-choices 1\nbooks\n-compat32\nports\n"
LATER_CHOICES = b"bird-choices 1\n-bluetooth\nbooks\n-compat32\nports\nwifi\n"


def part_payload(release, name):
    return f"test fixture {name} {release}\n".encode()


def rewrite(boot, name, body):
    """Give a release another version of a listed file, or none."""
    path, rows = boot/name, boot/"deploy-manifest.tsv"
    lines = rows.read_text().splitlines(keepends=True)
    at, = [i for i, line in enumerate(lines) if line.startswith(f"file\t{name}\t")]
    if body is None:
        path.unlink()
        del lines[at]
    else:
        path.write_bytes(body)
        size, sha = u.record(path)
        lines[at] = f"file\t{name}\t644\t{size}\t{sha}\n"
    rows.write_text("".join(lines))
    (boot/".complete").write_text(u.record(rows)[1]+"\n")


def committed(commit, path):
    found = subprocess.run(["git", "-C", ROOT, "show", f"{commit}:{path.relative_to(ROOT)}"], capture_output=True)
    return found.stdout if found.returncode == 0 else None


def known(commit):
    """How many of our loaders COMMIT's updater supports: the oldest ones."""
    text = committed(commit, ROOT/"kernel/rocknix/provision/offline.py").decode()
    has = [real in text for real in REAL]
    assert has == sorted(has, reverse=True) and has[0], "COMMIT knows a newer loader only"
    return sum(has)


def fallback_loaders(text, digests):
    """The updater with DIGESTS as the loaders that give a new build one try (docs/LOADER_SAFETY.md)."""
    text, count = re.subn(r"^FALLBACK_LOADERS = frozenset\([^)]*\)+$", f"FALLBACK_LOADERS = frozenset({digests!r})", text, flags=re.M)
    assert count == 1
    return text


def with_fallback(text, chip=False):
    """The guest's loader gives that try, and the clock chip's word is a file, unless the board has the chip."""
    text = fallback_loaders(text, DIGESTS[:1])
    for old, new in (("AT, OFFSET, FORM = 0x07000000, ", "AT, OFFSET, FORM = 0, "),
                     ("/proc/device-tree/compatible", "/run/board"),
                     ('"/dev/mem"', '"/run/word"'), ('"/dev/watchdog"', '"/dev/null"')) if not chip else ():
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return text


def prepare(work, count=2, *, parts=False, since=None, dress=None, packs=(), fallback=False):
    """parts: every build has optional parts, those of CHAIN_PARTS or {release: ({part: needs}, extras)}.
    since: the commit whose updater the first half of the builds carry, signed for the loaders it knows.
    packs: the builds with bird/ as one file.
    fallback: every build has a START, and an updater with_fallback(). "chip": on the emulated board.
    Without it no loader of the updater gives a try, and each choice writes the one selector.
    dress(name, boot, public) may change a release before it is signed."""
    u.LOADER, u.LOADER_BYTES = DIGESTS[0], len(LOADERS[0])
    supported = u.LOADERS = {digest: len(loader) for digest, loader in zip(DIGESTS, LOADERS)}
    first = dict(list(supported.items())[:known(since)]) if since else {}
    key = work/"release"
    run("openssl", "genrsa", "-out", key, "3072", stderr=subprocess.DEVNULL)
    run("openssl", "pkey", "-in", key, "-pubout", "-out", f"{key}.pub")
    public = Path(f"{key}.pub")
    tree = work/"tree"
    flash, data = tree/"boot", tree/"data"
    noise = random.Random(1)
    for number in range(1, count+1):
        name = f"v{number}"
        options = ["music"] if count == 2 or number == 1 else ["sys-gb"] if number == 2 else ["books"]
        fixture(work/name/"boot", work/name/"runtime", name, options,
                kernel=noise.randbytes(2*MIB), system=noise.randbytes(8*MIB), pack=name in packs or None,
                start=start_file() if fallback else None)
        if count > 2 and number > 1:
            # Different signed paths as well as different kernel/SYSTEM
            # bytes and packs: v3 removes v2's extra file.
            extra = f"bird/chain-{number}.txt"
            boot = work/name/"boot"
            put(boot, extra, f"build {number}\n".encode())
            rows = boot/"deploy-manifest.tsv"
            size, sha = u.record(boot/extra)
            rows.write_text(rows.read_text() + f"file\t{extra}\t644\t{size}\t{sha}\n")
        add_update(work/name/"boot", public)
        old = since is not None and number <= count//2
        if old:
            for file, source in handheld.parts().items():
                rewrite(work/name/"boot", "update/"+file, committed(since, source.resolve()))
        # The releases carry the names of the stand-ins.
        text = (work/name/"boot/update/offline.py").read_text()
        assert next(iter(REAL)) in text
        for real, digest in zip(REAL, DIGESTS):
            text = text.replace(real, digest)
        assert old or all(digest in text for digest in DIGESTS)
        if fallback:
            text = with_fallback(text, fallback == "chip")
        elif not old:
            text = fallback_loaders(text, [])  # As over a loader without that try.
        rewrite(work/name/"boot", "update/offline.py", text.encode())
        if dress:
            dress(name, work/name/"boot", public)
        u.LOADERS = first if old else supported
        if parts:
            runtime = work/name/"runtime"
            shutil.rmtree(runtime/"packs")
            (runtime/"components.json").unlink()
            needs, extras = (CHAIN_PARTS[name], CHAIN_EXTRAS[name]) if parts is True else parts[name]
            for part in needs:
                put(runtime, u.pack_file(part), part_payload(name, part) if parts is True else noise.randbytes(300000))
            u.sign_build(work/name, key, number, number-1, needs, extras)
        else:
            u.sign_build(work/name, key, number, number-1)
    u.LOADERS = supported
    (flash/"bird").mkdir(parents=True)  # Where a card's running build puts its small files.
    put(data, "Bird/layout", b"bird-layout-v1-A\n")
    put(data, "ROMS/GB/Test.sav", b"saved")
    if count > 2:
        # Same user-owned export schema as test-data-preservation, aligned
        # to this chain's actual initial release and component selection.
        options, packs = u.resolve(["music"])
        config = dict(schema=1, release="v1", preset="ultra-minimal", options=options, packs=packs,
                      background="bird-theme", backgroundColor="#123456", menu="list")
        put(flash, "bird-config.json", (json.dumps(config, indent=2)+"\n").encode())
        put(data, "Bird/state/favorites.txt", b"GB/Test.gb\n")
        put(data, "States/GB/Test.state", b"state")
        put(data, "ROMS/GB/Test.gb", b"original generated game bytes")
    put(data, u.STORAGE, STORAGE_SEED)
    boot, runtime = u.paths(flash, data, "v1")
    shutil.copytree(work/"v1/boot", boot)
    shutil.copytree(work/"v1/runtime", runtime)
    if parts is True:
        (runtime/u.pack_file("compat32")).unlink()
        put(data, u.CHOICES, INITIAL_CHOICES)
        put(data, "Bird/state/recent.txt", b"GB/Test.gb\n")
        put(data, "Bird/state/recent-games", b"18\n")
    for name in u.BUILD_MEMBERS:
        shutil.copyfile(work/"v1"/name, data/"Bird/runtime"/f"v1.{name}")
    put(flash, u.SELECTOR, (boot/u.SELECTOR).read_bytes())
    return tree, public


def storage_hash():
    digest = hashlib.sha256(STORAGE_SEED)
    remaining = STORAGE_SIZE - len(STORAGE_SEED)
    zeros = bytes(MIB)
    while remaining:
        length = min(remaining, len(zeros))
        digest.update(zeros[:length])
        remaining -= length
    return digest.hexdigest()


def check(guest, card, text, result, running, want, storage, extra=(), *, cut=False, screen=True):
    found, _ = rescue_guest.files(text)
    for name in extra:
        found.pop(name, None)
    problem = {k for k in found.keys() | want.keys() if found.get(k) != want.get(k)}
    assert (f"RESULT {result}\n" in text and f"RUNNING {running}\n" in text and not problem
            and "FLASH ro 1\n" in text and f"FRAME {1382400*screen}\n" in text
            and f"STORAGE {STORAGE_SIZE} {storage}\n" in text), (
        card.name, problem, [line for line in text.splitlines() if not line.startswith("FILE ")])
    (guest.check_after_cut if cut else guest.check_volumes)(card)


def main(kernel, python, busybox, *modules):
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        tree, public = prepare(work)
        flash, data = tree/"boot", tree/"data"
        storage = storage_hash()
        intact = expected(tree)
        handheld.pack(work/"v2", data/("v2"+handheld.SUFFIX))
        offered = expected(tree)

        # What the card must hold afterwards, made with the same host steps.
        after = work/"after"
        shutil.copytree(tree, after)
        os.truncate(after/"data"/u.STORAGE, 256*MIB)
        u.install_build(after/"boot", after/"data", work/"v2", public)
        (after/"data"/("v2"+handheld.SUFFIX)).unlink()
        installed = expected(after)
        went_back = {**installed, "f/"+u.SELECTOR: intact["f/"+u.SELECTOR]}
        u.accept_build(after/"boot", after/"data", public)
        kept = expected(after)

        guest = Guest(work, kernel, python, busybox, modules)
        fresh = guest.card("fresh", tree)

        def copy(name, source):
            card = work/name
            run("cp", "--sparse=always", source, card)
            return card

        card = copy("cancel", fresh)
        check(guest, card, guest.press(card, "B"), 0, "v1", offered, storage)
        print("ok cancel", flush=True)
        card = copy("install", fresh)
        check(guest, card, guest.press(card, "A"), 10, "v1", installed, storage)
        print("ok install", flush=True)
        back = copy("back", card)
        check(guest, back, guest.press(back, "BA"), 10, "v2", went_back, storage)
        print("ok go-back", flush=True)
        check(guest, card, guest.press(card, "AA"), 0, "v2", kept, storage)
        print("ok keep", flush=True)

        # A BIRD nearly full of holes, where only one takes KERNEL whole. Then none.
        holed, split = copy("holed", fresh), copy("split", fresh)
        guest.punch(holed, True)
        guest.punch(split, False)
        for source, most in ((holed, 1), (split, 9)):
            card = copy(source.name+"-install", source)
            text = guest.press(card, "A")
            check(guest, card, text, 10, "v1", installed, storage)
            pieces = guest.kernel_pieces(card, "v2")
            assert 0 < pieces <= most and f"kernel pieces: {pieces}\n" in text, (pieces, most)
            print(f"ok {card.name}: kernel pieces {pieces}", flush=True)
        card = work/"holed-install"
        back = copy("holed-back", card)
        check(guest, back, guest.press(back, "BA"), 10, "v2", went_back, storage)
        check(guest, card, guest.press(card, "AA"), 0, "v2", kept, storage)
        print("ok holed-go-back, holed-keep", flush=True)

        def cut(job):
            name, at, keys, source = job
            text = guest.cut(lambda: copy(name, source), f"cut keys={keys}", at)
            card = work/name
            assert "RESULT" not in text, text[-3000:]
            # Use Tools > Update until the new build is kept.
            for _ in range(3):
                text = guest.press(card, "AA")
                found, _ = rescue_guest.files(text)
                found.pop("d/v2"+handheld.SUFFIX, None)
                if found == kept:
                    assert f"STORAGE {STORAGE_SIZE} {storage}\n" in text, text[-3000:]
                    guest.check_after_cut(card)
                    assert source != holed or guest.kernel_pieces(card, "v2") == 1, name
                    card.unlink()
                    return f"ok {name}"
                assert "RESULT 10\n" in text or "RESULT 0\n" in text, [
                    line for line in text.splitlines() if not line.startswith("FILE ")]
            raise AssertionError((name, [k for k in found.keys() | kept.keys() if found.get(k) != kept.get(k)]))

        incoming = "data/Bird/incoming/update/"
        jobs = [(name, at, "A", fresh) for name, at in {
            "cut-unpacking": "+"+incoming+"runtime/"+u.SYSTEM,
            "cut-system-writing": "+data/Bird/runtime/.v2.installing/.bird-write",
            "cut-kernel-written": "+bird-releases/.v2.installing/KERNEL",
            "cut-tree-complete": "+bird-releases/.v2.installing/.complete",
            "cut-selector-writing": "+extlinux/.bird-write",
            "cut-unpacked-gone": "-"+incoming+"build.json"}.items()]
        jobs.append(("cut-keep", "-data/Bird/runtime/v1/"+u.SYSTEM, "A", copy("unkept", fresh)))
        check(guest, jobs[-1][3], guest.press(jobs[-1][3], "A"), 10, "v1", installed, storage)
        jobs += [("holed-"+name, "+bird-releases/.v2.installing/"+at, "A", holed) for name, at in {
            "cut-gap": u.GAP, "cut-kernel-writing": u.SCRATCH, "cut-kernel-written": "KERNEL"}.items()]
        with ThreadPoolExecutor(rescue_guest.guest_jobs()) as pool:
            for line in pool.map(cut, jobs):
                print(line, flush=True)


def link(commit, kernel, python, busybox, *modules):
    """v1 and v2 stand for the two old builds on the card, v2 running. v3 comes
    over the developer link, v4 through v3's Tools > Update."""
    count = known(commit)
    assert count < len(REAL), "COMMIT knows every loader"
    ours = DIGESTS[count]  # The one on the card.
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        tree, public = prepare(work, 4, since=commit)
        flash, data = tree/"boot", tree/"data"
        storage = storage_hash()

        # What the card must hold after each step, made with the same host steps.
        os.truncate(data/u.STORAGE, STORAGE_SIZE)
        u.install_build(flash, data, work/"v2", public)
        before = expected(tree)
        after = work/"after"
        shutil.copytree(tree, after)
        os.truncate(data/u.STORAGE, len(STORAGE_SEED))
        states = []
        for step in (u.accept_build, lambda *a: u.install_build(*a[:2], work/"v3", a[2], loader=ours),
                     u.accept_build, lambda *a: u.install_build(*a[:2], work/"v4", a[2], loader=ours)):
            step(after/"boot", after/"data", public)
            states.append(expected(after))
        accepted, installed, kept, later = states
        went_back = {**installed, "f/"+u.SELECTOR: accepted["f/"+u.SELECTOR]}

        guest = Guest(work, kernel, python, busybox, modules, loader=LOADERS[count], link=(work/"v3", public))
        fresh = guest.card("fresh", tree)

        def copy(name, source):
            card = work/name
            run("cp", "--sparse=always", source, card)
            return card

        def over_link(card, action, result, running, want, words):
            text = guest.press(card, "", f"tool link={action}")
            assert words in text, told(text)
            check(guest, card, text, result, running, want, storage, screen=False)

        def refuses(card, want, words):
            text = guest.press(card, "B")
            assert words in text, told(text)
            check(guest, card, text, 1, "v2", want, storage)

        sent = {"d/Bird/incoming/update/"+name: sha for name, (_, sha) in u.inventory(work/"v3").items()}
        card = copy("card", fresh)
        refuses(card, before, "supported loader")
        print("ok the old build's Tools > Update refuses, and changes nothing", flush=True)
        over_link(card, "install", 1, "v2", {**before, **sent}, "accept or switch back the previous update first")
        print("ok link install refuses while an older build is there", flush=True)
        over_link(card, "accept", 0, "v2", {**accepted, **sent}, '"action":"accepted"')
        print("ok link accept", flush=True)
        ready = copy("ready", card)
        if count > 1:  # Builds since 16 leave the loader to the build that comes.
            alone = copy("alone", card)
            guest.offer(alone, work/"v3")
            check(guest, alone, guest.press(alone, "A"), 10, "v2", installed, storage)
            alone.unlink()
            print("ok the old build alone takes the next one in Tools > Update", flush=True)
        over_link(card, "install", 0, "v2", installed, '"kernel_extents":1')
        print("ok link install", flush=True)
        back = copy("back", card)
        check(guest, back, guest.press(back, "BA"), 10, "v3", went_back, storage)
        refuses(back, went_back, "supported loader")
        print("ok go back from Tools > Update, where the old build refuses again", flush=True)
        over_link(back, "install", 0, "v2", installed, '"action":"installed"')
        over_link(back, "revert", 0, "v3", went_back, '"action":"reverted"')
        over_link(back, "install", 0, "v2", installed, '"action":"installed"')
        print("ok link install after going back, link revert, and again", flush=True)
        unkept = copy("unkept", card)
        check(guest, card, guest.press(card, "AA"), 0, "v3", kept, storage)
        print("ok keep from Tools > Update", flush=True)
        guest.offer(card, work/"v4")
        check(guest, card, guest.press(card, "A"), 10, "v3", later, storage)
        print("ok the next update from Tools > Update", flush=True)

        def cut(job):
            name, stage, at, source = job
            text = guest.cut(lambda: copy(name, source), stage, at)
            card = work/name
            assert "RESULT" not in text, text[-3000:]
            # The same steps again, by the build that starts, until v3 is kept.
            for _ in range(4):
                selector = run("mtype", "-i", f"{card}@@{rescue_guest.FAT_AT}", "::/"+u.SELECTOR,
                               stdout=subprocess.PIPE).stdout.decode()
                if "bird_release=v3" in selector:
                    text = guest.press(card, "AA")
                else:
                    text = guest.press(card, "", "tool link=accept")
                    assert "RESULT 0\n" in text, (name, told(text))
                    text = guest.press(card, "", "tool link=install")
                assert "RESULT 0\n" in text, (name, told(text))
                found, _ = rescue_guest.files(text)
                if found == kept:
                    assert f"STORAGE {STORAGE_SIZE} {storage}\n" in text, text[-3000:]
                    guest.check_after_cut(card)
                    card.unlink()
                    return f"ok {name}"
            raise AssertionError((name, [k for k in found.keys() | kept.keys() if found.get(k) != kept.get(k)]))

        incoming = "data/Bird/incoming/update/"
        jobs = [("cut-accept-"+name, "cut link=accept", at, fresh) for name, at in {
            "boot": "-bird-releases/v1/KERNEL", "system": "-data/Bird/runtime/v1/"+u.SYSTEM,
            "description": "-data/Bird/runtime/v1."+u.BUILD_MEMBERS[0]}.items()]
        jobs += [("cut-"+name, "cut link=install", at, ready) for name, at in {
            "sending": "+"+incoming+"runtime/"+u.SYSTEM,
            "system-writing": "+data/Bird/runtime/.v3.installing/.bird-write",
            "kernel-written": "+bird-releases/.v3.installing/KERNEL",
            "tree-complete": "+bird-releases/.v3.installing/.complete",
            "selector-writing": "+extlinux/.bird-write",
            "sent-files-gone": "-"+incoming+"build.json"}.items()]
        jobs.append(("cut-keep", "cut keys=A", "-data/Bird/runtime/v2/"+u.SYSTEM, unkept))
        with ThreadPoolExecutor(rescue_guest.guest_jobs()) as pool:
            for line in pool.map(cut, jobs):
                print(line, flush=True)


def later(kernel, python, busybox, *modules, since=None):
    path = importlib.import_module("test-update-path")
    sys.path.insert(0, str(ROOT/"tools/system"))
    steps = importlib.import_module("check-update-path")
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        ours = (path.PARTS, ())
        tree, public = prepare(work, parts=dict(v1=ours, v2=ours), since=since)
        bundle, tools = work/"v2", work/"tools"
        for name in u.BUILD_MEMBERS:
            (bundle/name).unlink()
        shutil.copytree(bundle/"boot/update", tools)
        path.make_later(bundle, tools)
        rows = bundle/"boot/deploy-manifest.tsv"
        real = {"KERNEL", "dtb.img", u.SYSTEM}
        kept = [line for line in rows.read_text().splitlines(keepends=True)
                if not line.startswith("input\t") or line.split("\t")[1] in real]
        size, sha = u.record(bundle/"runtime"/u.SYSTEM)
        kept += [f"input\t{name}\t644\t{size}\t{sha}\tfixture\n" for name in sorted(path.later_inputs() - real)]
        rows.write_text("".join(kept))
        path.seal(bundle, tools, work/"release", 2, 1)
        # The same steps in folders say which files have to be on the card.
        card = work/"oracle"
        shutil.copytree(tree/"boot", card/"flash")
        shutil.copytree(tree/"data", card/"data")
        os.truncate(card/"data"/u.STORAGE, STORAGE_SIZE)
        steps.around(card)
        guest = Guest(work, kernel, python, busybox, modules)
        disk = guest.card("later", tree)
        for name, offer, keys, status, running in (
                ("the older updater installs it", True, "A", 10, "v1"), ("it goes back to the older one", False, "BA", 10, "v2"),
                ("the older one installs it over itself", True, "A", 10, "v1"), ("it stays", False, "AA", 0, "v2")):
            if offer:
                guest.offer(disk, bundle)
                handheld.pack(bundle, card/"data"/("v2"+handheld.SUFFIX))
            assert steps.running(card) == running
            code, said = steps.step(card, DIGESTS[0], keys)
            assert code == status, (name, said)
            (card/"flash").rename(card/"boot")
            want = expected(card)
            (card/"boot").rename(card/"flash")
            check(guest, disk, guest.press(disk, keys), status, running, want, storage_hash())
            print("ok", name, flush=True)


def snapshot_chain(state, destination, public, running, storage):
    """Copy an exact pre-operation inventory, with the normal STORAGE seed.

    Guest.prepare reconstructs the 256 MiB sentinel from these bytes. Avoid
    copying or archiving 256 MiB of zeros in the disposable initramfs.
    """
    source = state/"data"/u.STORAGE
    assert u.record(source) == [STORAGE_SIZE, storage]
    with source.open("rb") as f:
        assert f.read(len(STORAGE_SEED)) == STORAGE_SEED
    shutil.copytree(state, destination, ignore=lambda root, names:
        [source.name] if Path(root) == source.parent else [])
    put(destination/"data", u.STORAGE, STORAGE_SEED)
    assert expected(destination) == expected(state)
    # Verify the exact logical file that the guest's normal prepare step
    # recreates, then leave the compact sentinel for that step.
    replica = destination/"data"/u.STORAGE
    os.truncate(replica, STORAGE_SIZE)
    assert u.record(replica) == [STORAGE_SIZE, storage]
    boot, data = destination/"boot", destination/"data"
    assert u.installed_build(boot, data, public)["release"] == running
    retained = u.stored_builds(data)
    assert retained == u.stored_builds(state/"data")
    for release in retained:
        assert u.installed_build(boot, data, public, release)["release"] == release
    os.truncate(replica, len(STORAGE_SEED))


def chain_plan(work, tree, public, *, snapshot_before=None, parts=False):
    """Host oracle, using the production signed-build operations on fixtures.

    The guest must independently produce the same file inventories. The
    offered files are legitimate synthetic signed updates, not bootable OS
    artifacts. All three payloads and their listed trees differ.
    """
    assert snapshot_before is None or snapshot_before in CHAIN_STEPS
    state = work/"chain-oracle"
    shutil.copytree(tree, state)
    flash, data = state/"boot", state/"data"
    os.truncate(data/u.STORAGE, STORAGE_SIZE)
    storage = storage_hash()
    assert u.record(data/u.STORAGE) == [STORAGE_SIZE, storage]
    bundles = {name: work/name for name in ("v1", "v2", "v3")}
    descriptions = {n: u.verify_build(bundle, public) for n, bundle in bundles.items()}
    assert len({d["boot"]["KERNEL"][1] for d in descriptions.values()}) == 3
    assert len({d["runtime"][u.SYSTEM][1] for d in descriptions.values()}) == 3
    assert "bird/chain-2.txt" in descriptions["v2"]["boot"]
    assert "bird/chain-2.txt" not in descriptions["v3"]["boot"]
    if parts:
        assert all(desc["packs"] == CHAIN_PARTS[name]
                   and tuple(desc.get("extras", ())) == CHAIN_EXTRAS[name]
                   for name, desc in descriptions.items())
    else:
        assert len({tuple(d["options"]) for d in descriptions.values()}) == 3
    user_paths = ("ROMS/GB/Test.sav", "Bird/state/favorites.txt",
                  "States/GB/Test.state", "ROMS/GB/Test.gb")
    if parts:
        user_paths += ("Bird/state/recent.txt", "Bird/state/recent-games")
    user = {name: u.record(data/name) for name in user_paths}
    config = u.record(flash/"bird-config.json")
    cases = []

    # Independent expectations, not derived from wanted_packs(). Include
    # retained rollback trees, not merely the selected release. The choice
    # record stays user-owned across switching/retirement, including names no
    # longer in the current description.
    part_sets = {"v1": {"books", "ports"}, "v2": {"ports", "wifi"},
                 "v3": {"books", "ports"}}
    retained_parts = {
        "skip-v2": ("v1",), "install-v2": ("v1", "v2"),
        "switch-back-v1": ("v1", "v2"), "reinstall-v2": ("v1", "v2"),
        "keep-v2": ("v2",), "refuse-old-v1": ("v2",),
        "install-v3": ("v2", "v3"), "keep-v3": ("v3",),
    }

    def check_parts(name):
        retained = retained_parts[name]
        assert u.stored_builds(data) == list(retained), name
        for release in retained:
            runtime = u.paths(flash, data, release)[1]
            found = {p.stem: p.read_bytes() for p in (runtime/"packs").glob("*.birdpack")}
            assert found == {part: part_payload(release, part)
                             for part in part_sets[release]}, (name, release, found)
            assert u.installed_build(flash, data, public, release) == descriptions[release]
        assert (data/u.CHOICES).read_bytes() == (
            INITIAL_CHOICES if name == "skip-v2" else LATER_CHOICES), name

    def step(name, keys, status, active, *, offer=None, operation=None, refusal=None):
        running = u.installed_build(flash, data, public)["release"]
        if offer:
            for v in bundles:
                (data/(v+handheld.SUFFIX)).unlink(missing_ok=True)
            handheld.pack(bundles[offer], data/(offer+handheld.SUFFIX))
        if name == snapshot_before:
            snapshot_chain(state, work/"chain-selected", public, running, storage)
        if refusal:
            before = expected(state)
            try:
                u.install_build(flash, data, bundles[offer], public)
            except ValueError as exc:
                assert refusal in str(exc), str(exc)
            else:
                raise AssertionError(f"{name}: host accepted incompatible sequence")
            assert expected(state) == before, name
        elif operation == "install":
            u.install_build(flash, data, bundles[offer], public)
            with zipfile.ZipFile(data/(offer+handheld.SUFFIX)) as archive:  # As the handheld's updater does.
                handheld.keep_left_out(types.SimpleNamespace(data=data), descriptions[offer], archive)
            (data/(offer+handheld.SUFFIX)).unlink()
        elif operation == "revert":
            u.revert_build(flash, data, public)
        elif operation == "accept":
            u.accept_build(flash, data, public)
        else:
            raise ValueError(operation)
        assert u.installed_build(flash, data, public)["release"] == active, name
        assert {n: u.record(data/n) for n in user_paths} == user, name
        assert u.record(flash/"bird-config.json") == config, name
        assert u.record(data/u.STORAGE) == [STORAGE_SIZE, storage], name
        if parts:
            check_parts(name)
        cases.append((name, offer, keys, status, running, expected(state)))

    step("skip-v2", "A", 0, "v1", offer="v3", refusal="build skipped")
    step("install-v2", "X" if parts else "A", 10, "v2", offer="v2", operation="install")
    step("switch-back-v1", "BA", 10, "v1", operation="revert")
    step("reinstall-v2", "A", 10, "v2", offer="v2", operation="install")
    step("keep-v2", "AA", 0, "v2", operation="accept")
    step("refuse-old-v1", "A", 0, "v2", offer="v1", refusal="older build")
    step("install-v3", "A", 10, "v3", offer="v3", operation="install")
    step("keep-v3", "AA", 0, "v3", operation="accept")
    assert tuple(case[0] for case in cases) == CHAIN_STEPS
    assert snapshot_before is None or (work/"chain-selected").is_dir()
    assert u.stored_builds(data) == ["v3"]
    assert not (flash/"bird-releases/v2").exists()
    return cases, storage


def chain(kernel=None, python=None, busybox=None, *modules, selected=None, parts=False):
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        tree, public = prepare(work, count=3, parts=parts)
        cases, storage = chain_plan(work, tree, public, snapshot_before=selected, parts=parts)
        if selected:
            tree = work/"chain-selected"
            cases = [case for case in cases if case[0] == selected]
            assert len(cases) == 1
            print(f"HOST oracle prepared pre-{selected}: {len(expected(tree))} files, signed running build; full STORAGE hash", flush=True)
        if kernel is None:
            for name, _, _, _, _, want in cases:
                print(f"host oracle {name}: {len(want)} files, full STORAGE hash", flush=True)
            return
        guest = Guest(work, kernel, python, busybox, modules)
        card = guest.card(f"oracle-{selected}" if selected else "chain", tree)
        if selected:
            print(f"GUEST separate oracle-prepared card: {selected} only (not same-card continuation)", flush=True)
        for name, offer, keys, status, running, want in cases:
            # Selected-mode tree already includes the exact offer, if any.
            if offer and not selected:
                guest.offer(card, work/offer, label=f"{name}:offer")
            check(guest, card, guest.press(card, keys, label=name), status, running, want, storage)
            print(f"ok {'oracle-prepared step' if selected else 'chain'} {name}: {len(want)} files, full STORAGE hash", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--chain", action="store_true", help="run the three-build guest chain")
    cli.add_argument("--chain-plan", action="store_true", help="host oracle only; no guest")
    cli.add_argument("--chain-parts", action="store_true", help="use signed optional parts in chain mode")
    cli.add_argument("--chain-step", choices=CHAIN_STEPS, help="separate oracle-prepared selected step")
    cli.add_argument("--later", action="store_true", help="a build of a time to come, on today's updater")
    cli.add_argument("--since", metavar="COMMIT", help="with --later: on COMMIT's updater")
    cli.add_argument("--link", metavar="COMMIT", help="a card with the second loader, on COMMIT's updater")
    cli.add_argument("paths", type=Path, nargs="*")
    args = cli.parse_args()
    if args.chain_plan and not args.chain and not args.paths:
        chain(selected=args.chain_step, parts=args.chain_parts)
    elif len(args.paths) < 3 or args.chain_plan or ((args.chain_step or args.chain_parts) and not args.chain):
        cli.error("provide KERNEL PYTHON_ROOT BUSYBOX [MODULE.ko ...], or --chain-plan; --chain-step and --chain-parts require chain mode")
    elif args.later:
        later(*args.paths, since=args.since)
    elif args.link:
        link(args.link, *args.paths)
    elif args.chain:
        chain(*args.paths, selected=args.chain_step, parts=args.chain_parts)
    else:
        main(*args.paths)
