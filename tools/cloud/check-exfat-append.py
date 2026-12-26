#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Lose power while a large DOS save grows in place on exFAT, and look for the old one.

usage: check-exfat-append.py [--folders | --slow MB_PER_SECOND] IMAGE

IMAGE is the Linux of check-exfat-replace.py. tools/system/dos-save.h writes the saves. exFAT keeps a file that
lies in one piece without a chain in its table. When it grows and another file lies right behind it, a chain has to be written for the
old part too, and if the file's entry reached the card first, the old saves could not be read any more. After every
write, and with every set of up to two writes since the last flush missing, either the new save is there whole, or the old
bytes are, with the note that leads back to them. Some of the cards go on in the guest: a start has to find the old or the new save.
With --folders it is a folder that gets its second piece: each of its 200 files has to be there after every such cut.
--slow times saves of 8 and 32 MB on a card that writes so many MB a second, and kills them at many moments.
Needs qemu-system-aarch64, aarch64-linux-gnu-g++ and exfatprogs.
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import importlib
import itertools
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zlib

replace = importlib.import_module("check-exfat-replace")
writes = importlib.import_module("check-update-writes")
HERE = Path(__file__).parent
FOLDERS, CARD, NAME = 8, 64 << 20, "Game.pure.zip"


def files(card):
    """{folder: {name: (first cluster, size, in one piece)}}"""
    volume = replace.Volume(card)
    top = volume.entries(volume.body(volume.root, volume.cluster, True)[0])
    return volume, {int(name): {e[0]: e[1:4] for e in volume.entries(volume.body(first, size, together)[0])}
                    for name, first, size, together, _ in top if name.isdigit()}


def saves(card):
    volume, folders = files(memoryview(card.read_bytes()))
    return {n: volume.body(*f[NAME])[0] for n, f in folders.items()}


def judged(image, log, old, new, part, parts):
    now, counts, worst, count = bytearray(image.read_bytes()), Counter(), {}, 0

    def many(inorder):
        volume = replace.Volume(memoryview(now))
        for name, first, size, together, _ in volume.entries(volume.body(volume.root, volume.cluster, True)[0]):
            if name.startswith("many"):
                blocks, whole = volume.blocks(first, size, together)
                body = b"".join(bytes(now[volume.at(c):volume.at(c+1)]) for c in blocks)
                # A chain that ends early is only shorter. One that leads to a free block makes Linux stop, and turn the card read-only.
                torn = not whole and int.from_bytes(now[volume.fat+4*blocks[-1]:][:4], "little") < 0xfffffff8
                verdict = "files there" if len(volume.entries(body)) >= 200 and not torn else "files lost"
                counts[verdict] += 1
                counts[verdict, "in order"] += inorder

    def judge(inorder):
        if old is None:
            return many(inorder)
        volume, folders = files(memoryview(now))
        for n in range(FOLDERS):
            held = folders.get(n, {})
            verdict = "no file of the name"
            if NAME in held:
                first, size, together = held[NAME]
                body = volume.body(first, size, together)[0] if size == len(new[n]) else None
                note = any(name.startswith(".bird-save-") for name in held)
                begin = volume.body(first, len(old[n]), together)[0] if size >= len(old[n]) else None
                if body == new[n]:
                    verdict = "new"
                elif begin != old[n]:
                    verdict = "old save lost"
                elif size == len(old[n]):
                    verdict = "old"
                else:
                    verdict = "old, by the note" if note else "old, and no note"
                    if note and not volume.blocks(first, size, together)[1]:
                        verdict = "old, by the note, new blocks not all known"
            counts[verdict] += 1
            counts[verdict, "in order"] += inorder
            worst.setdefault((verdict, n), zlib.compress(now, 1))
    for _, window in writes.windows(log):
        base = [(at, bytes(now[at:at+len(body)])) for at, body in window]
        for n in range(len(window)):
            for left in range(3 if n < 30 else 2):
                for missing in itertools.combinations(range(n), left):
                    count += 1
                    if count % parts != part:
                        continue
                    for at, body in reversed(base):
                        now[at:at+len(body)] = body
                    for k in range(n+1):
                        if k not in missing:
                            now[window[k][0]:window[k][0]+len(window[k][1])] = window[k][1]
                    judge(not missing)
        for at, body in window:
            now[at:at+len(body)] = body
    return counts, worst


def folders(work, image, card, log, boot):
    boot(image, 4, 0)
    shutil.copy(image, card)
    boot(card, 5, 0, log)
    counts = Counter()
    with ProcessPoolExecutor() as pool:
        parts = pool._max_workers
        for one, _ in pool.map(judged, *zip(*[(image, log, None, None, k, parts) for k in range(parts)])):
            counts += one
    volume = replace.Volume(memoryview(card.read_bytes()))
    assert all(not e[3] for e in volume.entries(volume.body(volume.root, volume.cluster, True)[0]) if e[0].startswith("many")), "a folder still lies in one piece"
    for verdict in ("files there", "files lost"):
        print("  FAIL" if verdict == "files lost" and counts[verdict] else "  ok",
              f"{verdict}: {counts[verdict]}, of them {counts[verdict, 'in order']} with every write in order")
    return 1 if counts["files lost"] else print("PASS")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--slow", type=float)
    parser.add_argument("--folders", action="store_true")
    parser.add_argument("image", type=Path)
    options = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        (work/"root").mkdir()
        subprocess.run([shutil.which("aarch64-linux-gnu-g++") or "aarch64-linux-gnu-g++-14", "-static", "-O2", "-Wall", "-Wextra", "-Wno-missing-field-initializers", 
                        "-o", work/"root/init", HERE/"check-exfat-append.cpp", "-lpthread"], check=True)
        with (work/"initrd").open("wb") as f:
            subprocess.run(["cpio", "-o", "-H", "newc", "--quiet"], cwd=work/"root", input=b"init\n", stdout=f, check=True)
        image, card, log = work/"image", work/"card", work/"log"
        with image.open("wb") as f:
            f.truncate(CARD * (8 if options.slow else 1))
        subprocess.run(["mkfs.exfat", "-c", "32K", image], check=True, stdout=subprocess.DEVNULL)
        if options.slow:
            for size in (8, 32):
                text = subprocess.run(
                    ["qemu-system-aarch64", "-M", "virt", "-cpu", "cortex-a53", "-m", "512", "-nographic", "-no-reboot", "-net", "none", "-kernel",
                     options.image, "-initrd", work/"initrd", "-drive", f"file={image},format=raw,if=none,id=card,cache=none,aio=threads,throttling.bps-write={int(options.slow*1e6)}",
                     "-device", "virtio-blk-pci,drive=card", "-append", f"console=ttyAMA0 quiet panic=-1 rdinit=/init bird=0,3,{size}"],
                    capture_output=True, text=True, timeout=900, stdin=subprocess.DEVNULL).stdout
                print("\n".join(re.findall(r"(?:TIME|KILLS|BIRD_FAIL).*", text)) or text[-2000:])
            return
        def boot(card, mode, last, log=None):
            found, text = replace.boot(work, options.image, card, mode, last, log, folders=FOLDERS)
            assert "BIRD_FAIL" not in text and "panic" not in text.replace("panic=-1", ""), text[-3000:]
            return found
        if options.folders:
            sys.exit(folders(work, image, card, log, boot))
        boot(image, 0, 0)
        old = saves(image)
        bad = 0
        for others in (0, 1):
            shutil.copy(image, card)
            boot(card, 1, others, log)
            new = saves(card)
            assert len(new) == FOLDERS and all(new[n] and len(new[n]) > len(old[n]) + 100000 for n in new), "not saved behind the old end"
            whole = files(memoryview(card.read_bytes()))[1]
            pieces = sum(not f[NAME][2] for f in whole.values())
            assert pieces >= FOLDERS // 2, "no file had to get a chain"
            counts, worst = Counter(), {}
            with ProcessPoolExecutor() as pool:
                parts = pool._max_workers
                for one, some in pool.map(judged, *zip(*[(image, log, old, new, k, parts) for k in range(parts)])):
                    counts += one
                    worst = {**some, **worst}
            print("another program syncs all the time" if others else "alone", f"({pieces} of {FOLDERS} files got a chain)")
            for verdict, count in sorted((v, c) for v, c in counts.items() if isinstance(v, str)):
                wrong = verdict in ("old save lost", "old, and no note", "no file of the name")
                bad += count * wrong
                print("  FAIL" if wrong else "  ok", f"{verdict}: {count}, of them {counts[verdict, 'in order']} with every write in order")

            def starts(job):
                (verdict, n), body = job
                path = work/f"on-{abs(hash((verdict, n)))}"
                path.write_bytes(zlib.decompress(body))
                found, text = replace.boot(work, options.image, path, 2, 0, folders=FOLDERS)
                held = saves(path)
                checked = subprocess.run(["fsck.exfat", "-n", path], capture_output=True, text=True)
                path.unlink()
                return verdict, n, found.get(n) in (0, 1) and held.get(n) in (old[n], new[n]), checked.returncode, text
            sound = [job for job in worst.items() if job[0][0] in ("new", "old") or "by the note" in job[0][0]]
            with ThreadPoolExecutor(4) as pool:
                for verdict, n, fine, dirty, text in pool.map(starts, sound):
                    if not fine:
                        bad += 1
                        print(f"  FAIL a start with '{verdict}' in folder {n} finds neither", re.findall("BIRD_FAIL.*|exFAT-fs.*", text)[:2])
            print(f"  {len(sound)} of these cards started")
        sys.exit(1 if bad else print("PASS"))


if __name__ == "__main__":
    main()
