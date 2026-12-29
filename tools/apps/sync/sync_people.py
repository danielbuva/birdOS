#!/usr/bin/env python3
"""The people who share this handheld (docs/PLAYERS.md), for a copy of each
one's saves.

A number says who somebody is on one card only: player 2 here can be somebody
else on another handheld, and every guest is called "guest". So each folder
gets a key of its own, and a copy goes by that. A guest's key goes with the
guest's saves, so the next one never gets the last one's back.
"""
from dataclasses import dataclass
import errno
import json
from pathlib import Path
import re
import secrets
import unicodedata

from sync_engine import ONE_FILE, read_cache

PLACE = "Bird/players"
PRIVATE = Path("/storage/.config/bird-players")
ID = re.compile(r"[a-z0-9]{1,16}")
KEY = re.compile(r"[0-9a-f]{16}")
FIRST, GUEST = "1", "guest"
MOST = 7                        # as in tools/system/bird-players.c, which also writes the names
NAME = 16


@dataclass(frozen=True)
class Person:
    id: str
    name: str
    kind: str = "player"        # player, kid, guest or removed
    key: str = ""

    @property
    def folder(self):
        """Theirs on the card. The first person's files are in the usual places."""
        return "" if self.id == FIRST else f"{PLACE}/{self.id}"


def clean(name):
    """A name that came from another card, as the screen would have taken it."""
    return "".join(c for c in str(name) if unicodedata.category(c)[0] != "C")[:NAME].strip()


def written(data):
    """The names file, or nothing without one. OSError if it can't be read: nobody may write it anew then."""
    try:
        return (data/PLACE/"names").read_bytes()
    except FileNotFoundError:
        return b""


def names(data, text=None):
    """{id: (name, kind)} as the Players screen wrote them. Without `text`, only to show: names that can't be
    read are none."""
    out = {}
    try:
        lines = (written(data) if text is None else text).decode(errors="replace").splitlines()
    except OSError:
        lines = []
    for line in lines:
        ident, name, kind, *_ = line.split("\t") + ["", ""]
        if ID.fullmatch(ident) and name and ident not in out:
            out[ident] = name, kind if kind in ("kid", "guest", "removed") else "player"
    return out


def people(data, write):
    """Everyone with a folder, also those taken off the list. [None] for a
    handheld that one person uses. `write(path, bytes, date)` puts a file on the card."""
    top, known, out = data/PLACE, names(data), []
    found = [p.name for p in top.iterdir() if ID.fullmatch(p.name) and p.is_dir() and not p.is_symlink()
             and (p.name == GUEST or p.name.isdigit()) and p.name != FIRST] if top.is_dir() else []
    for ident in sorted(found, key=lambda i: (i == GUEST, len(i), i)):
        name, kind = known.get(ident, ("GUEST", "guest") if ident == GUEST else (f"PLAYER {ident}", "player"))
        # A key that can't be read ends this: with a new one the copy of their saves would be nobody's.
        try:
            data_ = (top/ident/"key").read_bytes()
        except FileNotFoundError:
            data_ = b""
        key = data_.decode(errors="replace").strip()
        if not KEY.fullmatch(key):
            if data_ and not (top/ident/"key.damaged").exists():
                write(top/ident/"key.damaged", data_, None)
            key = secrets.token_hex(8)
            write(top/ident/"key", f"{key}\n".encode(), None)
        out.append(Person(ident, name, kind, key))
    return [Person(FIRST, known.get(FIRST, ("PLAYER 1", ""))[0]), *out] if out else [None]


# ---- on the second card: birdOS/players/KEY/ ----
def note_person(top, person, write):
    """Who a folder there belongs to."""
    about, path = {"name": person.name, "kind": person.kind}, top/person.key/"player.json"
    if read_cache(path, {}) != about:
        try:
            write(path, json.dumps(about, ensure_ascii=False).encode("utf-8", "surrogateescape"), None)
        except OSError as error:            # the saves don't need it
            if error.errno == errno.EIO or error.errno not in ONE_FILE:
                raise


def strangers(top, here):
    """[(Person without a number, date)] with a copy there and no folder here."""
    known, out = {p.key for p in here if p}, []
    for path in sorted(top.iterdir()) if top.is_dir() else ():
        if KEY.fullmatch(path.name) and path.name not in known and path.is_dir():
            about = read_cache(path/"player.json", {})
            kind = about.get("kind")
            when = max((p.stat().st_mtime for p in (path/"sums.json", path/"player.json") if p.exists()), default=0)
            out.append((Person("", clean(about.get("name", "")) or "PLAYER", kind if kind in ("kid", "guest") else "player",
                               path.name), when))
    return sorted(out, key=lambda s: -s[1])


def room_for(data, person):
    """Why this person can't come back here, or None."""
    if person.kind == "guest":
        return "The guest on this handheld has saves too. Choose GUEST and START FRESH in Settings > Profiles first." \
            if (data/PLACE/GUEST).exists() else None
    # Those without a name count: the Players screen lists them by their number.
    try:
        known, top = names(data, written(data)), data/PLACE
    except OSError:
        return "The names of the profiles here can't be read, so nobody can be added."
    listed = {i for i, (_, kind) in known.items() if kind in ("player", "kid")} | {FIRST} | \
        {p.name for p in top.iterdir() if p.name.isdigit() and p.name not in known} if top.is_dir() else {FIRST}
    return None if len(listed) < MOST else "Seven profiles are here already. Remove one in Settings > Profiles first."


def bring(data, person, write):
    """A place for somebody from another card, under a number nobody had here."""
    text = written(data)
    known, taken = names(data, text), [1]
    for top in (data/PLACE, PRIVATE):
        taken += [int(p.name) for p in top.iterdir() if p.name.isdigit()] if top.is_dir() else []
    taken += [int(i) for i in known if i.isdigit()]
    ident = GUEST if person.kind == "guest" else str(max(taken) + 1)
    # Every line that is there stays as it is, whoever wrote it.
    lines = [line for line in text.split(b"\n") if line and line.split(b"\t")[0] != ident.encode()]
    if FIRST not in known:
        lines.insert(0, f"{FIRST}\tPLAYER 1\tplayer".encode())
    lines.append("\t".join((ident, person.name, person.kind)).encode())
    # The key first: with a cut here they come back as themselves, only without a name.
    write(data/PLACE/ident/"key", f"{person.key}\n".encode(), None)
    write(data/PLACE/"names", b"".join(line + b"\n" for line in lines), None)
    return Person(ident, person.name, person.kind, person.key)
