#!/usr/bin/env python3
"""Can the sync lose a save to several power cuts in a row? The real tools/apps/sync/sync_engine.py on plain
files, with a card that forgets: what was not flushed when the power went is gone, a file's bytes and a rename alike.

usage: sync-cuts.py [--runs N] [--seed N] [--engine FOLDER]

Each run replaces saves, plays on, takes older ones back and ends what was begun, cut at random places, also while
ending an earlier cut. After it, every save has to be a whole one that somebody made, and what was played here last
has to be in its place or among the older saves."""
# SPDX-License-Identifier: GPL-2.0-or-later
import argparse
import os
from pathlib import Path
import random
import shutil
import struct
import sys
import tempfile
import unittest.mock

ROOT = Path(__file__).resolve().parents[2]
ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ask.add_argument("--runs", type=int, default=2000)
ask.add_argument("--seed", type=int, default=1)
ask.add_argument("--engine", type=Path, default=ROOT/"tools/apps/sync")
args = ask.parse_args()
sys.dont_write_bytecode = True
sys.path[:0] = [str(args.engine), str(ROOT/"kernel/rocknix/provision")]
import import_os_saves as ios  # noqa: E402
import sync_cards as cards  # noqa: E402
import sync_engine as engine  # noqa: E402

RUN_CONTENT = ROOT/"kernel/rocknix/stock-root/run-content.sh"
ROUTES, MORE, INDEX = ios.read_routes(RUN_CONTENT), engine.other_cores(RUN_CONTENT), ios.load_index()
GAMES = (("GBA/Test Quest (USA).gba", ".srm"), ("GB/Block Drop.gb", ".mgba.srm"), ("SEGACD/Disc Hero (USA).chd", ".brm"),
         ("NDS/Pocket Farm.nds", ".dsv"), ("PSP/ULUS10064", ".zip"))
REAL = {n: getattr(os, n) for n in ("open", "write", "fsync", "utime", "replace", "rename", "unlink", "mkdir", "rmdir")}


class Cut(BaseException):
    """The power went."""


class Disk:
    """What is on the card for certain, beside the real files. Each of the two filesystems keeps its changes in
    order, and any flush writes all of them. A file's bytes are only certain once that file was flushed."""

    def __init__(self, top, rng):
        self.top, self.rng, self.cut = top, rng, None
        self.settle()

    def settle(self):
        """Everything as it is now."""
        self.names, self.data, self.waiting = {}, {}, []
        for path in sorted(self.top.rglob("*")):
            at, inode = str(path), path.stat().st_ino
            self.names[at] = None if path.is_dir() else inode
            if path.is_file():
                self.data[inode] = (path.read_bytes(), path.stat().st_mtime)

    def side(self, path):
        return str(path).startswith(str(self.top/"home"))

    def done(self, change):
        self.names = dict(self.names)
        kind, a, b = change
        if kind == "name":
            self.names[a] = b
        elif kind == "gone":
            self.names.pop(a, None)
        else:
            moved = {n: v for n, v in self.names.items() if n == a or n.startswith(a + "/")}
            self.names = {n: v for n, v in self.names.items() if n not in moved and n != b}
            self.names.update({b + n[len(a):]: v for n, v in moved.items()})

    def flush(self, side):
        for at, change in self.waiting:
            if at == side:
                self.done(change)
        self.waiting = [w for w in self.waiting if w[0] != side]

    def step(self):
        if self.cut is not None:
            self.cut -= 1
            if self.cut < 0:
                raise Cut

    def lose(self):
        """The power is gone: the files become what the card has."""
        for side in (True, False):
            mine = [c for at, c in self.waiting if at == side]
            for change in mine[:self.rng.randint(0, len(mine))]:
                self.done(change)
        shutil.rmtree(self.top)
        self.top.mkdir()
        for at, inode in sorted(self.names.items()):
            if inode is None:
                Path(at).mkdir(parents=True, exist_ok=True)
        for at, inode in self.names.items():
            if inode is None:
                continue
            data, when = self.data.get(inode, (b"", 0))
            if inode not in self.data:
                data = self.rng.choice((b"", self.rng.randbytes(100)))
            Path(at).write_bytes(data)
            if when:
                os.utime(at, (when, when))
        self.settle()

    # ---- the calls that change something
    def open(self, path, flags, *rest, **kw):
        new = flags & os.O_CREAT and not os.path.lexists(path)
        if flags & (os.O_CREAT | os.O_TRUNC):
            self.step()
        fd = REAL["open"](path, flags, *rest, **kw)
        inode = os.fstat(fd).st_ino
        if new:
            self.data.pop(inode, None)
            self.waiting.append((self.side(path), ("name", str(path), inode)))
        elif flags & os.O_TRUNC:
            self.data.pop(inode, None)
        return fd

    def write(self, fd, data):
        self.step()
        return REAL["write"](fd, data)

    def utime(self, *a, **kw):
        self.step()
        return REAL["utime"](*a, **kw)

    def fsync(self, fd):
        self.step()
        path = os.readlink(f"/proc/self/fd/{fd}")
        if os.path.isfile(path):
            self.data[os.fstat(fd).st_ino] = (Path(path).read_bytes(), os.stat(path).st_mtime)
        self.flush(self.side(path))

    def rename(self, a, b, **kw):
        self.step()
        REAL["rename"](a, b)
        self.waiting.append((self.side(a), ("move", str(a), str(b))))

    def unlink(self, path, **kw):
        self.step()
        REAL["unlink"](path, **kw)
        self.waiting.append((self.side(path), ("gone", str(path), None)))

    def mkdir(self, path, *rest, **kw):
        self.step()
        REAL["mkdir"](path, *rest, **kw)
        self.waiting.append((self.side(path), ("name", str(path), None)))

    def rmdir(self, path, **kw):
        self.step()
        REAL["rmdir"](path, **kw)
        self.waiting.append((self.side(path), ("gone", str(path), None)))

    def rmtree(self, path):
        for name in os.listdir(path):
            at = Path(path)/name
            self.rmtree(at) if at.is_dir() else self.unlink(at)
        self.rmdir(path)

    def watched(self):
        calls = {n: getattr(self, n) for n in REAL if n not in ("replace",)}
        return unittest.mock.patch.multiple(os, replace=self.rename, **calls), \
            unittest.mock.patch.object(shutil, "rmtree", self.rmtree)


def sfo(n):
    """The page that makes a folder a PSP save, with a title of its own."""
    keys, values = b"CATEGORY\0TITLE\0", b"MS\0\0" + f"{n:.9f}\0".encode().ljust(16, b"\0")
    rows = struct.pack("<HHIII", 0, 0x204, 3, 4, 0) + struct.pack("<HHIII", 9, 0x204, 12, 16, 4)
    return struct.pack("<4s4I", b"\0PSF", 0x101, 52, 52 + len(keys), 2) + rows + keys + values


def made(kind, n):
    """Save number n, as a store has it."""
    body = random.Random(n).randbytes(3000)
    if kind == ".brm":
        return b"\0" + body.ljust(8127, b"\0") + b"_"*11 + bytes(4) + b"\x40" + bytes(16) + b"SEGA_CD_ROM\0\1\0\0\0RAM_CARTRIDGE___"
    if kind == ".zip":
        return cards.pack({f"ULUS10064{slot}/{name}": (sfo(n) if name[0] == "P" else random.Random(f"{n}{slot}").randbytes(500), 1e9)
                           for slot in ("DATA00", "DATA01") for name in ("PARAM.SFO", "DATA.BIN")})
    return body


def folders(data):
    """The files of each PSP folder in a pack."""
    out = {}
    for name, (content, _) in cards.unpack(data).items():
        out.setdefault(name.partition("/")[0], []).append(content)
    return [tuple(sorted(files)) for files in out.values()]


class Run:
    def __init__(self, top, seed):
        self.top, self.rng, self.n, self.said = top, random.Random(seed), 0, []
        for folder in ("Saves", "States", "Bird/state", "ROMS/NDS", "ROMS/PSP/PSP/SAVEDATA", "run", "home"):
            (top/folder).mkdir(parents=True)
        (top/"Bird/state/save-profile").write_bytes(b"bird-saves-v1\n")
        self.title, self.suffix = self.rng.choice(GAMES)
        self.title.startswith("PSP") or (top/"ROMS"/self.title).parent.mkdir(exist_ok=True)
        self.title.startswith("PSP") or (top/"ROMS"/self.title).write_bytes(b"game")
        self.versions, self.owed = {}, None
        self.disk = Disk(top, self.rng)

    def card(self):
        return engine.Card(self.top, ROUTES, INDEX, self.top/"home", self.top/"run", more=MORE, drastic=self.top/"none")

    def new(self):
        self.n += 1
        kind = "." + self.suffix.rpartition(".")[2]
        data = made(kind, self.rng.random())
        self.versions[engine.digest(self.suffix, data)] = self.n
        return data

    def play(self):
        """Whatever is there, the game saves over it, and its save is on the card."""
        data, card = self.new(), self.card()
        item = card.item(self.title, self.suffix)
        if self.suffix == ".zip":
            top = self.top/engine.PSP_SAVES
            for name, (content, at) in cards.unpack(data).items():
                (top/name).parent.mkdir(parents=True, exist_ok=True)
                (top/name).write_bytes(content)
        else:
            path = self.top/item.path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            os.utime(path, (2e9 + self.n, 2e9 + self.n))
        self.owed = engine.digest(self.suffix, data)
        self.owed_folders = folders(data) if self.suffix == ".zip" else []
        self.disk.settle()
        return f"plays {self.n}"

    def anywhere(self, digest):
        """Is this save whole somewhere a person or the next run finds it?"""
        if self.suffix != ".zip":
            return any(engine.digest(self.suffix, p.read_bytes()) == digest for p in self.top.rglob("*") if p.is_file())
        found = set()
        for path in self.top.rglob("*"):
            if path.name == "PARAM.SFO":
                found.add(tuple(sorted(p.read_bytes() for p in path.parent.iterdir() if p.is_file())))
            elif path.is_file() and path.suffix == ".zip":
                found |= set(folders(path.read_bytes()))
        return all(f in found for f in self.owed_folders)

    def now(self):
        card = self.card()
        return card.look(card.item(self.title, self.suffix)).here

    def do(self, what):
        card = self.card()
        if what == "finish":
            card.finish()
            return
        card.finish()
        item = card.look(card.item(self.title, self.suffix))
        if what == "replace":
            card.replace(item, self.coming, 1.5e9)
        elif what == "restore":
            names = [name for name, *_ in card.copies(self.title)]
            if names:
                card.restore(self.title, self.rng.choice(names))

    def go(self):
        self.said.append(self.play())
        for _ in range(self.rng.randint(2, 7)):
            what = self.rng.choice(("replace", "replace", "finish", "restore", "play"))
            if what == "play":
                self.said.append(self.play())
                continue
            self.coming = self.new() if what == "replace" else None
            self.disk.cut = self.rng.choice((None, self.rng.randint(0, 90), self.rng.randint(0, 30)))
            a, b = self.disk.watched()
            cut = self.disk.cut
            try:
                with a, b:
                    self.do(what)
                self.said.append(what)
            except Cut:
                self.said.append(f"{what} cut at {cut}")
                self.disk.lose()
            self.look()
        self.disk.cut = None
        self.do("finish")
        self.said.append("the end")
        self.look()
        here = self.now()
        if here not in self.versions:
            raise AssertionError("the save is nobody's" if here else "there is no save")

    def look(self):
        """At any moment: what was played last is somewhere."""
        if not self.anywhere(self.owed):
            raise AssertionError("what was played last is nowhere")


bad = {}
for n in range(args.runs):
    with tempfile.TemporaryDirectory(prefix="sync-cuts-", dir="/dev/shm" if os.path.isdir("/dev/shm") else None) as folder:
        run = Run(Path(folder), args.seed*1000003 + n)
        try:
            run.go()
        except Exception as error:
            bad.setdefault(f"{type(error).__name__}: {error}"[:150], []).append((n, run.title, run.said))
for what, runs in bad.items():
    print(f"{len(runs)} times: {what}")
    for n, title, said in sorted(runs, key=lambda r: len(r[2]))[:3]:
        print(f"  run {n}, {title}: {'; '.join(said)}")
print(f"{args.runs - sum(map(len, bad.values()))} of {args.runs} runs lose nothing")
sys.exit(bool(bad))
