#!/usr/bin/env python3
"""Real SD cards going in and out of a second slot on an emulated ARM64 machine.

usage: check-second-card-guest.py ROOT

The real bird-dev, bird-init, bird-second-card.py, library index, bird-scope
and the backup app's card code, on exFAT, FAT32 and ext4. The cards' bytes are
compared afterwards: only the backup may have written. Then it is switched off
with a card in, in order, at once as the menu does, and with one that stopped
answering, and the first card has to be clean. Its table of services
and the finished start are stand-ins, and so is the slot's address. A folder that
keeps its own name is shown, its system's folder deleted, and it is
switched off with a game of it open.

ROOT is a folder with these AArch64 packages unpacked over each other:
linux-image and its two linux-modules, busybox-static, python3.12-minimal,
libpython3.12-stdlib, libsystemd-dev, libc6-dev and what they need. Also needs
qemu-system-aarch64, aarch64-linux-gnu-gcc, mtools, dosfstools, exfatprogs,
e2fsprogs, sfdisk, zstd and cpio. About two minutes and a half.
"""
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

from guest_diagnostics import awake

ROOT = Path(__file__).resolve().parents[2]
MIB = 1 << 20
SLOT = "0000:00:04.0"
MODULES = "sdhci cqhci sdhci-pci fat vfat exfat nls_utf8 nls_iso8859-1".split()
TREES = {
    "a": {"ROMS/SFC/Zelda.sfc": "zelda", "ROMS/SFC/Shelf/Mario.sfc": "mario" * 200000, "ROMS/SFC/Same.sfc": "same",
          "ROMS/gb/Pokémon é.gb": "pokemon", "ROMS/psx/Disc.cue": 'FILE "Track.bin" BINARY\n', "ROMS/psx/Track.bin": "t",
          "ROMS/Ports/Run.sh": "no", "MUOS/save/file/x.srm": "theirs",
          "ROMS/gb/Tetris é.gb": "t", "MUOS/save/file/Gambatte/Tetris é.srm": "old" * 2730 + "ok",
          "ROMS/gb/Red.gb": "r", "MUOS/save/file/Gambatte/Red.srm": "x" * 32768,
          "MUOS/info/collection/Best é/Red.cfg": "/mnt/union/ROMS/gb/Red.gb\ngb\nRed\n",
          "MUOS/info/favourite/Zelda.cfg": "/mnt/mmc/ROMS/SFC/Zelda.sfc\nsfc\nZelda\n", "MUOS/info/catalogue/GB x/box/Red.png": "p",
          "ROMS/nds/Mario.nds": "ds", "MUOS/save/drastic-legacy/backup/Mario.dsv": "stars" * 1000 + "|-DESMUME SAVE-|"},
    "b": {"Game Boy (GB)/Tetris.gb": "tetris", "Super Nintendo (SFC)/Zelda.sfc": "another zelda", "Loose.gba": "loose"},
    "c": {"roms/snes/Ext.sfc": "ext"},
}

INIT = r"""#!/usr/bin/busybox sh
b=/usr/bin/busybox
$b --install -s /usr/bin
export PATH=/usr/bin
mount -t devtmpfs dev /dev; mount -t proc proc /proc; mount -t sysfs sys /sys; mount -t tmpfs run /run; mount -t tmpfs tmp /tmp
mkdir -p /run/bird /var/run
mount -t cgroup2 cgroup /sys/fs/cgroup
for m in /modules/*; do insmod $m || echo "GUEST insmod $m"; done
# The slots are found at the same time. The first has to be number 0.
i=0; until [ -b /dev/mmcblk0 ]; do
	i=$((i+1)); [ $i -lt 20 ] || { echo "GUEST FAIL no card"; poweroff -f; }
	usleep 500000
	[ ! -b /dev/mmcblk1 ] || { rmmod sdhci_pci; insmod /modules/*sdhci-pci.ko; }
done
case $(cat /proc/cmdline) in
*stage=prepare*)
	for disk in vda:exfat:one vdb2:exfat:a vdc:ext4:c; do
		set -- $(echo $disk | tr : ' ')
		mkdir -p /mnt; mount -t $2 /dev/$1 /mnt || echo "GUEST FAIL prepare $1"
		cp -r /trees/$3/. /mnt/; sync
		# The ext4 card was pulled without a goodbye.
		[ $2 = ext4 ] || umount /mnt
	done
	echo "GUEST prepared"; poweroff -f ;;
esac
case $(cat /proc/cmdline) in
*stage=off*)
	# As mount-storage.sh: /storage is a file on the games partition.
	mkdir -p /run/bird-data /storage
	mount -t exfat /dev/mmcblk0 /run/bird-data && mount -t ext4 -o loop /run/bird-data/storage.img /storage || echo "GUEST FAIL storage"
	mkdir -p /storage/bird-data /storage/roms /storage/media
	mount --bind /run/bird-data /storage/bird-data
	mount --bind /storage/bird-data/ROMS /storage/roms; mount --bind /storage/bird-data/MEDIA /storage/media
	: >/run/started
	sh /off.sh &
	case $(cat /proc/cmdline) in *stage=off-stuck*) exec bird-init-stuck ;; esac
	exec bird-init ;;
esac
mkdir -p /storage/bird-data /storage/roms /storage/media
mount -t exfat /dev/mmcblk0 /storage/bird-data || echo "GUEST FAIL first card"
mount --bind /storage/bird-data/ROMS /storage/roms; mount --bind /storage/bird-data/MEDIA /storage/media
sh /steps.sh 2>&1 | while IFS= read -r line; do echo "GUEST $line"; done
echo "GUEST end"; poweroff -f
"""

STEPS = r"""
D=/storage/bird-data L=/storage/bird-data/Bird/library/inventory.tsv
fail() {
	echo "FAIL $*"; cat /proc/mounts /run/bird/second-card.json /run/bird/log/* $D/Bird/library/report.txt; ps | grep -v '\['; dmesg | tail -20
	umount /storage/roms; umount /storage/media; umount $D; poweroff -f; sleep 100
}
until_() { what=$1; shift; i=0; until eval "$*"; do i=$((i+1)); [ $i -lt 600 ] || fail "$what: $*"; usleep 50000; done; }
starts() { grep -c "bird-second-card start" /run/bird/log/init; }
running() { for p in /proc/[0-9]*; do [ $p = /proc/$$ ] || ! tr '\0' ' ' 2>/dev/null <$p/cmdline | grep -q "$1" || return 0; done; return 1; }
ask() { echo "$*" >/tmp/turn; echo "WANT $*"; }
says() { until_ "the row to say $1" "grep -q '^$1' /run/bird/second-card.txt"; }
has() { grep -q "$1" $L; }
gone() { ! grep -q "\.sd2\|/run/bird/second/" /proc/mounts; }
# The kernel says it is there or not, then the list has caught up.
quiet() { until_ settled 'systemctl is-active --quiet bird-second-card; [ $? = 0 ] && ! running bird-library-index'; }

# Every step takes seconds. If one stands still, say where every process waits:
# once on 2026-12-24 all of it slept for minutes after a swap, and nothing told why.
(before=; while sleep 60; do
	now=$(cat /tmp/turn 2>/dev/null)
	[ "$now" != "$before" ] || { echo 8 >/proc/sys/kernel/printk; echo "GUEST stands still at: $now"; dmesg | tail -40; ps
		for key in w l t; do echo $key >/proc/sysrq-trigger; done; }
	before=$now
done) </dev/null >/dev/console 2>&1 &

# Keep the standard library compiled, as SYSTEM does.
python3 /flash/bird/bird-library-index.py $D >/dev/null || fail index
python3 -c "import ctypes, fcntl, json, shutil, subprocess"
has Same.sfc || fail "first card's own list"

# A folder that keeps its own name (docs/LIBRARY_INDEX.md) is shown
# read-only under the games' mount. Deleting the system's folder, by file sharing
# or a shell, takes nothing out of it.
A=/storage/roms/MD/.as/megadrive
kept() { [ "$(cat $D/ROMS/megadrive/Sonic.md)" = sonic ] && [ "$(cat $D/ROMS/megadrive/Shelf/Two.md)" = two ] || fail "lost after $1"; }
has "MD/.as/megadrive/Sonic.md" && has "MD/Own.md" || fail "folder of another name in the list"
[ "$(cat $A/Sonic.md)" = sonic ] || fail "shown folder"
touch $A/new 2>/dev/null && fail "the shown folder can be written"
[ -z "$(ls -A $D/ROMS/MD/.as/megadrive)" ] || fail "shown under the data mount"
bird-remove $D ROMS/MD && fail "a folder in use as a mount was removed"
kept "file sharing"
[ ! -e $D/ROMS/MD/Own.md ] || fail "the system's own folder was not deleted"
rm -rf /storage/roms/MD 2>/dev/null
kept "rm in a shell"
umount -l $A || fail "unmount"
[ "$(bird-scope owner $A/Sonic.md | head -1)" = MD/Sonic.md ] || fail "a start under another name"
touch $A/new 2>/dev/null && fail "a start mounts it writable"
rm -rf /storage/roms/MD 2>/dev/null
kept "rm after a start"
python3 /flash/bird/bird-library-index.py $D >/dev/null || fail "index again"
has "MD/.as/megadrive/Shelf/Two.md" || fail "gone from the list"
[ "$(grep -c " $A " /proc/mounts)" = 1 ] || fail "mounted twice"
kept "a second index"
echo "ok a folder of another name"
BIRD_INIT_ROOT=/ bird-init >/run/init.out 2>&1 &
until_ init '[ -S /run/bird/init.sock ]'
sleep 2
# Nobody put a card in: nothing ran for it.
[ "$(starts)" = 0 ] || fail "did not wait for the start's own work"
: >/run/started
until_ "the look at the slot" 'grep -q "bird-second-card exit" /run/bird/log/init'
[ ! -e /run/bird/log/bird-second-card ] || [ ! -s /run/bird/log/bird-second-card ] || fail "work without a card"
echo "ok nothing more than a look without a card: $(grep "bird-second-card exit" /run/bird/log/init)"

# A SNES game from snesna, started by the real launcher. The stand-in for
# RetroArch saves where it is told to, as the real one does.
mkdir -p /storage/.config/retroarch /storage/.config/system/configs /storage/.config/profile.d /var/log /var/run/0-runtime-dir /usr/lib/libretro /usr/lib/bird/core-id
: >$D/Bird/state/saves-p2
echo x >/usr/lib/libretro/snes9x_libretro.so; echo x >/usr/lib/libretro/snes9x_libretro.info
printf '%064d_%064d\n' 0 0 >/usr/lib/bird/core-id/snes9x
echo system.language=en >/storage/.config/system/configs/system.cfg
printf 'video_fullscreen_x = "0"\nvideo_fullscreen_y = "0"\nnetwork_cmd_enable = "true"\nnetwork_cmd_port = "55355"\nconfig_save_on_exit = "false"\n' >/storage/.config/retroarch/retroarch.cfg
printf 'contract_revision=bird-application-v1\npublished_uptime=0.42\n' >/run/bird/application-contract-ready
printf '#!/usr/bin/sh\nfor a; do case $a in */Saves/*) echo forty >"$a/Chrono.srm" && echo "$4" >/tmp/played ;; esac; done\n' >/usr/bin/retroarch
chmod 755 /usr/bin/retroarch
printf '1\n-\nChrono\n/storage/roms/SNES/.as/snesna/Chrono.sfc\n' >/tmp/request
bird-scope run /tmp/request || { s=$?; tail $D/Bird/log/* /var/log/exec.log; fail "the SNES game did not start: $s"; }
grep -q "/SNES/.as/snesna/Chrono.sfc" /tmp/played || fail "$(cat /tmp/played)"
saved=$(find $D/Saves -name Chrono.srm)
[ "$saved" = "$D/Saves/snes9x_p2/SNES/Chrono.sfc/Chrono.srm" ] || fail "the save is at: $saved"
[ "$(ls $D/ROMS/snesna)" = Chrono.sfc ] || fail "something was written beside the game"
echo "ok saved in a game of snesna: $saved"
# The later starts find no application settled, as before this one.
rm /run/bird/application-contract-ready /storage/.config/retroarch/retroarch.cfg

mkdir -p $D/Saves/gambatte_p2/GB/Red.gb; echo mine >$D/Saves/gambatte_p2/GB/Red.gb/Red.srm
ask insert a
until_ "games of card a" 'has "SNES/.sd2/sfc/Zelda.sfc"'
# The saves muOS left there are in place when the list is.
T=$D/Saves/gambatte_p2/GB; X=$(printf 'Tetris \303\251')
yes old | tr -d '\n' | head -c 8190 >/tmp/old; printf ok >>/tmp/old
cmp "$T/$X.gb/$X.srm" /tmp/old || fail "a save of muOS: $(find $D/Saves; cat $D/Bird/library/other-saves.txt)"
grep -q "^stars.*SAVE-|" $D/ROMS/NDS/Mario.dsv || fail "a DS save of muOS"
[ "$(cat $T/Red.gb/Red.srm)" = mine ] || fail "a save was replaced"
grep -q "saves-copied MUOS" /run/bird/menu-notice || fail "nobody was told"
rm /run/bird/menu-notice "$T/$X.gb/$X.srm"
quiet
echo "ok saves of muOS"
B=$(printf 'Best \303\251')
[ "$(cat $D/Bird/state/favorites.txt)" = /storage/roms/SNES/.sd2/sfc/Zelda.sfc ] || fail "favorites of muOS: $(cat $D/Bird/library/other-lists.txt)"
[ "$(cat "$D/Bird/state/collections/$B.txt")" = /storage/roms/GB/.sd2/gb/Red.gb ] || fail "a collection of muOS"
[ -f "/run/bird/second/card1/MUOS/info/catalogue/GB x/box/Red.png" ] && grep -q "^GB.*/card1/MUOS/info/catalogue/GB x/box$" $D/Bird/library/card-art || fail "box art of muOS"
rm "$D/Bird/state/collections/$B.txt"; : >$D/Bird/state/favorites.txt
# With the card in, as the kernel tells it, both count it as looked through.
for f in other-saves other-lists; do grep -q '"cards": {"' $D/Bird/state/$f.json || fail "$f did not finish: $(cat $D/Bird/state/$f.json)"; done
echo "ok lists of muOS"
for f in "SNES/.sd2/sfc/Shelf/Mario.sfc" "GB/.sd2/gb/Pokémon é.gb" "PS/.sd2/psx/Disc.cue"; do has "$f" || fail "no $f"; done
has "Run.sh" && fail "a port of the second card"
has "sd2/sfc/Same" && fail "the same game twice"
[ "$(cat /storage/roms/SNES/.sd2/sfc/Zelda.sfc)" = zelda ] || fail "game content"
touch /storage/roms/SNES/.sd2/sfc/new 2>/dev/null && fail "the card can be written"
touch /storage/roms/SNES/.sd2/new 2>/dev/null && fail "the view can be written"
grep mmcblk1 /proc/mounts | grep -v "ro," && fail "mounted writable"
grep "exit code" /run/bird/log/init | tail -1
echo "ok a muOS card with a boot partition"

# Whose save, on a real exFAT card. Case differs, which the file system ignores.
set -- $(ls /storage/bird-data/ROMS/SNES)
bird-scope owner /storage/roms/SNES/.sd2/sfc/Zelda.sfc >/tmp/owner || fail owner
[ "$(head -1 /tmp/owner)" = SNES/Zelda.sfc ] || fail "$(cat /tmp/owner)"
mkdir -p "$D/Saves/snes9x_p2/SNES/Zelda.sfc"; echo mine >"$D/Saves/snes9x_p2/SNES/Zelda.sfc/Zelda.srm"

# The backup writes the same card, in its own mounts.
python3 -B /backup.py || fail backup
[ "$(cat /storage/roms/SNES/.sd2/sfc/Zelda.sfc)" = zelda ] || fail "view after the backup"
touch /storage/roms/SNES/.sd2/sfc/new 2>/dev/null && fail "the card can be written after the backup"
echo "ok the backup app beside it"

# Pulled while a game reads it.
: >/run/bird/content-runner-x.state
exec 5</storage/roms/SNES/.sd2/sfc/Shelf/Mario.sfc
echo 3 >/proc/sys/vm/drop_caches
n=$(starts)
ask eject
until_ "a pulled card" gone
timeout 20 cat <&5 >/dev/null 2>&1; [ $? != 124 ] && [ $? != 143 ] || fail "reading a pulled card hangs"
exec 5<&-
has "Zelda.sfc" || fail "list renewed during a game"
until_ "Python to end during a game" '! grep -qx python3 /proc/[0-9]*/comm 2>/dev/null' 
rm /run/bird/content-runner-x.state
until_ "a list without the card" '! has "\.sd2"'; says none
has Same.sfc || fail "the first card's list"
[ -z "$(ls -A /storage/roms/SNES/.sd2)" ] || fail "leftovers"
quiet
cp /request /tmp/request; bird-scope run /tmp/request >/dev/null 2>&1
grep -q "NOT IN" /tmp/said || fail "no message for a game whose card is gone"
echo "ok pulled during a game"

ask insert b
until_ "card b" 'has "Tetris.gb"'
quiet; says "files 3"
has "GBA/.sd2/files/Loose.gba" || fail "a loose file"
bird-scope owner "/storage/roms/SNES/.sd2/super nintendo (sfc)/zelda.SFC" >/tmp/owner || fail "owner b"
case "$(head -1 /tmp/owner)" in SNES/zelda.SFC@*) ;; *) fail "one save for two games: $(cat /tmp/owner)" ;; esac
[ "$(cat "$D/Saves/snes9x_p2/SNES/Zelda.sfc/Zelda.srm")" = mine ] || fail "a save changed"
echo "ok a MinUI card without partitions, and another game of the same name"

# Swapped before anything had time to look.
ask swap c
until_ "card c" 'has "SNES/.sd2/snes/Ext.sfc"'
has Tetris && fail "two cards mixed"
quiet
echo "ok swapped for an ext4 card that was not unmounted"

ask swap junk
until_ "junk" 'grep -q "only exFAT, FAT32 and ext4" $D/Bird/library/report.txt'
says format
has "\.sd2" && fail "rows of an unreadable card"
echo "ok unreadable card"
ask swap hurt
sleep 1; quiet
echo "the row says $(cat /run/bird/second-card.txt)"
has Same.sfc || fail "the first card's list beside a damaged card"
echo "ok damaged card"
dmesg | grep -i "oops\|BUG:\|blocked for more" && fail "kernel trouble"

# A last one, in place when the handheld starts: chosen before it is attached.
ask swap a
until_ "again" 'has "SNES/.sd2/sfc/Zelda.sfc"'
quiet
[ ! -e "$T/$X.gb/$X.srm" ] || fail "a save deleted here came back"
[ ! -e /run/bird/menu-notice ] || fail "told twice"
[ ! -s $D/Bird/state/favorites.txt ] && [ ! -e "$D/Bird/state/collections/$B.txt" ] || fail "rows taken out came back"
umount -l /storage/roms/*/.sd2 /run/bird/second/card*; rm /run/bird/second-card.json; rm -f /tmp/said
cp /request /tmp/request; bird-scope run /tmp/request >/dev/null 2>&1
[ -e /storage/roms/SNES/.sd2/sfc/Zelda.sfc ] && [ ! -e /tmp/said ] || fail "a launch does not attach the card"
echo "ok a game chosen first"
awk '/bird-second-card (start|exit)/' /run/bird/log/init
kill %1; sleep 1
umount -l /storage/roms/*/.sd2 /run/bird/second/card* /storage/roms/*/.as/*
umount /storage/roms; umount /storage/media; umount $D || fail "first card stays busy"
echo "PASS"
"""

OFF = r"""
i=0
until [ -S /run/bird/init.sock ] && systemctl is-active --quiet bird-second-card; do usleep 50000; done
echo "GUEST WANT insert a"
until [ -e /run/bird/second-card.json ]; do
	i=$((i+1)); [ $i -lt 600 ] || { echo "GUEST FAIL no card to switch off with"; poweroff -f; }
	usleep 50000
done
exec 5</storage/roms/SNES/.sd2/sfc/Shelf/Mario.sfc
# A game of a folder that keeps its own name is still open too.
bird-scope owner /storage/roms/MD/.as/megadrive/Sonic.md >/dev/null || echo "GUEST FAIL alias"
exec 6</storage/roms/MD/.as/megadrive/Sonic.md
echo "GUEST off with $(grep -c "\.sd2" /proc/mounts) folders of the second card"
# What is mounted read-only while its filesystem is writable: power off has to count it too.
awk '{ for (i = 7; $i != "-"; i++); if ($6 ~ /^ro/ && $(i+3) ~ /^rw/) print "GUEST read-only view", $5, $(i+1), $(i+2) }
	END { print "GUEST", NR, "mounts" }' /proc/self/mountinfo
case $(cat /proc/cmdline) in *stage=off-stuck*) python3 -B /stuck.py || echo "GUEST FAIL stuck.py" ;; esac
echo SAVED-JUST-BEFORE-THE-END >/storage/bird-data/Saves/last.srm
case $(cat /proc/cmdline) in *stage=off-*) systemctl poweroff --force ;; *) systemctl poweroff ;; esac
sleep 60; echo "GUEST FAIL still on"
"""

# A second card the backup writes to, which then stops answering: device-mapper
# holds every request. Afterwards sync() never returns.
STUCK = r"""
import ctypes, fcntl, struct
def ask(number, flags=0, targets=0, data=b""):
    size = 312 + len(data)
    head = struct.pack("<3I2I2i3IQ", 4, 0, 0, size, 312, targets, 0, flags, 0, 0, 0) + b"stuck".ljust(264, b"\0")
    fcntl.ioctl(control, 3 << 30 | 312 << 16 | 0xfd << 8 | number, bytearray(head + data))
control = open("/dev/mapper/control", "r+b", buffering=0)
sectors = int(open("/sys/block/vda/size").read())
ask(3)
table = b"/dev/vda 0\0".ljust(16, b"\0")
ask(9, 0, 1, struct.pack("<2QiI", 0, sectors, 0, 40 + len(table)) + b"linear".ljust(16, b"\0") + table)
ask(6)
import os
os.makedirs("/run/spare")
assert not ctypes.CDLL(None).mount(b"/dev/dm-0", b"/run/spare", b"ext4", 0, None)
with open("/run/spare/copy", "wb") as file:
    file.write(b"copy" * 500000)
ask(6, 1 << 1 | 1 << 10 | 1 << 11)      # suspend, as it is, without a flush
"""

BACKUP = r"""
import sys
sys.path[:0] = ["/sync", "/provision"]
from pathlib import Path
import sync_spare as spare
spare.alone()
found = [d for n, d in enumerate(spare.partitions()) if spare.mount(d, spare.MOUNTS/str(n)) and (spare.MOUNTS/str(n)/"ROMS").is_dir()]
assert len(found) == 1, found
place = spare.MOUNTS/str(spare.partitions().index(found[0]))
assert spare.writable(place)
assert Path("/storage/roms/SNES/.sd2/sfc/Zelda.sfc").read_text() == "zelda"
spare.write_on_card(place/"birdOS/saves/x.srm", b"copy" * 5000, 1700000000)
for n in range(len(spare.partitions())):
    spare.unmount(spare.MOUNTS/str(n))
line, = [l.split() for l in open("/proc/self/mountinfo") if "/run/bird/second/card" in l]
assert line[-1].split(",")[0] == "ro", line
"""



def run(*command, **more):
    return subprocess.run([str(c) for c in command], check=True, **more)


def tree(top, files):
    for name, text in files.items():
        path = top/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


def swap_address(text):
    assert "4022000.mmc" in text
    return text.replace("4022000.mmc", SLOT)


def build(work, system):
    root = work/"root"
    for name in ("usr/bin", "usr/lib", "dev", "proc", "sys", "run", "tmp", "etc", "var", "modules", "storage", "flash/bird", "sync",
                 "provision", "mnt"):
        (root/name).mkdir(parents=True)
    for name in ("bin", "lib", "sbin"):
        (root/name).symlink_to("usr/" + {"sbin": "bin"}.get(name, name))
    triple = "aarch64-linux-gnu"
    shutil.copy(next(p for p in (system/"bin/busybox", system/"usr/bin/busybox") if p.exists()), root/"usr/bin/busybox")
    shutil.copy(system/"usr/bin/python3.12", root/"usr/bin/python3")
    shutil.copytree(system/"usr/lib/python3.12", root/"usr/lib/python3.12", symlinks=True,
                    ignore=shutil.ignore_patterns("test", "idlelib", "__pycache__", "config-*", "sitecustomize.py"))
    (root/"usr/lib"/triple).mkdir()
    for path in (system/"usr/lib"/triple).glob("*.so*"):
        if path.exists() and not path.is_dir():
            shutil.copy(path, root/"usr/lib"/triple/path.name)
    shutil.copy(next((system/"usr/lib"/triple).glob("ld-linux-aarch64.so.1")), root/"usr/lib/ld-linux-aarch64.so.1")
    release = next(p for m in ("lib/modules", "usr/lib/modules") if (system/m).is_dir() for p in (system/m).iterdir())
    for n, name in enumerate(MODULES):
        found = next(release.rglob(f"{name}.ko*"), None)
        if found:
            run("zstd", "-qdf", found, "-o", root/f"modules/{n:02}-{name}.ko")
    # ---- what is tested
    cc = ["aarch64-linux-gnu-gcc", "-std=gnu11", "-O1", "-w", f"-I{work}"]
    real = (ROOT/"tools/system/bird-init.h").read_text()
    head = real[:real.index("static const struct service services[] = {")]
    entry = real[real.index('    { .name = "bird-second-card"'):]
    entry = entry[:entry.index("\") },\n") + 6]

    head = re.sub(r"(\} (?:mounts|sysctls)\[\] = )\{.*?\n\};", r"\1{ { 0 } };", head, flags=re.S)
    (work/"table.h").write_text(head + 'static const struct service services[] = {\n'
        '    { .name = "bird-coldplug", .kind = ONESHOT, .argv = ARGV("/usr/bin/sh", "-c", "until [ -e /run/started ]; do usleep 50000; done") },\n'
        '    { .name = "bird-last-game", .kind = ONESHOT, .after = "bird-coldplug", .argv = ARGV("/usr/bin/true") },\n'
        '    { .name = "pipewire", .kind = SIMPLE, .argv = ARGV("/usr/bin/sleep", "1000") },\n'
        '    { .name = "bird-mounts", .kind = ONESHOT, .argv = ARGV("/usr/bin/true") },\n'
        '    { .name = "bird-dev-watch", .kind = SIMPLE, .argv = ARGV("/usr/bin/bird-dev", "watch") },\n' + entry + "};\n")
    run(*cc, f'-DBIRD_INIT_TABLE="{work}/table.h"', "-o", root/"usr/bin/bird-init", ROOT/"tools/system/bird-init.c")
    (work/"remove.c").write_text('#define _GNU_SOURCE\n#include "bird-files.h"\n'
        "int main(int c, char **v) { return c != 3 || files_remove(open(v[1], O_RDONLY | O_DIRECTORY), v[2]) != 0; }\n")
    run(*cc, f"-I{ROOT}/tools/phone", "-o", root/"usr/bin/bird-remove", work/"remove.c")
    # The same with the held device as the second card, and less patience.
    run(*cc, f'-DBIRD_INIT_TABLE="{work}/table.h"', '-DCARDS="mmcblk0","dm-0"', '-DSECOND_DEVICE="/dev/dm-0"', "-DCARD_STUCK_MS=5000",
        "-DCARD_IDLE_MS=5000", "-o", root/"usr/bin/bird-init-stuck", ROOT/"tools/system/bird-init.c")
    for name in ("systemctl", "systemd-run"):
        (root/"usr/bin"/name).symlink_to("bird-init")
    run(*cc, f'-DBIRD_DEV_TABLE="{ROOT}/kernel/rocknix/tests/bird-dev/table.h"', f'-DSECOND_SLOT="/{SLOT}/"', "-o",
        root/"usr/bin/bird-dev", ROOT/"tools/system/bird-dev.c")
    (work/"content-tuples.h").write_text(run("bash", ROOT/"tools/system/content-tuples.sh",
        ROOT/"kernel/rocknix/stock-root/run-content.sh", capture_output=True, text=True).stdout)
    run(*cc, f"-I{system}/usr/include", '-DPART_SCREEN="/screen"', "-o", root/"usr/bin/bird-scope",
        ROOT/"tools/system/bird-scope.c", system/"usr/lib"/triple/"libsystemd.so.0", "-Wl,--allow-shlib-undefined")
    for name in ("bird-library-index.py", "generate-launcher-catalog.py", "kernel/rocknix/stock-root/run-content.sh"):
        shutil.copy(ROOT/name, root/"flash/bird")
    (root/"usr/lib/bird-saves").mkdir()
    for name in ("other_saves.py", "other_lists.py", "import_os_saves.py", "relocate.py"):
        shutil.copy(ROOT/"kernel/rocknix/provision"/name, root/"usr/lib/bird-saves")
    (root/"flash/bird/bird-second-card.py").write_text(swap_address((ROOT/"bird-second-card.py").read_text()))
    for path in (ROOT/"tools/apps/sync").glob("*.py"):
        shutil.copy(path, root/"sync")
    (root/"sync/sync_spare.py").write_text(swap_address((ROOT/"tools/apps/sync/sync_spare.py").read_text()))
    for path in (ROOT/"kernel/rocknix/provision").glob("*.py"):
        shutil.copy(path, root/"provision")
    (root/"backup.py").write_text(BACKUP)
    (root/"steps.sh").write_text(STEPS)
    (root/"off.sh").write_text(OFF)
    (root/"stuck.py").write_text(STUCK)
    (root/"init").write_text(INIT)
    (root/"screen").write_text('#!/usr/bin/sh\necho "$@" >/tmp/said\n')
    (root/"request").write_text("2\nx\nZelda\n/storage/roms/SNES/.sd2/sfc/Zelda.sfc\n")
    for name in ("init", "screen"):
        (root/name).chmod(0o755)
    tree(root/"trees/one", {"ROMS/SNES/Same.sfc": "same", "ROMS/GB/x.gb": "x", "ROMS/PS/y.cue": "y", "ROMS/GBA/z.gba": "z",
                            "MEDIA/LISTEN/a.mp3": "a", "Bird/state/save-profile": "bird-saves-v1\n", "Bird/log/x": "",
                            "Saves/x": "", "States/x": "", "ROMS/MD/Own.md": "own",
                            "ROMS/snesna/Chrono.sfc": "chrono", "ROMS/megadrive/Sonic.md": "sonic", "ROMS/megadrive/Shelf/Two.md": "two"})
    with open(root/"trees/one/storage.img", "wb") as file:
        file.truncate(8 * MIB)
    run("mkfs.ext4", "-q", root/"trees/one/storage.img")
    for name in "ac":
        tree(root/"trees"/name, TREES[name])
    names = subprocess.run(["find", ".", "-print0"], cwd=root, check=True, capture_output=True).stdout
    with open(work/"initrd", "wb") as out:
        run("cpio", "--null", "-o", "-H", "newc", "--quiet", cwd=root, input=names, stdout=out)
    return next(system.glob("boot/vmlinuz-*"))


def cards(work):
    def blank(name, size=128):
        with open(work/name, "wb") as file:
            file.truncate(size * MIB)
        return work/name
    run("mkfs.exfat", "-q", blank("one"), stdout=subprocess.DEVNULL)
    a = blank("a")
    run("sfdisk", "-q", a, input="start=2048,size=65536,type=c\nstart=67584,type=7\n", text=True)
    run("mkfs.fat", "-F", "16", "--offset", "2048", a, "32768", stdout=subprocess.DEVNULL)
    part = blank("part", 95)
    run("mkfs.exfat", "-q", part, stdout=subprocess.DEVNULL)
    with open(a, "r+b") as file:
        file.seek(67584 * 512)
        file.write(part.read_bytes())
    part.unlink()
    b = blank("b")
    run("mkfs.fat", "-F", "32", b, stdout=subprocess.DEVNULL)
    tree(work/"tree-b", TREES["b"])
    run("mcopy", "-s", "-i", b, *(work/"tree-b").iterdir(), "::/", env=dict(os.environ, LC_ALL="C.UTF-8"))
    run("mkfs.ext4", "-q", "-F", blank("c"))
    with open(blank("junk"), "r+b") as file:
        file.write(b"\xebR\x90NTFS    " + os.urandom(1 << 20))


def boot(work, kernel, stage, drives, talk=None):
    command = ["qemu-system-aarch64", "-M", "virt", "-cpu", "cortex-a53", "-smp", "2", "-m", "1024", "-accel", "tcg,thread=multi",
               "-display", "none", "-serial", "stdio", "-no-reboot", "-net", "none", "-kernel", kernel, "-initrd", work/"initrd",
               "-qmp", f"unix:{work}/qmp,server=on,wait=off",
               "-append", f"console=ttyAMA0 quiet loglevel=3 panic=-1 stage={stage}", *drives]
    with awake([str(c) for c in command]) as command:
        # As PCI devices the slots get their numbers in this order: 3 and 4.
        guest = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        timer = threading.Timer(280, guest.kill)
        timer.start()
        said, begin = [], time.monotonic()
        try:
            for raw in guest.stdout:
                line = raw.decode(errors="replace").rstrip()
                said.append(line)
                print(f"{time.monotonic() - begin:6.1f} {line}", flush=True)
                if talk and "GUEST WANT " in line:
                    talk(line.split("GUEST WANT ")[1].split())
        finally:
            timer.cancel()
            guest.kill()
            guest.wait()
    return "\n".join(said)


def switch_off(work, kernel, stage, drives, talk):
    said = boot(work, kernel, stage, drives, talk)
    assert ("Power down" in said or stage == "off-stuck") and "GUEST FAIL" not in said, f"{stage}: did not switch off"
    first = (work/"one").read_bytes()
    assert "bird-init-shutd".encode("utf-16le") not in first, f"{stage}: bird-init-shutdown.log on the first card"
    assert b"SAVED-JUST-BEFORE-THE-END" in first, f"{stage}: a save is lost"
    # exFAT's VolumeDirty
    assert not first[106] & 2, f"{stage}: the first card is marked as in use"


def main(system):
    with tempfile.TemporaryDirectory(prefix="bird-second-card-") as temp:
        work = Path(temp)
        kernel = build(work, Path(system))
        cards(work)
        disks = [x for name in ("one", "a", "c") for x in
                 ("-drive", f"file={work}/{name},format=raw,if=none,id={name}", "-device", f"virtio-blk-pci,drive={name}")]
        spare = ["-drive", f"file={work}/b,format=raw,if=none,id=sd", "-device", "sdhci-pci", "-device", "sd-card,drive=sd"]
        assert "GUEST prepared" in boot(work, kernel, "prepare", disks + spare)
        # A card with its folders damaged but its first sector fine.
        shutil.copy(work/"a", work/"hurt")
        with open(work/"hurt", "r+b") as file:
            for at in range(67584 * 512 + 2 * MIB, 67584 * 512 + 8 * MIB, 65536):
                file.seek(at)
                file.write(os.urandom(4096))
        before = {name: hashlib.sha256((work/name).read_bytes()).digest() for name in ("b", "c", "hurt")}
        first = ["-drive", f"file={work}/one,format=raw,if=none,id=one", "-device", "sdhci-pci,id=s1,addr=3",
                 "-device", "sd-card,bus=pcie.0/s1/sd-bus,drive=one",
                 "-drive", "if=none,id=empty", "-device", "sdhci-pci,id=s2,addr=4", "-device", "sd-card,bus=pcie.0/s2/sd-bus,drive=empty,id=slot"]

        def qmp(*commands):
            with socket.socket(socket.AF_UNIX) as s:
                s.settimeout(30)    # The console is not read meanwhile.
                s.connect(str(work/"qmp"))
                f = s.makefile("rw")
                f.readline()
                for name, arguments in (("qmp_capabilities", {}), *commands):
                    f.write(json.dumps({"execute": name, "arguments": arguments}) + "\n")
                    f.flush()
                    while "event" in (answer := json.loads(f.readline())):
                        pass
                    assert "return" in answer, answer

        def talk(want):
            if want[0] in ("eject", "swap"):
                qmp(("eject", {"id": "slot", "force": True}))
            if want[0] == "swap":
                time.sleep(0.6)
            if want[0] in ("insert", "swap"):
                qmp(("blockdev-change-medium", {"id": "slot", "filename": str(work/want[1]), "format": "raw"}))

        said = boot(work, kernel, "steps", first, talk)
        assert "GUEST PASS" in said and "GUEST FAIL" not in said, "the guest did not finish"
        for name, digest in before.items():
            assert hashlib.sha256((work/name).read_bytes()).digest() == digest, f"card {name} was written"
        for name, at in (("one", 0), ("a", 67584 * 512)):
            with open(work/name, "rb") as file:
                file.seek(at)
                (work/"check").write_bytes(file.read())
            run("fsck.exfat", "-n", work/"check", stdout=subprocess.DEVNULL)
        for stage in ("off", "off-now"):
            switch_off(work, kernel, stage, first, talk)
        # And with a second card that no longer answers.
        shutil.copy(work/"c", work/"spare")
        switch_off(work, kernel, "off-stuck", [*first, "-drive", f"file={work}/spare,format=raw,if=none,id=v",
                                               "-device", "virtio-blk-pci,drive=v"], talk)
        print("PASS second card on ARM64: nothing written on it but the backup, and both exFAT cards are clean")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
