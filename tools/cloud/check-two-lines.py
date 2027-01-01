#!/usr/bin/env python3
"""The early start with the data partition opened beside the release check (two_lines.py) and with bird/ in one file (packed.py).

usage: check-two-lines.py [--reuse-reads] [--ahead-events] [--warm-order 2|3|4] [--script-folder] [--click-device] [--rest-shell] [--early-root DIR] [--map-later] [--only NAME,...] [--forms NAME,...] [--times N] [--keep DIR] [--late DIRECTORY] QEMU IMAGE DTB BUSYBOX DOSFSTOOLS INIT_SCRIPTS

Starts Linux on the h700-qemu.patch board with the real /init, launcher, early
programs, release loader and hooks, on the same card in these forms: one (today's), both
(both lines), pack (bird.sqfs), pack-both, and pack-shell, where the native check is
missing and the shell has to check and mount the pack. -tables adds bird-tables (early-tables.c),
which asks for SYSTEM's folder lists early, -lists the same program built to read /storage's too,
and -warm bird-warm (early-warm.c), which asks for the files that bird-ready compares, and for the menu's shell, and -ahead bird-ahead
(early-ahead.c), which asks for the reads of BIRD's check and of both mounts. -onward has one program in the place
of /init's script (early-onward.c), with all three. PID 1 has to find the same environment and files. The refused-N
cases tell it to refuse at its check number N: the script then has to start all as if nothing had been. SYSTEM is a small stand-in with lists as long
as the real one's, whose PID 1 reports what it finds.
--reuse-reads tries early_ahead=3, early_tables=3 (in -lists) and early_seal_reads=1
together. The seal in the single program has to match the one in fsck.vfat and
the one made on the build computer. Use --map-later for a kernel with map_later.
--ahead-events makes bird-ahead wait for the partition with inotify.
--warm-order selects the order of the reads in bird-warm. 3 looks up the last two
names on SYSTEM and reads PID 1 early. 4 brings just the lookups forward.
--script-folder opens the folder for the final scripts before /init moves /flash.
--rest-shell loads repair and update functions without the command builtin.
--click-device gives the native click process an open device directory. Require it to reach
the serial device again after PID 1 has moved the mounts. No audio hardware is needed.
--early-root DIR uses the BusyBox, musl and fsck.fat from the root made by early.sh.
The static BUSYBOX still builds the data fixture and runs the test PID 1. Try whole,
old-update and forced-repair with and without --rest-shell. A host shell or a full
BusyBox can conceal missing builtins in the one on the card.
All have to arrive with the same mounts. A damaged release, and every step of
the data partition that can fail, has to stop all with the same reason, with
nothing left mounted and PID 1 never started. A BIRD that was not closed has to be repaired on
the card itself, not only in memory. first-start is a small image on a larger card, which
bird-grow makes larger. forced-repair is a check that gives up, so that /init asks and repairs.
no-rest and half-rest are an early archive whose /init-rest is missing or cut off: the
start goes on without what lies there, and card mode is still reached. Each of these is a card's first start,
with the full check of BIRD. --times compares the marks and the card's reads
of N starts each, with the emulated card's own speed: ordinary starts, after
a first one, or with --first the first ones. They show order and
a rough gain, not the handheld's times. --late starts them from the card through
bird-boot, which leaves while the early archive still arrives: IMAGE then needs
late_archive=1, and DIRECTORY is what kernel/bird-boot/build.sh made for sector 1024.

QEMU, IMAGE and DOSFSTOOLS are as for check-update-writes.py. DTB is the board's. BUSYBOX is a
static AArch64 one. INIT_SCRIPTS is the folder of ROCKNIX's initramfs scripts at
the pinned commit, with init and functions.
"""
import argparse
import concurrent.futures
import gzip
import hashlib
import mmap
import os
from pathlib import Path
import re
import shutil
import statistics
import struct
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
ROCK, STOCK = ROOT/"kernel/rocknix", ROOT/"kernel/rocknix/stock-root"
sys.path.insert(0, str(ROCK/"provision"))
sys.path.insert(0, str(ROCK))
import growable
import packed
import onward
import two_lines
from release_verify import RUNTIME_FILES
sys.path.insert(0, str(ROOT/"tools/system"))
import card as composed

MIB, RELEASE = 1 << 20, "two-lines-test"
BOOT_AT, BOOT_SIZE, DATA_SIZE = 16*MIB, 128*MIB, 112*MIB
CARD = 1024*MIB  # What a first start has to fill.
BUILDER, LOCAL = ROCK/"build-stock-root-early-initramfs.sh", ROCK/"build-bird-local-binary.sh"
INIT_SHA = "3473415af0cf5df44e70259c3392817b1df421a12a617ec083ec018ff51dbc48"
LISTED = 6000
STORAGE = "Bird/system/ROCKNIX-STORAGE"

FILL = """#!/usr/bin/busybox sh
/usr/bin/busybox --install -s /usr/bin
export PATH=/usr/bin
mount -t devtmpfs dev /dev; mount -t proc proc /proc
i=0; until [ -b /dev/mmcblk0p2 ]; do i=$((i+1)); [ $i -lt 100 ] || poweroff -f; usleep 100000; done
mkdir /data; mount -t exfat /dev/mmcblk0p2 /data && cp -r /fill/. /data/ && umount /data && echo FILLED >/dev/ttyS0
sync; poweroff -f
"""
PID1 = """#!/usr/bin/busybox sh
export PATH=/usr/bin:/usr/sbin
echo "bird-handoff mark=pid1" >/dev/kmsg
# The real start opens programs all over SYSTEM. So does this.
for i in 3 9 14 21 26 33 38 41 47 52 55 59; do for f in /usr/share/lists/$i/a*; do [ -f "$f" ]; done; done
echo "bird-handoff mark=lists" >/dev/kmsg
exec >/dev/ttyS0 2>&1
echo "CARD $(cat /sys/block/mmcblk0/stat)"
echo "PID1 $$"
tr '\\0' '\\n' </proc/1/environ | sort | sed 's/^/ENV /'
for f in 0 1 2 3; do echo "FD $f $(readlink /proc/1/fd/$f)"; done
while read -r id parent dev root at options rest; do echo "MOUNT $at $root $options ${rest#* - }"; done </proc/self/mountinfo
[ -f /storage/marker ] && [ -f /storage/roms/game ] && [ -f /storage/media/film ] && [ -f /run/bird-data/ROMS/game ] && echo FOLDERS
echo written >/storage/bird-data/ROMS/new && echo written >/storage/new && echo WRITABLE
cat /run/bird/boot-watchdog-disarmed
sed 's/^/MENU /' /run/bird/initramfs-launcher.log
ls -l /run/bird
echo "LOADER $(cat /proc/device-tree/chosen/bird,boot-loader)"
dmesg | grep -E 'bird-(init|handoff|archive)|bird (mount_storage|card-mode)|error|EXT4-fs|SQUASHFS|exfat' | sed 's/^/LOG /'
for f in bird-launcher supervisor.sh bird-device-contract.tsv launcher-base.xrgb; do sha256sum "/flash/bird/$f"; done | sed 's/^/SUM /'
ls -l /flash/bird/supervisor.sh | sed 's/^/MODE /'
for d in /sys/block/loop*/loop; do echo "LOOP $(cat "$d/backing_file") $(cat "$d/dio") $(cat "$d/../ro")"; done
sh -c 'echo x >/flash/bird/supervisor.sh' 2>/dev/null && echo WROTE
echo "CLICK $(cat /run/clicked 2>/dev/null)"
echo "OVERLAYS $(readlink /run/kernel-overlays) $(cat /run/overlays-script 2>/dev/null)"
sleep 1; echo "EARLY FILES LEFT $(sed -n 's/^Shmem: *//p' /proc/meminfo)"
wait; for p in /proc/[0-9]*/stat; do read -r pid name state rest <"$p"; [ "$state" = Z ] && echo "ZOMBIE $name"; done
echo END; sync; poweroff -f
"""


def run(*args, **more):
    return subprocess.run([str(a) for a in args], check=True, **more)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def put(root, name, body=b"", mode=0o644):
    path = root/name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body if isinstance(body, bytes) else body.encode())
    path.chmod(mode)
    return path


def archive(tree):
    names = run("find", ".", "-print0", cwd=tree, capture_output=True).stdout
    cpio = run("cpio", "-0o", "-H", "newc", "--quiet", "--owner=0:0", cwd=tree, input=names, stdout=subprocess.PIPE).stdout
    return gzip.compress(cpio, 1, mtime=0)


CLICKED = r"""
#include <fcntl.h>
#include <stdio.h>
#include <unistd.h>
int main(int argc, char **argv)
{
    int run, number = 0;
    char path[200];
    /* A refused release never reaches the test PID 1, so say it here too. */
    int held = BIRD_CLICK_DEVICE && argc == 2 && argv[1][0] != '/';
    int tty = held ? openat(0, "ttyS0", O_WRONLY) : open("/dev/ttyS0", O_WRONLY);
    if (tty >= 0) {
        dprintf(tty, "TEST click started\n");
        close(tty);
    }
    if (argc != 2)
        return 1;
    run = open(argv[1][0] == '/' ? "/run" : ".", O_DIRECTORY);
    if (held) {
        int found = 0;
        for (int i = 0; i < 1000 && !found; i++) {
            found = faccessat(run, "test-after-move", F_OK, 0) == 0;
            if (!found)
                usleep(1000);
        }
        if (!found || (tty = openat(0, "ttyS0", O_WRONLY)) < 0)
            return 1;
        dprintf(tty, "TEST click after move\n");
        close(tty);
    }
    snprintf(path, sizeof path, "%s/click-level", argv[1]);
    if (access(path, R_OK))
        return 1;
    /* The script writes it once we run. */
    for (int i = 0; i < 1000 && !number; i++, usleep(1000)) {
        int fd = openat(run, "bird-click.pid", O_RDONLY);
        if (fd >= 0) {
            ssize_t got = read(fd, path, sizeof path - 1);
            close(fd);
            if (got > 0) {
                path[got] = 0;
                sscanf(path, "%d\n", &number);
            }
        }
    }
    if (number == getpid())
        dprintf(openat(run, "clicked", O_WRONLY | O_CREAT, 0644), "its own number and the folder\n");
    unlinkat(run, "bird-click", 0);
}
"""


class Bench:
    more = "printk.time=1 printk.devkmsg=on"  # On Linux's command line, for the marks.
    end = r"^(END|FILLED)\r?$|reboot: "

    def __init__(self, work, args):
        self.work, self.args = work, args
        self.early()
        self.system()
        (work/"storage").mkdir()
        put(work/"storage", "marker")
        with (work/"STORAGE").open("wb") as f:
            f.truncate(64*MIB)
        run("mkfs.ext4", "-q", "-O", "orphan_file", "-d", work/"storage", work/"STORAGE")

    def early(self):
        """The early archive: the builder's own /init and programs."""
        root, scripts = self.work/"early", self.args.scripts
        for name in "dev proc sys tmp flash sysroot storage run update etc usr/bin usr/sbin usr/lib opt/bird".split():
            (root/name).mkdir(parents=True)
        for name in ("bin", "sbin", "lib"):
            (root/name).symlink_to("usr/"+name)
        early = self.args.early_root
        shutil.copy(early/"usr/bin/busybox" if early else self.args.busybox, root/"usr/bin/busybox")
        (root/"usr/bin/busybox").chmod(0o755)
        # The static fixture needs links. The early shell can also start applets by itself.
        listed = run("qemu-aarch64", self.args.busybox, "--list", capture_output=True, text=True).stdout.split() \
            if shutil.which("qemu-aarch64") else None
        self.applets = listed or APPLETS
        # Only the fixture in SYSTEM needs all of its applets. Copy the early
        # links as early.sh made them, or a missing command can look available.
        if early:
            for name in ("sh", "bash", "bc"):
                if (early/"usr/bin"/name).is_symlink():
                    (root/"usr/bin"/name).symlink_to("busybox")
        else:
            for name in self.applets:
                if name not in ("busybox", "bash"):
                    (root/"usr/bin"/name).symlink_to("busybox")
            (root/"usr/bin/bash").symlink_to("busybox")
        shutil.copy(scripts/"functions", root/"functions")
        put(root, "device.init")
        official = self.work/"init.official"
        official.write_text((scripts/"init").read_text().replace("@DISTRONAME@", "ROCKNIX").replace("@KERNEL_NAME@", "KERNEL"))
        if sha(official) != INIT_SHA:
            raise SystemExit("INIT_SCRIPTS is not the pinned init")
        # The words of Linux's line that this init knows, and those that make early-onward.c leave it to the script.
        loop = official.read_text().split("for arg in $(cat /proc/cmdline); do\n")[1].split("\ndone\n")[0]
        ours = (ROOT/"tools/system/early-onward.c").read_text().split("others[] = {")[1].split("};")[0]
        if set(re.findall(r"(?m)^    (\w+=?)\*?\)$", loop)) - {"quiet"} != set(re.findall('"([^"]+)"', ours)) - {"bird_release="}:
            raise SystemExit("early-onward.c doesn't know the words of the pinned init")
        text = BUILDER.read_text()
        start, end = text.index("awk -v source_overlay="), text.index("# The native mount table is fixed")
        recipe = "set -e\nfail() { echo \"$1\" >&2; exit 1; }\n" + text[start:end] + "mv \"$PAYLOAD/init.ordered\" \"$PAYLOAD/init\"\n"
        (root/"etc").rmdir()
        run("bash", "-c", recipe, env=dict(os.environ, PAYLOAD=str(root), OFFICIAL_INIT=str(official), SOURCE_OVERLAY="1",
                                            BIRD_REST_SHELL=str(int(self.args.rest_shell))))
        for name in ("bird-early.sh", "bird-card-mode.sh", "bird-card-update.sh",
                     "bird-card-apply.sh", "bird-release-loader.sh"):
            put(root, name, (STOCK/name).read_text().replace("=v0.0.0-unbuilt", "="+RELEASE), 0o755)
        (root/"init").chmod(0o755)
        shutil.copy(ROOT/"launcher/bird-launcher.c", self.work)
        self.programs = {}
        for name in ("early-launcher", "bird-early-fifo", "bird-card-keys", "bird-sha256", "bird-release-verify-source", "bird-wait-tf1", "bird-hand-over"):
            out = root/"opt/bird"/{"early-launcher": "bird-launcher"}.get(name, name.replace("-source", ""))
            run("sh", LOCAL, "--build", name, "--object", self.work/"o", "--output", out,
                env=dict(os.environ, CLANG=shutil.which("clang"), LLD=shutil.which("ld.lld"),
                         READELF=shutil.which("llvm-readelf") or shutil.which("readelf")), stdout=subprocess.DEVNULL)
        flags = "-Os -ffreestanding -fno-builtin -fno-stack-protector -fno-asynchronous-unwind-tables -fno-pic -no-pie " \
                "-static -nostdlib -Wl,--build-id=none,-z,noexecstack,-e,_start".split()
        reuse = int(self.args.reuse_reads)
        seal = f"-DBIRD_SEAL_READS={reuse}"
        for source, name in (("early-blkid.c", "blkid"), ("early-fatseal.c", "fsck.vfat")):
            run("aarch64-linux-gnu-gcc", *flags, seal, ROOT/"tools/system"/source, "-o", root/"usr/sbin"/name)
        if early:
            # early.sh links these two programs against one reduced musl.
            shutil.copy(early/"usr/lib/libc.so", root/"usr/lib/libc.so")
            (root/"usr/lib/ld-musl-aarch64.so.1").symlink_to("libc.so")
            shutil.copy(early/"usr/sbin/fsck.fat", root/"usr/sbin/fsck.fat")
        else:
            dos = self.work/"dosfstools"
            dos.mkdir()
            run("tar", "-xf", self.args.dosfstools, "-C", dos, "--strip-components=1")
            with (self.work/"dosfstools.log").open("wb") as log:
                run("./configure", "--host=aarch64-linux-gnu", "--without-iconv", "CC=aarch64-linux-gnu-gcc",
                    "LDFLAGS=-static", cwd=dos, stdout=log, stderr=log)
                run("make", "-C", "src", "-j4", "fsck.fat", cwd=dos, stdout=log, stderr=log)
            shutil.copy(dos/"src/fsck.fat", root/"usr/sbin/fsck.fat")
        shutil.copy(ROOT/"tools/system/early-fsck.sh", root/"usr/sbin/fsck")
        for path in (root/"usr/sbin").iterdir():
            path.chmod(0o755)
        if early:
            (root/"usr/sbin/blockdev").symlink_to("../bin/busybox")
            (root/"etc/mtab").symlink_to("/proc/self/mounts")
            (root/"lib64").symlink_to("lib")
            (root/"usr/lib64").symlink_to("lib")
            (root/"usr/lib/ld-linux-aarch64.so.1").symlink_to("/sysroot/usr/lib/ld-linux-aarch64.so.1")
        self.initrd = self.work/"initrd"
        self.initrd.write_bytes(archive(root))
        # The other /init: one program for its first steps, and one for the rest.
        self.second = self.work/"second"
        self.second.mkdir()
        run("python3", ROCK/"native-early-shell.py", root/"init", self.second/"bird-init-shell")
        run("sh", LOCAL, "--build", "bird-early-init-onward", "--object", self.work/"o", "--output", self.second/"init",
            env=dict(os.environ, CLANG=shutil.which("clang"), LLD=shutil.which("ld.lld"),
                     READELF=shutil.which("llvm-readelf") or shutil.which("readelf")), stdout=subprocess.DEVNULL)
        put(self.second, "bird-hand-rest.sh", (STOCK/"bird-hand-rest.sh").read_text(), 0o755)
        inputs = self.work/"onward-inputs.h"
        inputs.write_text(composed.source_input_header())
        (self.second/"usr/sbin").mkdir(parents=True)
        run("aarch64-linux-gnu-gcc", "-mcpu=cortex-a53", "-ffunction-sections", "-fdata-sections", *flags, "-Wl,--gc-sections,-s,-z,max-page-size=4096",
            f"-DBIRD_CLICK_DEVICE={int(self.args.click_device)}", seal, "-DBIRD_ONWARD", "-DBIRD_RELEASE_SOURCE_INPUTS", "-DONWARD_TEST", "-include", inputs,
            *(ROOT/f"tools/system/early-{x}.c" for x in ("onward", "blkid", "fatseal")),
            *(STOCK/f"bird-{x}.c" for x in ("release-verify", "hand-over")), "-o", self.second/"usr/sbin/bird-onward")
        # In place of bird-click, which needs a speaker. It says whether it was given the right folder and its own number.
        (self.work/"clicked.c").write_text(CLICKED)
        run("aarch64-linux-gnu-gcc", "-O1", "-static", f"-DBIRD_CLICK_DEVICE={int(self.args.click_device)}",
            self.work/"clicked.c", "-o", self.work/"clicked")
        run("cc", "-O1", "-DEARLY_FATSEAL_HOST", ROOT/"tools/system/early-fatseal.c", "-o", self.work/"fatseal")
        # The programs that only ask for reads, alone and together.
        self.hints = {}
        for hints in (("tables",), ("warm",), ("tables", "warm"), ("ahead",), ("ahead", "warm"), ("lists", "warm"), ("ahead", "tables", "warm"), ("ahead", "lists", "warm")):
            for hint in hints:
                source = {"lists": "tables"}.get(hint, hint)
                storage = 1 + reuse if hint == "lists" else 0
                run("aarch64-linux-gnu-gcc", *flags, seal, f"-DBIRD_WARM={self.args.warm_order}", f"-DBIRD_STORAGE_TOO={storage}",
                    f"-DBIRD_SCRIPT_FOLDER={int(self.args.script_folder)}",
                    f"-DBIRD_SELECTED_RELEASE={2 * reuse}", f"-DMAP_LATER={int(self.args.map_later)}",
                    f"-DBIRD_AHEAD_EVENTS={int(self.args.ahead_events)}", "-I", STOCK,
                    ROOT/f"tools/system/early-{source}.c", "-o", root/f"usr/sbin/bird-{source}")
            self.hints[hints] = self.work/("initrd-"+"-".join(hints))
            self.hints[hints].write_bytes(archive(root))
            for hint in hints:
                (root/"usr/sbin"/("bird-tables" if hint == "lists" else f"bird-{hint}")).unlink()
        # The shell's own lines stand in for both programs.
        for name in ("bird-release-verify", "bird-hand-over"):
            (root/"opt/bird"/name).rename(self.work/name)
        self.shell = self.work/"initrd-shell"
        self.shell.write_bytes(archive(root))

    def archive_for(self, form, name="whole"):
        """The early archive of this form. A case's own files lie behind it, and Linux lets the last one win."""
        hints = tuple(hint for hint in HINTS if hint in form)
        found = self.shell if "shell" in form else self.hints.get(hints, self.initrd)
        if "onward" in form:
            found = self.one_program(form, found)
        if name not in EARLY:
            return found
        over = self.work/f"over-{name}-{form}"
        shutil.rmtree(over, ignore_errors=True)
        EARLY[name](self.work/"early", over)
        both = self.work/f"initrd-{name}-{form}"
        both.write_bytes(found.read_bytes()+archive(over))
        shutil.rmtree(over)
        return both

    def one_program(self, form, found):
        """The same archive with /init in one program, early-onward.c, and what it has to know of this form's texts."""
        both, over, texts = self.work/f"initrd-{form}", self.work/f"over-{form}", self.work/f"texts-{form}"
        if not both.exists():
            shutil.copytree(self.second, over)
            texts.mkdir()
            self.hooks(form, texts)
            put(over, onward.NAME, onward.facts(RELEASE, onward.layout(*((texts/x).read_bytes() for x in ("post-flash.sh", "mount-storage.sh")))))
            both.write_bytes(found.read_bytes()+archive(over))
        return both

    @staticmethod
    def hooks(form, folder):
        """The card's two texts, as the tools that make a card write them."""
        hook, mount = folder/"post-flash.sh", folder/"mount-storage.sh"
        for path in (hook, mount):
            path.write_text((STOCK/path.name).read_text().replace("MUOS/runtime/ROCKNIX-STORAGE", STORAGE)
                            .replace("/dev/mmcblk0p6", "/dev/mmcblk0p2"))
        composed.bind_inputs(hook)
        if "both" in form:
            two_lines.apply(hook, mount)

    def seal(self, image):
        """As after a first start, whose check of BIRD found no fault."""
        part = image.with_name("bird")
        with image.open("r+b") as card:
            card.seek(BOOT_AT)
            part.write_bytes(card.read(BOOT_SIZE))
            run(self.work/"fatseal", "-p", "-a", part, env=dict(os.environ, EARLY_FATSEAL_FSCK=shutil.which("true")))
            card.seek(BOOT_AT)
            card.write(part.read_bytes())
        part.unlink()

    def system(self):
        root = self.work/"system"
        for name in "dev proc sys tmp flash storage run etc var usr/bin usr/sbin".split():
            (root/name).mkdir(parents=True)
        for name in ("bin", "sbin", "lib"):
            (root/name).symlink_to("usr/"+name)
        shutil.copy(self.args.busybox, root/"usr/bin/busybox")
        for name in self.applets:
            if name != "busybox":
                (root/"usr/bin"/name).symlink_to("busybox")
        (root/"usr/lib/kernel-overlays/base/lib/modules/7.0.11").mkdir(parents=True)
        put(root, "usr/sbin/kernel-overlays-setup", "#!/bin/sh\necho script >/run/overlays-script\n", 0o755)
        pid1 = PID1
        if self.args.click_device:
            pid1 = pid1.replace('# The real start', ': >/run/test-after-move\n# The real start')
        put(root, "usr/lib/systemd/systemd", pid1, 0o755)
        # About 250 KB of lists, as in the real one. Names don't pack.
        for i in range(LISTED):
            put(root, f"usr/share/lists/{i % 60}/{hashlib.sha256(b'%d' % i).hexdigest()}")
        run("mksquashfs", root, self.work/"SYSTEM", "-quiet", "-no-progress", "-comp", "gzip", "-all-root", stdout=subprocess.DEVNULL)

    def card(self, name, form, change):
        """One card with a complete release, then what the case damages."""
        work = self.work/name
        shutil.rmtree(work, ignore_errors=True)
        boot, data = work/"boot", work/"fill/fill"
        card = boot/"bird-releases"/RELEASE
        bird = card/"bird"
        bird.mkdir(parents=True)
        for file in RUNTIME_FILES:
            shutil.copy(self.programs.get(file, STOCK/file), bird/file)
        for file in ("bird-launcher", "bird-pidwait", "bird-fixed-controls", "bird-kiosk"):
            shutil.copy(self.programs.get(file, self.work/"early/opt/bird/bird-launcher"), bird/file)
        put(bird, "launcher-base.xrgb", bytes(852848))
        put(bird, "bird-device-contract.tsv", "contract\n")
        shutil.copy(self.work/"clicked", bird/"bird-click")
        self.hooks(form, card)
        zero = "0"*64
        rows = ["schema\tbird-deploy-v1", f"release\t{RELEASE}", "target-mode-policy\tfat-capability",
                "source-commit\t"+"0"*40+"\tclean",
                "artifact\tdevice-contract\tbird/bird-device-contract.tsv\t"+sha(bird/"bird-device-contract.tsv"),
                "artifact\tcatalog\tlauncher/catalog.generated.h\t"+zero]
        rows += [f"input\t{x}\t644\t1\t{zero}\ttest" for x in sorted(composed.INPUT_PATHS)]
        rows += [f"file\t{p.relative_to(card)}\t644\t{p.stat().st_size}\t{sha(p)}" for p in sorted(card.rglob("*")) if p.is_file()]
        if "pack" in form:
            rows = [r.split("\t") for r in rows]
            packed.make(card, rows, lambda p: (p.stat().st_size, sha(p)))
            rows = ["\t".join(r) for r in rows]
        put(card, "deploy-manifest.tsv", "".join(r+"\n" for r in rows))
        put(card, ".complete", sha(card/"deploy-manifest.tsv")+"\n")
        (boot/"bird").mkdir()
        put(boot, "SYSTEM")
        put(boot, "mount-storage.sh")
        put(data, "Bird/namespace-v1.tsv", "revision\tbird-canonical-namespace-v1\nstate\tcommitted\n")
        put(data, "ROMS/game")
        put(data, "MEDIA/film")
        (data/"Bird/log").mkdir()
        (data/"Bird/state").mkdir()  # The menu opens it.
        for source, target in (("SYSTEM", f"Bird/runtime/{RELEASE}/ROCKNIX-SYSTEM"), ("STORAGE", STORAGE)):
            (data/target).parent.mkdir(parents=True, exist_ok=True)
            run("cp", "--sparse=always", self.work/source, data/target)
        change(card, data)
        image, small = work/"card", name.startswith("first-start")
        data_size = CARD-BOOT_AT-BOOT_SIZE if small else DATA_SIZE
        if small:
            shutil.copy(self.grow(), boot/"bird-grow")
        with image.open("wb") as f:
            f.truncate(BOOT_AT+BOOT_SIZE+data_size)
        run("sfdisk", "-q", image, input=f"label: dos\n{BOOT_AT//512},{BOOT_SIZE//512},c\n{(BOOT_AT+BOOT_SIZE)//512},{data_size//512},7\n".encode())
        run("mkfs.vfat", "-F", "32", "-n", "BIRD", "--offset", BOOT_AT//512, image, BOOT_SIZE//1024, stdout=subprocess.DEVNULL)
        env = dict(os.environ, MTOOLS_SKIP_CHECK="1")
        run("mcopy", "-s", "-i", f"{image}@@{BOOT_AT}", *sorted(boot.iterdir()), "::", env=env)
        part = work/"part"
        with part.open("wb") as f:
            f.truncate(data_size)
        run("mkfs.exfat", "-q", *(("-c", "128K") if small else ()), part, stdout=subprocess.DEVNULL)
        run("dd", f"if={part}", f"of={image}", "bs=1M", f"seek={(BOOT_AT+BOOT_SIZE)//MIB}", "conv=notrunc,sparse", "status=none")
        part.unlink()
        for folder in ("usr/bin", "dev", "proc"):
            (work/"fill"/folder).mkdir(parents=True)
        shutil.copy(self.args.busybox, work/"fill/usr/bin/busybox")
        put(work/"fill", "init", FILL, 0o755)
        (work/"fill.gz").write_bytes(archive(work/"fill"))
        if "FILLED" not in self.start(image, work/"fill.gz", 300):
            raise SystemExit(f"{name}: could not fill the data partition")
        shutil.rmtree(work/"fill")
        if small:
            shrink(image)
        elif "onward" in form and "forced-repair" not in name:     # With the seal nobody would check it.
            self.seal(image)
        return image

    def grow(self):
        out = self.work/"bird-grow"
        if not out.exists():
            run("sh", LOCAL, "--build", "bird-grow", "--object", self.work/"grow.o", "--output", out,
                env=dict(os.environ, CLANG=shutil.which("clang"), LLD=shutil.which("ld.lld"),
                         READELF=shutil.which("llvm-readelf") or shutil.which("readelf")), stdout=subprocess.DEVNULL)
        return out

    def late(self, image, initrd, line):
        """Everything on the card, bird-boot where our first stage puts it. Returns what replaces QEMU's own start."""
        work, release = image.parent, f"/bird-releases/{RELEASE}"
        run("zstd", "-q", "-f", "-3", "--check", self.args.image, "-o", work/"KERNEL")
        put(work, "extlinux.conf", f"LABEL BIRD\n  LINUX {release}/KERNEL\n  INITRD {release}/bird-initramfs.cpio.gz\n"
            f"  FDT {release}/dtb.img\n  APPEND {line} bird.unfinished=1 bird.archive=late\n")
        env, fat = dict(os.environ, MTOOLS_SKIP_CHECK="1"), f"{image}@@{BOOT_AT}"
        run("mmd", "-i", fat, "::extlinux", env=env)
        for source, target in ((work/"KERNEL", release+"/KERNEL"), (initrd, release+"/bird-initramfs.cpio.gz"),
                               (self.args.dtb, release+"/dtb.img"), (work/"extlinux.conf", "/extlinux/extlinux.conf")):
            run("mcopy", "-o", "-i", fat, source, "::"+target, env=env)
        with image.open("r+b") as f:
            f.truncate(4 << 30)  # It knows cards above 2 GB, which count in blocks.
            f.seek(1024*512)
            f.write((self.args.late/"uboot.bin").read_bytes())
        (work/"bird-boot").write_bytes(b"".join((self.args.late/f"bird-boot.{x}").read_bytes() for x in ("bin", "dtb")))
        # Leaves the card selected, as our first stage does.
        run("aarch64-linux-gnu-gcc", "-O2", "-ffreestanding", "-nostdlib", "-static", "-mgeneral-regs-only",
            "-fno-stack-protector", "-Wl,-e,begin", "-Wl,-Ttext=0x4c000000", "-Wl,--build-id=none",
            ROOT/"kernel/bird-boot/check/first-stage.c", "-o", work/"stage")
        return ["-device", f"loader,file={work/'bird-boot'},addr=0x4a000000,force-raw=on",
                "-device", f"loader,file={work/'stage'},cpu-num=0"]

    def start(self, image, initrd, limit, slow=False, loud=False, more=""):
        console = image.parent/"console"
        console.unlink(missing_ok=True)
        slowly = ["-icount", "shift=0"] if slow else []
        line = (f"quiet boot=LABEL=BIRD disk=FILE=BIRD-STORAGE bird_release={RELEASE} panic=5 fbcon=map:1 "
                "vt.global_cursor_default=0 pty.legacy_count=0 8250.nr_uarts=2 console=ttyS0,115200 "+self.more +
                " ignore_loglevel"*loud + more)
        first = self.late(image, initrd, line) if self.args.late and initrd.name != "fill.gz" else \
            ["-kernel", self.args.image, "-initrd", initrd, "-dtb", self.args.dtb, "-append", line]
        command = [self.args.qemu, "-M", "h700", "-m", "2G", "-display", "none", "-monitor", "none",
                   "-serial", f"file:{console}", "-accel", "tcg,thread=single", *slowly, "-no-reboot", *first,
                   "-drive", f"if=sd,index=0,format=raw,file={image}"]
        env = dict(os.environ, H700_PANEL=str(image.parent/"panel"), **({"H700_SLOW": "1"} if slow else {}),
                   **({"H700_CARD_SLOW": "10"} if self.args.late else {}))
        done = subprocess.Popen([str(x) for x in command], env=env, stdout=subprocess.DEVNULL)
        until = time.monotonic()+limit
        while time.monotonic() < until and done.poll() is None:
            time.sleep(0.5)
            text = console.read_text(errors="replace") if console.exists() else ""
            if re.search(self.end, text, re.M):
                time.sleep(1)
                break
        done.kill()
        done.wait()
        return console.read_text(errors="replace").replace("\r", "") if console.exists() else ""

    def left(self, image):
        """What a failed start wrote: the reason on BIRD, and the watchdog's record on either partition."""
        done = subprocess.run(["mtype", "-i", f"{image}@@{BOOT_AT}", "::bird-loader-failure.txt"], capture_output=True,
                              env=dict(os.environ, MTOOLS_SKIP_CHECK="1"))
        return (done.stdout + last_watchdog(image)).decode(errors="replace")


def last_watchdog(image):
    """On a fresh card the record is one piece. Keep only the last complete one."""
    mark = b"schema=bird-early-storage-watchdog-v1\n"
    # Two guests can finish at once. Each image can be a GiB.
    with image.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as card:
        limit = len(card)
        while (at := card.rfind(mark, 0, limit)) >= 0:
            end = card.find(b"capture=complete", at, min(limit, at+MIB))
            if end >= 0:
                return card[at:end]
            limit = at
    return b""


def shrink(image):
    """As a fresh image is: the volume cut to a small one, its table with room for the whole card."""
    at, part = BOOT_AT+BOOT_SIZE, image.with_name("part")
    run("dd", f"if={image}", f"of={part}", "bs=1M", f"skip={at//MIB}", "conv=sparse", "status=none")
    with part.open("r+b") as f:
        region = bytearray(f.read(12*512))
        struct.pack_into("<Q", region, 64, at//512)
        region[11*512:] = struct.pack("<I", growable.checksum(region))*128
        f.seek(0)
        f.write(region*2)
    sectors = growable.cut(part, DATA_SIZE//512)
    with image.open("r+b") as f:
        f.truncate(at)
        f.truncate(CARD)
        f.seek(446+16+12)
        f.write(struct.pack("<I", sectors))
    run("dd", f"if={part}", f"of={image}", "bs=1M", f"seek={at//MIB}", "conv=notrunc,sparse", "status=none")
    part.unlink()


def fills_card(image):
    """The data partition reaches the end of the card, and the tool that did it is gone."""
    with image.open("rb") as f:
        f.seek(446+16+8)
        start, length = struct.unpack("<2I", f.read(8))
    listed = run("mdir", "-b", "-i", f"{image}@@{BOOT_AT}", "::", capture_output=True, text=True,
                 env=dict(os.environ, MTOOLS_SKIP_CHECK="1")).stdout
    return (start+length)*512 > CARD-MIB and "bird-grow" not in listed


def flip(path):
    if path.parent.name == "bird" and not path.exists():  # In the pack.
        path = path.parent.parent/packed.PACK
    body = bytearray(path.read_bytes())
    body[len(body)//2] ^= 1
    path.write_bytes(body)


def own_firmware(image):
    for command in ("mkdir .config", "mkdir .config/firmware", "write /dev/null .config/firmware/own.bin"):
        run("debugfs", "-w", "-R", command, image, stderr=subprocess.DEVNULL)


def old_update(image):
    """Another system's update: /init says so, clears the folder and goes on. That takes the functions in /init-rest."""
    for command in ("mkdir .update", "write /etc/hostname .update/other.tar"):
        run("debugfs", "-w", "-R", command, image, stderr=subprocess.DEVNULL)


def handed_over(text, script):
    """Who made the link for modules, and that the early archive's files are gone from memory. What stays is the running menu."""
    link = "OVERLAYS  script" if script else "OVERLAYS /usr/lib/kernel-overlays/base/lib "
    left = re.search(r"^EARLY FILES LEFT (\d+) kB$", text, re.M)
    return bool(re.search(rf"^{link}$", text, re.M) and left and int(left[1]) < 800 and "ZOMBIE" not in text)


def took_way(name, text):
    """The shell can also reach PID 1 when the exec of bird-onward failed. Require the program's own answer."""
    answers = re.findall(r"bird-init onward=(ordinary|not ordinary, \d{2})$", text, re.M)
    if name in ("whole", "own-firmware", "no-rest", "clicks"):
        return answers == ["ordinary"]
    if name.startswith("refused-"):
        return answers == [f"not ordinary, {int(name.split('-')[1]):02}"]
    if name in REFUSAL:
        return answers == [f"not ordinary, {REFUSAL[name]:02}"]
    return len(answers) == 1 and answers[0].startswith("not ordinary, ")


def lose(path):
    (path if path.exists() else path.parent.parent/packed.PACK).unlink()


def cut(card):
    path = card/"bird/launcher-base.xrgb"
    os.truncate(path if path.exists() else card/"launcher-base.xrgb", 1000)


CARD_MODE = "card-mode: entering", "card-mode: leaving: no computer connected (reboot)"  # After two minutes.
DAMAGED = "runtime checksum mismatch: bird/supervisor.sh", "runtime checksum mismatch: bird.sqfs"
HINTS = "ahead", "tables", "lists", "warm"
REFUSED = 15    # Checks in early-onward.c that can be told to say no. The last is its own file of facts, which that case empties.
FORMS = ("one", "both", "pack", "pack-both", "pack-shell", "tables", "pack-tables", "pack-both-tables",
         "pack-warm", "pack-both-tables-warm", "ahead", "pack-ahead-warm", "pack-lists-warm", "pack-both-lists-warm", "pack-both-ahead-tables-warm",
         "pack-both-ahead-tables-warm-onward", "pack-ahead-lists-warm", "pack-ahead-lists-warm-onward")
CASES = {  # What is damaged, and a word of the reason. None: it has to start.
    "whole": (lambda card, data: None, None),
    **{f"refused-{n}": (lambda card, data: None, None) for n in range(1, REFUSED + 1)},
    "refused-14-slow": (lambda card, data: None, None),
    "clicks": (lambda card, data: put(data, "Bird/state/click-level", "2\n"), None),
    "open-card": (lambda card, data: None, None),
    "own-firmware": (lambda card, data: own_firmware(data/STORAGE), None),
    "old-update": (lambda card, data: old_update(data/STORAGE), None),
    "first-start": (lambda card, data: None, None),
    "forced-repair": (lambda card, data: None, None),
    "no-rest": (lambda card, data: None, None),
    "no-rest-old-update": (lambda card, data: old_update(data/STORAGE), None),
    "half-rest-old-update": (lambda card, data: old_update(data/STORAGE), None),
    "no-rest-forced-repair": (lambda card, data: None, None),
    "half-rest-forced-repair": (lambda card, data: None, None),
    "card-mode": (lambda card, data: put(card.parent.parent, "bird-card-mode"), CARD_MODE),
    "no-rest-card-mode": (lambda card, data: put(card.parent.parent, "bird-card-mode"), CARD_MODE),
    "half-rest-card-mode": (lambda card, data: put(card.parent.parent, "bird-card-mode"), CARD_MODE),
    "damaged-file": (lambda card, data: flip(card/"bird/supervisor.sh"), DAMAGED),
    "damaged-with-clicks": (lambda card, data: (put(data, "Bird/state/click-level", "2\n"), flip(card/"bird/supervisor.sh")), DAMAGED),
    "damaged-mount-storage": (lambda card, data: flip(card/"mount-storage.sh"), "runtime checksum mismatch: mount-storage.sh"),
    "missing-file": (lambda card, data: lose(card/"bird/supervisor.sh"),
                     ("missing runtime file: bird/supervisor.sh", "release structure invalid")),
    "short-background": (lambda card, data: cut(card), "launcher-base.xrgb"),
    "no-system": (lambda card, data: (data/f"Bird/runtime/{RELEASE}/ROCKNIX-SYSTEM").unlink(), "bird-system: Missing"),
    "no-storage": (lambda card, data: (data/STORAGE).unlink(), "bird-storage: Missing"),
    "damaged-namespace": (lambda card, data: put(data, "Bird/namespace-v1.tsv", "state\tcommitted\n"), "mount_storage failed closed"),
    "no-games-folder": (lambda card, data: shutil.rmtree(data/"ROMS"), "mount_storage failed closed"),
    "damaged-storage": (lambda card, data: put(data, STORAGE, bytes(MIB)), "reason=boot-step-failed"),
    "damaged-file-and-storage": (lambda card, data: (flip(card/"bird/supervisor.sh"), put(data, STORAGE, bytes(MIB))),
                                 DAMAGED),
}

# A fall back at the wrong check can leave the right message from the shell.
# Check where the one program stopped as well as what the script did next.
BAD_RELEASE = ("damaged-file", "damaged-with-clicks", "missing-file", "damaged-mount-storage", "short-background")
REFUSAL = {
    **{name: 5 for name in ("card-mode", "no-rest-card-mode", "half-rest-card-mode")},
    **{name: 8 for name in (*BAD_RELEASE, "damaged-file-and-storage")},
    "no-system": 10, "no-storage": 11, "damaged-namespace": 13, "damaged-storage": 13, "no-games-folder": 14,
}


def open_bird(image, mark=None):
    """BIRD's own note that it was not closed. Sets it, or returns it."""
    with image.open("r+b" if mark else "rb") as card:
        card.seek(BOOT_AT+0x41)
        found = card.read(1)[0]
        if mark:
            card.seek(BOOT_AT+0x41)
            card.write(bytes([found | mark]))
    return found & 1


def repaired(image, first):
    """Check the forced pass before another normal boot can clear the evidence."""
    _, prompt, result = first.partition("Repairing filesystem...\n")
    return bool(prompt and re.search(r"^fsck\.fat .*?^/dev/mmcblk0p1:", result, re.M | re.S)
                and not open_bird(image))


# What is damaged once the card is made.
AFTER = dict.fromkeys(("open-card", "forced-repair"), lambda image: open_bird(image, 1))


def reads_on(early, over):
    """A card so slow that bird-tables and its copy are still reading when the program takes everything back."""
    put(over, "usr/sbin/bird-tables", "#!/usr/bin/busybox sh\nsleep 2 <\"$2\" &\nsleep 2 <\"$1\"\n", 0o755)


def no_rest(early, over):
    over.mkdir(exist_ok=True)
    (over/"init-rest").symlink_to("nowhere")  # An archive can't take a file away. This can't be opened either.


def half_rest(early, over):
    put(over, "init-rest", (early/"init-rest").read_text().partition("Repairing filesystem")[0])


def gives_up(early, over, always=True):
    """A check of BIRD that finds what it can't repair by itself, once or always. fsck.fat itself says so
    only when it can't open the card. /init then asks for 120 seconds and the boot watchdog ends the
    start before that, so here the first time has to call it off."""
    put(over, "usr/sbin/fsck.vfat", "#!/usr/bin/busybox sh\n" + ("" if always else
        "[ ! -e /run/gave-up ] || exec /usr/sbin/fsck.own \"$@\"\n: >/run/gave-up\n"
        "echo test >/run/bird/boot-watchdog-disarmed\n") + "exit 4\n", 0o755)
    shutil.copy(early/"usr/sbin/fsck.vfat", over/"usr/sbin/fsck.own")


EARLY = {  # What differs in the early archive.
    "refused-15": lambda early, over: put(over, onward.NAME),
    "refused-14-slow": reads_on,
    "forced-repair": lambda early, over: gives_up(early, over, False),
    **{f"no-rest{x}": no_rest for x in ("", "-old-update", "-card-mode")},
    **{f"half-rest{x}": half_rest for x in ("-old-update", "-card-mode")},
    "no-rest-forced-repair": lambda early, over: (gives_up(early, over), no_rest(early, over)),
    "half-rest-forced-repair": lambda early, over: (gives_up(early, over), half_rest(early, over)),
}


def mounts(text):
    """Mounts without what a second start may name in another way."""
    found = sorted(re.sub(r"size=\d+k,nr_inodes=\d+", "size", re.sub(r"/dev/loop\d+", "/dev/loop", x)) for x in re.findall(r"^MOUNT (.*)$", text, re.M))
    return [x for x in found if not x.startswith("/flash/bird")]


def same_files(text, form):
    """What stands at /flash/bird: the same bytes, nothing to write to, the pack read through memory."""
    if len(re.findall(r"^SUM ", text, re.M)) != 4 or "WROTE" in text or not re.search(r"^MODE -rwxr-xr-x", text, re.M):
        return False
    if "pack" not in form:
        return True
    return bool(re.search(r"^LOOP /\S*bird\.sqfs 0 1$", text, re.M) and
                re.search(r"^MOUNT /flash/bird / ro,nosuid,nodev,noatime \S*.*squashfs", text, re.M) and
                re.search(r"^MOUNT /flash/bird/launcher-base\.xrgb /bird-releases/\S+/launcher-base\.xrgb ", text, re.M))


def same_storage(image, original):
    """The fresh fixture has one contiguous ext4 file. Compare every byte, including mount count and journal."""
    with original.open("rb") as before, image.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as card:
        before.seek(1024)
        block = before.read(1024)
        if len(block) != 1024 or block[56:58] != b"\x53\xef":
            raise ValueError("expected the ext4 fixture")
        at = card.find(block, BOOT_AT + BOOT_SIZE) - 1024
        if at < BOOT_AT + BOOT_SIZE:
            return False
        before.seek(0)
        while chunk := before.read(MIB):
            if card[at:at+len(chunk)] != chunk:
                return False
            at += len(chunk)
    return True


def marks(text):
    found = {}
    for at, name in re.findall(r"^LOG \[ *([0-9.]+)\] bird-(?:init|handoff) (?:step|release|mark|data_line)=(\S+)", text, re.M):
        found.setdefault(name, float(at)*1000)
    card = re.search(r"CARD +(\d+) +\d+ +(\d+)", text, re.M)
    if card:
        found["card reads"], found["card KB"] = int(card[1]), int(card[2])/2
    return found


# Used when qemu-aarch64 cannot list them.
APPLETS = """[ ash awk basename blockdev cat chmod chroot clear cp cut date dd dirname dmesg echo env false find grep head
kill ln losetup ls mkdir mknod mktemp modprobe mount mv poweroff printf ps readlink reboot rm rmdir sed setsid sh sha256sum sleep sort
stat switch_root sync tail tee test touch tr true umount uname usleep vi wc""".split()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only")
    parser.add_argument("--forms", default=",".join(FORMS))
    parser.add_argument("--times", type=int, default=0)
    parser.add_argument("--reuse-reads", action="store_true")
    parser.add_argument("--ahead-events", action="store_true")
    parser.add_argument("--script-folder", action="store_true")
    parser.add_argument("--click-device", action="store_true")
    parser.add_argument("--rest-shell", action="store_true")
    parser.add_argument("--early-root", type=lambda x: Path(x).resolve())
    parser.add_argument("--warm-order", type=int, choices=(2, 3, 4), default=2)
    parser.add_argument("--map-later", action="store_true")
    parser.add_argument("--first", action="store_true")
    parser.add_argument("--keep", type=Path)
    parser.add_argument("--late", type=lambda x: Path(x).resolve())
    for name in ("qemu", "image", "dtb", "busybox", "dosfstools", "scripts"):
        parser.add_argument(name, type=lambda x: Path(x).resolve())
    args = parser.parse_args()
    if args.early_root and args.keep:
        kept = args.keep.resolve()
        if kept == args.early_root or kept in args.early_root.parents or args.early_root in kept.parents:
            parser.error("--keep must be separate from --early-root")
    forms = args.forms.split(",")
    if len(set(forms)) != len(forms) or set(forms) - set(FORMS):
        parser.error("use each form at most once from " + ", ".join(FORMS))
    jobs = min(2, len(forms), os.cpu_count() or 1)
    with tempfile.TemporaryDirectory(prefix="bird-two-lines.") as folder:
        work = args.keep.resolve() if args.keep else Path(folder)
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir()
        bench, failed, whole = Bench(work, args), [], None
        for name in args.only.split(",") if args.only else CASES:
            change, reason = CASES[name]
            seen = {}
            def one(form):
                image = bench.card(f"{name}-{form}", form, change)
                if name in AFTER:
                    AFTER[name](image)
                # The two-lines experiment opens /storage before verification. A normal script and its replacement
                # must leave it untouched when the release is refused.
                untouched = "both" not in form and name in BAD_RELEASE
                if untouched and not same_storage(image, work/"STORAGE"):
                    raise SystemExit(f"{image.parent.name}: could not locate the exact ext4 fixture before the start")
                text = bench.start(image, bench.archive_for(form, name), 300 if name == "forced-repair" or reason is CARD_MODE else 120,
                                   loud=reason is CARD_MODE or (reason is not None and "onward" in form),
                                   more=f" bird.onward={name.split('-')[1]}" if name.startswith("refused-") else "")
                first = text
                fixed = name != "forced-repair" or repaired(image, first)
                if name in ("first-start", "forced-repair"):  # And the next one, on what this one left.
                    text = bench.start(image, bench.archive_for(form), 120)
                    (image.parent/"first").write_text(first)
                if untouched and not same_storage(image, work/"STORAGE"):
                    raise SystemExit(f"{image.parent.name}: refusing the release changed /storage")
                return form, image, first, text, bench.left(image), fixed
            with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
                started = list(pool.map(one, forms))
            for form, image, first, text, notes, fixed in started:
                (image.parent/"notes").write_text(notes)
                if reason is None:
                    good = all(re.search(rf"{x}$", text, re.M) for x in ("PID1 1", "FOLDERS", "WRITABLE",
                                                                          "storage-anchor-ready", "END")) and \
                        same_files(text, form) and handed_over(text, form.endswith("shell") or name in ("own-firmware", "old-update"))
                    seen[form] = mounts(text), re.findall("^SUM (.*)$", text, re.M), re.findall("^(?:FD|ENV|CLICK) .*$", text, re.M)
                    good &= ("CLICK its own number and the folder" in text) == (name == "clicks")
                    # Only the ordinary start goes the short way, and that one always.
                    if "onward" in form:
                        # After a repair it says no at the seal, which that start then sets for the next one.
                        if name == "forced-repair":
                            good &= took_way("refused-3", first) and took_way("whole", text)
                        else:
                            good &= took_way(name, text)
                elif reason is CARD_MODE:
                    good = "PID1" not in text and all(x in text for x in reason) and "reboot: Restarting" in text
                    seen[form] = None
                else:
                    good = "PID1" not in text and any(x in notes for x in ([reason] if isinstance(reason, str) else reason))
                    found = (x.split()[1] for x in notes.partition("section=mounts\n")[2].partition("section=")[0].splitlines())
                    seen[form] = sorted(x for x in found if x != "/flash/bird/launcher-base.xrgb")  # Lies beside the pack.
                if reason is not None and "onward" in form:
                    good &= took_way(name, text)
                good &= text.count("TEST click started") == int(name == "clicks")
                after = args.click_device and "onward" in form and name == "clicks"
                good &= text.count("TEST click after move") == int(after)
                if name == "open-card" and open_bird(image) or \
                        name == "old-update" and not re.search(r"Unsupported operating.*\nCleaning up.*done\n(.*\n)*Normal startup in 30s", text):
                    good = False
                if name == "first-start" and not (fills_card(image) and "fill the card: 0" in first and re.search("^END$", first, re.M)) or \
                        name == "forced-repair" and (not fixed or open_bird(image)):
                    good = False
                # The one function that this start asked for in vain, once, or none.
                if name in EARLY and "rest" in name and reason is None and \
                        re.findall(r"^LOG .*bird-init missing=(\S+)", text, re.M) != \
                        ["check_update"]*("update" in name) + ["force_fsck"]*("repair" in name):
                    good = False
                if args.late and reason is None and not re.search(r"^LOADER bird-boot[^\0]*\0?\n(.*\n)*LOG .*bird-archive: complete", text, re.M):
                    good = False
                if not good:
                    failed.append(image.parent.name)
                elif not args.keep:
                    shutil.rmtree(image.parent)
                print(f"{'ok  ' if good else 'FAIL'} {image.parent.name}", flush=True)
            if name == "whole":
                whole = seen[forms[0]]
            if any(x != seen[forms[0]] for x in seen.values()) or "refused" in name and whole and seen[forms[0]] != whole:
                print(f"FAIL {name}: not the same mounts", *(f"  {k:10} {v}" for k, v in seen.items()), sep="\n")
                failed.append(name)
        if args.times:
            def measure(form):
                image = bench.card(f"time-{form}", form, lambda card, data: None)
                if not args.first:
                    bench.start(image, bench.archive_for(form), 120)
                runs = []
                for _ in range(args.times):
                    run("cp", "--sparse=always", image, image.with_name("run"))
                    text = bench.start(image.with_name("run"), bench.archive_for(form), 600, slow=True)
                    if "onward" in form and not took_way("whole", text):
                        raise SystemExit("the timed start did not take the ordinary way in bird-onward")
                    runs.append(marks(text))
                return {k: statistics.median(r[k] for r in runs) for k in runs[0] if all(k in r for r in runs)}
            # The clock counts instructions, so starts beside each other don't change it.
            with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
                table = dict(zip(forms, pool.map(measure, forms)))
            print(f"{'mark, ms':24}" + "".join(f"{x:>17}" for x in forms))
            for key in dict.fromkeys(k for x in table.values() for k in x):
                print(f"{key:24}" + "".join(f"{table[x][key]:17.1f}" if key in table[x] else "                -" for x in forms))
        print("PASS" if not failed else "FAILED: "+", ".join(failed))
        sys.exit(bool(failed))


if __name__ == "__main__":
    main()
