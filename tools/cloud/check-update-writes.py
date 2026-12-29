#!/usr/bin/env python3
"""Lose power after every single card write of an update, and look what starts.

usage: check-update-writes.py [--only NAME,...] [--keep DIR] [--shuffle] [--pack old|new|both] [--since COMMIT]
           [--other panel2|rgsp]
           [--start QEMU UBOOT_DIRECTORY IMAGE DTB DOSFSTOOLS [--bird-boot DIRECTORY]]
           KERNEL PYTHON_ROOT BUSYBOX [MODULE.ko ...]
       check-update-writes.py --new BUNDLE --keys PUBLIC [--old BUNDLE] [--only ...] [--keep DIR]
           [--start QEMU UBOOT_DIRECTORY [--loader FILE]] KERNEL PYTHON_ROOT BUSYBOX [MODULE.ko ...]

KERNEL, PYTHON_ROOT, BUSYBOX and the modules are as for check-update-guest.py.
Each case (install, install on a BIRD full of holes, go back, install again,
keep, and the rescue tool's repair and go back, then the same with an added theme
chosen, and choosing, changing, renewing and leaving one, and deleting and adding an
emulator, with RetroArch and without) runs once in a guest
that logs its card writes. The host replays the log. After every write, and every sector
of a write to a file table or folder, it takes the card as a power cut would
leave it and asks:

  the loader  the selector names a complete build and the three files the
              loader reads are whole, before anything checks the card. With a
              theme that is the archive made for it
  /init       the same after its `fsck.fat -p -a`, for every file of the build
              on BIRD and BIRD-DATA, with no more than LOST bytes lost (one new file
              on its way, or the old build or a theme's archive
              being deleted, can be more; the owner's next step has to give that back)
  the owner   installing and keeping the update afterwards ends with exactly
              the files of an undisturbed one. From the worst cards of an
              install the guest does this too

along-install takes an update file from the card, with a newer version of a language this
card has inside it and one of a look beside it. along-wifi gets all three from the page.
along-later adds the two to a card that has the new build already.

wifi-install gets the update from a page that the guest only pretends to have
(the guest does the background job's work between two visits to Updates),
installs it, and after a cut goes on with nothing but A in Updates. With --testers the card is a
tester's (docs/ONE_BUILD_UPDATE.md): the page is encrypted, the first download breaks off inside a
piece, the second brings a changed byte, and the third is right.

The try- cases have a loader that gives a new build one try (docs/LOADER_SAFETY.md) and an
updater that knows it: installing, the start that keeps it, one that failed, keeping, going
back, taking the try back, staying with the loader's spare and trying the other build again. There extlinux.conf may name only a build that has run, trial.conf
only a whole one and spare.conf only one that has run, and the owner goes on from every card
with the clock chip's word lost, armed and failed.

A repair is exempt from the first two until it is done: the build it repairs
is damaged. Its selector has to stay readable all the same.
repair-file takes the files from the .birdupdate on BIRD-DATA (L2+R2, then A).

--start also starts Linux from the worst of those cards, twice in a row,
through our own U-Boot proper (build-proper.sh) on the h700-qemu.patch board,
with the early archive's own check of BIRD. IMAGE needs the H616 card, clock and
power-chip drivers, vfat and exfat. DTB is the RG35XX-SP's from the same tree.
DOSFSTOOLS is the pinned source. The first stage and BL31 are not in it.

--new takes a real signed build in place of the small ones, with its own updater,
which bird-update.py of this checkout starts, and its own rescue tool.
A folder "along" beside BUNDLE is what was signed to come with it.
--old is the build it updates. The cases with a theme need a build's private key
and are left out. Without --old a small build stands in, and the rescue
tool can't go back to that, because it is signed with a key of its own. The
card's loader is random bytes, and the updater is told that they are a loader
the build is signed for. With --start the build's own kernel, device tree and
early archive start, and count if they reach /init with nothing going wrong
in the next 20 s. --bird-boot starts them through bird-boot in U-Boot's place,
with U-Boot behind it, and fails if U-Boot had to help. DIRECTORY is what
kernel/bird-boot/build.sh made with that u-boot-dtb.bin and sector 1024. SYSTEM needs a complete guest start, not this board.
--loader FILE starts real builds through a whole loader file, as it lies on a card
from sector 16 on. A build whose KERNEL is two halves (from 26 on) starts no other way.
update-writes-docker.sh runs all of it in a container.

--pack makes bird/ one file (docs/BIRD_PACK.md) in the old build, the new one or
both. The guest has the running build's mounted while the updater works. --since
gives the old build COMMIT's updater and rescue tool, and adds what it does by
itself: Tools > Update with the new build offered (old-install, old-install-again
after going back), keeping it, which removes the new one (old-keep), and its
repair with the new one beside it (repair-old). No themes then.

--other makes both builds hold a second start file and tree (docs/UNIT_SETUP.md), and
the card one that starts with them: panel2 for the revised screen, rgsp for an RG SP.
A card that ends up with the ordinary start file fails.

--shuffle gives the guest a card with a write cache, which may store the writes
between two flushes in any order. Instead of every cut it looks at the cards with
one or two of those writes missing, or one there before all others. A card with a
file whose blocks are marked free is allowed if the file is the update's own
temporary one: the next step moves it out of the way, which is tried with new saves.

A card may tear a write inside a sector, or say that it stored what it only
cached. Neither is tried. Needs fsck.fat and what check-update-guest.py needs.
"""
import argparse
import contextlib
from array import array
import base64
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import functools
import gzip
import hashlib
import importlib
import io
import itertools
import json
import mmap
import os
from pathlib import Path
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace

update_guest = importlib.import_module("check-update-guest")
rescue_guest = update_guest.rescue_guest
u, run, MIB = rescue_guest.u, rescue_guest.run, rescue_guest.MIB
rescue, card_map = rescue_guest.rescue, importlib.import_module("card_map")
handheld = importlib.import_module("handheld")
sys.path.append(str(update_guest.ROOT/"kernel/rocknix/tests"))
from seal import seal  # noqa: E402
themes = importlib.import_module("themes")
FAT_AT, FAT_SIZE = rescue_guest.FAT_AT, rescue_guest.FAT_SIZE
DATA_AT = FAT_AT + FAT_SIZE
wireless = handheld.wireless
WIFI = "wifi-install"  # Get the update from a pretend release page and install it, all with A.
ALONG = {"along-install", "along-wifi", "along-later"}  # With a look and a language that come along.
PAGE = {WIFI, *ALONG}  # Only A is pressed.
OLD = {"old-install", "old-install-again", "old-keep"}  # With --since.
PARTS = {"part-delete": "part-delete-core-gb", "part-delete-last": "part-delete-core-gb", "part-add": "part-add-core-gb",
         "part-install": "install", "part-into-system": "install", "part-out-of-system": "install"}
# In builds of their own, whose emulators are parts, and the last two in one of them only (docs/CHOICES.md, LAYOUT).
TRY = {"try-install": "v1", "try-start": "v1 v2", "try-failed-change": "v1", "try-install-again": "v1", "try-keep": "v1 v2",
       "try-go-back": "v1 v2", "try-keep-old": "v1 v2", "try-spare": "v1 v2", "try-spare-again": "v1 v2", "try-keep-armed": "v1", "try-go-back-armed": "v1",
       "try-install-usb": "v1 v2", "try-rescue-go-back": "v1 v2",
       "try-theme-install": "v1", "try-theme-start": "v1 v2", "try-theme-go-back": "v1 v2"}  # And the builds that have run by then.
AGAIN = {"install", "install-holes", "install-again", "keep", "keep-old", *PAGE, *OLD, *PARTS, *TRY}  # Played on and done again.
OFFERED = (handheld.SUFFIX, ".birdapp", ".birdlang")  # At the top of the drive.
PAIRS = 10  # Writes between two flushes of which any two are left out.
LOST = MIB  # A lost kernel would be more.
SHM = os.environ.get("BIRD_WRITES_DIR", "/dev/shm")  # Cards and trees being looked at.
STARTED = 20  # Seconds a real build runs on after /init.
LOADED = ("KERNEL", "dtb.img", "bird-initramfs.cpio.gz")
OWN_START = u.SELECTOR  # The build's start file that this card uses. --other changes both.

# The /init of the builds that are really started.
INIT = r"""#!/bin/busybox sh
/bin/busybox --install -s /bin
export PATH=/bin
mkdir -p /sys; mount -t devtmpfs dev /dev; mount -t proc proc /proc; mount -t sysfs sys /sys
# The board's empty slot may be counted first.
i=0; until [ -b /dev/mmcblk0p2 ] || [ -b /dev/mmcblk1p2 ]; do i=$((i+1)); [ $i -lt 600 ] || break; usleep 100000; done
card=/dev/mmcblk0; [ -b ${card}p2 ] || card=/dev/mmcblk1
fsck.vfat -p -a ${card}p1 >/fsck.txt 2>&1; echo "CHECKED $?"; cat /fsck.txt
mkdir -p /flash /birddata
mount -t vfat -o ro,noatime ${card}p1 /flash; mount -t exfat -o ro ${card}p2 /birddata
for a in $(cat /proc/cmdline); do case $a in bird_release=*) release=${a#*=};; esac; done
echo "RUNNING $release $(cat /release)"
echo "MENU $(tail -n 1 /opt/bird/bird-launcher)"
echo "LOADER $(tr '\\0' ' ' </sys/firmware/devicetree/base/chosen/bird,boot-loader)"
cd /flash/bird-releases/$release &&
	[ "$(sha256sum deploy-manifest.tsv | cut -d' ' -f1)" = "$(cat .complete)" ] &&
	sed -n 's/^file\t\([^\t]*\)\t[^\t]*\t[^\t]*\t\(.*\)$/\2  \1/p' deploy-manifest.tsv | sha256sum -c - >/sums.txt 2>&1 &&
	system=$(sed -n 's/^input\tROCKNIX-SYSTEM\t[^\t]*\t[^\t]*\t\([^\t]*\)\t.*/\1/p' deploy-manifest.tsv) &&
	echo "$system  /birddata/Bird/runtime/$release/ROCKNIX-SYSTEM" | sha256sum -c - && echo WHOLE || grep -v OK /sums.txt
cd /; umount /flash; umount /birddata; sync
echo END
while :; do sleep 1; done
"""

# A theme's step with the updater's files, as Tools > Themes and the app store
# take it after their questions (themes.run). SCOPE stands for bird-scope, which
# mounts a package and names a file in it.
THEME = """import sys
sys.path.insert(0, "/run/bird-update/tool")
import themes
from handheld import Card
step, _, theme = sys.argv[1].partition("-")
card = Card()
if step == "welcome":  # A power off on a new card: themes.py start.
    themes.start_look(card)
    why = None
else:
    why = card.change({"use": themes.use, "renew": themes.renew, "leave": themes.leave}[step], card.running,
                      *[theme] * (step == "use"), card.work)
if why:
    sys.exit(why)
"""
SCOPE = """#!/bin/sh
number=$(sed -n "s/^app\t$2\t\\([0-9]*\\)\t.*/\\1/p" /storage/bird-data/Bird/apps/installed.tsv)
echo "/link/themes/$2-$number/bin/menu"
"""
# The program a new card starts with is a package as a theme is (apps/welcome/start).
THEMES = "plain-1", "plain-2", "other-7", f"{themes.WELCOME_START}-1", f"{themes.OWN_APP}-3"
TESTERS_KEY = bytes(range(32))
PIECE = 1 << 20  # Of an encrypted update, for the small builds here.
DIGITS = b"2071\n"  # What the look "plain" keeps on the card for its first picture.
# Wi-Fi and curl for WIFI: the page is a folder in the guest.
PHONE = """#!/bin/sh
echo ready 192.168.0.9 locked
cat >/dev/null
"""
CURL = """#!/bin/sh
start=0
while [ $# -gt 0 ]; do case $1 in -C) start=$2 ;; --url) url=$2 ;; esac; shift; done
page=/link/page/${url##*/}
[ -f $page ] || { printf 404 >&2; exit 22; }
case $page in *.sealed)
	half=$(($(wc -c <$page)/2))
	if [ ! -e /broke ]; then
		: >/broke; tail -c +$((start+1)) $page | head -c $half; printf 200 >&2; exit 18
	elif [ ! -e /lied ]; then
		: >/lied; tail -c +$((start+1)) $page | head -c 1000; printf X; tail -c +$((start+1002)) $page; printf 200 >&2; exit 0
	fi ;;
esac
tail -c +$((start+1)) $page
printf 200 >&2
"""
# What `bird-store index` does (bird-store.h): the list of the newest ones, then the older go.
REPAIR_FILE = "birdOS"+handheld.SUFFIX
STORE = """#!/bin/sh
cd ${BIRD_DATA:-/storage/bird-data}/Bird/apps || exit 1
newest() { ls | sed -n 's/^\\([a-z0-9-]*\\)-\\([0-9]*\\)\\.birdapp$/\\1 \\2/p' | sort -k1,1 -k2,2nr | awk '!seen[$1]++'; }
{ echo "bird-apps 1"; newest | while read id n; do echo "app	$id	$n	1.0	$(wc -c <$id-$n.birdapp)	A LOOK"; done
echo "end	$(newest | wc -l)"; } >.new-installed.tsv
# Deleted as offline.erase does: a file's blocks are free once its name is off the card.
sync; [ ! -e installed.tsv ] || exec 3<installed.tsv
mv .new-installed.tsv installed.tsv; sync; exec 3<&-
newest | while read id n; do for f in $id-[0-9]*.birdapp; do
	[ $f = $id-$n.birdapp ] || { exec 3<$f; rm $f; sync; exec 3<&-; }
done; done
"""
# Another zlib packs the same archive into other bytes. Unpacked, the guest and
# this host make one file, which can be compared.
STORED = """

def stored(body, level=0, mtime=0):
    out = bytearray(bytes.fromhex("1f8b08000000000000ff"))
    for at in range(0, len(body), 65535):
        part = body[at:at+65535]
        out += struct.pack("<BHH", at+65535 >= len(body), len(part), len(part) ^ 65535) + part
    return bytes(out) + struct.pack("<II", zlib.crc32(body), len(body))


gzip = type("gzip", (), dict(compress=staticmethod(stored)))
"""
exec(STORED, vars(themes))


def replace(boot, name, body):
    """Give a release another version of a file, in every row that names it."""
    (boot/name).write_bytes(body)
    size, sha = u.record(boot/name)
    rows = boot/"deploy-manifest.tsv"
    lines = [line.split("\t") for line in rows.read_text().splitlines()]
    for row in lines:
        if row[:2] in (["file", name], ["input", name]):
            row[3:5] = str(size), sha
    rows.write_text("".join("\t".join(row)+"\n" for row in lines))
    (boot/".complete").write_text(u.record(rows)[1]+"\n")


BUILD_RESCUE = """import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import rescue
rows = []
rescue.install(*map(Path, sys.argv[2:]), rows)
print("\\n" + json.dumps(rows))
"""


def committed_tree(work, commit):
    """COMMIT's files, for the parts of it that a build keeps on a card."""
    tree = work/"since"
    if not tree.is_dir():
        tree.mkdir()
        run("git", "-C", update_guest.ROOT, "archive", "-o", work/"since.tar", commit)
        run("tar", "-xf", work/"since.tar", "-C", tree)
    return tree


class Dress:
    """What the fixture's builds lack: the rescue tool, and files that start."""
    def __init__(self, work, start, busybox, since=None):
        self.work, self.tools, self.start, self.since = work, {}, start, since
        if not start:
            return
        self.root = work/"early"
        for name in ("bin", "dev", "proc"):
            (self.root/name).mkdir(parents=True)
        shutil.copy(busybox, self.root/"bin/busybox")
        source = work/"dosfstools"
        source.mkdir()
        run("tar", "-xf", start.dosfstools, "-C", source, "--strip-components=1")
        with (work/"dosfstools.log").open("wb") as log:
            run("./configure", "--host=aarch64-linux-gnu", "--without-iconv",
                "CC=aarch64-linux-gnu-gcc", "LDFLAGS=-static", cwd=source, stdout=log)
            run("make", "-C", "src", "-j4", "fsck.fat", cwd=source, stdout=log, stderr=log)
        (self.root/"usr/sbin").mkdir(parents=True)
        shutil.copy(source/"src/fsck.fat", self.root/"usr/sbin/fsck.fat")
        run("aarch64-linux-gnu-gcc", "-Os", "-ffreestanding", "-fno-builtin", "-fno-stack-protector",
            "-fno-asynchronous-unwind-tables", "-fno-pic", "-no-pie", "-static", "-nostdlib",
            "-Wl,-z,noexecstack,-e,_start", update_guest.ROOT/"tools/system/early-fatseal.c",
            "-o", self.root/"bin/fsck.vfat")
        (self.root/"init").write_text(INIT)
        for name in ("init", "bin/busybox"):
            (self.root/name).chmod(0o755)

    def __call__(self, name, boot, public):
        old = bool(self.since) and name == "v1"
        if old not in self.tools:
            source = committed_tree(self.work, self.since) if old else update_guest.ROOT
            root = self.work/("rescue-old" if old else "rescue")
            (root/"overlay").mkdir(parents=True)
            (root/"tool").mkdir()
            shutil.copy(source/"kernel/rocknix/stock-root/bird-card-mode.sh", root/"overlay")
            rows = run(sys.executable, "-B", "-c", BUILD_RESCUE, source/"kernel/rocknix/provision", public, root/"build",
                       root/"tool", root/"overlay", stdout=subprocess.PIPE).stdout.splitlines()[-1]
            self.tools[old] = root/"tool"/rescue.NAME, json.loads(rows)
        tool, listed = self.tools[old]
        shutil.copy(tool, boot)
        if not self.since:  # A release for people, which notes its download every MB.
            rescue_guest.put(boot, wireless.NEWEST, b"https://birdos.test/newest\n")
            listed = [*listed, ["file", wireless.NEWEST, "644", *map(str, u.record(boot/wireless.NEWEST))]]
            source = (boot/"update/wireless.py").read_bytes()
            assert b"\nSTEP = 4 << 20" in source
            replace(boot, "update/wireless.py", source.replace(b"\nSTEP = 4 << 20", b"\nSTEP = 1 << 20").replace(b"\nPIECE = 8 << 20", b"\nPIECE = %d" % PIECE))
        if (boot/"bird").is_dir():  # As many names as a real build has there, over many sectors.
            for source in sorted((update_guest.ROOT/"kernel/rocknix/stock-root").iterdir()):
                if source.suffix != ".c" and not (boot/"bird"/source.name).exists():
                    rescue_guest.put(boot, "bird/"+source.name, f"{source.name} {name}\n".encode())
                    listed = [*listed, ["file", "bird/"+source.name, "644", *map(str, u.record(boot/"bird"/source.name))]]
        rows = boot/"deploy-manifest.tsv"
        rows.write_text(rows.read_text() + "".join("\t".join(r)+"\n" for r in listed))
        # Our menu's picture, which leaves the room a converted theme may take.
        wall = themes.entry(themes.WALL, 0o100644, random.Random(name).randbytes(60000))
        if not self.start:
            (tools, _), (_, menu) = themes.pieces((boot/themes.ARCHIVE).read_bytes())
            replace(boot, themes.ARCHIVE, tools + bytes(-len(tools) % 512) + themes.packed(
                wall if path == themes.WALL else whole for path, whole in themes.entries(menu)))
            replace(boot, "dtb.img", (boot/"dtb.img").read_bytes())
            return
        # Both builds start the same Linux, but no byte of the file is the same.
        packed = subprocess.run(["zstd", "-q", "-c", "--check", "-19" if name == "v1" else "-12", self.start.image],
                                check=True, stdout=subprocess.PIPE).stdout
        replace(boot, "KERNEL", packed)
        replace(boot, "dtb.img", self.start.dtb.read_bytes())
        (self.root/"release").write_text(f"BIRD_LOADER_RELEASE={name}\n")
        names = subprocess.run(["find", ".", "-print0"], cwd=self.root, check=True, capture_output=True).stdout
        archive = run("cpio", "-0o", "-H", "newc", "--quiet", cwd=self.root, input=names, stdout=subprocess.PIPE).stdout
        replace(boot, "bird-initramfs.cpio.gz", gzip.compress(archive, mtime=0) + themes.packed([  # Two parts, as a real one.
            themes.entry("opt", 0o40755), themes.entry("opt/bird", 0o40755),
            themes.entry(themes.MENU, 0o100755, b"our menu\nours\n"), wall]))
        selector = (boot/u.SELECTOR).read_text().rstrip("\n")
        replace(boot, u.SELECTOR, (selector+" console=ttyS0,115200 panic=5\n").encode())


def use_other(start):
    """Every small build from here on holds this start file and its tree, and the cards use it."""
    global OWN_START, LOADED
    OWN_START, LOADED = start, ("KERNEL", u.OTHER_STARTS[start], "bird-initramfs.cpio.gz")
    update_guest.fixture = functools.partial(rescue_guest.fixture, panel2=start)


def prepare(work, **options):
    tree, public = update_guest.prepare(work, **options)
    selector = tree/"boot"/u.SELECTOR
    selector.write_bytes((work/"v1/boot"/OWN_START).read_bytes())
    return tree, public


# ---- themes ----
def write_apps(data, *names):
    """The app store's list, with these themes on it and the one that draws converted themes."""
    lines = ["app\t{}\t{}\t1.0\t1000\tTheme".format(*name.rsplit("-", 1)) for name in (*names, THEMES[-1])]
    rescue_guest.put(data, "Bird/apps/installed.tsv",
                     "".join(line+"\n" for line in ("bird-apps 1", *lines, f"end\t{len(lines)}")).encode())


def make_themes(work, builds, data):
    """The packages in work/themes, a converted theme on the card, and
    {build+theme: (its start file, its archives without and with digits)}."""
    noise, made = random.Random(3), {}
    write_apps(data, "plain-1", "other-7")
    converted = noise.randbytes(20000)
    rescue_guest.put(data, themes.OWN_FILE, converted)
    for name in THEMES:
        folder, (theme, number) = work/"themes"/name, name.rsplit("-", 1)
        files = {"menu": b"\x7fELF of a menu\n%s\n" % name.encode()}
        if theme == themes.OWN_APP:
            rescue_guest.put(folder, "bin/menu", b'#!/bin/sh\n[ "$1" = --try ] && [ -s "$2" ]\n')
            (folder/"bin/menu").chmod(0o755)
        else:
            files["picture.xrgb"] = noise.randbytes(200000)
        for path, body in files.items():
            rescue_guest.put(folder, "early/"+path, body)
        rescue_guest.put(folder, "app.tsv", b"")
        rescue_guest.put(folder, "early.tsv", themes.listing(theme, number, files))
        run("openssl", "dgst", "-sha256", "-sign", work/"release", "-out", folder/"early.sig", folder/"early.tsv")
        for build in builds:
            boot = work/build/"boot"
            ours = (boot/themes.ARCHIVE).read_bytes()
            label, archives = name, [themes.with_theme(ours, files)]
            if theme == "plain":
                archives.append(themes.with_theme(ours, {**files, "choice": DIGITS}))
            if theme == themes.OWN_APP:
                label = f"{themes.OWN}-{themes.own_number(data, converted)}"
                archives = [themes.with_theme(ours, {**files, "start.bird": converted}, 0)]
            selector = (boot/OWN_START).read_bytes().replace(
                f"/bird-releases/{build}/{themes.ARCHIVE}".encode(), f"/{u.THEMES}/{build}/{label}.cpio.gz".encode())
            made[f"{build}+{label}"] = tuple((len(x), hashlib.sha256(x).hexdigest()) for x in (selector, *archives))
    return made


def give_themes(guest, work):
    """The packages, where the guest's bird-scope finds them, and what chooses one."""
    shutil.copytree(work/"themes", guest.root/"link/themes")
    (guest.root/"link/theme.py").write_text(THEME)
    scope = guest.root/"usr/bin/bird-scope"
    scope.write_text(SCOPE)
    scope.chmod(0o755)
    tool = guest.root/"link/tool/themes.py"
    if STORED not in tool.read_text():
        with tool.open("a") as f:
            f.write(STORED)
    guest.archive()


def testers_page(page, file, number):
    """The same page as a tester's card finds it."""
    whole = (page/file).read_bytes()
    count = -(-len(whole)//PIECE)
    assert count > 3, "too small to break off between two pieces"
    wireless.announce(page/file, f"https://birdos.test/t/{file}.sealed", page/"plain")
    (page/(file+".sealed")).write_bytes(b"".join(
        seal(TESTERS_KEY, f"update {number} {n} {count}", whole[n*PIECE:(n+1)*PIECE]) for n in range(count)))
    (page/"newest").write_bytes(seal(TESTERS_KEY, "newest", (page/"plain").read_bytes()))
    for name in (file, "plain"):
        (page/name).unlink()


def give_page(guest, work, new, testers=False):
    """Wi-Fi, and a page that has this build as the newest one."""
    page = guest.root/"link/page"
    page.mkdir()
    handheld.pack(work/new, page/(new+handheld.SUFFIX))
    if testers:
        testers_page(page, new+handheld.SUFFIX, json.loads((work/new/"build.json").read_bytes())["build"])
    else:
        wireless.announce(page/(new+handheld.SUFFIX), f"https://birdos.test/{new}{handheld.SUFFIX}", page/"newest")
    for path, body in ((wireless.PHONE, PHONE), (wireless.CURL, CURL)):
        (guest.root/path[1:]).write_text(body)
        (guest.root/path[1:]).chmod(0o755)
    guest.archive()


def new_card(work, tree):
    """The welcome's program where the start's menu is, as the page writes it. Nobody can
    choose it on a handheld, so themes.use() does not."""
    release = u.selected(tree/"boot"/u.SELECTOR)
    head, late = u.apart((tree/"boot/bird-releases"/release/themes.ARCHIVE).read_bytes())
    early = work/"themes"/f"{themes.WELCOME_START}-1/early"
    content = u.together(themes.with_theme(head, {p.name: p.read_bytes() for p in early.iterdir()}), late)
    name = f"{u.THEMES}/{release}/{themes.WELCOME_START}-1.cpio.gz"
    rescue_guest.put(tree/"boot", name, content)
    selector = tree/"boot"/u.SELECTOR
    selector.write_bytes(selector.read_bytes().replace(f"/bird-releases/{release}/{themes.ARCHIVE}".encode(),
                                                       f"/{name}".encode()))
    assert themes.welcoming(tree/"boot")


def finish(work, tree):
    """What the next power off does on a new card that still has its welcome."""
    themes.finish_welcome(tree/"boot", tree/"data", u.selected(tree/"boot"/u.SELECTOR), work/f"run-{os.getpid()}",
                          folder=lambda name: work/"themes"/f"{name}-{themes.installed(tree/'data', name)}")


def finish_again(work, tree):
    """As themes.py start after a power cut: the rest of it, or its word erased."""
    if themes.welcoming(tree/"boot"):
        finish(work, tree)
        return
    u.tidy(tree/"boot")  # As after any choice that was cut: the next one, or an update, drops what was left.
    if os.path.lexists(tree/"data"/themes.CHOSEN_LOOK):
        u.erase([tree/"data"/themes.CHOSEN_LOOK])


def choose(work, tree, theme):
    themes.use(tree/"boot", tree/"data", u.selected(tree/"boot"/u.SELECTOR), theme, work/f"run-{os.getpid()}",
               folder=lambda name: work/"themes"/f"{name}-{themes.installed(tree/'data', name)}")


# ---- reading a card image without mounting it ----
class Fat:
    """BIRD's folders and file tables, as Linux and the loader follow them."""
    def __init__(self, view):
        self.view, self.after = view, None  # after: what the check makes of it.
        sector, per, reserved, tables = struct.unpack_from("<HBHB", view, 11)
        length, = struct.unpack_from("<I", view, 36)
        self.table, self.length = reserved*sector, length*sector
        self.cluster, self.heap = per*sector, (reserved + tables*length)*sector
        self.root, = struct.unpack_from("<I", view, 44)
        self.clusters = (len(view) - self.heap)//self.cluster
        self.load()

    def at(self, cluster):
        return self.heap + (cluster-2)*self.cluster

    def chain(self, first, need=None):
        """Runs of a file, or None if the table ends or breaks before its size."""
        fat, runs, last = self.fat, [], None
        limit = self.clusters if need is None else need
        while limit:
            if not 2 <= first < self.clusters+2:
                return None
            if last is not None and first == last+1:
                runs[-1][1] = first
            else:
                runs.append([first, first])
            last, first, limit = first, fat[first] & 0x0fffffff, limit-1
            if first >= 0x0ffffff8:
                return runs if need is None or not limit else None
        return runs if need is not None else None

    def load(self):
        self.fat = memoryview(bytes(self.view[self.table:self.table+self.length])).cast("I")
        self.files, self.folders, self.used, self.damaged = {}, set(), set(), set()  # path: (size, runs)
        waiting = [("", self.root)]
        while waiting:
            folder, first = waiting.pop()
            if not first:  # What one pass of fsck.fat makes of a folder whose blocks are gone.
                self.damaged.add(folder)  # Linux makes BIRD read-only when it meets one.
                continue
            runs = self.chain(first)
            if runs is None or first in self.used:
                self.files[folder+"/?"] = 0, None
                continue
            self.folders.add(folder)
            body = bytearray()
            for a, b in runs:
                self.used.update(range(a, b+1))
                body += self.view[self.at(a):self.at(b+1)]
            long = []  # The parts of a long name so far, the last one first, as Linux's fat_parse_long wants them.
            for i in range(0, len(body), 32):
                entry = body[i:i+32]
                if entry[0] == 0:
                    break
                if entry[0] == 0xe5:
                    long = []
                    continue
                if entry[11] == 15:
                    # A cut deletion can leave the rest of a name without its start (0x40). That names nothing.
                    if entry[0] & 0x40:
                        long = [entry]
                    elif not long or entry[0] != (long[-1][0] & 0x3f)-1 or entry[13] != long[0][13]:
                        long = []
                    else:
                        long.append(entry)
                    continue
                total = 0
                for byte in entry[:11]:
                    total = ((total & 1) << 7 | total >> 1) + byte & 255
                if long and long[-1][0] & 0x3f == 1 and long[0][13] == total:
                    name = b"".join(e[1:11]+e[14:26]+e[28:32] for e in reversed(long)).decode(
                        "utf-16-le", "replace").split("\0")[0]
                else:
                    stem, end = entry[:8].decode("cp437").rstrip(), entry[8:11].decode("cp437").rstrip()
                    stem, end = stem.lower() if entry[12] & 8 else stem, end.lower() if entry[12] & 16 else end
                    name = stem + ("."+end if end else "")
                long = []
                if entry[11] & 8 or name in (".", ".."):
                    continue
                start = struct.unpack_from("<H", entry, 26)[0] | struct.unpack_from("<H", entry, 20)[0] << 16
                size, = struct.unpack_from("<I", entry, 28)
                path = f"{folder}/{name}"
                if entry[11] & 16:
                    waiting.append((path, start))
                else:
                    self.files[path] = size, self.chain(start, -(-size//self.cluster)) if size else []


class Data(card_map.Volume):
    def load(self):
        self.listed = []  # The runs of every folder, and of the free-space record.
        super().load()
        faults = self.faults()  # Of folders too.
        self.unmarked = sorted({m[0] if (m := card_map.OURS.match(name)) else name
                                for _, *names in faults for name in names})
        known = {id(runs) for runs in self.listed}
        self.folders = {path for path, (_, runs) in self.files.items() if id(runs) in known}
        for path in self.folders:
            del self.files[path]

    def read(self, at, size):
        return super().read(at+DATA_AT, size)

    def content(self, runs):
        self.listed.append(runs)
        return super().content(runs)


def check_fat(volume):
    """early-fatseal.c: until a pass has nothing to repair."""
    for _ in range(4):
        p = subprocess.run(["fsck.fat", "-p", "-a", str(volume)], capture_output=True, text=True, errors="replace")
        if p.returncode != 1:
            break
    assert not p.returncode, p.stdout+p.stderr


class Card:
    """A replayed image, and what its files hold after the writes so far."""
    def __init__(self, image, scratch):
        self.path = Path(tempfile.mkstemp(dir=SHM, prefix="bird-writes-")[1])
        run("cp", "--sparse=always", image, self.path)
        self.file = self.path.open("r+b")
        self.map = mmap.mmap(self.file.fileno(), 0)
        self.view = memoryview(self.map)
        self.copy, self.whole = Path(str(self.path)+"-fsck"), {}
        self.sums, self.written, self.now = {}, array("I", bytes(4*(len(self.map)//512))), 0
        self.touched = array("I", bytes(4*(len(self.map)//MIB + 1)))  # The same per MiB, for large files.
        self.read_boot()
        self.read_data()

    def read_boot(self):
        self.boot = Fat(self.view[FAT_AT:DATA_AT])

    def read_data(self):
        self.data = Data(self.path)

    def write(self, at, body):
        self.now += 1
        self.view[at:at+len(body)] = body
        for sector in range(at//512, (at+len(body)+511)//512):
            self.written[sector] = self.now
        for block in range(at//MIB, (at+len(body)-1)//MIB + 1):
            self.touched[block] = self.now

    def close(self):
        self.path.unlink()
        for path in (self.copy, *self.whole.values()):
            path.unlink(missing_ok=True)

    def spans(self, volume, base, runs):
        return [(base+volume.at(a), base+volume.at(b+1)) for a, b in runs]

    def record(self, volume, base, path):
        """(size, sha256) of a file on the card, None if it is not all there."""
        size, runs = volume.files[path]
        if runs is None:
            return None
        spans = self.spans(volume, base, runs)
        key = base, size, tuple(spans)
        old = self.sums.get(key)
        if old and any(max(self.touched[a//MIB:(b-1)//MIB + 1]) > old[0] for a, b in spans):
            if any(max(self.written[a//512:b//512]) > old[0] for a, b in spans):
                old = None
            else:
                old = self.sums[key] = self.now, old[1]
        if not old:
            digest, left = hashlib.sha256(), size
            for a, b in spans:
                digest.update(self.view[a:min(b, a+left)])
                left -= min(b-a, left)
            old = self.sums[key] = self.now, digest.hexdigest()
        return size, old[1]

    def checked(self):
        """BIRD after the check that /init makes at every start."""
        with self.copy.open("wb") as f:
            f.truncate(FAT_SIZE)
            for at in range(0, FAT_SIZE, MIB):
                part = self.map[FAT_AT+at:FAT_AT+at+MIB]
                if part != ZEROS:
                    f.seek(at)
                    f.write(part)
        check_fat(self.copy)
        with self.copy.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
            with memoryview(m) as view:
                fat = Fat(view)
                fat.view = None
        return fat

    def extract(self, fat, root, whole=()):
        """The two volumes as folders. The settings image stays a hole. Large
        files that are whole are links to one copy: the updater replaces files."""
        for volume, base, top in ((fat, FAT_AT, root/"boot"), (self.data, DATA_AT, root/"data")):
            for path in volume.folders:
                (top/path[1:]).mkdir(parents=True, exist_ok=True)
            for path, (size, runs) in volume.files.items():
                if path.startswith("/holes/"):
                    continue
                to = top/path[1:]
                to.parent.mkdir(parents=True, exist_ok=True)
                found = self.record(volume, base, path) if size > MIB and runs else None
                if found in whole:
                    if found not in self.whole:
                        self.whole[found] = Path(str(self.path)+f"-{len(self.whole)}")
                        shutil.copyfile(whole[found], self.whole[found])
                    os.link(self.whole[found], to)
                    continue
                with to.open("wb") as f:
                    for a, b in self.spans(volume, base, runs or []):
                        part = self.map[a:min(b, a+size-f.tell())]
                        f.seek(len(part), 1) if part == ZEROS[:len(part)] else f.write(part)
                    f.truncate(size)


ZEROS = bytes(MIB)


def log_entries(path, flushes=False):
    """(byte, body) of every write, and None for a flush."""
    with path.open("rb") as log:
        magic, _, count, sector = struct.unpack("<QQQI", log.read(28))
        assert magic == 0x6a736677736872, "not a write log"
        at = sector
        for _ in range(count):
            log.seek(at)
            start, length, flags, _ = struct.unpack("<QQQQ", log.read(32))
            at += sector
            if flags & 1 and flushes:
                yield None
            if flags & 5:  # A flush or a discard carries no data.
                continue
            log.seek(at)
            yield start*sector, log.read(length*sector)
            at += length*sector


def touched(card, at, body):
    """(is it BIRD's, was it metadata) of a write to this card."""
    boot = FAT_AT <= at < DATA_AT
    if not boot and at < DATA_AT:
        raise AssertionError("a write outside both volumes")
    if boot:
        first = (at-FAT_AT-card.boot.heap)//card.boot.cluster+2
        last = (at-FAT_AT+len(body)-1-card.boot.heap)//card.boot.cluster+2
        return boot, first < 2 or not card.boot.used.isdisjoint(range(first, last+1))
    volume = card.data
    a, b = at-DATA_AT, at-DATA_AT+len(body)
    return boot, a < volume.heap or any(volume.at(x) < b and a < volume.at(y+1)
                                        for runs in volume.listed for x, y in runs)


def states(card, log):
    """Apply the log write by write. Yields (write, is it BIRD's, was it metadata)."""
    for number, (at, body) in enumerate(log_entries(log)):
        boot, tables = touched(card, at, body)
        step = 512 if tables else len(body)
        for i in range(0, len(body), step):
            card.write(at+i, body[i:i+step])
            if tables:
                card.read_boot() if boot else card.read_data()
            yield number, boot, tables


def windows(log):
    """The writes between two flushes: a cache may store them in any order."""
    first, window = 0, []
    for entry in log_entries(log, flushes=True):
        if entry:
            window.append(entry)
        elif window:
            yield first, window
            first, window = first+len(window), []
    if window:
        yield first, window


def shuffles(log, read, write, part=0, parts=1):
    """Cards that a cache can leave: one write missing, or two in a window of up
    to PAIRS, or one that came before all that are missing. Applies the log with
    write(byte, body) and yields (name, [(byte, body)] over that)."""
    counted = 0
    for first, window in windows(log):
        versions = {}  # sector: [(write, body)], oldest first
        for n, (at, body) in enumerate(window):
            for i in range(0, len(body), 512):
                versions.setdefault(at+i, [(-1, read(at+i, 512))]).append((n, body[i:i+512]))

        def without(n, missing):
            """The sectors that look different when these of the first n writes are missing."""
            over = []
            for sector in sorted({x for m in missing for x in range(window[m][0], window[m][0]+len(window[m][1]), 512)}):
                done = [v for v in versions[sector] if v[0] <= n]
                left = [v for v in done if v[0] not in missing][-1][1]
                if left == done[-1][1]:
                    continue
                if over and over[-1][0]+len(over[-1][1]) == sector:
                    over[-1][1] += left
                else:
                    over.append([sector, bytearray(left)])
            return over
        few = max(1, len(window)//20)  # Of a long run of data, 20 places to stop.
        for n in range(-1, len(window)):
            if n >= 0:
                write(*window[n])
            if n % few and n < len(window)-3:
                continue
            found = [((m,), "without") for m in range(n)]
            if len(window) <= PAIRS:
                found += [(pair, "without") for pair in itertools.combinations(range(n), 2)]
            found += [((m,), "and") for m in range(n+2, len(window))]
            for numbers, how in found:
                counted += 1
                if counted % parts == part:
                    over = without(n, numbers) if how == "without" else [window[numbers[0]]]
                    if over:
                        yield f"{first+n} {how} {' '.join(str(first+m) for m in numbers)}", over


def shuffled(card, log, part, parts):
    """Like states(), for a card with a write cache."""
    def write(at, body):
        boot, tables = touched(card, at, body)
        card.write(at, body)
        if tables:
            card.read_boot() if boot else card.read_data()

    for name, over in shuffles(log, lambda at, size: bytes(card.view[at:at+size]), write, part, parts):
        before = [(at, bytes(card.view[at:at+len(body)])) for at, body in over]
        kinds = [touched(card, at, body) for at, body in over]
        volumes = card.boot, card.data
        for at, body in over:
            card.write(at, body)
        tables = {boot for boot, table in kinds if table}
        if True in tables:
            card.read_boot()
        if False in tables:
            card.read_data()
        yield name, kinds[0][0], bool(tables)
        for at, body in before:
            card.write(at, body)
        card.boot, card.data = volumes


# ---- what each cut has to leave ----
def look(job, shuffle=None):
    """Replay one case. shuffle: (n, parts), the nth part of its shuffled cards. Returns its report and the writes worth starting from."""
    name, image, log, work, builds, allowed, want, theme, made = job
    descriptions = {n: json.loads((work/n/"build.json").read_bytes()) for n in builds}
    selectors = {tuple(d["boot"][OWN_START]): n for n, d in descriptions.items()}
    selectors.update((selector, label) for label, (selector, *_) in made.items())
    for n in builds:  # As spare.conf has it.
        text = (work/n/"boot"/u.SELECTOR).read_bytes() if (work/n/"boot"/u.SELECTOR).is_file() else None
        if text:
            marked = re.sub(rb"(?mi)^(\s*APPEND\b[^\r\n]*)", rb"\1 " + u.SPARE_WORD, text)
            selectors[len(marked), hashlib.sha256(marked).hexdigest()] = n
    repairing = name.startswith("repair")
    large = {tuple(row): work/n/tree/path for n, d in descriptions.items() for tree in ("boot", "runtime")
             for path, row in d[tree].items() if row[0] > MIB}
    card = Card(image, work)
    seen, problems = set(), []
    known = {row[1] for d in descriptions.values() for tree in ("boot", "runtime") for row in d[tree].values()}
    known.update(want.values())
    count = most = torn = 0
    chosen = {}  # reason: write
    fat = previous = None

    def build(volume):
        found = "/"+u.SELECTOR in volume.files and card.record(volume, FAT_AT, "/"+u.SELECTOR)
        return selectors.get(found or ())

    def whole(volume, label, names):
        release, _, chosen_theme = label.partition("+")
        also = [n for n in ("bird.sqfs", u.START) if n in descriptions[release]["boot"]] if names is LOADED else ()
        for path in (*names, *also):
            if chosen_theme and names is LOADED and path == themes.ARCHIVE:
                at = f"/{u.THEMES}/{release}/{chosen_theme}.cpio.gz"
                if at not in volume.files or card.record(volume, FAT_AT, at) not in made[label][1:]:
                    return at
                continue
            at = f"/bird-releases/{release}/{path}"
            if at not in volume.files or card.record(volume, FAT_AT, at) != tuple(descriptions[release]["boot"][path]):
                return path

    def whole_data(label):
        release = label.partition("+")[0]
        base = "/Bird/runtime/"+release
        for path, row in descriptions[release]["runtime"].items():
            at = f"{base}/{path}"
            if at not in card.data.files and name in PARTS and path.startswith("packs/"):
                continue  # recover() looks whether it may be away.
            if at not in card.data.files or card.record(card.data, DATA_AT, at) != tuple(row):
                return path
        for member in u.BUILD_MEMBERS:
            at = f"{base}.{member}"
            if at not in card.data.files or card.record(card.data, DATA_AT, at) != tuple(u.record(work/release/member)):
                return member

    def inspect(number, boot, tables):
        nonlocal fat, most, previous
        if card.boot.after is None:
            card.boot.after = card.checked()
        fat = card.boot.after
        if fat.damaged:
            return f"damaged folders after the check: {sorted(fat.damaged)}"
        before, after = build(card.boot), build(fat)
        if before != after or after not in allowed:
            return f"selector {before}, after the check {after}"
        if not repairing:
            for bad in (whole(card.boot, after, LOADED), whole(fat, after, LOADED),
                        whole(fat, after, descriptions[after.partition("+")[0]]["boot"]), whole_data(after)):
                if bad:
                    return f"{after} lost {bad}"
        lost = sum(size for path, (size, _) in fat.files.items() if re.fullmatch(r"/FSCK\d{4}\.REC", path))
        # Installing or choosing it can be a file on its way to its folder. Otherwise what is
        # deleted: the old build, or a theme's archive. recover() sees that the next step gives the space back.
        # So is the file that a repair writes, when the writes were stored in another order.
        moving = "install|along|keep|choose|change|renew|leave|own|digits|welcome|theme-go-back" + "|repair"*bool(shuffle)
        if lost > LOST and not re.search(moving, name):
            return f"{lost} bytes lost"
        if name in TRY:
            for volume in (card.boot, fat):
                for path, can in ((u.SECOND, builds), (u.SPARE_SELECTOR, TRY[name].split())):
                    if "/"+path not in volume.files:
                        continue
                    label = selectors.get(card.record(volume, FAT_AT, "/"+path)) or "?"
                    if label.partition("+")[0] not in can:
                        return f"{path} names {label}"
                    bad = whole(volume, label, LOADED) or \
                        volume is fat and whole(fat, label, descriptions[label.partition("+")[0]]["boot"])
                    if bad:
                        return f"{path} names {label}, which lost {bad}"
        if lost > most:
            most, chosen["most lost"] = lost, number
        for path in fat.files:  # A deleted file that is left with only its short name.
            _, folder, release, inside = (path+"///").split("/", 3)
            if folder == "bird-releases" and release in descriptions and inside.rstrip("/") not in descriptions[release]["boot"]:
                chosen.setdefault("odd name "+path, number)
        if shuffle:
            around = "/extlinux/"+u.SCRATCH in card.boot.files
            chosen.setdefault(f"first of {after} {around}", number)
            chosen[f"last of {after} {around}"] = number
            return
        if after != previous:
            if previous:
                chosen["last of "+previous], chosen["first of "+after] = last, number
            previous = after
        if name in PAGE and any(path.endswith(".part") for path in card.data.files):
            chosen.setdefault(f"first part {count//6000}", number)  # Some from the middle of the download.
            chosen["last part"] = number
        if name in ALONG:  # While the look is fetched, waits, and comes into its place.
            where = " ".join(sorted(path for path in card.data.files if "linnet" in path or path.endswith(".birdlang")))
            chosen.setdefault("first with "+where, number)
        around = "/extlinux/"+u.SCRATCH in card.boot.files
        if around:
            chosen["both selectors %d" % number] = number
        chosen.setdefault("first", number)
        chosen["end"] = number

    last = free = 0
    others = {}
    for number, boot, tables in shuffled(card, log, *shuffle) if shuffle else states(card, log):
        count += 1
        if count % (1000 if shuffle else 20000) == 0:
            print(f"   {name}: {count} cuts checked so far", flush=True)
        if card.data.halves:
            torn += 1
            chosen.setdefault("nameless", number)
        if card.data.unmarked:
            free += 1
            chosen.setdefault("first marked free", number)
            chosen["last marked free"] = number
            named = [path for path in card.data.unmarked if not card_map.OURS.match(path)]
            if shuffle and named:
                problems.append(f"write {number}: marked free {named[:5]}")
            for path in card.data.unmarked:
                others.setdefault(path, [0, number])[0] += 1
        problem = inspect(number, boot, tables)
        if problem:
            problems.append(f"write {number}: {problem}")
            if len(problems) < 4:
                chosen[problem] = number
        # Every different set of whole files the owner can be left with.
        if tables or shuffle:
            def holds(volume, base, path):
                found = card.record(volume, base, path)  # Shuffled cards have too many kinds of damage.
                return found if not shuffle or not found or found[1] in known else (found[0], "damaged")
            mark = hashlib.sha256(repr([sorted(
                (p, holds(v, base, p)) for p in v.files if not p.startswith("/holes/"))
                for v, base in ((fat, FAT_AT), (card.data, DATA_AT))]).encode()).digest()
            if mark not in seen:
                seen.add(mark)
                with tempfile.TemporaryDirectory(dir=SHM) as temp:
                    problem = recover(card, fat, Path(temp), work, builds, name, want, large, theme)
                if problem:
                    problems.append(f"write {number}, going on: {problem}")
        if len(problems) > 20:
            break
        last = number
        if shuffle and card.data.unmarked:
            chosen.setdefault("first of "+" ".join(card.data.unmarked), number)
    card.close()
    report = f"{name}: {count} {'shuffled cards' if shuffle else 'cuts'}, {len(seen)} different cards, at most {most} bytes lost"
    if torn:
        report += f", {torn} with a nameless entry on BIRD-DATA"
    if free and shuffle:
        report += f", {free} with files whose blocks are marked free"
    elif free:
        report += f", {free} with files whose blocks are marked free: " + ", ".join(
            f"{path} ({times} from write {first})" for path, (times, first) in sorted(others.items())[:8])
        # A new folder's name can be stored before its empty contents, and then shows what an older
        # folder had there. In ours the next step moves that out of the way: tried below with new saves.
        if not all(map(card_map.OURS.fullmatch, others)) or name not in AGAIN:
            problems.append("a cut can leave a name that leads to free blocks. New saves would get the same blocks")
    return name, report, problems, chosen, last


def bring_along(data, work, public):
    os.environ["BIRD_DATA"], handheld.STORE = str(data), str(work/"bird-store")
    here = SimpleNamespace(data=data)
    desc, archive = handheld.read_update(work/("v2"+handheld.SUFFIX), public)
    files = handheld.to_bring(here, handheld.signed_text(archive, desc, handheld.ALONG_LIST))
    for name in files.keys() - handheld.at_hand(here, archive, files).keys():
        shutil.copy(work/"files"/name, data)
    assert not handheld.bring(here, archive, files)
    # A cut can leave the old package beside its new one. The store clears that when it next opens.
    run(handheld.STORE, "index")


def clear_offers(data):
    """What was fetched, and what the person copied to the top. A cut after a look came
    into its place leaves that copy there, which is theirs to delete."""
    shutil.rmtree(data/wireless.FOLDER, ignore_errors=True)
    for path in data.iterdir():
        if path.name.endswith(OFFERED):
            path.unlink()


class Word:
    """The clock chip's word, and the watchdog."""
    def __init__(self, value):
        self.value, self.stopped = value, False

    def get(self):
        return self.value

    def set(self, value):
        self.value = value

    def stop_watchdog(self):
        self.stopped = True


def go_on_trying(work, tree, builds, name, want, theme, value):
    """The next start of a card with a loader that gives a build one try, for
    this word of the clock chip, and then the update once more."""
    flash, data, public = tree/"boot", tree/"data", work/"release.pub"
    selector, second = flash/u.SELECTOR, flash/u.SECOND
    armed = value == u.TRIAL_ARMED and second.exists()
    word = Word(u.TRIAL_TRIED if armed else value)
    u.Word, u.on_handheld = lambda *_: word, lambda: True

    def settle(running):
        (tree/"cmdline").write_text(f"bird_release={running}\n")
        card = handheld.Card(flash, data, tree/"run", cmdline=tree/"cmdline", console=SimpleNamespace(),
                             writable=lambda flash, _: contextlib.nullcontext(flash), word=word)
        with contextlib.redirect_stdout(io.StringIO()):
            handheld.settle_trial(card)
    number = lambda release: builds.index(release)
    running, other = u.selected(second if armed else selector), second.exists() and u.selected(second)
    failed = value == u.TRIAL_FAILED and other and number(other) > number(running)
    note = data/handheld.NOT_STARTED
    said = note.exists()  # By an earlier start. It stays until Updates opens.
    settle(running)
    if u.selected(selector) != running or second.exists() and u.record(second) != u.record(selector) and not theme:
        return f"{running} started, and the selectors name {u.selected(selector)} and {u.selected(second)}"
    if armed and other != running or armed and not word.stopped or word.value and second.exists():
        return f"the word stays {word.value:#x}, watchdog stopped: {word.stopped}"
    if note.exists() != bool(failed or said):
        return "it says that the update did not start" if note.exists() else "nothing says that the update did not start"
    note.unlink(missing_ok=True)
    if name.startswith("try-keep-") and running == builds[0]:  # What a cut left of the other one.
        u.accept_build(flash, data, public)
    u.install_build(flash, data, work/builds[1], public, arm=lambda: word.set(u.TRIAL_ARMED))
    if u.pending(flash):
        if word.value != u.TRIAL_ARMED or u.selected(selector) != builds[0]:
            return "the update did not ask for a try"
        word.value = u.TRIAL_TRIED
        settle(builds[1])
    u.accept_build(flash, data, public)
    shutil.rmtree(data/"Bird/incoming", ignore_errors=True)
    clear_offers(data)
    if theme:
        choose(work, tree, theme)
    if word.value:
        return f"the word is {word.value:#x} at the end"
    found = update_guest.expected(tree)
    wrong = sorted(k for k in found.keys() | want.keys() if found.get(k) != want.get(k))
    return f"other files: {wrong[:5]}" if wrong else None


def recover(card, fat, root, work, builds, name, want, large, theme):
    """Do what the owner would, with the updater on plain folders. A theme that
    the cut took back is chosen again."""
    if name in TRY:
        for value in (0, u.TRIAL_ARMED, u.TRIAL_FAILED):
            tree = root/str(value)
            card.extract(fat, tree, large)
            second = tree/"boot"/u.SECOND
            waits = second.exists() and u.record(second) != u.record(tree/"boot"/u.SELECTOR)
            try:
                problem = go_on_trying(work, tree, builds, name, want, theme, value)
            except (OSError, ValueError) as error:
                problem = f"{type(error).__name__}: {error}"
            if problem:
                return f"word {value:#x}: {problem}"
            shutil.rmtree(tree)
            if not waits:
                break
        return None
    card.extract(fat, root, large)
    flash, data, public = root/"boot", root/"data", work/"release.pub"
    try:
        if name in PARTS:
            running = u.installed_build(flash, data, public)
            held = u.present_packs(running, data/"Bird/runtime"/running["release"])
            if held != u.closure(running["packs"], held):
                return f"{sorted(held)} can't run"
            listed = u.chosen_packs(data)
            if listed and not listed[0] & running["packs"].keys() <= held:
                return f"the menu shows {sorted(listed[0] - held)}, which isn't there"
        if theme and not name.startswith("repair"):
            u.installed_build(flash, data, public)
        if (theme or name.startswith("theme-welcome")) and len(builds) == 1 and not name.startswith("repair"):
            pass
        elif name in PARTS and PARTS[name] != "install":
            if name == "part-add":
                offered = data/(builds[0]+handheld.SUFFIX)
                u.add_parts(data, running, ["core-gb"], handheld.stored(offered, running))
                offered.unlink()
            else:
                u.delete_part(data, running, "core-gb", lambda names: contextlib.nullcontext())
        elif name.startswith("repair"):
            u.repair_build(flash, data, work/builds[0], public)
            shutil.rmtree(data/"Bird/incoming", ignore_errors=True)
            shutil.rmtree(data/"Bird/log", ignore_errors=True)
            (data/REPAIR_FILE).unlink(missing_ok=True)
        elif name == "along-later":
            bring_along(data, work, public)
            clear_offers(data)
        else:
            if name in ("keep-old", "old-keep"):  # The same build can come back only once it is gone.
                u.accept_build(flash, data, public)
            u.install_build(flash, data, work/builds[1], public)
            if name in ALONG:
                bring_along(data, work, public)
            u.accept_build(flash, data, public)
            shutil.rmtree(data/"Bird/incoming", ignore_errors=True)
            clear_offers(data)
        if name.startswith("theme-welcome"):
            finish_again(work, root)
        elif theme:
            choose(work, root, theme)
    except (OSError, ValueError) as error:
        return f"{type(error).__name__}: {error}"
    found = update_guest.expected(root)
    wrong = sorted(k for k in found.keys() | want.keys() if found.get(k) != want.get(k)
                   and not k.startswith("f/bird-config"))
    return f"other files: {wrong[:5]}" if wrong else None


# ---- really going on ----
def cards(work, image, log, wanted, name):
    """[(write, card)]: the card as each of these writes left it, or as shuffles() names it."""
    card = work/f"cut-{name}"
    jobs = []

    def keep(f, mark, over=()):
        f.flush()
        cut = work/f"cut-{name}-{str(mark).replace(' ', '-')}"
        run("cp", "--sparse=always", card, cut)
        with cut.open("r+b") as other:
            for at, body in over:
                other.seek(at)
                other.write(body)
        jobs.append((mark, cut))

    run("cp", "--sparse=always", image, card)
    with card.open("r+b") as f:
        def read(at, size):
            f.seek(at)
            return f.read(size)

        def write(at, body):
            f.seek(at)
            f.write(body)
        if any(isinstance(mark, str) for mark in wanted):
            for mark, over in shuffles(log, read, write):
                if mark in wanted:
                    keep(f, mark, over)
        else:
            for number, (at, body) in enumerate(log_entries(log)):
                write(at, body)
                if number in wanted:
                    keep(f, number)
    card.unlink()
    return jobs


def check_bird(card):
    """What /init does before BIRD is mounted at any start."""
    part = card.with_suffix(".bird")
    run("dd", f"if={card}", f"of={part}", "bs=1M", f"skip={FAT_AT//MIB}", f"count={FAT_SIZE//MIB}", "conv=sparse",
        "status=none")
    check_fat(part)
    run("dd", f"if={part}", f"of={card}", "bs=1M", f"seek={FAT_AT//MIB}", "conv=notrunc", "status=none")
    part.unlink()


def bird_names(card):
    """The files on BIRD, as this script reads the volume."""
    with card.open("rb") as f, mmap.mmap(f.fileno(), DATA_AT, access=mmap.ACCESS_READ) as m:
        return {path for path in Fat(memoryview(m[FAT_AT:DATA_AT])).files if not path.startswith("/holes/")}


def talk(card):
    """Let a real build's kernel say what it does, in the same number of bytes."""
    with card.open("r+b") as f, mmap.mmap(f.fileno(), DATA_AT) as m:
        found = [x.start(1) for x in re.finditer(rb"APPEND [^\n]*?\b(quiet)\b", m)]
        assert found, "no quiet in the start file"
        for at in found:
            m[at:at+5] = b"debug"


def started(text, real, bird_boot=None):
    """The build that runs, and +THEME, "" while it may still come, None if it went wrong."""
    if real:
        running = re.search(r"Kernel command line:.*?\bbird_release=(\S+)", text)
        if "Kernel panic" in text:
            return None
        return running[1] if running and "Run /init as init process" in text else ""
    if "\nEND" not in text:
        return ""
    running = re.search(r"^RUNNING (\S+) BIRD_LOADER_RELEASE=(\S+)$", text, re.M)
    menu = re.search(r"^MENU (\S+)$", text, re.M)
    whole = (running and running[1] == running[2] and menu and "\nWHOLE\n" in text
             and re.search(r"^CHECKED [01]$", text, re.M)
             and (not bird_boot or "\nLOADER bird-boot" in text))
    return (running[1] if menu[1] == "ours" else f"{running[1]}+{menu[1]}") if whole else None


def start(options, work, jobs):
    """Start each card twice in a row."""
    real = options.new is not None

    def twice(job):
        number, cut = job
        said = []
        if real:
            talk(cut)
        first = ["-device", f"loader,file={options.uboot/'u-boot-dtb.bin'},addr=0x4a000000,force-raw=on",
                 "-device", "loader,addr=0x4a000000,cpu-num=0"]
        if options.bird_boot:
            with cut.open("r+b") as f:
                f.truncate(4 << 30)  # It knows cards above 2 GB, which count in blocks.
                f.seek(1024*512)
                f.write((options.bird_boot/"uboot.bin").read_bytes())
        if options.loader:
            with cut.open("r+b") as f:
                f.truncate(4 << 30)
                f.seek(16*512)
                f.write(options.loader.read_bytes())
        if options.bird_boot or options.loader:
            first = ["-device", f"loader,file={work/'bird-boot'},addr=0x4a000000,force-raw=on",
                     "-device", f"loader,file={work/'stage'},cpu-num=0"]
        for _ in range(2):
            out = cut.with_suffix(".console")
            out.unlink(missing_ok=True)
            guest = subprocess.Popen(
                [options.qemu, "-M", "h700", "-m", "2G", "-display", "none", "-monitor", "none",
                 "-serial", f"file:{out}", "-drive", f"if=sd,index=0,format=raw,file={cut}",
                 "-device", f"loader,file={work/'sram'},addr=0x20000,force-raw=on", *first],
                stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                env={**os.environ, "H700_PANEL": "/dev/null", "H700_CARD_SLOW": "1"})
            text, end, running = "", time.monotonic()+300, ""

            def listen():
                time.sleep(0.2)
                text = out.read_text(errors="replace").replace("\r", "") if out.exists() else ""
                return text, started(text, real, options.bird_boot)
            try:
                while running == "" and time.monotonic() < end and guest.poll() is None:
                    text, running = listen()
                end = time.monotonic()+STARTED*real
                while running and time.monotonic() < end and guest.poll() is None:
                    text, running = listen()
            finally:
                guest.kill()
                guest.wait()
            said.append(running or "NO START "+text[-1500:])
        cut.unlink()
        return number, said

    with ThreadPoolExecutor(2 if options.new else 3) as pool:
        return list(pool.map(twice, jobs))


def real_builds(options, work):
    """The signed bundle, beside another or a small stand-in, on a card's trees."""
    public = work/"release.pub"
    keys = options.keys.read_bytes()
    new = json.loads((options.new/"build.json").read_bytes())
    builds = []
    if options.old:
        builds.append(json.loads((options.old/"build.json").read_bytes())["release"])
        (work/builds[0]).symlink_to(options.old.resolve())
    else:
        builds.append("v1")
        key = work/"stand-in"
        run("openssl", "genrsa", "-out", key, "3072", stderr=subprocess.DEVNULL)
        keys += run("openssl", "pkey", "-in", key, "-pubout", stdout=subprocess.PIPE).stdout
        rescue_guest.fixture(work/"v1/boot", work/"v1/runtime", "v1", ["music"],
                             kernel=os.urandom(2*MIB), system=os.urandom(8*MIB))
        replace(work/"v1/boot", u.SELECTOR, (work/"v1/boot"/u.SELECTOR).read_bytes().replace(b"APPEND ", b"APPEND quiet "))
        u.sign_build(work/"v1", key, new["build"]-1, new["build"]-1)
    builds.append(new["release"])
    (work/builds[1]).symlink_to(options.new.resolve())
    public.write_bytes(keys)
    tree = work/"tree"
    flash, data = tree/"boot", tree/"data"
    rescue_guest.put(data, "Bird/layout", b"bird-layout-v1-A\n")
    rescue_guest.put(data, "ROMS/GB/Test.sav", b"saved")
    rescue_guest.put(data, u.STORAGE, update_guest.STORAGE_SEED)
    (flash/"bird").mkdir(parents=True)  # As image.py: where the running build puts its small files.
    boot, runtime = u.paths(flash, data, builds[0])
    shutil.copytree(work/builds[0]/"boot", boot)
    shutil.copytree(work/builds[0]/"runtime", runtime)
    for name in u.BUILD_MEMBERS:
        shutil.copyfile(work/builds[0]/name, data/"Bird/runtime"/f"{builds[0]}.{name}")
    rescue_guest.put(flash, u.SELECTOR, (boot/u.SELECTOR).read_bytes())
    # The card's rescue tool, pinned as the build's own early archive pins it.
    overlay = work/"rescue/overlay"
    overlay.mkdir(parents=True)
    script = (update_guest.ROOT/"kernel/rocknix/stock-root/bird-card-mode.sh").read_text()
    sha = u.record(options.new/"boot"/rescue.NAME)[1]
    (overlay/"bird-card-mode.sh").write_text(script.replace(rescue.PIN, f"RESCUE_SHA={sha}\n"))
    os.environ.setdefault("QEMU_GUEST_TIMEOUT", "3600")
    rescue_guest.DATA_SIZE, rescue_guest.CARD_SIZE, rescue_guest.MEMORY = 1900*MIB, 2048*MIB, 4096
    return tree, public, tuple(builds), new


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only")
    parser.add_argument("--keep", type=Path)
    parser.add_argument("--shuffle", action="store_true")
    parser.add_argument("--start", nargs="+", type=Path)
    parser.add_argument("--bird-boot", type=Path)
    parser.add_argument("--loader", type=Path)
    parser.add_argument("--pack", choices=("old", "new", "both"))
    parser.add_argument("--since", metavar="COMMIT")
    parser.add_argument("--testers", action="store_true")
    parser.add_argument("--other", choices=("panel2", "rgsp"))
    parser.add_argument("--new", type=Path)
    parser.add_argument("--old", type=Path)
    parser.add_argument("--keys", type=Path)
    parser.add_argument("inputs", nargs="+", type=Path)
    options = parser.parse_args()
    kernel, python, busybox, *modules = options.inputs
    if bool(options.new) != bool(options.keys) or options.old and not options.new:
        parser.error("--new needs --keys, and --old needs both")
    if options.shuffle and options.new:
        parser.error("--shuffle is for the small builds: real ones have too many writes between two flushes")
    if options.new and (options.pack or options.since):
        parser.error("--pack and --since are for the small builds")
    if options.testers and (options.new or options.since):
        parser.error("--testers is for the small builds of this checkout")
    if options.other:
        if options.new or options.since or options.start:
            parser.error("--other is for the small builds of this checkout, without --start")
        use_other({"panel2": u.PANEL2, "rgsp": u.RG_SP}[options.other])
    if options.bird_boot and (options.new or not options.start):
        parser.error("--bird-boot needs --start, and the small builds, which say who started them")
    if options.loader and not (options.new and options.start):
        parser.error("--loader needs --new and --start")
    if options.start:
        if len(options.start) != (2 if options.new else 5):
            parser.error("--start needs two paths with --new, five without")
        options.qemu, options.uboot = options.start[:2]
        if not options.new:
            options.image, options.dtb, options.dosfstools = options.start[2:]
    with tempfile.TemporaryDirectory() as temp:
        work = options.keep.resolve() if options.keep else Path(temp)
        work.mkdir(exist_ok=True)
        if options.new:
            tree, public, both, described = real_builds(options, work)
        else:
            both = "v1", "v2"
            dress = Dress(work, options if options.start else None, busybox, options.since)
            tree, public = prepare(work, dress=dress, since=options.since, packs={
                "old": ("v1",), "new": ("v2",), "both": both, None: ()}[options.pack])
        old, new = both
        flash, data = tree/"boot", tree/"data"
        made = {} if options.new or options.since else make_themes(work, both, data)
        for name in ("incoming", "log"):  # As every card has them after its first update.
            (data/"Bird"/name).mkdir()
        if options.testers:
            words = "bird-testers 1 https://birdos.test/t " + base64.urlsafe_b64encode(TESTERS_KEY).decode().rstrip("=")
            rescue_guest.put(data, wireless.CHANNEL, words.encode().ljust(511)+b"\n")
        intact = update_guest.expected(tree)
        after = work/"after"
        shutil.copytree(tree, after)
        os.truncate(after/"data"/u.STORAGE, update_guest.STORAGE_SIZE)
        u.install_build(after/"boot", after/"data", work/new, public)
        u.accept_build(after/"boot", after/"data", public)
        kept = update_guest.expected(after)
        installed = {**kept, **{k: v for k, v in intact.items() if f"/{old}/" in k or f"/{old}.build" in k}}

        # Real builds come over the older one's updater, which knows no try. The tries have cases of their own (TRY).
        guest = update_guest.Guest(work, kernel, python, busybox, modules, link=(work/new, public, not options.new))
        if made:
            give_themes(guest, work)
        if not options.new and not options.since:
            give_page(guest, work, new, options.testers)
        if options.new:
            # The updater is NEW's own, as on a handheld. Its card has no loader. A Keep that
            # was cut is done again as over USB, with the files of this checkout.
            usb = guest.root/"link/old"
            usb.mkdir()
            for name in update_guest.bird_update.PARTS:
                shutil.copy(update_guest.ROOT/"kernel/rocknix/provision"/name, usb/name)
            for name in ("bird-update.py", "catalog.json", "key.pub"):
                shutil.copy(guest.root/"link/tool"/name, usb/name)
            for tool in (guest.root/"link/tool", usb):
                with (tool/"handheld.py").open("a") as f:
                    f.write(f"\n\ndef check_loader(disk):\n    return {described['loaders'][0]!r}\n")
            guest.archive()
        rescuer = rescue_guest.Guest(work/"rescue", kernel, busybox, modules, public)
        if options.since:
            # The old build's own updater, as its own bird-update.py sends it.
            own = guest.root/"link/old"
            shutil.copytree(work/"v1/boot/update", own)
            shutil.copy(work/"since/bird-update.py", own)
            shutil.copy(public, own/"key.pub")
            guest.archive()
            old_rescuer = rescue_guest.Guest(work/"rescue-old", kernel, busybox, modules, public)
        fresh = guest.card("fresh", tree)
        log = [None]
        capture = rescue_guest.capture

        def logged(args, **kwargs):
            if log[0]:
                at = next(i for i, a in enumerate(args) if str(a).startswith("if=none,id=card"))
                log[0].write_bytes(b"")
                node = lambda path: {"driver": "raw", "file": {"driver": "file", "filename": str(path)}}
                args[at-1:at+1] = ["-blockdev", json.dumps({
                    "driver": "blklogwrites", "node-name": "card", "file": node(kwargs["card"]), "log": node(log[0])})]
                if options.shuffle:
                    args[args.index("sd-card,drive=card")] = "virtio-blk-pci,drive=card,request-merging=off"
            return capture(args, **kwargs)
        rescue_guest.capture = logged

        jobs, only = [], set((options.only or "").split(","))
        made_at = {work: made}  # The themes that fit the builds of a folder.

        def case(name, source, act, builds, allowed, want, theme=None, at=work):
            """Run one step on a copy of a card, and keep the card from before it.
            theme: the owner then wants this one. at: the folder of the builds."""
            after = {"install": {"go-back", "install-again", "keep", "rescue-go-back", "keep-old", *OLD}, "go-back": {"install-again", "keep-old", *OLD},
                     "theme-choose": {"theme-change", "theme-leave", "theme-rescue", "theme-install", "theme-keep",
                                      "theme-go-back", "theme-own", "theme-own-install", "theme-digits"},
                     "theme-own": {"theme-own-install"},
                     "theme-welcome": {"theme-welcome-ours"},
                     "theme-install": {"theme-keep", "theme-go-back"},
                     "try-install": TRY.keys() - {"try-install", *(name for name in TRY if "theme" in name)},
                     "try-start": {"try-keep", "try-go-back", "try-keep-old", "try-install-usb", "try-rescue-go-back",
                                   "try-spare", "try-spare-again"},
                     "try-spare": {"try-spare-again"},
                     "try-go-back": {"try-keep-old", "try-install-usb"},
                     "try-failed-change": {"try-install-again"},
                     "try-theme-install": {"try-theme-start", "try-theme-go-back"},
                     "try-theme-start": {"try-theme-go-back"}}
            if options.only and only.isdisjoint({name, *after.get(name, ())}):
                return None
            card = work/name
            run("cp", "--sparse=always", source, card)
            log[0] = work/(name+".log")
            text = act(card)
            log[0] = None
            assert re.search("^(RESULT (0|10)|LEAVE reboot)$", text, re.M), update_guest.told(text)
            assert "RESULT" not in text or "FLASH ro 1\n" in text, update_guest.told(text)
            running = re.search(r"^RUNNING (\S+)$", text, re.M)
            if running and not options.new and options.pack in ("both", {old: "old", new: "new"}[running[1]]):
                assert f"PACK {running[1]}\n" in text, update_guest.told(text)
            jobs.append((name, source, work/(name+".log"), at, builds, allowed, want, theme, made_at.get(at, {})))
            print(f"ran {name}", flush=True)
            return card

        def link(action):
            return lambda card: guest.press(card, "", f"tool link={action}")

        updated = case("install", fresh, link("install"), both, both, kept)
        if not options.new and not options.since:
            case(WIFI, fresh, lambda card: guest.press(card, "A", "wifi"), both, both, kept)
        holed = work/"holed"
        run("cp", "--sparse=always", fresh, holed)
        sizes = [size for size, _ in u.inventory(work/new/"boot").values()]
        guest.punch(holed, True, (work/new/"boot/KERNEL").stat().st_size,
                    sum(sizes) + len(sizes)*u.PER_FILE + u.MARGIN + MIB)
        case("install-holes", holed, link("install"), both, both, kept)
        back = case("go-back", updated, link("revert"), both, both, kept)
        case("install-again", back, link("install"), both, both, kept)
        case("keep", updated, link("accept"), both, (new,), kept)
        # The same for a build that the updater wrote, whose names lie otherwise in BIRD's folders.
        case("keep-old", back, link("accept"), both, (old,), kept)
        if options.old or not options.new:
            case("rescue-go-back", updated, lambda card: rescuer.boot(card, "A", release=new), both, both, kept)
        def damage(tree, new=new):
            (tree/"boot/bird-releases"/new/"KERNEL").write_bytes(b"rot")
            (tree/"boot/bird-releases"/new/".complete").unlink()
            # One damaged file that is still there, and one that is gone. An ordinary real
            # build has only SYSTEM beside the games, so there the second one is on BIRD.
            with (tree/"data/Bird/runtime"/new/u.SYSTEM).open("r+b") as f:
                f.seek(MIB)
                f.write(b"rot")
            build = json.loads((work/new/"build.json").read_bytes())
            extra = [name for name in build["runtime"] if name != u.SYSTEM]
            gone = extra[0] if extra else "dtb.img"    # as the build lists it: a part's is packs/NAME
            (tree/("data/Bird/runtime" if extra else "boot/bird-releases")/new/gone).unlink()
            changed = {name for part, root in (("boot", tree/"boot/bird-releases"/new),
                                               ("runtime", tree/"data/Bird/runtime"/new))
                       for name, row in build[part].items()
                       if not (root/name).is_file() or u.record(root/name) != row}
            u.require({"KERNEL", u.SYSTEM, gone} <= changed, f"the damage for the repair changed only {changed}")
            os.truncate(tree/"data"/u.STORAGE, len(update_guest.STORAGE_SEED))
            shutil.copytree(work/new, tree/"data/Bird/incoming"/new)

        if options.since:
            # What the old build does itself, with the new one offered or beside it.
            def offered(name, source):
                card = work/name
                run("cp", "--sparse=always", source, card)
                guest.offer(card, work/new)
                return card
            console = lambda card: guest.press(card, "A")
            case("old-install", offered("offered", fresh), console, both, both, kept)
            if back:
                case("old-install-again", offered("offered-again", back), console, both, both, kept)
            case("old-keep", back, link("old-accept"), both, (old,), kept)
            # Its own rescue tool repairs it, and leaves the new build alone.
            beside = work/"beside"
            shutil.copytree(tree, beside)
            os.truncate(beside/"data"/u.STORAGE, update_guest.STORAGE_SIZE)
            u.install_build(beside/"boot", beside/"data", work/new, public)
            u.revert_build(beside/"boot", beside/"data", public)
            left = update_guest.expected(beside)
            damage(beside, old)
            case("repair-old", guest.card("beside-damaged", beside),
                 lambda card: old_rescuer.boot(card, "repair", release=old), (old,), (old,), left)
        kept_tree = after
        if made:
            kept_tree = work/"kept"
            shutil.copytree(after, kept_tree, ignore=shutil.ignore_patterns("storage.ext4"))

        damage(after)
        # A repair replaces its log. The other repairs start without one.
        (after/"data"/rescue_guest.LOG).write_text("an older repair\n"*90)
        # Both builds and the new one again, as files or as the update file: more than the usual guest can unpack.
        def damaged_card(name):
            usual = rescue_guest.MEMORY
            rescue_guest.MEMORY = max(usual, 5632) if options.new else usual
            try:
                return guest.card(name, after)
            finally:
                rescue_guest.MEMORY = usual

        damaged = damaged_card("damaged")
        (after/"data"/rescue_guest.LOG).unlink()
        if not options.since:
            # The same damage, repaired from the update file that a person copied. It stays.
            shutil.rmtree(after/"data/Bird/incoming"/new)
            beside = Path(options.new).resolve().parent/"along" if options.new else None    # As release.sh leaves it.
            handheld.pack(work/new, after/"data"/REPAIR_FILE, beside if beside and beside.is_dir() else None)
            case("repair-file", damaged_card("damaged-file"),
                 lambda card: rescuer.boot(card, "A", release=new), (new,), (new,), kept)
            (after/"data"/REPAIR_FILE).unlink()
            shutil.copytree(work/new, after/"data/Bird/incoming"/new)
        case("repair", damaged, lambda card: rescuer.boot(card, "repair", release=new), (new,), (new,), kept)

        # The steps to take again on the real volumes after a cut, and what they leave.
        again_with = {**{name: (["install"], installed) for name in AGAIN if "install" in name},
                      "keep": (["accept"], kept), "keep-old": (["accept"], intact),
                      "old-keep": (["accept"], intact)}  # The way out for a card that is stuck: bird-update.py from here.
        if options.new:
            again_with["keep"] = ["old-accept"], kept
        # A again, as often as it takes: go on with the download, install, keep, and nothing newer.
        again_with[WIFI] = ["A", "A", "A"], kept
        if made:
            def themed(name, source, theme, apps=("plain-1", "other-7")):
                """A tree with a theme chosen, and its files."""
                copy = work/f"tree-{name}"
                shutil.copytree(source, copy, ignore=shutil.ignore_patterns("storage.ext4"))
                rescue_guest.put(copy/"data", u.STORAGE, update_guest.STORAGE_SEED)
                write_apps(copy/"data", *apps)
                choose(work, copy, theme)
                return copy, update_guest.expected(copy)

            one = lambda *labels: tuple("v1"+label for label in labels)
            _, plain = themed("plain", tree, "plain")
            _, other = themed("other", tree, "other")
            chosen = case("theme-choose", fresh, link("theme-use-plain"), (old,), one("", "+plain-1"), plain, "plain")
            again_with["theme-choose"] = ["theme-use-plain"], plain
            case("theme-change", chosen, link("theme-use-other"), (old,), one("+plain-1", "+other-7"), other, "other")
            again_with["theme-change"] = ["theme-use-other"], other
            case("theme-leave", chosen, link("theme-leave"), (old,), one("+plain-1", ""), plain, "plain")
            again_with["theme-leave"] = ["theme-leave"], intact
            case("theme-rescue", chosen, lambda card: rescuer.boot(card, "A", release=old), (old,),
                 one("+plain-1", ""), plain, "plain")
            updated_app = themed("renew", tree, "plain")[0]
            write_apps(updated_app/"data", "plain-2", "other-7")
            _, renewed = themed("renewed", tree, "plain", ("plain-2", "other-7"))
            case("theme-renew", guest.card("updated-app", updated_app), link("theme-renew"), (old,),
                 one("+plain-1", "+plain-2"), renewed, "plain")
            # Renewing one that fits writes nothing: what a cut left goes with the next choice or update.
            again_with["theme-renew"] = ["theme-renew", "theme-use-plain"], renewed
            start_files = lambda files: {k: v for k, v in files.items()
                                         if k == "f/"+u.SELECTOR or k.startswith(f"f/{u.THEMES}/")}
            # A theme the person converted, and a look's digits written over the archive that the start names.
            _, own = themed("own", tree, themes.OWN)
            label, = (label[2:] for label in made if label.startswith(f"v1+{themes.OWN}-"))
            use_own = "theme-use-"+themes.OWN
            with_own = case("theme-own", chosen, link(use_own), (old,), one("+plain-1", label), own, themes.OWN)
            again_with["theme-own"] = [use_own], own
            _, own_final = themed("own-final", kept_tree, themes.OWN)
            case("theme-own-install", with_own, link("install"), both, ("v1"+label, "v2", "v2"+label), own_final, themes.OWN)
            again_with["theme-own-install"] = ["install", use_own], {**installed, **start_files(own_final)}
            digits = themed("digits", tree, "plain")[0]
            rescue_guest.put(digits/"data", "Bird/state/theme-choice-plain", DIGITS)
            before = guest.card("with-digits", digits)
            choose(work, digits, "plain")
            shown = update_guest.expected(digits)
            case("theme-digits", before, link("theme-use-plain"), (old,), one("+plain-1"), shown, "plain")
            again_with["theme-digits"] = ["theme-use-plain"], shown
            # A new card starts with the welcome's program (apps/welcome/start), and the power off after it
            # puts the card's theme there, or our menu where none was chosen.
            welcome = themes.WELCOME_START
            for name, wanted, label in (("theme-welcome", "plain", "+plain-1"), ("theme-welcome-ours", "", "")):
                copy = work/f"tree-{name}"
                shutil.copytree(tree, copy, ignore=shutil.ignore_patterns("storage.ext4"))
                rescue_guest.put(copy/"data", u.STORAGE, update_guest.STORAGE_SEED)
                write_apps(copy/"data", "plain-1", "other-7")
                new_card(work, copy)
                rescue_guest.put(copy/"data", themes.CHOSEN_LOOK, wanted.encode().ljust(32, b"\0"))
                rescue_guest.put(copy/"data", "Bird/state/welcome", b"1\n")
                done = work/f"done-{name}"
                shutil.copytree(copy, done)
                finish(work, done)
                want = update_guest.expected(done)
                case(name, guest.card(name+"-card", copy), link("theme-welcome"), (old,), one(f"+{welcome}-1", label),
                     want, wanted or None)
                # As with any theme, what a cut left on BIRD goes with the next choice.
                again_with[name] = ["theme-welcome", "theme-use-plain" if wanted else "theme-leave"], want
            _, final = themed("final", kept_tree, "plain")
            two = case("theme-install", chosen, link("install"), both, ("v1+plain-1", "v2", "v2+plain-1"), final, "plain")
            again_with["theme-install"] = ["install", "theme-use-plain"], {**installed, **start_files(final)}
            case("theme-keep", two, link("accept"), both, ("v2+plain-1",), final, "plain")
            again_with["theme-keep"] = ["accept"], final
            case("theme-go-back", two, link("revert"), both, ("v2+plain-1", "v1"), final, "plain")
            rotten, _ = themed("rotten", kept_tree, "plain")
            damage(rotten)
            case("repair-theme", guest.card("rotten", rotten), lambda card: rescuer.boot(card, "repair", release=new),
                 (new,), ("v2+plain-1", "v2"), final, "plain")

        with_parts, needs = {}, {"core-gb": ["retroarch"], "core-snes": ["retroarch"], "psp": [], "retroarch": []}
        inside = {"psp": []}  # The others are in SYSTEM.

        def holding(name, *left):
            """A card without these parts, or with those in SYSTEM switched off."""
            copy = home/f"tree-{name}"
            shutil.copytree(full, copy)
            for part in left:
                (copy/"data/Bird/runtime/v1"/u.pack_file(part)).unlink(missing_ok=True)
            (copy/"data"/u.CHOICES).write_text("bird-choices 1\n" + "".join(
                ("-" if part in left else "")+part+"\n" for part in sorted(needs)))
            return copy

        def install_parts(name):
            """The update on a card that left core-snes out, which it stays."""
            some = holding(name, "core-snes")
            before = part_guest.card(name+"-from", some)
            os.truncate(some/"data"/u.STORAGE, update_guest.STORAGE_SIZE)
            u.install_build(some/"boot", some/"data", home/"v2", key)
            beside = update_guest.expected(some)
            u.accept_build(some/"boot", some/"data", key)
            assert "\n-core-snes\n" in (some/"data"/u.CHOICES).read_text()
            case(name, before, lambda card: part_guest.press(card, "", "tool link=install"),
                 ("v1", "v2"), ("v1", "v2"), update_guest.expected(some), at=home)
            again_with[name] = ["install"], beside
            return some

        if not (options.new or options.since or options.pack or options.start or options.only and only.isdisjoint(ALONG)):
            home, noise = work/"along", random.Random(5)
            home.mkdir()
            for path, size in (("apps/linnet-2.birdapp", 300000), ("apps/tern-2.birdapp", 300000),
                               ("languages/es.birdlang", 20000), ("languages/pt.birdlang", 20000)):
                rescue_guest.put(home/"files", path, noise.randbytes(size))
            plain = Dress(home, None, busybox)

            def dressed(name, boot, public):
                plain(name, boot, public)
                if name == "v2":
                    listed = handheld.list_along(home/"files")
                    rescue_guest.put(boot, handheld.ALONG_LIST, listed)
                    rows = boot/"deploy-manifest.tsv"
                    rows.write_text(rows.read_text() + "\t".join(
                        ["file", handheld.ALONG_LIST, "644", *map(str, u.record(boot/handheld.ALONG_LIST))]) + "\n")
                    (boot/".complete").write_text(u.record(rows)[1]+"\n")
            full, key = prepare(home, dress=dressed)
            handheld.pack(home/"v2", home/("v2"+handheld.SUFFIX), home/"files")
            for path, size in (("apps/linnet-1.birdapp", 200000), ("apps/clock-1.birdapp", 50000),
                               ("languages/es.birdlang", 15000), ("languages/xx.birdlang", 15000)):
                rescue_guest.put(full/"data/Bird", path, noise.randbytes(size))
            store = home/"bird-store"
            store.write_text(STORE)
            store.chmod(0o755)
            run(store, "index", env={**os.environ, "BIRD_DATA": str(full/"data")})
            file = "v2"+handheld.SUFFIX
            before = home/"before"
            shutil.copytree(full, before)
            shutil.copy(home/file, before/"data")
            shutil.copy(home/"files/apps/linnet-2.birdapp", before/"data")
            along = update_guest.Guest(home, kernel, python, busybox, modules, link=(home/"v2", key))
            with_parts.update(dict.fromkeys(ALONG, along))
            page = along.root/"link/page"  # The last A looks for a newer one.
            page.mkdir()
            for path in (home/file, *(home/"files").rglob("*.bird*")):
                shutil.copy(path, page)
            wireless.announce(home/file, "https://birdos.test/"+file, page/"newest")
            for path, body in ((wireless.PHONE, PHONE), (wireless.CURL, CURL), (handheld.STORE, STORE)):
                (along.root/path[1:]).write_text(body)
                (along.root/path[1:]).chmod(0o755)
            along.archive()
            ends = home/"ends"
            shutil.copytree(full, ends)
            os.truncate(ends/"data"/u.STORAGE, update_guest.STORAGE_SIZE)
            u.install_build(ends/"boot", ends/"data", home/"v2", key)
            bring_along(ends/"data", home, key)
            u.accept_build(ends/"boot", ends/"data", key)
            want = update_guest.expected(ends)
            assert {k[len("d/Bird/"):] for k in want if k.startswith(("d/Bird/apps/", "d/Bird/languages/"))} == {
                "apps/linnet-2.birdapp", "apps/clock-1.birdapp", "apps/installed.tsv",
                "languages/es.birdlang", "languages/xx.birdlang"}
            later = home/"later"  # The new build is kept, and its look came afterwards.
            shutil.copytree(full, later)
            os.truncate(later/"data"/u.STORAGE, update_guest.STORAGE_SIZE)
            u.install_build(later/"boot", later/"data", home/"v2", key)
            u.accept_build(later/"boot", later/"data", key)
            os.truncate(later/"data"/u.STORAGE, len(update_guest.STORAGE_SEED))
            for name in ("apps/linnet-2.birdapp", "languages/es.birdlang"):
                shutil.copy(home/"files"/name, later/"data")
            for name, source, builds in (("along-install", before, ("v1", "v2")), ("along-wifi", full, ("v1", "v2")),
                                         ("along-later", later, ("v2",))):
                case(name, along.card(name+"-from", source), lambda card: along.press(card, "A", "wifi"),
                     builds, builds, want, at=home)
                again_with[name] = ["A", "A", "A"], want

        for name, v1, v2 in (("part-into-system", needs, inside), ("part-out-of-system", inside, needs)):
            if options.new or options.since or options.pack or options.start or options.only and name not in only:
                continue
            home = work/name.replace("part-", "home-")
            home.mkdir()
            full, key = prepare(home, dress=Dress(home, None, busybox), parts={"v1": (v1, ()), "v2": (v2, ())})
            with_parts[name] = part_guest = update_guest.Guest(home, kernel, python, busybox, modules, link=(home/"v2", key))
            held = u.present_packs({"packs": v2}, install_parts(name)/"data/Bird/runtime/v2")
            assert held == v2.keys() - {"core-snes"}, held

        if not (options.new or options.since or options.pack or options.start or options.only and
                only.isdisjoint(PARTS.keys() - with_parts.keys())):
            home = work/"parts"
            home.mkdir()
            full, key = prepare(home, dress=Dress(home, None, busybox), parts={
                "v1": (needs, ()), "v2": ({**needs, "core-new": ["retroarch"]}, ("core-new",))})
            part_guest = update_guest.Guest(home, kernel, python, busybox, modules, link=(home/"v2", key))
            with_parts.update(dict.fromkeys(PARTS.keys() - with_parts.keys(), part_guest))
            only_psp = holding("psp", "core-gb", "core-snes", "retroarch")
            handheld.pack(home/"v1", only_psp/"data"/("v1"+handheld.SUFFIX))
            for name, before, after in (
                    ("part-delete", holding("full"), holding("snes", "core-gb")),
                    ("part-delete-last", holding("gb", "core-snes"), only_psp),
                    ("part-add", only_psp, holding("gb-again", "core-snes"))):
                want = {k: v for k, v in update_guest.expected(after).items() if not k.endswith(handheld.SUFFIX)}
                case(name, part_guest.card(name+"-before", before),
                     lambda card: part_guest.press(card, "", "tool link="+PARTS[name]), ("v1",), ("v1",), want, at=home)
                again_with[name] = [PARTS[name]], want
            assert "-core-new\n" in (install_parts("part-install")/"data"/u.CHOICES).read_text()
        if not (options.new or options.since or options.pack or options.start or options.only and only.isdisjoint(TRY)):
            home = work/"try"
            home.mkdir()
            plain = Dress(home, None, busybox)

            def dressed(name, boot, public):
                plain(name, boot, public)
                replace(boot, "update/themes.py", (boot/"update/themes.py").read_bytes() + STORED.encode())
            full, key = prepare(home, dress=dressed, fallback=True)
            made_at[home] = make_themes(home, ("v1", "v2"), full/"data")
            for name in ("incoming", "log"):
                (full/"data/Bird"/name).mkdir()
            rescue_guest.put(full/"data", "Bird/state/favorites.txt", b"GB/Test.gb\n")  # Every card has this folder.
            trying = update_guest.Guest(home, kernel, python, busybox, modules, link=(home/"v2", key))
            give_themes(trying, home)
            give_page(trying, home, "v2")
            with_parts.update(dict.fromkeys(TRY, trying))
            rescue_try = rescue_guest.Guest(home/"rescue", kernel, busybox, modules, key)

            def offered(name, source):
                """The card with the update file on it, as the person copies it there."""
                if not source:  # Left out by --only.
                    return None
                card = home/name
                run("cp", "--sparse=always", source, card)
                trying.offer(card, home/"v2")
                return card

            def tried(source, theme=None):
                """What the card holds once the try has ended well and the build is kept."""
                copy = home/f"kept-{theme}"
                shutil.copytree(source, copy)
                os.truncate(copy/"data"/u.STORAGE, update_guest.STORAGE_SIZE)
                u.install_build(copy/"boot", copy/"data", home/"v2", key)
                u.accept_build(copy/"boot", copy/"data", key)
                if theme:
                    choose(home, copy, theme)
                shutil.copy(copy/"boot"/u.SELECTOR, copy/"boot"/u.SECOND)
                return update_guest.expected(copy)
            step = lambda keys, stage="tool", guest=trying: lambda card: guest.press(card, keys, stage)
            for prefix, theme in (("try-", None), ("try-theme-", "plain")):
                before = full
                if theme:
                    before = home/"themed"
                    shutil.copytree(full, before)
                    choose(home, before, theme)
                want = tried(before, theme)
                ran = ("v1+plain-1",) if theme else ("v1",)
                later = ("v2", "v2+plain-1") if theme else ("v2",)
                put = lambda name, source, act, allowed: case(
                    prefix+name, source, act, ("v1", "v2"), allowed, want, theme, at=home)
                armed = put("install", offered(prefix+"offered", trying.card(prefix+"fresh", before)), step("A"), ran)
                started = put("start", armed, step("", "start word=2 from=trial"), ran+later)
                back = put("go-back", started, step("BA"), later[-1:]+("v1",))
                if theme:
                    continue
                put("keep", started, step("A"), later)
                # Three starts of v2 didn't finish: the loader started v1. Then "try it again".
                stayed = put("spare", started, step("", "start from=spare"), ran+later)
                put("spare-again", stayed, step("A", "note"), ran+later)
                failed = put("failed-change", armed, step("", "start word=2"), ran)
                put("install-again", offered("offered-again", failed), step("A"), ran)
                put("keep-old", back, step("", "tool link=accept"), ran)
                put("keep-armed", armed, step("", "tool word=1 link=accept"), ran)
                put("go-back-armed", armed, step("", "tool word=1 link=revert"), ran)
                put("install-usb", back, step("", "tool link=install"), ran+later)
                put("rescue-go-back", started, lambda card: rescue_try.boot(card, "A", release="v2"), ran+later)
            again_with.update(dict.fromkeys(TRY, (None, None)))
        if options.only:
            jobs = [job for job in jobs if job[0] in only]
        failed = False
        if options.start:
            sram = bytearray((options.uboot/"spl/sunxi-spl.bin").read_bytes())
            struct.pack_into("<I", sram, 0x24, 2048)
            (work/"sram").write_bytes(sram)
        if options.loader:
            sram, boot = importlib.import_module("check-loader-build").parts(options.loader.read_bytes(), work)
            (work/"sram").write_bytes(sram)
            (work/"bird-boot").write_bytes(boot)
        elif options.bird_boot:
            (work/"bird-boot").write_bytes(b"".join((options.bird_boot/f"bird-boot.{end}").read_bytes()
                                                    for end in ("bin", "dtb")))
        if options.loader or options.bird_boot:
            # Leaves the card selected, as our first stage does.
            run("aarch64-linux-gnu-gcc", "-O2", "-ffreestanding", "-nostdlib", "-static", "-mgeneral-regs-only",
                "-fno-stack-protector", "-Wl,-e,begin", "-Wl,-Ttext=0x4c000000", "-Wl,--build-id=none",
                update_guest.ROOT/"kernel/bird-boot/check/first-stage.c", "-o", work/"stage")
        workers = min(4, os.cpu_count() or 1)
        parts = [(n, workers) for n in range(workers)] if options.shuffle else [None]
        looks = [(job, part) for job in jobs for part in parts]
        with ProcessPoolExecutor(workers) as pool:
            looked = pool.map(look, *zip(*looks))
            if options.shuffle:  # Its cards are many. With guests beside them 16 GB are not enough.
                looked = list(looked)
            for (job, _), (name, report, problems, chosen, last) in zip(looks, looked):
                print("FAIL" if problems else "ok", report, flush=True)
                for problem in problems:
                    print("  ", problem, flush=True)
                failed |= bool(problems)
                if name in again_with:
                    # Play on, then the same step again, by the updater on the
                    # real volumes. No save may be lost.
                    end, theme = job[6], job[7]

                    def tries(number, card):
                        """Updates with A at every start, until the new build is kept. The clock
                        chip's word was armed for half of the cuts, and the guest's loader reads it."""
                        trying.offer(card, home/"v2")
                        texts, word = [], "1" if number % 2 else ""
                        for _ in range(6):
                            word = {"1": " word=2 from=trial", "2": " word=0", "0": " word=0"}.get(word, "")
                            texts.append(trying.press(card, "A", "tool"+word))
                            word = re.search("^WORD (.?)", texts[-1], re.M)[1]
                            if "/v1/" not in "".join(rescue_guest.files(texts[-1])[0]):
                                break
                        if theme:
                            texts.append(trying.press(card, "", f"tool link=theme-use-{theme}"))
                        return texts
                    wanted = {chosen[k] for k in chosen if k == "nameless" or k.startswith(("most", "last", "first", "odd"))}
                    def again(job):
                        number, card = job
                        check_bird(card)
                        ours = bird_names(card)
                        # A leftover folder may list the same new files. They count where they belong.
                        shown = rescue_guest.files(guest.boot(card, "play"))[0]
                        linux = {k[1:] for k in shown if k.startswith("f/")}
                        assert linux == ours, f"Linux shows other names on BIRD: {sorted(linux ^ ours)}"
                        played = {k: v for k, v in shown.items() if k.startswith("d/ROMS/") and "/played" in k}
                        steps, left = again_with[name]
                        want = {**(end if name in TRY else left), **played}
                        texts = tries(number, card) if name in TRY else [with_parts.get(name, guest).press(card, step, "wifi") if name in PAGE else
                                 with_parts.get(name, guest).press(card, "", f"tool link={step}")
                                 for step in steps]
                        text, ends = texts[-1], "^RESULT (0|10)$" if name in PAGE or name in TRY else "^RESULT 0$"
                        found = {k: v for k, v in rescue_guest.files(text)[0].items() if "/Bird/.lost-" not in k and not (k.count("/") == 1 and k.endswith(OFFERED))}
                        bad = [k for k in found.keys() | want.keys() if found.get(k) != want.get(k)]
                        card.unlink()
                        return number, len(played) == 120 and all(re.search(ends, t, re.M) for t in texts) and not bad, bad[:5], text

                    with ThreadPoolExecutor(1 if options.new else 3) as guests:  # 4 GB each with real builds.
                        for number, good, bad, text in guests.map(again, cards(work, job[1], job[2], wanted, name)):
                            aside = ", leftovers moved aside" if "moved out of the way" in text else ""
                            print("ok" if good else "FAIL", f"{name}: done again after write {number}{aside}",
                                  "" if good else (bad, update_guest.told(text)), flush=True)
                            failed |= not good
                if options.start:
                    wanted = {last} if name.startswith("repair") else set(chosen.values())
                    found = start(options, work, cards(work, job[1], job[2], wanted, name))
                    bad = [(n, said) for n, said in found if said[0] != said[1] or said[0] not in job[5]]
                    names = [said[0] for _, said in found]
                    print("FAIL" if bad else "ok", f"{name}: started twice from {len(found)} cuts,",
                          ", ".join(f"{names.count(n)} times {n}" for n in job[5]), bad or "", flush=True)
                    failed |= bool(bad)
        sys.exit(1 if failed else print("PASS"))


if __name__ == "__main__":
    main()
