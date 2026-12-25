#!/usr/bin/env python3
"""Lose power while a save is replaced on exFAT, and look which save is there.

usage: check-exfat-replace.py [--keep DIR] IMAGE

IMAGE is the Linux of check-update-writes.py. Its real exFAT driver replaces saves
the way bird-save.h does (new file, fsync, rename over the old one, fsync of the
folder), in folders with other files before the save, with and without a hole.
The card has a write cache. After every write, and with every set of up to
two writes since the last flush missing, the save has to be there once, whole,
old or new, on blocks marked used. The cards that are worst go on in the guest:
three more replacements have to leave the last one. Beside each save another program's file is
emptied and written again, and has to stay whole, old or new. A file deleted just before
each save is only counted: is its name back on blocks that are free, or another file's? Other renames over a file
(to another folder, not synced, empty, other lengths and case) only have to work.
Needs qemu-system-aarch64, an AArch64 C compiler and exfatprogs.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import importlib
import itertools
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile

writes = importlib.import_module("check-update-writes")
HERE = Path(__file__).parent
FOLDERS, SIZE, CARD = 24, 40000, 64 << 20
NAME = "Pocket Adventure (World).srm"
# A program that empties its own file gives up the old blocks before the name leads to
# the new ones. No order inside the driver helps it: it has to write beside and rename.
# Linux writes the freed blocks before or after the missing name, in no order of its own. The
# updater and the store take the name off first (offline.erase).
KNOWN = {"emptied file marked free", "deleted file back, marked free", "deleted file back on blocks of another"}


def boot(work, image, card, first, last, log=None, folders=FOLDERS):
    drive = f"driver=raw,node-name=card,file.driver=file,file.filename={card}"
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

    def body(self, first, size, together):
        out, at = [], first
        while len(out)*self.cluster < size:
            out.append(at)
            at = at+1 if together else struct.unpack_from("<I", self.card, self.fat+4*at)[0]
            if not together and not 2 <= at < 0xfffffff7 and len(out)*self.cluster < size:
                return None, out
        return b"".join(bytes(self.card[self.at(c):self.at(c+1)]) for c in out)[:size], out

    def at(self, cluster):
        return self.heap + (cluster-2)*self.cluster

    def used(self, clusters):
        return all(self.bitmap[(c-2) >> 3] >> ((c-2) & 7) & 1 for c in clusters)

    def entries(self, body):
        i = 0
        while i < len(body) and body[i]:
            if body[i] == 0x81:
                first, size = struct.unpack_from("<IQ", body, i+20)
                self.bitmap = self.body(first, size, True)[0]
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

    def saves(self):
        """{folder: [fault, ...]} and {folder: version}"""
        top = list(self.entries(self.body(self.root, self.cluster, True)[0]))
        faults, found = {}, {}
        for name, first, size, together, _ in top:
            if not name.isdigit():
                continue
            wrong = faults[int(name)] = []
            files = list(self.entries(self.body(first, size, together)[0]))
            owned = Counter(c for entry in files if entry[2] for c in self.body(*entry[1:4])[1])
            for entry, first, size, together, _ in files:
                # A new file that the cut left. Deleting it would free what somebody else got since.
                if entry.startswith(NAME+".") and size and not self.used(self.body(first, size, together)[1]):
                    wrong.append("new file marked free")
                if entry.startswith("Deleted "):
                    blocks = self.body(first, size, together)[1]
                    if not self.used(blocks):
                        wrong.append("deleted file back, marked free")
                    if any(owned[c] > 1 for c in blocks):
                        wrong.append("deleted file back on blocks of another")
                if entry == "Settings.ini":
                    body, blocks = self.body(first, size, together) if size else (None, [])
                    if not size:
                        wrong.append("emptied file still empty")
                    elif body is None or len(set(body)) != 1:
                        wrong.append("emptied file damaged")
                    elif not self.used(blocks):
                        wrong.append("emptied file marked free")
            saves = [e for e in files if e[0] == NAME]
            if len(saves) != 1:
                wrong.append("twice" if saves else "missing")
            for _, first, size, together, good in saves[:1]:
                body, blocks = self.body(first, size, together)
                if not good:
                    wrong.append("checksum")
                if body is None or size != SIZE or len(set(body)) != 1:
                    wrong.append("damaged")
                else:
                    found[int(name)] = body[0]-65
                if not self.used(blocks):
                    wrong.append("marked free")
        return faults, found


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
        checked = subprocess.run(["fsck.exfat", "-n", card], capture_output=True, text=True)
        assert not checked.returncode, checked.stdout+checked.stderr
        shutil.copy(image, card)
        found, text = boot(work, options.image, card, 1, 2, log)
        assert found == dict.fromkeys(range(FOLDERS), 2), text[-3000:]
        checked = subprocess.run(["fsck.exfat", "-n", card], capture_output=True, text=True)
        assert not checked.returncode, checked.stdout+checked.stderr

        now = bytearray(image.read_bytes())
        counts, count, worst, ordered = Counter(), 0, {}, Counter()

        def write(at, body):
            now[at:at+len(body)] = body

        def judge(name, inorder):
            nonlocal count
            count += 1
            faults, found = Volume(memoryview(now)).saves()
            for folder in range(FOLDERS):
                for fault in faults.get(folder, ["missing"]):
                    counts[fault] += 1
                    ordered[fault] += inorder
                    case = fault, folder % 2, folder//2 % 6
                    if case not in worst and fault not in KNOWN:
                        worst[case] = name, folder, bytes(now)
        flat = list(writes.log_entries(log))
        for first, window in writes.windows(log):
            base = [(at, bytes(now[at:at+len(body)])) for at, body in window]
            for n in range(len(window)):
                for left in range(3):
                    for missing in itertools.combinations(range(n), left):  # The last one is there, or it is a cut before.
                        for entry in reversed(base):
                            write(*entry)
                        for k in range(n+1):
                            if k not in missing:
                                write(*window[k])
                        judge(f"{first+n} without {[first+m for m in missing]}" if missing else f"{first+n}", not missing)
            for entry in window:
                write(*entry)
        print(f"{count} cards after {len(flat)} writes, {FOLDERS} saves on each, replaced twice")
        for fault in ("missing", "twice", "marked free", "new file marked free", "damaged", "checksum",
                      "emptied file still empty", "emptied file damaged", *KNOWN):
            said = "known" if fault in KNOWN else "FAIL"
            print(said if counts[fault] else "ok", f"{fault}: {counts[fault]}, of them {ordered[fault]} with every write in order")

        def go_on(job):
            (fault, *_), (name, folder, body) = job
            path = work/f"on-{abs(hash((fault, name, folder)))}"
            path.write_bytes(body)
            found, text = boot(work, options.image, path, 3, 5)
            path.unlink()
            return fault, name, folder, found.get(folder), text
        bad = 0
        with ThreadPoolExecutor(3) as pool:
            for fault, name, folder, version, text in pool.map(go_on, worst.items()):
                if version != 5:
                    bad += 1
                    print(f"FAIL {fault} in folder {folder} after write {name}: three saves later it holds {version}, not 5",
                          re.findall("BIRD_FAIL.*|exFAT-fs.*", text)[:2])
        print("FAIL" if bad else "ok", f"{bad} of {len(worst)} such cards end with another save than the last one")
        sys.exit(1 if counts.keys() - KNOWN or bad else print("PASS"))


if __name__ == "__main__":
    main()
