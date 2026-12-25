#!/usr/bin/env python3
"""The real writer of loader files, firmware/bird-uboot-flash.sh, with the power cut anywhere and as often as one likes.

usage: write-cuts.py [--tree CHECKOUT] [--torn]

The rules are those of writes.blood. This runs the script's own write_area() on a small card: the same places, a few
sectors each. Its writes between two flushes can land in any order, so a cut leaves any part of them. From every card
that comes out, each file is written again, the same one or another, until nothing new comes out.
--torn: the first stage's header sector may also be left half written, with its name in place and its checksum wrong.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import itertools
import os
from pathlib import Path
import subprocess
import tempfile
import threading

SECTOR, COPY, BEHIND, AREA = 512, 4, 8, 10
ZERO = "zero"
# What each sector of a loader file holds. A: a first stage, BL31 with bird-boot, and U-Boot across the second place, as
# 1c9d2aa6. F: no bird-boot, its images reach over the second place, as fe50103b. N and M: two files with a copy.
KINDS = {"A": "head stage boot uboot uboot uboot uboot uboot".split(), "F": "head stage image image image image image image".split(),
         "N": "head stage image boot head stage image boot uboot uboot".split()}
KINDS["M"] = KINDS["N"]
FILES = {name: tuple((name, at % COPY if name in "NM" and at < BEHIND else at) for at in range(len(kind))) for name, kind in KINDS.items()}
ILL = ("ill", 0)  # A torn header.


def sector(what):
    if what == ZERO:
        return bytes(SECTOR)
    if what == ILL:
        return b"torneGON.BT0".ljust(SECTOR, b"?")
    name, at = what
    if name == "card":
        return f"nothing of ours {at}".encode().ljust(SECTOR, b".")
    kind = KINDS[name][at]
    return ((b"jumpeGON.BT0" if kind == "head" else b"") + f"{name} {at} {kind} ".encode() + (b"" if kind != "boot" else b"bird-boot 1 " if name == "A" else b"bird.start=1 ")).ljust(SECTOR, b".")


def script(tree, folder):
    """Its functions, with the small places, and each write noted instead of flushed."""
    text = (tree/"firmware/bird-uboot-flash.sh").read_text()
    text = text[:text.index("\n[ $# -eq 3 ]")]
    for name, value in (("OFFSET_SECTORS", 0), ("AREA_SECTORS", AREA), ("COPY", COPY), ("BEHIND", BEHIND)):
        lines = [x for x in text.splitlines() if x.startswith(name+"=")]
        assert len(lines) == 1, name
        text = text.replace(lines[0], f"{name}={value}")
    assert text.count("\nput() {") == 1 and text.count("\nflush() {") == 1
    text = text.replace("\nput() {", "\nput() { echo \"$2 $3\" >>\"$TMP/writes\"; dd if=\"$1\" bs=512 skip=$([ \"$1\" = /dev/zero ] && echo 0 || echo \"$2\") count=\"$3\" 2>/dev/null >>\"$TMP/bytes\"; wrote \"$@\"; }\nwrote() {")
    text += "\nflush() { :; }\nsync() { :; }\nfinished() { :; }\nTMP=$1 DEV=$1/card BACKUP=none\ncp \"$DEV\" \"$TMP/area\"\nwrite_area \"$2\"\n"
    path = folder/"write.sh"
    path.write_text(text)
    return path


def write(path, folder, card, file):
    """The groups of sectors that the script writes, in order, and the card at the end."""
    (folder/"card").write_bytes(b"".join(map(sector, card)))
    (folder/"file").write_bytes(b"".join(map(sector, file)))
    (folder/"writes").write_text("")
    (folder/"bytes").write_text("")
    done = subprocess.run(["sh", path, folder, folder/"file"], capture_output=True, text=True)
    assert done.returncode == 0, (card, file, done.stderr)
    known = {sector(what): what for what in (*card, *file, ZERO)}
    data, now, groups = (folder/"bytes").read_bytes(), list(card), []
    for line in (folder/"writes").read_text().splitlines():
        first, count = map(int, line.split())
        groups.append({first+at: known[data[at*SECTOR:(at+1)*SECTOR]] for at in range(count)})
        data = data[count*SECTOR:]
        for at, what in groups[-1].items():
            now[at] = what
    assert (folder/"card").read_bytes() == b"".join(map(sector, now)), "the notes are not what was written"
    return groups, tuple(now)


def starts(card):
    """What the ROM starts: a file's name and what is wrong with it."""
    for first in (0, COPY):
        head = card[first]
        if head in (ZERO, ILL) or head[1] != 0 or head[0] == "card":
            continue
        name = head[0]
        if card[first+1] != (name, 1):
            continue
        kinds = KINDS[name]
        end = min(at for at in range(len(kinds)) if kinds[at] in ("uboot",) or at and kinds[at] == "head") if "uboot" in kinds else len(kinds)
        if any(card[first+at] != (name, at) for at in range(2, end)):
            return name, "starts images that are not its own"
        uboot = [at for at in range(len(kinds)) if kinds[at] == "uboot"]
        return name, "has no whole U-Boot behind it" if any(card[at] != (name, at) for at in uboot) else ""
    return None, "stays dark"


def cuts(card, groups, torn):
    for group in groups:
        new = {at: what for at, what in group.items() if card[at] != what}
        for size in range(len(new)):
            for some in itertools.combinations(new, size):
                yield tuple(new[at] if at in some else what for at, what in enumerate(card))
        if torn:
            for at in {0, COPY} & new.keys():
                yield tuple(ILL if here == at else what for here, what in enumerate(card))
        card = tuple(group.get(at, what) for at, what in enumerate(card))
        yield card


def explore(tree, before, torn):
    rest = tuple(("card", at) for at in range(AREA))
    whole = {name: file+rest[len(file):] for name, file in FILES.items()}
    first = whole[before]
    targets = {"N": FILES["N"], "M": FILES["M"], "back to "+before: first}
    if before == "F":  # Large pieces: what the second new file adds is in the other two.
        del targets["M"]
    found, came, todo, runs = {}, {first: None}, [first], 0
    with tempfile.TemporaryDirectory(dir="/dev/shm" if os.path.isdir("/dev/shm") else None) as folder:
        path = script(tree, Path(folder))
        own = threading.local()

        def one(job):
            if not hasattr(own, "folder"):
                own.folder = Path(tempfile.mkdtemp(dir=folder))
            card, name = job
            groups, end = write(path, own.folder, card, targets[name])
            assert end[:len(targets[name])] == targets[name] and starts(end)[1] == "", (name, end)
            return groups

        with ThreadPoolExecutor(2*os.cpu_count()) as pool:
            while todo:  # All that one more cut leads to.
                jobs = [(card, name) for card in todo for name in targets]
                runs, todo = runs+len(jobs), []
                for (card, name), groups in zip(jobs, pool.map(one, jobs)):
                    for after in cuts(card, groups, torn):
                        if after not in came:
                            came[after] = card, name
                            todo.append(after)
    for card in came:
        name, wrong = starts(card)
        if wrong:
            found.setdefault((wrong, name), []).append(card)
    print(f"{before} on the card: {runs} writes from {len(came)} cards")
    for (wrong, name), cards in sorted(found.items(), key=str):
        def way(card):
            steps = []
            while came[card]:
                card, step = came[card]
                steps.append(step)
            return steps[::-1]
        best = min(cards, key=lambda c: len(way(c)))
        print(f"  {name or 'nothing'} {wrong}: {len(cards)} cards, first after cuts while writing {', '.join(way(best))}")
        print("    "+" ".join(what if what == ZERO else f"{what[0]}{what[1]}" for what in best))
    return found


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tree", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--torn", action="store_true")
    parser.add_argument("--only", default="NAF", help="what is on the card before")
    a = parser.parse_args()
    for before in a.only:
        explore(a.tree, before, a.torn)
