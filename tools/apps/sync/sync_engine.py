#!/usr/bin/env python3
"""The rules every way to sync shares: what moves, what waits for the person,
and how a save is replaced. docs/SYNC.md explains them.

A store (sync_romm.py) only lists, fetches and sends. It never decides. For
each game there are three facts: the save here, the save there, and the one
both sides last agreed on. Clocks never decide, because a handheld's clock
can be wrong. Dates are only shown.
"""
from dataclasses import dataclass, field
import fcntl
import hashlib
import json
import os
from pathlib import Path
import time

import import_os_saves as ios

# The one battery file of a game. A clock (.rtc) alone is no progress, and it
# changes at every start, so it only travels along with its save.
MAIN = tuple(s for s in ios.BATTERY if s != ".rtc")
KEEP = 20                       # replaced saves kept for each game
LARGEST = 16 << 20              # no battery file comes near this
RUN = Path("/run/bird")

SEND, FETCH, ASK, SAME, REST = "send", "fetch", "ask", "same", "rest"


class Busy(Exception):
    """A game is open or its save is still being written."""


def md5(data):
    return hashlib.md5(data, usedforsecurity=False).hexdigest()


def blank(data):
    """Unused cartridge memory. A game opened once without its save leaves it."""
    return not data or (data[0] in (0, 255) and data.count(data[:1]) == len(data))


@dataclass
class There:
    """The newest save a store has for one game."""
    key: str                    # the store's own name for this version
    digest: str | None          # MD5 of the bytes, or None when it can't say
    when: float = 0.0
    device: str = ""            # who sent it, to show to the person
    core: str = ""              # the emulator that wrote it, as the store says
    size: int = -1
    clock: object = None        # the store's clock file that belongs to it
    rival: bool = False         # a second version the store itself put aside


@dataclass
class Item:
    title: str                  # GBA/Folder/Game.gba
    suffix: str
    path: str                   # Saves/mgba_p2/GBA/Folder/Game.gba/Game.srm
    core: str
    here: str | None = None     # MD5, or None without a save or with a blank one
    when: float = 0.0
    size: int = -1
    there: There | None = None
    action: str = REST
    why: str = ""
    remote: object = None       # the store's own handle on this game

    @property
    def name(self):
        return Path(self.title).stem

    @property
    def system(self):
        return self.title.split("/")[0]


def decide(here, there, base, other_core=False):
    """(action, why) from three digests. None means there is no save.

    Only the side that did not change since both agreed may be replaced
    without asking. Nothing is ever deleted on either side."""
    if there is None:
        if here is None:
            return REST, ""
        # It was there once and somebody removed it. Leave both as they are
        # until there is something new to send.
        return (REST, "removed there") if here == base else (SEND, "")
    if here == there:
        return SAME, ""
    if here is not None and there == base:
        return SEND, ""
    if other_core:
        return ASK, "other core"
    if here is None or here == base:
        return FETCH, ""
    return ASK, "both changed" if base else "both have one"


# ---- the card ----
def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_new(path, data, when=None, mode=0o644):
    """A complete, synced file, or none. The caller owns the name."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | os.O_CLOEXEC, mode)
    try:
        view = memoryview(data)
        while view:
            view = view[os.write(fd, view):]
        if when and when > 0:
            os.utime(fd, (when, when))
        os.fsync(fd)
    finally:
        os.close(fd)


def write_state(path, value):
    """Settings and records live on ext4, where a rename replaces in one step."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("." + path.name + ".new")
    write_new(tmp, json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode(), mode=0o600)
    os.replace(tmp, path)
    sync_dir(path.parent)


def read_state(path, default):
    try:
        value = json.loads(path.read_text())
    except (OSError, ValueError):
        return default
    return value if isinstance(value, type(default)) else default


def playing(run=RUN, own=()):
    """A game is open, or its save is still on the way to the card. `own` is
    the lease of the app that asks."""
    try:
        names = os.listdir(run)
    except FileNotFoundError:
        return False
    return any((n.startswith("content-runner-") and n not in own) or
               (n.startswith("unsaved-") and os.path.exists(run/n/"job")) for n in names)


class Card:
    """The games and saves on the birdOS card."""

    def __init__(self, data, routes, index, home, run=RUN, own=()):
        ios.profile(data)
        self.own = own
        self.data, self.routes, self.index, self.home, self.run = data, routes, index, home, run
        self.library = ios.Library(data, index)
        self.kept = data/"Bird/sync/kept"
        self.stage = data/"Bird/sync/stage"
        self.journal = home/"replacing.json"
        self._titles = None

    # -- games
    def titles(self, folder):
        """{stem: [title]} from the list birdOS already made, else from the card."""
        if self._titles is None:
            self._titles = {}
            try:
                lines = (self.data/"Bird/library/inventory.tsv").read_text().split("\n")[1:]
            except (OSError, ValueError):
                lines = []
            for line in lines:
                row = line.split("\t")
                if len(row) == 6:
                    path = row[3].removeprefix("ROMS/")
                    top, _, rest = path.partition("/")
                    if rest and top in self.routes:
                        self._titles.setdefault(top, {}).setdefault(ios.nfc(Path(path).stem), []).append(path)
        if folder not in self._titles:
            self._titles[folder] = self.library.games(folder)
        return self._titles[folder]

    def find(self, folder, stem):
        """The one game with this name, or None without one or with several."""
        table = self.titles(folder)
        found = table.get(ios.nfc(stem))
        if found is None:
            want = ios.nfc(stem).casefold()
            found = [t for k, v in table.items() if k.casefold() == want for t in v]
        return found[0] if len(found) == 1 else None

    def item(self, title, suffix):
        core, owner = self.routes[title.split("/")[0]]
        return Item(title, suffix, f"Saves/{owner}/{title}/{Path(title).stem}{suffix}", core)

    # -- saves
    def look(self, item):
        """Fill in the save here. A blank one counts as none."""
        path = ios.safe(self.data, item.path)
        item.here, item.when, item.size = None, 0.0, -1
        try:
            info = path.lstat()
        except FileNotFoundError:
            return item
        ios.check(path.is_file() and info.st_size <= LARGEST, "unexpected save file")
        data = path.read_bytes()
        if not blank(data):
            item.here, item.when, item.size = md5(data), info.st_mtime, len(data)
        return item

    def saved(self):
        """Every game with a battery file, in the folders birdOS uses today."""
        for folder, (_, owner) in sorted(self.routes.items()):
            top = self.data/"Saves"/owner/folder
            if not top.is_dir():
                continue
            for path in ios.walk(top):
                title = path.parent.relative_to(self.data/"Saves"/owner).as_posix()
                suffix = ios.save_suffix(path.name)
                if suffix in MAIN and path.name == Path(title).stem + suffix:
                    yield self.look(self.item(title, suffix))

    def read(self, item, suffix=None):
        path = ios.safe(self.data, item.path if suffix is None else item.path.removesuffix(item.suffix) + suffix)
        try:
            return path.read_bytes(), path.stat().st_mtime
        except FileNotFoundError:
            return None, 0.0

    def keep(self, item, suffix, data, when, who):
        """A copy of a save that is about to stop being the current one."""
        folder = self.kept/item.title
        folder.mkdir(parents=True, exist_ok=True)
        digest = md5(data)[:8]
        # Named by its content, so doing it twice keeps one.
        for old in folder.iterdir():
            if old.name.endswith(f"-{digest}{suffix}") and old.read_bytes() == data:
                return old
        stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(when or time.time()))
        tmp = folder/".new"
        write_new(tmp, data, when)
        path = folder/f"{stamp}-{who}-{digest}{suffix}"
        os.rename(tmp, path)
        at = folder
        while at != self.data:
            sync_dir(at)
            at = at.parent
        return path

    def kept_titles(self):
        """Games with older saves, the last one replaced first."""
        if not self.kept.is_dir():
            return []
        when = {}
        for path in ios.walk(self.kept):
            if path.suffix in MAIN:
                title = path.parent.relative_to(self.kept).as_posix()
                when[title] = max(when.get(title, 0), path.stat().st_ctime)
        return sorted((t for t in when if t.split("/")[0] in self.routes), key=when.get, reverse=True)

    def copies(self, title):
        """[(name, date, "here" or "there")] of one game, newest first."""
        found = [(p.name, p.stat().st_mtime, p.stem.split("-")[-2]) for p in ios.walk(ios.safe(self.kept, title))
                 if p.suffix in MAIN]
        return sorted(found, key=lambda c: c[1], reverse=True)

    def restore(self, title, name):
        """An older save becomes the current one, and the current one is kept."""
        ios.check("/" not in name, "bad name")
        path = ios.safe(self.kept, f"{title}/{name}")
        item = self.look(self.item(title, path.suffix))
        self.replace(item, path.read_bytes(), path.stat().st_mtime)

    def prune(self, item):
        """Old copies go only after the new ones are on the card."""
        folder = self.kept/item.title
        if folder.is_dir():
            for suffix in (item.suffix, ".rtc"):
                files = sorted((p for p in folder.iterdir() if p.name.endswith(suffix) and p.name[0] != "."),
                               key=lambda p: p.stat().st_mtime_ns)
                for path in files[:-KEEP]:
                    path.unlink()

    def replace(self, item, data, when, clock=None):
        """Make `data` the save of this game, if the save is still the one seen.

        exFAT can't swap two files in one step. So the old save is copied
        first, the new one is complete under another name, and a note on ext4
        says what is going on. finish() ends it after a power cut."""
        ios.check(data and len(data) <= LARGEST and not blank(data), "not a usable save")
        with open(self.run/"save-adopt.lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if playing(self.run, self.own):
                raise Busy
            before = item.here
            if self.look(item).here != before:
                raise Busy
            target = ios.safe(self.data, item.path)
            parts = [(item.suffix, data, when)] + ([(".rtc", clock[0], clock[1])] if clock else [])
            for suffix, _, _ in parts:
                old, old_when = self.read(item, suffix)
                if old:
                    self.keep(item, suffix, old, old_when, "here")
            self.stage.mkdir(parents=True, exist_ok=True)
            target.parent.mkdir(parents=True, exist_ok=True)
            note = []
            for n, (suffix, new, stamp) in enumerate(parts):
                dest = item.path.removesuffix(item.suffix) + suffix
                old, _ = self.read(item, suffix)
                write_new(self.stage/f"{n}", new, stamp)
                note.append([str(n), dest, md5(new), md5(old) if old else None])
            sync_dir(self.stage)
            write_state(self.journal, note)
            self.settle(note)
        item.here, item.when, item.size = md5(data), when, len(data)
        self.prune(item)

    def settle(self, note):
        """Put staged saves in place. The staged copy goes last, so a cut at any
        point leaves either the old save or everything needed to do it again."""
        for name, dest, digest, before in note:
            staged, target = self.stage/name, ios.safe(self.data, dest)
            now = target.read_bytes() if target.is_file() else b""
            # Played on after the cut: that is newer progress, so leave it. The
            # next comparison sees both and asks.
            if (now and md5(now) not in (digest, before) and not blank(now)) or \
                    not staged.is_file() or md5(staged.read_bytes()) != digest:
                continue
            if not now or md5(now) != digest:
                tmp = target.with_name(".bird-sync-new")
                target.parent.mkdir(parents=True, exist_ok=True)
                write_new(tmp, staged.read_bytes(), staged.stat().st_mtime)
                os.replace(tmp, target)
            at = target.parent
            while at != self.data:
                sync_dir(at)
                at = at.parent
        self.journal.unlink(missing_ok=True)
        sync_dir(self.home)
        for name, *_ in note:
            (self.stage/name).unlink(missing_ok=True)

    def finish(self):
        """The first thing every run does: end a replacement a power cut left."""
        note = read_state(self.journal, [])
        if note:
            with open(self.run/"save-adopt.lock", "a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                if playing(self.run, self.own):
                    raise Busy
                self.settle(note)


# ---- one run ----
@dataclass
class Result:
    sent: list = field(default_factory=list)
    fetched: list = field(default_factory=list)
    asked: list = field(default_factory=list)       # waiting for the person
    failed: list = field(default_factory=list)      # (item, reason)
    left: list = field(default_factory=list)        # nothing to do, with the reason in .why
    same: int = 0
    note: str = ""              # one more thing to say


def agreed(home, item):
    """What this game's save was when both sides last had the same, or None."""
    return read_state(home/"agreed.json", {}).get("saves", {}).get(item.title + "|" + item.suffix)


class Sync:
    def __init__(self, card, store, home):
        self.card, self.store, self.home = card, store, home
        self.path = home/"agreed.json"
        # {"GBA/Game.gba|.srm": MD5}. It belongs to one server and one sign-in.
        record = read_state(self.path, {})
        self.base = record.get("saves", {}) if record.get("server") == store.identity else {}
        self.trusted = read_state(home/"cores.json", [])

    def agree(self, item, digest):
        key = item.title + "|" + item.suffix
        if self.base.get(key) == digest:
            return False
        self.base[key] = digest
        write_state(self.path, {"server": self.store.identity, "saves": self.base})
        return True

    def judge(self, item):
        if item.remote is None:
            item.action, item.why = REST, "not on the server"
            return item
        there = item.there
        base = self.base.get(item.title + "|" + item.suffix)
        other = bool(there) and not self.same_core(item)
        if there and there.rival:
            item.action, item.why = ASK, "both changed"
            return item
        item.action, item.why = decide(item.here, there and (there.digest or "?"), base, other)
        return item

    def same_core(self, item):
        """Written by birdOS's own core, or by one the person said yes to for
        this system, as long as the size matches the save here."""
        wrote = ios.canonical(item.there.core)
        if wrote == ios.canonical(item.core):
            return True
        return [item.system, wrote] in self.trusted and item.size in (-1, item.there.size)

    def plan(self, titles=None, note=lambda text: None):
        """Every game either side has a save for. One game after playing it."""
        self.card.finish()
        items = {}
        if titles is None:
            for item in self.card.saved():
                items[item.title, item.suffix] = item
        else:
            for title in titles:
                if title.split("/")[0] in self.card.routes:
                    for suffix in MAIN:
                        item = self.card.look(self.card.item(title, suffix))
                        if item.here:
                            items[title, suffix] = item
        note("compare")
        for item in self.store.attach(self.card, items, titles):
            yield self.judge(item)

    def fetch(self, item):
        data = self.store.get(item.there)
        digest = md5(data)
        ios.check(item.there.digest in (None, digest), "the save arrived damaged")
        clock = self.store.get_clock(item.there)
        self.card.replace(item, data, item.there.when, clock)
        self.agree(item, digest)
        self.store.have(item.there, digest)

    def send(self, item, over=False):
        """`over`: the person chose this save. Keep a copy of the other one."""
        if over and item.there:
            data = self.store.get(item.there)
            self.card.keep(item, item.suffix, data, item.there.when, "there")
        data, when = self.card.read(item)
        ios.check(data and md5(data) == item.here, "the save changed meanwhile")
        clock = self.card.read(item, ".rtc")
        self.store.put(item, data, when, clock[0], over)
        self.agree(item, item.here)

    def answer(self, item, mine):
        """The person looked at both. The other one is kept either way."""
        if mine:
            self.send(item, over=True)
        else:
            if item.why == "other core":
                self.trusted.append([item.system, ios.canonical(item.there.core)])
                write_state(self.home/"cores.json", self.trusted)
            self.fetch(item)

    def run(self, titles=None, note=lambda *a: None):
        result = Result()
        items = list(self.plan(titles, note))
        work = [i for i in items if i.action in (SEND, FETCH)]
        for item in items:
            if item.action == ASK:
                result.asked.append(item)
            elif item.action == SAME:
                result.same += 1
                if self.agree(item, item.here):
                    self.store.have(item.there, item.here)
            elif item.why:
                result.left.append(item)
        for n, item in enumerate(work, 1):
            note(item.action, n, len(work), item.name)
            try:
                if item.action == SEND:
                    self.send(item)
                    result.sent.append(item)
                else:
                    self.fetch(item)
                    result.fetched.append(item)
            except Moved:
                # Another device was quicker. Look again, once.
                self.store.refresh(item)
                if self.judge(self.card.look(item)).action == ASK:
                    result.asked.append(item)
                else:
                    result.failed.append((item, "it changed meanwhile, sync again"))
            except (ValueError, Busy) as error:
                result.failed.append((item, str(error) or "a game is open"))
        return result


class Moved(Exception):
    """The store has something newer than what was compared."""
