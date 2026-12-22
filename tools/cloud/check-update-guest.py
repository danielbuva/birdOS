#!/usr/bin/env python3
"""Run Tools > Update (provision/handheld.py) on a FAT32 + exFAT card in QEMU.

usage: check-update-guest.py KERNEL PYTHON_ROOT BUSYBOX [MODULE.ko ...]

KERNEL, BUSYBOX and the modules are as for check-rescue-guest.py. PYTHON_ROOT
is a directory holding an AArch64 python3 with its libraries, for example the
distribution's python3-minimal, stdlib and libc packages unpacked with
dpkg-deb. Also needs what check-rescue-guest.py needs. The guest checks what a
host test can't: the writable window on BIRD, FAT and exFAT writes, buttons,
and real power cuts.
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(Path(__file__).parent), str(ROOT/"kernel/rocknix/tests"), str(ROOT/"kernel/rocknix/provision")]
import handheld
import offline as u

rescue_guest = importlib.import_module("check-rescue-guest")
put, fixture = rescue_guest.put, rescue_guest.fixture
add_update = importlib.import_module("test-handheld").add_update
run, MIB = rescue_guest.run, rescue_guest.MIB

# The real loader is not in the repository: both sides name this one instead.
LOADER = random.Random(2).randbytes(4096)

INIT = r"""#!/bin/busybox sh
b=/bin/busybox
$b --install -s /bin
export PATH=/bin:/usr/bin
mount -t devtmpfs dev /dev; mount -t proc proc /proc; mount -t sysfs sys /sys
mkdir -p /run /flash /storage/bird-data /mnt/f /mnt/d
mount -t tmpfs run /run
for m in /modules/*; do [ ! -e "$m" ] || insmod "$m" || echo "GUEST insmod $m"; done
i=0; until [ -b /dev/mmcblk0p2 ]; do i=$((i+1)); [ $i -lt 100 ] || { echo "GUEST no card"; poweroff -f; }; usleep 100000; done
stage= at= keys=
for a in $(cat /proc/cmdline); do case $a in stage=*) stage=${a#*=};; at=*) at=${a#*=};; keys=*) keys=${a#*=};; esac; done
: >/dev/fb0
mount -t tmpfs power /sys/class/power_supply; mkdir /sys/class/power_supply/battery
echo 80 >/sys/class/power_supply/battery/capacity
list() {
	mount -t vfat -o ro /dev/mmcblk0p1 /mnt/f && mount -t exfat -o ro /dev/mmcblk0p2 /mnt/d || echo "GUEST mount"
	(cd /mnt; find f d -type f ! -name storage.ext4 -exec sha256sum {} +) | sed 's/^/FILE /'
	echo "STORAGE $(wc -c </mnt/d/Bird/runtime/storage.ext4) $(head -c 65536 /mnt/d/Bird/runtime/storage.ext4 | sha256sum)"
	umount /mnt/f; umount /mnt/d
}
if [ "$stage" = prepare ]; then
	mount -t vfat /dev/mmcblk0p1 /mnt/f; mount -t exfat /dev/mmcblk0p2 /mnt/d
	cp -r /tree/boot/. /mnt/f/; cp -r /tree/data/. /mnt/d/
	truncate -s 268435456 /mnt/d/Bird/runtime/storage.ext4
	umount /mnt/f; umount /mnt/d; echo PREPARED; sync; poweroff -f
fi
# As birdOS runs: BIRD read-only at /flash, running what the selector names.
mount -t vfat -o ro,noatime /dev/mmcblk0p1 /flash || echo "GUEST flash"
mount -t exfat -o noatime /dev/mmcblk0p2 /storage/bird-data || echo "GUEST data"
release=$(sed -n 's/.*bird_release=//p' /flash/extlinux/extlinux.conf)
echo "quiet bird_release=$release" >/run/cmdline; mount --bind /run/cmdline /proc/cmdline
echo "RUNNING $release"
tool="python3 -B /flash/bird-releases/$release/update/handheld.py"
/press "$keys" &
if [ "$stage" = cut ]; then
	# Stop as soon as one file appears (+path) or goes away (-path).
	$tool & pid=$!
	# BIRD is writable only in the updater's own mount namespace.
	w=/proc/$pid/root/run/bird-update/flash/${at#?}
	case $at in *data/*) w=/storage/bird-data/${at#*data/} ;; esac
	# An exited child stays signalable until waited for: read its state.
	alive() { read -r _ _ state _ </proc/$pid/stat && [ "$state" != Z ] || { echo "GUEST missed $at"; poweroff -f; }; }
	case $at in
	+*) until [ -e "$w" ]; do alive; done ;;
	-*) until [ -e "$w" ]; do alive; done; while [ -e "$w" ]; do alive; done ;;
	esac
	echo b >/proc/sysrq-trigger
fi
$tool; echo "RESULT $?"
echo "FRAME $(wc -c </dev/fb0)"
echo "FLASH $(grep " /flash " /proc/1/mounts | cut -d" " -f4 | cut -d, -f1) $(grep -c mmcblk0p1 /proc/1/mounts)"
umount /flash; umount /storage/bird-data
list
sync; poweroff -f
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
        ioctl(fd, UI_SET_KEYBIT, BTN_SOUTH) ||
        ioctl(fd, UI_DEV_SETUP, &s) || ioctl(fd, UI_DEV_CREATE)) { write(1, "GUEST uinput\n", 13); return 1; }
    for (int i = 0;; i++) {
        if (!stat("/dev/fb0", &st) && st.st_size == 720 * 480 * 4) {
            long long now = st.st_mtim.tv_sec * 1000000000LL + st.st_mtim.tv_nsec;
            if (now != seen) { seen = now; if (argv[1][n + 1]) n++; }
        }
        if (n >= 0) {
            struct input_event e[2] = { { .type = EV_KEY, .value = i & 1 }, { .type = EV_SYN } };
            e[0].code = argv[1][n] == 'A' ? BTN_EAST : BTN_SOUTH;
            write(fd, e, sizeof(e));
        }
        usleep(100000);
    }
}
"""


class Guest(rescue_guest.Guest):
    def __init__(self, work, kernel, python, busybox, modules):
        self.work = work
        self.kernel = work/"Image"
        raw = kernel.read_bytes()
        self.kernel.write_bytes(__import__("gzip").decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)
        self.root = work/"root"
        for name in ("bin", "dev", "proc", "sys", "mnt", "modules", "usr/bin", "usr/lib"):
            (self.root/name).mkdir(parents=True)
        (self.root/"lib").symlink_to("usr/lib")
        shutil.copy(busybox, self.root/"bin/busybox")
        shutil.copy(python/"usr/bin/python3.12", self.root/"usr/bin/python3")
        for name in ("python3.12", "aarch64-linux-gnu"):
            shutil.copytree(python/"usr/lib"/name, self.root/"usr/lib"/name, symlinks=True)
        shutil.copy(python/"usr/lib/ld-linux-aarch64.so.1", self.root/"usr/lib/ld-linux-aarch64.so.1")
        for i, module in enumerate(modules):
            shutil.copy(module, self.root/f"modules/{i:02}.ko")
        (self.root/"init").write_text(INIT)
        (work/"press.c").write_text(PRESS)
        run("aarch64-linux-gnu-gcc", "-O1", "-w", "-static", work/"press.c", "-o", self.root/"press")
        for name in ("init", "press", "bin/busybox", "usr/bin/python3"):
            (self.root/name).chmod(0o755)
        self.archive()

    def press(self, card, keys, stage="tool", at=""):
        return self.boot(card, f"{stage} keys={keys}", at=at)

    def check_after_cut(self, card):
        """A cut may leave FAT's dirty flag, which lasts until a host clears it.
        Nothing else may be wrong, on either volume."""
        for tool, at, size in (("fsck.vfat", rescue_guest.FAT_AT, rescue_guest.FAT_SIZE),
                               ("fsck.exfat", rescue_guest.FAT_AT+rescue_guest.FAT_SIZE, rescue_guest.DATA_SIZE)):
            part = card.with_suffix(".part")
            run("dd", f"if={card}", f"of={part}", "bs=1M", f"skip={at//MIB}", f"count={size//MIB}",
                "conv=sparse", "status=none")
            if tool == "fsck.vfat":
                subprocess.run([tool, "-a", part], capture_output=True)  # clears the flag only
            run(tool, "-n", part, stdout=subprocess.DEVNULL)
            part.unlink()

    def card(self, name, tree):
        path = super().card(name, tree)
        with path.open("r+b") as f:
            f.seek(8192)
            f.write(LOADER)
        return path


def expected(tree):
    return rescue_guest.expected(tree)


def main(kernel, python, busybox, *modules):
    u.LOADER, u.LOADER_BYTES = hashlib.sha256(LOADER).hexdigest(), len(LOADER)
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        key = work/"release"
        run("openssl", "genrsa", "-out", key, "3072", stderr=subprocess.DEVNULL)
        run("openssl", "pkey", "-in", key, "-pubout", "-out", f"{key}.pub")
        public = Path(f"{key}.pub")
        tree = work/"tree"
        flash, data = tree/"boot", tree/"data"
        noise = random.Random(1)
        for number, name in enumerate(("v1", "v2"), 1):
            fixture(work/name/"boot", work/name/"runtime", name, ["music"],
                    kernel=noise.randbytes(2*MIB), system=noise.randbytes(8*MIB))
            add_update(work/name/"boot", public)
            # The releases carry the test's loader name.
            source = work/name/"boot/update/offline.py"
            text = source.read_text()
            text = text.replace(f'LOADER = "{REAL[0]}"', f'LOADER = "{u.LOADER}"')
            text = text.replace(f"LOADER_BYTES = {REAL[1]:_}", f"LOADER_BYTES = {u.LOADER_BYTES}")
            assert u.LOADER in text
            rows = work/name/"boot/deploy-manifest.tsv"
            old = "\t".join(map(str, u.record(source)))
            source.write_text(text)
            listed = rows.read_text()
            assert listed.count(old) == 1
            rows.write_text(listed.replace(old, "\t".join(map(str, u.record(source)))))
            (work/name/"boot/.complete").write_text(u.record(rows)[1]+"\n")
            u.sign_build(work/name, key, number, number-1)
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

        def check(card, text, result, running, want, extra=()):
            found, _ = rescue_guest.files(text)
            for name in extra:
                found.pop(name, None)
            problem = {k for k in found.keys() | want.keys() if found.get(k) != want.get(k)}
            assert (f"RESULT {result}\n" in text and f"RUNNING {running}\n" in text and not problem
                    and "FLASH ro 1\n" in text and "FRAME 1382400\n" in text and "STORAGE 268435456 " in text), (
                card.name, problem, [line for line in text.splitlines() if not line.startswith("FILE ")])
            guest.check_volumes(card)

        def copy(name, source):
            card = work/name
            run("cp", "--sparse=always", source, card)
            return card

        card = copy("cancel", fresh)
        check(card, guest.press(card, "B"), 0, "v1", offered)
        print("ok cancel", flush=True)
        card = copy("install", fresh)
        check(card, guest.press(card, "A"), 10, "v1", installed)
        print("ok install", flush=True)
        back = copy("back", card)
        check(back, guest.press(back, "BA"), 10, "v2", went_back)
        print("ok go-back", flush=True)
        check(card, guest.press(card, "AA"), 0, "v2", kept)
        print("ok keep", flush=True)

        def cut(job):
            name, at, keys, source = job
            card = copy(name, source)
            text = guest.press(card, keys, "cut", at)
            assert "sysrq: Resetting" in text and "RESULT" not in text, text[-3000:]
            # Use Tools > Update until the new build is kept.
            for _ in range(3):
                text = guest.press(card, "AA")
                found, _ = rescue_guest.files(text)
                found.pop("d/v2"+handheld.SUFFIX, None)
                if found == kept:
                    guest.check_after_cut(card)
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
        check(jobs[-1][3], guest.press(jobs[-1][3], "A"), 10, "v1", installed)
        with ThreadPoolExecutor(max(1, min(6, (os.cpu_count() or 2)-1))) as pool:
            for line in pool.map(cut, jobs):
                print(line, flush=True)


REAL = u.LOADER, u.LOADER_BYTES

if __name__ == "__main__":
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    main(*map(Path, sys.argv[1:]))
