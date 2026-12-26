#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Does the updater put SYSTEM in one piece on a BIRD-DATA full of holes?

    check-system-place.py IMAGE GUEST_ROOT BUSYBOX [ROUNDS]

IMAGE is an AArch64 Linux with grow-guest.config and update-guest.config,
GUEST_ROOT holds an AArch64 python3 as for check-update-guest.py. The image of
update-writes-docker.sh has all three: /inputs/Image /guest /guest/usr/bin/busybox.
Also needs qemu-system-aarch64, exfatprogs and cpio.

Each round has a new exFAT volume that files of many sizes filled, some of
which are deleted again. Then offline.py's own publish() writes a SYSTEM:

  whole    one hole takes it: one piece
  saves    the same, and a save is written and flushed while the places are held
  tight    too little would be left beside the held places: nothing is held
  none     no hole takes it: written all the same
  cut      power is lost while the places are held, after SYSTEM has its place,
           and after they are given back. Then the updater does it again

Every time SYSTEM and all saves have to be right, no held place may stay behind
and card_map.py and fsck.exfat have to find nothing after an unmount.
"""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parents[2]
MIB = 1 << 20
INIT = """#!/bin/busybox sh
/bin/busybox --install -s /bin
export PATH=/bin:/usr/bin
mount -t devtmpfs dev /dev; mount -t proc proc /proc; mount -t sysfs sys /sys
mkdir -p /m /tmp; mount -t tmpfs tmp /tmp
i=0; until [ -b /dev/vda ]; do i=$((i+1)); [ $i -lt 100 ] || break; usleep 50000; done
mount -t exfat -o noatime /dev/vda /m || echo NO mount
python3 -B /place.py 2>&1 || echo NO python
umount /m || echo NO umount
echo DONE; sync; poweroff -f
"""
GUEST = r"""
import ctypes, hashlib, io, os, random, sys, time
from pathlib import Path
sys.path.insert(0, "/provision")
import card_map, offline as u
words = dict(w.split("=", 1) for w in Path("/proc/cmdline").read_text().split() if "=" in w)
case, at, noise = words["case"], words.get("at"), random.Random(int(words["seed"]))
top, MIB = Path("/m"), 1 << 20
folder = top/"Bird/runtime/.v2.installing"
target, scratch, gap = folder/u.SYSTEM, folder/u.SCRATCH, folder/u.GAP
size = 40*MIB - 12345
body = random.Random(9).randbytes(MIB)*40
body = body[:size]
expected = [size, hashlib.sha256(body).hexdigest()]
cluster = os.statvfs(top).f_bsize

def free():
    s = os.statvfs(top)
    return s.f_bavail*s.f_frsize

def put(path, data):
    with path.open("wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())

def saves():
    for path in sorted((top/"saves").iterdir()):
        data = path.read_bytes()
        if hashlib.sha256(data[32:]).digest() != data[:32]:
            print("NO save", path.name, len(data))

def save(name, length):
    data = noise.randbytes(length)
    put(top/"saves"/name, hashlib.sha256(data).digest()+data)

if not folder.exists():  # The first start: holes, then the case.
    folder.mkdir(parents=True)
    (top/"saves").mkdir()
    (top/"games").mkdir()
    names = []
    whole = None
    n = 0
    while free() > 3*MIB:
        # The hole that fits is somewhere in the last part, with holes before it.
        if whole is None and case != "none" and free() < 170*MIB:
            whole = top/"games/whole"
            length = size + 6*MIB
            with whole.open("wb") as f:
                f.truncate(length)
        path = top/f"games/{n:04}"
        with path.open("wb") as f:
            f.truncate(min(noise.randint(1, 24)*128*1024, free()-2*MIB))
        names.append(path)
        if n % 9 == 0:
            save(f"s{n:04}", noise.randint(100, 90000))
        n += 1
    os.sync()
    gone = names[::2]
    if case == "tight":
        gone = gone[:max(8, len(gone)//12)]
    for path in gone:
        path.unlink()
    if whole:
        whole.unlink()
    os.sync()
    os.sync()

saves()
u.drop(scratch)
u.drop_gap(folder)
os.sync()
before = free()
print("FREE", before//MIB)
held, real = [], os.ftruncate

def cut(name):
    if at == name:
        print("CUT", name, flush=True)
        ctypes.CDLL(None).reboot(0x4321fedc)  # Off, and nothing is written first.
        time.sleep(60)

def ftruncate(fd, length):
    real(fd, length)
    if gap.exists() and os.path.samestat(os.fstat(fd), gap.stat()):
        held.append(length)
        if case == "saves":
            save("while-held", 70000)
            save("s0000", 50000)
        cut("held")
    elif held:
        cut("placed")

os.ftruncate = ftruncate
erase = u.erase
def erased(paths, *more, **words):
    erase(paths, *more, **words)
    if held and gap in paths:
        cut("given")
u.erase = erased
u.publish(lambda: io.BytesIO(body), target, expected, scratch)
os.ftruncate = real
os.sync()
saves()
if u.record(target) != expected:
    print("NO system")
if gap.exists() or scratch.exists():
    print("NO left behind")
gone = before - free() - (size+cluster-1)//cluster*cluster
if not 0 <= gone <= (3*cluster if case == "saves" else 0):
    print("NO free space", gone)
for fault in card_map.look("/dev/vda"):
    print("NO fault", fault)
print("PLACED", u.pieces(target), sum(held)//cluster)
if not at and case == "whole":  # What it does without this.
    target.unlink()
    os.sync()
    u.place_data = lambda *a: None
    u.publish(lambda: io.BytesIO(body), folder/"other", expected, scratch)
    print("WITHOUT", u.pieces(folder/"other"))
    (folder/"other").unlink()
else:
    print("WITHOUT", 0)
"""


def boot(work, card, words):
    text = subprocess.run(
        ["qemu-system-aarch64", "-M", "virt", "-cpu", "cortex-a53", "-m", "768", "-nographic", "-no-reboot", "-net", "none",
         "-kernel", work/"Image", "-initrd", work/"initrd", "-append", f"console=ttyAMA0 quiet panic=-1 rdinit=/init {words}",
         "-drive", f"if=none,id=d,format=raw,file={card},cache=writeback", "-device", "virtio-blk-pci,drive=d"],
        capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL, timeout=900).stdout
    return [line.strip() for line in text.splitlines() if line.strip()]


def one(job):
    work, seed, cluster, case, at = job
    card, wrong = work/f"card-{seed}-{case}-{at}", []
    with card.open("wb") as f:
        f.truncate(512*MIB)
    subprocess.run(["mkfs.exfat", "-c", cluster, card], check=True, capture_output=True)
    words = f"seed={seed} case={case}"
    if at:
        lines = boot(work, card, words+f" at={at}")
        wrong += [] if f"CUT {at}" in lines and "DONE" not in lines else [("not cut", lines[-8:])]
    lines = boot(work, card, words)
    wrong += [line for line in lines if line.startswith("NO ") or "exFAT-fs" in line or "Traceback" in line or "Error" in line]
    if "DONE" not in lines:
        wrong.append(lines[-12:])
    checked = subprocess.run(["fsck.exfat", "-n", card], capture_output=True, text=True)
    # A cut may cost free space until a disk check, and says so.
    if checked.returncode and not at:
        wrong.append(checked.stdout[-400:])
    said = {m[1]: m[2] for line in lines if (m := re.match(r"(FREE|PLACED|WITHOUT) (.*)", line))}
    pieces, held = (said.get("PLACED", "None 0").split()+["0"])[:2]
    if case in ("whole", "saves") and pieces != "1" or case == "tight" and held != "0" or case == "none" and pieces in ("None", "1"):
        wrong.append(("pieces", pieces, "held", held))
    card.unlink()
    return (f"{case}{' '+at if at else ''}, seed {seed}, clusters {cluster}, {said.get('FREE')} MB free: "
            f"{pieces} pieces, {held} clusters held, "
            f"without it {said.get('WITHOUT')}"), wrong


def main(image, guest, busybox, rounds="2"):
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        shutil.copy(image, work/"Image")
        root = work/"root"
        shutil.copytree(guest, root, symlinks=True)
        for name in ("bin", "lib"):
            if not (root/name).exists():
                (root/name).mkdir() if name == "bin" else (root/name).symlink_to("usr/lib")
        for name in ("dev", "proc", "sys"):
            (root/name).mkdir(exist_ok=True)
        shutil.copy(busybox, root/"bin/busybox")
        shutil.copytree(ROOT/"kernel/rocknix/provision", root/"provision")
        (root/"place.py").write_text(GUEST)
        (root/"init").write_text(INIT)
        for name in ("init", "bin/busybox"):
            (root/name).chmod(0o755)
        names = subprocess.run(["find", ".", "-print0"], cwd=root, check=True, capture_output=True).stdout
        with (work/"initrd").open("wb") as f:
            subprocess.run(["cpio", "-0o", "-H", "newc", "--quiet"], cwd=root, input=names, stdout=f, check=True)
        shutil.rmtree(root)
        jobs = [(work, seed, ("128K", "32K")[seed % 2], case, at) for seed in range(int(rounds))
                for case, at in (("whole", ""), ("saves", ""), ("tight", ""), ("none", ""),
                                 ("whole", "held"), ("whole", "placed"), ("whole", "given"))]
        faults = 0
        with ThreadPoolExecutor(2) as pool:
            for text, wrong in pool.map(one, jobs):
                print("FAIL" if wrong else "ok", text, *wrong, sep="\n     " if wrong else " ", flush=True)
                faults += bool(wrong)
        print(f"{len(jobs)} runs, {faults} with a fault")
        return bool(faults)


if __name__ == "__main__":
    if len(sys.argv) not in (4, 5):
        sys.exit(__doc__)
    sys.exit(main(*sys.argv[1:]))
