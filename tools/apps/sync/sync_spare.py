#!/usr/bin/env python3
"""A second SD card as a store: plain save files in birdOS/saves/GBA/Game.srm,
and copies of the save states in birdOS/states.

Unlike a server, a card can be pulled out in the middle of a write and wears
out. So every file is read back from the card, birdOS/sums.json says what each
save should be, and a save that is neither that nor what both sides had last
is asked about and never taken over by itself.
"""
import errno
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import subprocess

import import_os_saves as ios
from sync_engine import ASK, ONE_FILE, REST, SEND, Sync, earlier, md5, read_state, sync_dir, write_new
from sync_things import Mirror

TF2 = "4022000.mmc"             # the second slot, always at this address
MOUNTS = Path("/run/bird/backup")
ROOM = 32 << 20                 # stays free on the card
ID = re.compile(r"[0-9a-f]{16}")


# ---- the card in the second slot ----
def partitions(block=Path("/sys/class/block")):
    """Its partitions, or the whole card when it has no table."""
    disks = [d for d in sorted(block.glob("mmcblk*")) if TF2 in d.resolve().parts]
    parts = [d for d in disks if (d/"partition").exists()]
    return ["/dev/" + d.name for d in parts or [d for d in disks if "p" not in d.name[6:] and "boot" not in d.name]]


def quiet(*command):
    return subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0


def alone():
    """Mounts only this app sees. However it ends, the card is free again."""
    os.unshare(os.CLONE_NEWNS)
    quiet("mount", "--make-rprivate", "/")


def mount(device, target):
    """Read-only: what is on a card is looked at before anything is written."""
    target.mkdir(parents=True, exist_ok=True)
    options = "ro,nodev,nosuid,noexec,noatime"
    return quiet("mount", "-t", "exfat", "-o", options, device, str(target)) or \
        quiet("mount", "-t", "vfat", "-o", options + ",utf8=1,tz=UTC", device, str(target))


def writable(target):
    return quiet("mount", "-o", "remount,rw", str(target))


def unmount(target):
    # The menu may show games of this card (docs/SECOND_CARD.md) and keep it
    # attached. Nothing may be left to write when it is pulled.
    quiet("mount", "-o", "remount,ro", str(target))
    return quiet("umount", str(target)) or quiet("umount", "-l", str(target))


def write_on_card(path, data, when):
    """Whole and read back, or an error. The old file stays until then."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(".bird-" + md5(path.name.encode())[:12])
    try:
        write_new(tmp, data, when)
        with open(tmp, "rb") as file:
            # Ask the card, not the memory the bytes just came from.
            os.posix_fadvise(file.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
            if file.read() != data:
                raise OSError(errno.EIO, "read back wrong")
        os.replace(tmp, path)
        sync_dir(path.parent)
    except OSError:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


class Spare(Mirror):
    """birdOS's folder on the card. Another player's part is in players/KEY."""

    def __init__(self, top, person=None):
        self.root = self.top = Path(top)/"birdOS"
        self.damaged = {}               # {path: what it held}: kept beside the new one, once this may write
        # This names a folder on the handheld. Even well-formed JSON can have a cut ID.
        record = read_state(self.root/"backup.json", {}, self.damaged.__setitem__,
                            good=lambda r: isinstance(r.get("id"), str) and ID.fullmatch(r["id"]))
        self.id = record.get("id")
        if person and person.folder:
            self.top = self.root/"players"/person.key
        super().__init__(self.top/"saves", self.id)
        self.identity = f"spare|{self.id}"
        # {"GBA/Game.srm": [MD5 of what birdOS wrote, the ones it went on from]}. Anyone can write to the card.
        self.sums = {k: [d for d in (v if isinstance(v, list) else [v]) if isinstance(d, str)]
                     for k, v in read_state(self.top/"sums.json", {}, self.damaged.__setitem__).items()}
        self.changed = False

    def begin(self):
        """A card that was never used for this gets its folder."""
        if not self.id:
            ident = secrets.token_hex(8)
            self.replace("backup.json", {"id": ident})
            self.id = ident
            self.identity = f"spare|{self.id}"

    def replace(self, name, value):
        """A list of birdOS's own on the card."""
        path = self.top/name if name != "backup.json" else self.root/name
        aside = path.with_name(name + ".damaged")
        if data := self.damaged.get(path):
            try:
                aside.lstat()
            except FileNotFoundError:
                write_on_card(aside, data, None)
        write_on_card(path, json.dumps(value, ensure_ascii=False).encode("utf-8", "surrogatepass"), None)
        self.damaged.pop(path, None)

    def key(self, item):
        return f"{item.system}/{item.name}{item.suffix}"

    def refresh(self, item):
        super().refresh(item)
        if item.there and item.there.size == 0:
            item.there = None               # a cut on a card without a journal

    def write(self, path, data, when):
        write_on_card(path, data, when)

    def know(self, item, digest):
        wrote, *before = self.sums.get(self.key(item)) or [None]
        if wrote != digest:
            self.sums[self.key(item)] = [digest, *earlier(digest, wrote, before)]
            self.changed = True

    def put(self, item, data, when, clock, over):
        super().put(item, data, when, clock, over)
        self.know(item, item.here)

    def close(self):
        if self.changed:
            self.replace("sums.json", self.sums)
            self.changed = False


class Backup(Sync):
    """The same rules, with a card that may lose or damage files."""

    def judge(self, item):
        super().judge(item)
        if item.action == REST and item.why == "removed there":
            item.action, item.why = SEND, ""        # a backup is there to be complete
        elif item.there and (item.here or self.store.key(item) in self.store.sums) and item.there.digest not in (
                item.here, self.base.get(item.title + "|" + item.suffix), *self.store.sums.get(self.store.key(item), ())[:1]):
            item.action, item.why = ASK, "both changed"
        return item

    def older(self, item):
        """A card can be put back from a computer, or copied to another one and played on there. So its
        save counts as progress only if the card says that the one here was on it before."""
        return bool(item.here) and item.here[:12] not in self.store.sums.get(self.store.key(item), ())[1:]

    def send(self, item, over=False):
        """What the card had is kept here, so one bad save can't become the only one."""
        super().send(item, over=True)
        self.card.prune(item)

    def agree(self, item, both):
        self.store.know(item, both)
        return super().agree(item, both)


# ---- save states: copies, with nothing to decide ----
def states(top, only=None):
    """A complete list of regular files, or an error before either copy can change."""
    out = {}

    # is_file(), is_dir() and the importer's walk can skip a failed lookup.
    # An omitted entry here would invite a write over the other card's copy.
    def entries(folder):
        for path in sorted(folder.iterdir()):
            if not path.name.startswith("."):
                yield path, path.lstat()

    def collect(folder):
        pending = [folder]
        while pending:
            below = []
            for path, info in entries(pending.pop()):
                if stat.S_ISREG(info.st_mode):
                    out[path.relative_to(top).as_posix()] = info.st_size, info.st_mtime
                elif stat.S_ISDIR(info.st_mode):
                    below.append(path)
            pending.extend(reversed(below))

    try:
        top.stat()
    except FileNotFoundError:
        return out
    for owner, info in entries(top):
        if not stat.S_ISDIR(info.st_mode):
            continue
        if only is None:
            collect(owner)
            continue
        for title in only:
            place = owner/title
            try:
                info = place.lstat()
            except FileNotFoundError:
                continue
            if stat.S_ISDIR(info.st_mode):
                collect(place)
    return out


def stale(mine, theirs, here, there, bad):
    """An unchanged state must match in full, even when the clock repeats."""
    def reader(path, flags):
        return os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK)

    def same(name, size):
        with open(here/name, "rb", opener=reader) as first, open(there/name, "rb", opener=reader) as second:
            for f in (first, second):
                st = os.fstat(f.fileno())
                if not stat.S_ISREG(st.st_mode) or st.st_size != size:
                    raise OSError("state changed during backup")
            while size:
                count = min(65536, size)
                a, b = first.read(count), second.read(count)
                if len(a) != count or len(b) != count:
                    raise OSError("short state read")
                if a != b:
                    return False
                size -= count
            return True

    todo = []
    for name, (size, when) in mine.items():
        # FAT keeps even seconds, exFAT hundredths. Different metadata
        # already calls for a copy, so only compare bytes on a possible tie.
        other = theirs.get(name)
        if other and other[0] == size and (abs(other[1] - when) <= .02 or other[1] == when//2*2):
            try:
                if same(name, size):
                    continue
            except OSError:
                if bad is None:
                    raise
                bad.append(name)
                continue
        todo.append(name)
    return todo


def state_places(top, person=None):
    """Where one person's are: on birdOS's card, and in full on this one."""
    folder = person.folder if person else ""
    return (f"{folder}/States" if folder else "States"), Spare(top, person).top/"states"


def back_up_states(data, top, note, only=None, person=None, bad=None):
    """(copied, left out because the card is full). Names that can't be read go into `bad`."""
    here, there = state_places(top, person)
    here = data/here
    mine = states(here, only)
    todo, done = stale(mine, states(there, only), here, there, bad), 0
    for n, name in enumerate(todo):
        note("Copying save states", n, len(todo))
        if shutil.disk_usage(top).free < mine[name][0] + ROOM:
            return done, len(todo) - n
        source = here/name
        try:
            content = source.read_bytes()
            if source.stat().st_mtime != mine[name][1]:
                continue                    # being written, next time
        except OSError:                     # the others are copied all the same
            if bad is not None:
                bad.append(name)
            continue
        try:
            write_on_card(there/name, content, mine[name][1])
        except OSError as error:            # a folder has its name there, say
            if error.errno == errno.EIO or error.errno not in ONE_FILE:
                raise
            if bad is not None:
                bad.append(name)
            continue
        done += 1
    return done, 0


def missing_states(data, top, person=None):
    here, there = state_places(top, person)
    mine = {n.casefold() for n in states(data/here)}
    return [n for n in states(there) if n.casefold() not in mine]


def bring_states(data, top, names, note, person=None, bad=None):
    """Only those that aren't here. Never replaces one. Names that can't be read go into `bad`."""
    done, (here, there) = 0, state_places(top, person)
    for n, name in enumerate(names):
        note("Bringing back save states", n, len(names))
        source, target = there/name, ios.safe(data, f"{here}/{name}")
        try:
            target.lstat()
        except FileNotFoundError:
            try:
                info = source.stat()
                if shutil.disk_usage(data).free < info.st_size + ROOM:
                    raise OSError(errno.ENOSPC, "full")
                content = source.read_bytes()
            except OSError as error:
                if error.errno not in ONE_FILE:
                    raise
                if bad is not None:
                    bad.append(name)
                continue
            write_on_card(target, content, info.st_mtime)
            done += 1
    return done
