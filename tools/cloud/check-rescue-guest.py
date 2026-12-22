#!/usr/bin/env python3
"""Run the shipped AArch64 bird-rescue on a real FAT32 + exFAT card in QEMU.

usage: check-rescue-guest.py KERNEL BUSYBOX [MODULE.ko ...]

KERNEL is an uncompressed or gzip AArch64 Image with an SD host, vfat, exfat,
evdev and uinput; pass whatever it builds as modules, in load order.
BUSYBOX is a static AArch64 one. Also needs qemu-system-aarch64,
aarch64-linux-gnu-gcc, clang, lld, dosfstools, exfatprogs and cpio. No root,
Docker, card or real key. The guest checks the kernel paths a host test can't:
mounts, FAT and exFAT writes, power cuts, buttons and the frame.
"""
from concurrent.futures import ThreadPoolExecutor
import gzip
import importlib
import os
from pathlib import Path
import random
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/"kernel/rocknix/tests"), str(ROOT/"kernel/rocknix/provision")]
import offline as u
import rescue

put = importlib.import_module("test-offline").put
fixture = importlib.import_module("test-offline").fixture
MIB = 1 << 20
FAT_AT, FAT_SIZE, DATA_SIZE = 16*MIB, 128*MIB, 480*MIB

INIT = r"""#!/bin/busybox sh
b=/bin/busybox
$b --install -s /bin
export PATH=/bin
mount -t devtmpfs dev /dev; mount -t proc proc /proc; mkdir -p /run /mnt/f /mnt/d
mount -t tmpfs run /run; mkdir -p /run/bird
for m in /modules/*; do [ ! -e "$m" ] || insmod "$m" || echo "GUEST insmod $m"; done
i=0; until [ -b /dev/mmcblk0p2 ]; do i=$((i+1)); [ $i -lt 100 ] || { echo "GUEST no card"; poweroff -f; }; usleep 100000; done
stage= at=
for a in $(cat /proc/cmdline); do case $a in stage=*) stage=${a#*=};; at=*) at=${a#*=};; esac; done
: >/dev/fb0
both() { mount -t vfat -o "$1" /dev/mmcblk0p1 /mnt/f && mount -t exfat -o "$1" /dev/mmcblk0p2 /mnt/d || echo "GUEST mount"; }
list() {
	both ro
	(cd /mnt; find f d -type f ! -name storage.ext4 -exec sha256sum {} +) | sed 's/^/FILE /'
	echo "STORAGE $(wc -c </mnt/d/Bird/runtime/storage.ext4) $(head -c 65536 /mnt/d/Bird/runtime/storage.ext4 | sha256sum)"
	umount /mnt/f; umount /mnt/d
}
case $stage in
prepare)
	both rw
	cp -r /tree/boot/. /mnt/f/; cp -r /tree/data/. /mnt/d/
	truncate -s 268435456 /mnt/d/Bird/runtime/storage.ext4
	umount /mnt/f; umount /mnt/d; echo PREPARED ;;
repair)
	/bird-rescue; echo "RESULT $?"; echo "FRAME $(wc -c </dev/fb0)"
	echo "MOUNTS $(grep -c mmcblk0 /proc/mounts)"; dmesg | tail -n 9; list ;;
cut)
	# Stop as soon as one file appears (+path) or goes away (-path).
	/bird-rescue & tool=$! w=/run/bird/rescue-${at#?}
	alive() { kill -0 $tool 2>/dev/null || { echo "GUEST missed $at"; poweroff -f; }; }
	# Looking inside a mount would block its unmount, so wait for the last one.
	until grep -q rescue-bird /proc/mounts; do alive; done
	case $at in +*) until [ -e "$w" ]; do alive; done ;; -*) while [ -e "$w" ]; do alive; done ;; esac
	echo b >/proc/sysrq-trigger ;;
A|B)
	/press "$stage" & usleep 500000
	/bird-rescue offer; echo "RESULT $?"; echo "FRAME $(wc -c </dev/fb0)"
	echo "MOUNTS $(grep -c mmcblk0 /proc/mounts)"; list ;;
esac
sync; poweroff -f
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
        ioctl(fd, UI_DEV_SETUP, &s) || ioctl(fd, UI_DEV_CREATE)) { write(1, "GUEST uinput\n", 13); return 1; }
    for (int i = 0; i < 600; i++) {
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
        run("aarch64-linux-gnu-gcc", "-O1", "-w", "-static", work/"press.c", "-o", self.root/"press")
        rescue.compile_tool(public, work/"rescue", self.root/"bird-rescue")
        for name in ("init", "press", "bird-rescue", "bin/busybox"):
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

    def boot(self, card, stage, initrd="initrd", at=""):
        p = subprocess.run([str(a) for a in ("timeout", "240", "qemu-system-aarch64", "-M", "virt", "-cpu", "cortex-a53", "-m", "1024",
                "-nographic", "-no-reboot", "-net", "none", "-kernel", self.kernel, "-initrd", self.work/initrd,
                "-append", f"console=ttyAMA0 quiet panic=-1 bird_release=v1 stage={stage} at={at}",
                "-device", "sdhci-pci", "-drive", f"if=none,id=card,format=raw,file={card}",
                "-device", "sd-card,drive=card")], stdin=subprocess.DEVNULL, capture_output=True, text=True)
        text = p.stdout.replace("\r", "")
        assert p.returncode == 0, (p.returncode, stage, at, text[-3000:])
        assert "GUEST" not in text and "Kernel panic" not in text, text[-3000:]
        return text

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
            f.truncate(1024*MIB)  # QEMU's SD card needs a power of two.
        for part, at in ((fat, FAT_AT), (data, FAT_AT+FAT_SIZE)):
            run("dd", f"if={part}", f"of={path}", "bs=1M", f"seek={at//MIB}", "conv=notrunc,sparse", "status=none")
            part.unlink()
        assert "PREPARED" in self.boot(path, "prepare", self.archive(tree, name+".initrd").name)
        return path

    def check_volumes(self, card):
        for tool, at, size in (("fsck.vfat", FAT_AT, FAT_SIZE), ("fsck.exfat", FAT_AT+FAT_SIZE, DATA_SIZE)):
            part = card.with_suffix(".part")
            run("dd", f"if={card}", f"of={part}", "bs=1M", f"skip={at//MIB}", f"count={size//MIB}",
                "conv=sparse", "status=none")
            run(tool, "-n", part, stdout=subprocess.DEVNULL)
            part.unlink()


def files(text):
    """What the guest read back, without the tool's own log."""
    found = {}
    for line in text.splitlines():
        if line.startswith("FILE "):
            _, sha, name = line.split(maxsplit=2)
            found[name] = sha
    log = found.pop("d/Bird/log/rescue.txt", None)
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
        for number, name in enumerate(("v1", "v2"), 1):
            fixture(work/name/"boot", work/name/"runtime", name, ["music"],
                    kernel=noise.randbytes(2*MIB), system=noise.randbytes(8*MIB))
            u.sign_build(work/name, keys[number-1], number, number-1)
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

        guest = Guest(work, kernel, busybox, modules, public)
        broken = guest.card("broken", damaged)
        newer = guest.card("newer", updated)
        stranger = guest.card("stranger", foreign)

        def finish(name, source, stage, result, want, cut=None):
            card = work/name
            run("cp", "--sparse=always", source, card)
            if cut is not None:
                text = guest.boot(card, "cut", at=cut)
                assert "sysrq: Resetting" in text and "RESULT" not in text, text
            text = guest.boot(card, stage)
            found, log = files(text)
            if cut:  # Without its description a leftover signature is not a bundle.
                found.pop("d/Bird/incoming/v1/build.sig", None)
            problem = {k for k in found.keys() | want.keys() if found.get(k) != want.get(k)}
            assert f"RESULT {result}\n" in text and "MOUNTS 0\n" in text and not problem, (
                name, problem, [line for line in text.splitlines() if not line.startswith("FILE ")])
            assert ("FRAME 1382400\n" in text or cut) and "STORAGE 268435456 " in text, text[-3000:]
            if cut is None:
                assert bool(log) == (stage == "repair"), "rescue log"
                guest.check_volumes(card)
            card.unlink()
            return f"ok {name}" + (
                f" ({text.count('damaged or missing')} of 3 files still to write)" if cut else "")

        jobs = [("repair", broken, "repair", 0, intact), ("go-back", newer, "A", 0, went_back),
                ("keep-new", newer, "B", 1, after_update), ("foreign-key", stranger, "repair", 1, untouched)]
        # One stop inside each write and after each point of no return.
        cuts = {"system-writing": "+data/Bird/runtime/v1/.bird-write", "system-renamed": f"+data/Bird/runtime/v1/{u.SYSTEM}",
                "kernel-writing": "+bird/bird-releases/v1/.bird-write", "tree-complete": "+bird/bird-releases/v1/.complete",
                "selector-writing": "+bird/extlinux/.bird-write", "cleanup": f"-data/Bird/incoming/v1/runtime/{u.SYSTEM}",
                "bundle-gone": "-data/Bird/incoming/v1/build.json"}
        jobs += [("cut-"+name, broken, "repair", 0, intact, at) for name, at in cuts.items()]
        with ThreadPoolExecutor(max(1, min(6, (os.cpu_count() or 2)-1))) as pool:
            for line in pool.map(lambda job: finish(*job), jobs):
                print(line, flush=True)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(*map(Path, sys.argv[1:]))
