#!/usr/bin/env python3
"""Lose power while a save is replaced on exFAT, and look which save is there.

usage: check-exfat-replace.py [--keep DIR] IMAGE

IMAGE is the Linux of check-update-writes.py. Its real exFAT driver replaces saves
with bird-save.h, the code our emulators save with (new file, fsync, rename over the old
one, fsync of the folder), in folders with other files before the save, with and without a hole.
The card has a write cache. After every write, and with every set of up to
two writes since the last flush missing (one after the 40th without a flush), the save has to be there once, whole,
old or new, on blocks marked used. The cards that are worst go on in the guest:
three more replacements have to leave the last one. Beside each save another program's file is
emptied and written again, and has to stay whole, old or new. A file deleted just
before each save, and 100 at once, must not have its name back on blocks that are free or another file's, nor the
name it had before it was moved or renamed and then deleted. When the card refuses such a block, one fsync says so and
the next ones go through, also when a sync or syncfs met it first. Other renames over a file
(to another folder, not synced, empty, other lengths and case) only have to work.
What is deleted or cut off has to be free space at once, also on a full card, and to be
free on the card 50 seconds later without any sync. After six programs at once, and after
every clean end, each block is one file's or free.
Needs qemu-system-aarch64, an AArch64 C compiler and exfatprogs.
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import functools
import importlib
import itertools
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib

writes = importlib.import_module("check-update-writes")
HERE = Path(__file__).parent
FOLDERS, SIZE, CARD = 24, 40000, 64 << 20
NAME = "Pocket Adventure (World).srm"


def boot(work, image, card, first, last, log=None, folders=FOLDERS, refuse=None):
    """refuse: the 512-byte sector that takes no write, once."""
    drive = f"driver=raw,node-name=card,file.driver=file,file.filename={card}"
    if refuse is not None:
        drive = (f"driver=raw,node-name=card,file.driver=blkdebug,file.image.driver=file,file.image.filename={card},"
                 f"file.inject-error.0.event=none,file.inject-error.0.iotype=write,file.inject-error.0.errno=5,"
                 f"file.inject-error.0.once=on,file.inject-error.0.sector={refuse}")
    if log:
        log.write_bytes(b"")
        drive = (f"driver=blklogwrites,node-name=card,file.driver=raw,file.file.driver=file,file.file.filename={card},"
                 f"log.driver=raw,log.file.driver=file,log.file.filename={log}")
    p = subprocess.run(["qemu-system-aarch64", "-M", "virt", "-cpu", "cortex-a53", "-m", "256", "-nographic",
                        "-no-reboot", "-net", "none", "-kernel", image, "-initrd", work/"initrd", "-blockdev", drive,
                        "-device", "virtio-blk-pci,drive=card,request-merging=off", "-append",
                        f"console=ttyAMA0 quiet panic=-1 rdinit=/init bird={folders},{first},{last}"],
                       capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL)
    found = {int(n): int(v) for n, v in re.findall(r"FOLDER (\d+) VERSION (-?\d+)", p.stdout)}
    return found, p.stdout


class Volume:
    """The saves on a card, as Linux finds them: the first of a name counts."""
    def __init__(self, card):
        self.card = card
        fat, _, heap, count, root = struct.unpack_from("<IIIII", card, 80)
        self.sector = 1 << card[108]
        self.cluster, self.heap = self.sector << card[109], heap*self.sector
        self.fat, self.bitmap, self.root = fat*self.sector, None, root

    def blocks(self, first, size, together):
        """The clusters, and whether the chain is long enough."""
        need = -(-size//self.cluster)
        if together:
            return list(range(first, first+need)), True
        out, at = [], first
        while len(out) < need:
            out.append(at)
            at = struct.unpack_from("<I", self.card, self.fat+4*at)[0]
            if not 2 <= at < 0xfffffff7 and len(out) < need:
                return out, False
        return out, True

    def body(self, first, size, together):
        out, whole = self.blocks(first, size, together)
        return b"".join(bytes(self.card[self.at(c):self.at(c+1)]) for c in out)[:size] if whole else None, out

    def at(self, cluster):
        return self.heap + (cluster-2)*self.cluster

    def used(self, clusters):
        return all(self.bitmap[(c-2) >> 3] >> ((c-2) & 7) & 1 for c in clusters)

    def entries(self, body):
        if self.bitmap is None:  # The first entries of the root lead to it.
            first, size = struct.unpack_from("<IQ", body, next(i for i in range(0, 256, 32) if body[i] == 0x81)+20)
            self.bitmap = self.body(first, size, True)[0]
        return self.listed(body)

    @staticmethod
    @functools.lru_cache(4096)  # Most folders are the same on the next card.
    def listed(body):
        return list(Volume.named(body))

    @staticmethod
    def named(body):
        i = 0
        while i < len(body) and body[i]:
            if body[i] == 0x85:
                rows = body[i:i+32*(body[i+1]+1)]
                name = b"".join(rows[k+2:k+32] for k in range(64, len(rows), 32) if rows[k] == 0xc1)
                total = 0
                for k, byte in enumerate(rows):
                    if k not in (2, 3):
                        total = ((total << 15 | total >> 1) + byte) & 0xffff
                yield (name.decode("utf-16-le", "replace")[:rows[35]], struct.unpack_from("<I", rows, 52)[0],
                       struct.unpack_from("<Q", rows, 56)[0], bool(rows[33] & 2),
                       total == struct.unpack_from("<H", rows, 2)[0])
            i += 32

    def lost(self):
        """Clusters marked used that nothing leads to. fsck.exfat 1.2 does not tell."""
        def chain(at):
            while 2 <= at < 0xfffffff7:
                yield at
                at = struct.unpack_from("<I", self.card, self.fat+4*at)[0]

        def folder(clusters):
            body = b"".join(bytes(self.card[self.at(c):self.at(c+1)]) for c in clusters)
            self.entries(body)
            for i in range(0, len(body), 32):
                if not body[i]:
                    break
                if body[i] in (0x81, 0x82):  # The bitmap itself, and the table of capitals.
                    first, size = struct.unpack_from("<IQ", body, i+20)
                    owned.update(self.blocks(first, size, body[i] == 0x81)[0])
                if body[i] == 0x85:
                    first, size = struct.unpack_from("<IQ", body, i+52)
                    clusters = self.blocks(first, size, body[i+33] & 2)[0] if size else []
                    owned.update(clusters)
                    if body[i+4] & 0x10:
                        folder(clusters)
        owned = set(chain(self.root))
        folder(list(owned))
        used = {8*k+b+2 for k, byte in enumerate(self.bitmap) for b in range(8) if byte >> b & 1}
        return len(used-owned), len(owned-used)

    def saves(self):
        """{folder: [fault, ...]} and {folder: version}"""
        top = self.entries(self.body(self.root, self.cluster, True)[0])
        faults, found = {}, {}
        for name, first, size, together, _ in top:
            if not name.isdigit():
                continue
            wrong = faults[int(name)] = []
            files = self.entries(self.body(first, size, together)[0])
            owned = Counter(c for entry in files if entry[2] for c in self.blocks(*entry[1:4])[0])
            for entry, first, size, together, _ in files:
                # A new file that the cut left. Deleting it would free what somebody else got since.
                if entry.startswith(NAME+".") and size and not self.used(self.blocks(first, size, together)[0]):
                    wrong.append("new file marked free")
                if entry.startswith("Deleted") and size:
                    blocks = self.blocks(first, size, together)[0]
                    if not self.used(blocks):
                        wrong.append("deleted file back, marked free")
                    if any(owned[c] > 1 for c in blocks):
                        wrong.append("deleted file back on blocks of another")
                if entry == "Settings.ini":
                    body, blocks = self.body(first, size, together) if size else (None, [])
                    if not size:
                        wrong.append("emptied file still empty")
                    elif body is None or body.count(body[:1]) != len(body):
                        wrong.append("emptied file damaged")
                    elif not self.used(blocks):
                        wrong.append("emptied file marked free")
            if int(name) >= FOLDERS:  # Only what a rename took from.
                continue
            saves = [e for e in files if e[0] == NAME]
            if len(saves) != 1:
                wrong.append("twice" if saves else "missing")
            for _, first, size, together, good in saves[:1]:
                body, blocks = self.body(first, size, together)
                if not good:
                    wrong.append("checksum")
                if body is None or size != SIZE or body.count(body[:1]) != len(body):
                    wrong.append("damaged")
                else:
                    found[int(name)] = body[0]-65
                if not self.used(blocks):
                    wrong.append("marked free")
        return faults, found


def judged(image, log, part, parts):
    """Every parts-th of the cards a cut can leave: faults, those with every write
    in order, one card for each kind of fault, and how many cards that were."""
    now = bytearray(image.read_bytes())
    counts, ordered, worst, count = Counter(), Counter(), {}, 0

    def write(at, body):
        now[at:at+len(body)] = body

    def judge(name, inorder):
        faults, _ = Volume(memoryview(now)).saves()
        for folder in {*range(FOLDERS), *faults}:
            for fault in faults.get(folder, ["missing"]):
                counts[fault] += 1
                ordered[fault] += inorder
                case = fault, folder % 2, folder//2 % 6
                if case not in worst:
                    worst[case] = name, folder, zlib.compress(now, 1)
    for first, window in writes.windows(log):
        base = [(at, bytes(now[at:at+len(body)])) for at, body in window]
        for n in range(len(window)):
            for left in range(3 if n < 40 else 2):  # Two of eighty writes would be hours.
                for missing in itertools.combinations(range(n), left):  # The last one is there, or it is a cut before.
                    count += 1
                    if count % parts != part:
                        continue
                    for entry in reversed(base):
                        write(*entry)
                    for k in range(n+1):
                        if k not in missing:
                            write(*window[k])
                    judge(f"{first+n} without {[first+m for m in missing]}" if missing else f"{first+n}", not missing)
        for entry in window:
            write(*entry)
    return counts, ordered, worst, sum(1 for k in range(1, count+1) if k % parts == part)


def whole(card):
    """After a clean end: fsck finds nothing, and every cluster is one file's or free."""
    checked = subprocess.run(["fsck.exfat", "-n", card], capture_output=True, text=True)
    lost = Volume(memoryview(card.read_bytes())).lost()
    assert not checked.returncode and lost == (0, 0), f"{lost}\n{checked.stdout}{checked.stderr}"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--keep", type=Path)
    parser.add_argument("image", type=Path)
    options = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        work = options.keep or Path(temp)
        root = work/"root"
        root.mkdir(parents=True)
        subprocess.run(["aarch64-linux-gnu-gcc", "-static", "-O2", "-Wall", "-Wextra", "-Werror", "-o", root/"init",
                        HERE/"check-exfat-replace.c"], check=True)
        with (work/"initrd").open("wb") as f:
            subprocess.run(["cpio", "-o", "-H", "newc", "--quiet"], cwd=root, input=b"init\n", stdout=f, check=True)
        image, card, log = work/"image", work/"card", work/"log"
        with image.open("wb") as f:
            f.truncate(CARD)
        subprocess.run(["mkfs.exfat", "-c", "32K", image], check=True, stdout=subprocess.DEVNULL)
        found, text = boot(work, options.image, image, 0, 0)
        assert found == dict.fromkeys(range(FOLDERS), 0), text[-3000:]
        shutil.copy(image, card)
        found, text = boot(work, options.image, card, 6, 5)  # The other renames, and no replacement.
        assert found == dict.fromkeys(range(FOLDERS), 0), text[-3000:]
        whole(card)
        def alone(job):
            first, last, said = job
            one = work/f"card-{first}"
            shutil.copy(image, one)
            _, text = boot(work, options.image, one, first, last)
            assert "BIRD_FAIL" not in text and said in text, text[-3000:]
            if first != 9:
                whole(one)
                return None
            card = Volume(memoryview(one.read_bytes()))
            return card.saves()[0], card.lost()
        apart = ThreadPoolExecutor(3)
        others = apart.map(alone, [(8, 0, "FULL ok"), (9, 0, "FORGOTTEN ok"), (10, 40, "CROWD")])
        shutil.copy(image, card)
        name = image.read_bytes().index("Deleted 1.gba".encode("utf-16-le"))  # In the first folder.
        _, text = boot(work, options.image, card, 7, 0, refuse=name // 512)
        refused = re.search(r"REFUSED (\d+)", text)
        assert refused, text[-3000:]
        later = refused[1] != "8"  # Four saves, the first one the high bit.
        print("FAIL" if later else "ok", f"a refused block fails the next save and no later one: {int(refused[1]):04b}")
        shutil.copy(image, card)
        for all_, what in enumerate(("syncfs", "sync")):
            shutil.copy(image, card)
            _, text = boot(work, options.image, card, 11, all_, refuse=name // 512)
            told = re.search(r"TOLD (\d)", text)
            assert told, text[-3000:]
            silent = told[1] == "0"
            later |= silent
            print("FAIL" if silent else "ok", f"a block refused in a {what}: {'nobody is told' if silent else 'that or the next fsync says so'}")
        shutil.copy(image, card)
        found, text = boot(work, options.image, card, 1, 2, log)
        assert found == dict.fromkeys(range(FOLDERS), 2), text[-3000:]
        whole(card)

        counts, ordered, worst, count = Counter(), Counter(), {}, 0
        with ProcessPoolExecutor() as pool:
            parts = pool._max_workers
            for one, inorder, bad, seen in pool.map(judged, *zip(*[(image, log, k, parts) for k in range(parts)])):
                counts += one
                ordered += inorder
                count += seen
                worst = {**bad, **worst}
        flat = list(writes.log_entries(log))
        print(f"{count} cards after {len(flat)} writes, {FOLDERS} saves on each, replaced twice")
        for fault in ("missing", "twice", "marked free", "new file marked free", "damaged", "checksum",
                      "deleted file back, marked free", "deleted file back on blocks of another",
                      "emptied file still empty", "emptied file damaged", "emptied file marked free"):
            print("FAIL" if counts[fault] else "ok", f"{fault}: {counts[fault]}, of them {ordered[fault]} with every write in order")

        def go_on(job):
            (fault, *_), (name, folder, body) = job
            path = work/f"on-{abs(hash((fault, name, folder)))}"
            path.write_bytes(zlib.decompress(body))
            found, text = boot(work, options.image, path, 3, 5)
            path.unlink()
            return fault, name, folder, found.get(folder % 100), text
        bad = 0
        with ThreadPoolExecutor(3) as pool:
            for fault, name, folder, version, text in pool.map(go_on, worst.items()):
                if version != 5:
                    bad += 1
                    print(f"FAIL {fault} in folder {folder} after write {name}: three saves later it holds {version}, not 5",
                          re.findall("BIRD_FAIL.*|exFAT-fs.*", text)[:2])
        next(others)
        print("ok what is deleted or cut off is free space at once on a full card")
        faults, lost = next(others)
        late = any(set(f) - {"emptied file still empty"} for f in faults.values()) or lost != (0, 0)
        print("FAIL" if late else "ok", f"a cut 50 seconds after a delete without a sync: {faults[0]}, clusters lost and shared {lost}")
        next(others)
        print("ok no cluster is lost after six programs at once")
        print("FAIL" if bad else "ok", f"{bad} of {len(worst)} such cards end with another save than the last one")
        sys.exit(1 if counts or bad or later or late else print("PASS"))


if __name__ == "__main__":
    main()
