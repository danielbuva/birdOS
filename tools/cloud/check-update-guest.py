#!/usr/bin/env python3
"""Run Tools > Update (provision/handheld.py) on a FAT32 + exFAT card in QEMU.

usage: check-update-guest.py [--chain [--chain-parts]] KERNEL PYTHON_ROOT BUSYBOX [MODULE.ko ...]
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

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(Path(__file__).parent), str(ROOT/"kernel/rocknix/tests"), str(ROOT/"kernel/rocknix/provision")]
import handheld
import offline as u
from fat_cut_check import check_cut as check_disposable_cut

rescue_guest = importlib.import_module("check-rescue-guest")
put, fixture = rescue_guest.put, rescue_guest.fixture
add_update = importlib.import_module("test-handheld").add_update
run, MIB = rescue_guest.run, rescue_guest.MIB

# The real loader is not in the repository: both sides name this one instead.
LOADER = random.Random(2).randbytes(4096)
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
# As birdOS runs: BIRD read-only at /flash, running what the selector names.
mount -t vfat -o ro,noatime /dev/mmcblk0p1 /flash || echo "GUEST flash"
mount -t exfat -o noatime /dev/mmcblk0p2 /storage/bird-data || echo "GUEST data"
release=$(sed -n 's/.*bird_release=//p' /flash/extlinux/extlinux.conf)
echo "quiet bird_release=$release" >/run/cmdline; mount --bind /run/cmdline /proc/cmdline
echo "RUNNING $release"
tool="python3 -B /flash/bird-releases/$release/update/handheld.py"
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
        (work/"cut.c").write_text(CUT)
        for name in ("press", "cut"):
            run("aarch64-linux-gnu-gcc", "-O1", "-w", "-static", work/f"{name}.c", "-o", self.root/name)
        for name in ("init", "press", "cut", "bin/busybox", "usr/bin/python3"):
            (self.root/name).chmod(0o755)
        self.archive()

    def press(self, card, keys, stage="tool", at="", *, label=None):
        return self.boot(card, f"{stage} keys={keys}", at=at, label=label)

    def offer(self, card, bundle, *, label=None):
        with tempfile.TemporaryDirectory(dir=self.work) as temp:
            tree = Path(temp)
            handheld.pack(bundle, tree/(bundle.name+handheld.SUFFIX))
            initrd = self.archive(tree, "offer.initrd")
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
            print(f"{card.name}: {check_disposable_cut(disks)}", flush=True)

    def card(self, name, tree):
        path = super().card(name, tree)
        with path.open("r+b") as f:
            f.seek(8192)
            f.write(LOADER)
        return path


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


def prepare(work, count=2, *, parts=False):
    u.LOADER, u.LOADER_BYTES = hashlib.sha256(LOADER).hexdigest(), len(LOADER)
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
                kernel=noise.randbytes(2*MIB), system=noise.randbytes(8*MIB))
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
        if parts:
            runtime = work/name/"runtime"
            shutil.rmtree(runtime/"packs")
            (runtime/"components.json").unlink()
            for part in CHAIN_PARTS[name]:
                put(runtime, u.pack_file(part), part_payload(name, part))
            u.sign_build(work/name, key, number, number-1,
                         CHAIN_PARTS[name], CHAIN_EXTRAS[name])
        else:
            u.sign_build(work/name, key, number, number-1)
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
    if parts:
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


def check(guest, card, text, result, running, want, storage, extra=(), *, cut=False):
    found, _ = rescue_guest.files(text)
    for name in extra:
        found.pop(name, None)
    problem = {k for k in found.keys() | want.keys() if found.get(k) != want.get(k)}
    assert (f"RESULT {result}\n" in text and f"RUNNING {running}\n" in text and not problem
            and "FLASH ro 1\n" in text and "FRAME 1382400\n" in text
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

        def cut(job):
            name, at, keys, source = job
            for tries in range(5, -1, -1):
                card = copy(name, source)
                try:
                    text = guest.press(card, keys, "cut", at)
                    break
                except AssertionError as error:
                    # The selector's scratch file lives for a moment only, so
                    # a busy host can miss it. That run cut nothing.
                    if not tries or "GUEST missed" not in str(error):
                        raise
            assert "sysrq: Resetting" in text and "RESULT" not in text, text[-3000:]
            # Use Tools > Update until the new build is kept.
            for _ in range(3):
                text = guest.press(card, "AA")
                found, _ = rescue_guest.files(text)
                found.pop("d/v2"+handheld.SUFFIX, None)
                if found == kept:
                    assert f"STORAGE {STORAGE_SIZE} {storage}\n" in text, text[-3000:]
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
        check(guest, jobs[-1][3], guest.press(jobs[-1][3], "A"), 10, "v1", installed, storage)
        with ThreadPoolExecutor(rescue_guest.guest_jobs()) as pool:
            for line in pool.map(cut, jobs):
                print(line, flush=True)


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

    step("skip-v2", "A", 1, "v1", offer="v3", refusal="build skipped")
    step("install-v2", "A", 10, "v2", offer="v2", operation="install")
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


REAL = u.LOADER, u.LOADER_BYTES

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--chain", action="store_true", help="run the three-build guest chain")
    cli.add_argument("--chain-plan", action="store_true", help="host oracle only; no guest")
    cli.add_argument("--chain-parts", action="store_true", help="use signed optional parts in chain mode")
    cli.add_argument("--chain-step", choices=CHAIN_STEPS, help="separate oracle-prepared selected step")
    cli.add_argument("paths", type=Path, nargs="*")
    args = cli.parse_args()
    if args.chain_plan and not args.chain and not args.paths:
        chain(selected=args.chain_step, parts=args.chain_parts)
    elif len(args.paths) < 3 or args.chain_plan or ((args.chain_step or args.chain_parts) and not args.chain):
        cli.error("provide KERNEL PYTHON_ROOT BUSYBOX [MODULE.ko ...], or --chain-plan; --chain-step and --chain-parts require chain mode")
    elif args.chain:
        chain(*args.paths, selected=args.chain_step, parts=args.chain_parts)
    else:
        main(*args.paths)
