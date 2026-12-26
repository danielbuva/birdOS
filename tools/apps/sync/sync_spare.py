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
import secrets
import shutil
import subprocess

import import_os_saves as ios
from sync_engine import REST, SEND, ASK, Sync, earlier, md5, read_state, sync_dir, write_new
from sync_things import Mirror

TF2 = "4022000.mmc"             # the second slot, always at this address
MOUNTS = Path("/run/bird/backup")
ROOM = 32 << 20                 # stays free on the card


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
        self.id = read_state(self.root/"backup.json", {}).get("id")
        if person and person.folder:
            self.top = self.root/"players"/person.key
        super().__init__(self.top/"saves", self.id)
        self.identity = f"spare|{self.id}"
        # {"GBA/Game.srm": [MD5 of what birdOS wrote, the ones it went on from]}. Anyone can write to the card.
        self.sums = {k: [d for d in (v if isinstance(v, list) else [v]) if isinstance(d, str)]
                     for k, v in read_state(self.top/"sums.json", {}).items()}
        self.changed = False

    def begin(self):
        """A card that was never used for this gets its folder."""
        if not self.id:
            self.id = secrets.token_hex(8)
            self.identity = f"spare|{self.id}"
            write_on_card(self.root/"backup.json", json.dumps({"id": self.id}).encode(), None)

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
            write_on_card(self.top/"sums.json", json.dumps(self.sums, ensure_ascii=False).encode(), None)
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
    """{"mgba_p2_s2/GBA/Game.gba/Game.state": (size, date)}"""
    out = {}
    owners = [p for p in sorted(top.iterdir()) if p.is_dir() and p.name[0] != "."] if top.is_dir() else []
    for owner in owners:
        for place in [owner] if only is None else [owner/title for title in only]:
            for path in ios.walk(place) if place.is_dir() else ():
                if not any(part[0] == "." for part in path.relative_to(top).parts):
                    info = path.stat()
                    out[path.relative_to(top).as_posix()] = info.st_size, info.st_mtime
    return out


def stale(mine, theirs):
    """Those the other side lacks or has another version of. States of one game are often equally long, so
    the date decides: exFAT keeps hundredths of a second, FAT rounds down to two seconds."""
    return [n for n, (size, when) in mine.items()
            if n not in theirs or theirs[n][0] != size or
            abs(theirs[n][1] - when) > .02 and theirs[n][1] != when//2*2]


def state_places(top, person=None):
    """Where one person's are: on birdOS's card, and in full on this one."""
    folder = person.folder if person else ""
    return (f"{folder}/States" if folder else "States"), Spare(top, person).top/"states"


def back_up_states(data, top, note, only=None, person=None):
    """(copied, left out because the card is full)"""
    here, there = state_places(top, person)
    here = data/here
    mine = states(here, only)
    todo, done = stale(mine, states(there, only)), 0
    for n, name in enumerate(todo):
        note("Copying save states", n, len(todo))
        if shutil.disk_usage(top).free < mine[name][0] + ROOM:
            return done, len(todo) - n
        source = here/name
        content = source.read_bytes()
        if source.stat().st_mtime != mine[name][1]:
            continue                        # being written, next time
        write_on_card(there/name, content, mine[name][1])
        done += 1
    return done, 0


def missing_states(data, top, person=None):
    here, there = state_places(top, person)
    mine = {n.casefold() for n in states(data/here)}
    return [n for n in states(there) if n.casefold() not in mine]


def bring_states(data, top, names, note, person=None):
    """Only those that aren't here. Never replaces one."""
    done, (here, there) = 0, state_places(top, person)
    for n, name in enumerate(names):
        note("Bringing back save states", n, len(names))
        source, target = there/name, ios.safe(data, f"{here}/{name}")
        if not os.path.lexists(target):
            if shutil.disk_usage(data).free < source.stat().st_size + ROOM:
                raise OSError(errno.ENOSPC, "full")
            write_on_card(target, source.read_bytes(), source.stat().st_mtime)
            done += 1
    return done
