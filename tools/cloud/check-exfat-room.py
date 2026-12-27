#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Lose power while the room for saves is held, given away and held again on exFAT.

usage: check-exfat-room.py IMAGE

IMAGE is the Linux of check-exfat-replace.py. The guest runs tools/system/bird-room.h itself: it holds room, a file fills the
rest of the card, a save finds no room, the held file goes, the saves go through, the large file is deleted and room is held again.
After every write, and with every set of up to two writes since the last flush missing, the saves have to be there whole, and the
held file on blocks that are marked used and nobody else's: deleting it would free the blocks of a save otherwise. The cards that are
worst, and one for each step, go on in the guest: the held file is deleted, all free blocks get other bytes, and each save has to be as it was.
Needs qemu-system-aarch64, an AArch64 C compiler and exfatprogs.
"""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import importlib
import itertools
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zlib

replace = importlib.import_module("check-exfat-replace")
writes = importlib.import_module("check-update-writes")
HERE = Path(__file__).parent
FOLDERS, CARD, SIZE = 8, 64 << 20, 40000
HELD = "room-for-saves"


def look(card):
    """What is wrong with the held file and the saves, and whether room is held."""
    volume = replace.Volume(card)
    top = volume.entries(volume.body(volume.root, volume.cluster, True)[0])
    owned, faults, room = Counter(), [], None
    for name, first, size, together, _ in top:
        blocks = volume.blocks(first, size, together)[0] if size else []
        owned.update(blocks)
        if not (name.isdigit() or name == "Bird"):
            continue
        saves = []
        for entry, first, size, together, _ in volume.entries(volume.body(first, volume.cluster, True)[0]):
            blocks = volume.blocks(first, size, together)[0] if size else []
            owned.update(blocks)
            if entry == HELD and size:
                room = blocks
            if entry == "Game.srm":
                body = volume.body(first, size, together)[0]
                saves.append(size == SIZE and body is not None and body.count(body[:1]) == SIZE and volume.used(blocks))
        if name.isdigit() and saves != [True]:
            faults.append("a save is not there whole")
    if room and not volume.used(room):
        faults.append("held on blocks marked free")
    if room and any(owned[c] > 1 for c in room):
        faults.append("held on blocks of another file")
    return faults, room is not None


def judged(image, log, part, parts):
    now, counts, ordered, some, count = bytearray(image.read_bytes()), Counter(), Counter(), {}, 0
    for first, window in writes.windows(log):
        base = [(at, bytes(now[at:at+len(body)])) for at, body in window]
        for n in range(len(window)):
            for left in range(3 if n < 40 else 2):
                for missing in itertools.combinations(range(n), left):
                    count += 1
                    if count % parts != part:
                        continue
                    for at, body in reversed(base):
                        now[at:at+len(body)] = body
                    for k in range(n+1):
                        if k not in missing:
                            now[window[k][0]:window[k][0]+len(window[k][1])] = window[k][1]
                    faults, room = look(memoryview(now))
                    counts["cards"] += 1
                    counts["held"] += room
                    for fault in faults:
                        counts[fault] += 1
                        ordered[fault] += not missing
                    if room and (faults or not n):  # One for each flush, and one for each kind of fault.
                        some.setdefault(faults[0] if faults else f"after write {first}", zlib.compress(now, 1))
        for at, body in window:
            now[at:at+len(body)] = body
    return counts, ordered, some


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    linux = Path(sys.argv[1])
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        (work/"root").mkdir()
        subprocess.run(["aarch64-linux-gnu-gcc", "-static", "-O2", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function", "-o",
                        work/"root/init", HERE/"check-exfat-room.c"], check=True)
        with (work/"initrd").open("wb") as f:
            subprocess.run(["cpio", "-o", "-H", "newc", "--quiet"], cwd=work/"root", input=b"init\n", stdout=f, check=True)
        image, card, log = work/"image", work/"card", work/"log"
        with image.open("wb") as f:
            f.truncate(CARD)
        subprocess.run(["mkfs.exfat", "-c", "32K", image], check=True, stdout=subprocess.DEVNULL)
        for mode, target in ((0, image), (1, card)):
            if mode:
                shutil.copy(image, card)
            _, text = replace.boot(work, linux, target, mode, 0, log if mode else None, folders=FOLDERS)
            assert "BIRD_FAIL" not in text and "Power down" in text, text[-3000:]
        assert look(memoryview(card.read_bytes())) == ([], True)
        replace.whole(card)
        counts, ordered, some = Counter(), Counter(), {}
        with ProcessPoolExecutor() as pool:
            parts = pool._max_workers
            for one, inorder, cards in pool.map(judged, *zip(*[(image, log, k, parts) for k in range(parts)])):
                counts += one
                ordered += inorder
                some = {**cards, **some}
        print(f"{counts['cards']} cards after {len(list(writes.log_entries(log)))} writes, {counts['held']} of them with room held")
        bad = 0
        for fault in ("a save is not there whole", "held on blocks marked free", "held on blocks of another file"):
            bad += counts[fault]
            print("FAIL" if counts[fault] else "ok", f"{fault}: {counts[fault]}, of them {ordered[fault]} with every write in order")

        def go_on(job):
            what, body = job
            path = work/f"on-{abs(hash(what))}"
            path.write_bytes(zlib.decompress(body))
            found, text = replace.boot(work, linux, path, 2, 0, folders=FOLDERS)
            path.unlink()
            return what, len(found) == FOLDERS and min(found.values()) >= 0, text
        with ThreadPoolExecutor(3) as pool:
            for what, fine, text in pool.map(go_on, some.items()):
                if not fine:
                    bad += 1
                    print(f"FAIL {what}: a save is gone once the room was taken", text[-300:])
        print(f"{len(some)} of these cards went on")
        sys.exit(1 if bad else print("PASS"))


if __name__ == "__main__":
    main()
