#!/usr/bin/env python3
"""Saves another system left on the card in the second slot (docs/SECOND_CARD.md#saves-from-another-system).

A game on that card that has no save here gets a copy of the one it had there. The library
index calls this with the card's games, before the menu lists them, and only while a card is
attached: no start of the handheld or of a game does anything for it. The old card is
only read. No save, state or note of this handheld is ever replaced, and what isn't
certain stays where it is and is named in Bird/library/other-saves.txt.
"""
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time

import import_os_saves as ios
from relocate import check, digest, profile

LEDGER = "Bird/state/other-saves.json"      # what was taken over, and each card as it was last seen
LIST = "Bird/library/other-saves.txt"
VERSION = 1                                 # raise it to have every card looked at again
ROUTES = Path("/flash/bird/run-content.sh")
SCOPE = "/usr/bin/bird-scope"
SUFFIXES = (*ios.BATTERY, ".sav", ".dsv")
FOOTER = b"|-DESMUME SAVE-|"                # ends DraStic's saves
FULL = (errno.ENOSPC, errno.EROFS)
PULLED = 2                                  # seconds in which the kernel lets go of a card that was pulled
LIMIT = 4 << 20                             # no battery save is larger

# Where systems keep saves, by the emulator's name and by the console's.
BY_CORE = ("MUOS/save/file", "MUOS/pickles/sram")
BY_SYSTEM = ("saves", "Saves", "batocera/saves", "saves_RA/Roms")
DS_PLACES = ("MUOS/save/drastic/backup", "MUOS/save/drastic-legacy/backup", "saves/nds/advanced_drastic/saves",
             "saves/nds/drastic/saves", "saves/nds")
NAMES = (("MUOS", "MUOS"), ("system/batocera.conf", "KNULLI"), ("system/knulli.conf", "KNULLI"),
         (".config/system", "ROCKNIX"), (".system", "MINUI"), ("saves_RA", "THE OLD SYSTEM"))
CONFIGS = ("system/batocera.conf", "system/knulli.conf", ".config/system/configs/system.cfg")


def folder(top, name):
    path = top/name
    return path if path.is_dir() and not path.is_symlink() else None


def cut(name):
    """Game.srm: ("Game", ".srm"). Game.gba.sav keeps the game's ending."""
    for suffix in SUFFIXES:
        if name.lower().endswith(suffix) and len(name) > len(suffix):
            return name[:-len(suffix)], suffix
    return None, None


class Save:
    def __init__(self, path, stem, suffix, core=None, system=None, sub=None, beside=None, called=""):
        self.path, self.stem, self.suffix = path, ios.nfc(stem).casefold(), suffix
        self.called = called.lower()        # the console's folder on that card, as its settings name it
        self.core, self.system, self.sub, self.beside, self.ours = core, system, sub, beside, False
        status = path.stat()
        self.size, self.facts = status.st_size, [str(path), status.st_size, status.st_mtime_ns]


def listed(places, seen, only=SUFFIXES):
    """Save files below each of the folders, each file once."""
    for top in places:
        for path in ios.walk(top):
            stem, suffix = cut(path.name)
            if stem and suffix in only:
                try:
                    status = path.stat()
                except OSError:             # this one is left; the next look sees another list of files
                    continue
                key = status.st_dev, status.st_ino
                # Two spellings of one folder on exFAT are one file.
                if key not in seen and 0 < status.st_size <= LIMIT:
                    seen.add(key)
                    yield path, stem, suffix


def collect(index, tops, roots):
    """Every save file on the card, with what its place says about it."""
    saves, seen = [], set()
    for top in map(Path, tops):
        for path, stem, suffix in listed(filter(None, (folder(top, name) for name in DS_PLACES)), seen, (".dsv",)):
            saves.append(Save(path, stem, suffix, system="NDS"))
        for name in BY_CORE:
            for core in sorted((folder(top, name) or Path("/nowhere")).glob("[!.]*")):
                for path, stem, suffix in listed([core] if core.is_dir() else [], seen):
                    saves.append(Save(path, stem, suffix, core=core.name))
        for name in BY_SYSTEM:
            for place in sorted((folder(top, name) or Path("/nowhere")).glob("[!.]*")):
                if not place.is_dir() or place.is_symlink():
                    continue
                system = index.system_for(place.name) or ios.SYSTEM_ALIASES.get(place.name.lower())
                core = None if system else place.name       # RetroArch can sort by either
                for path, stem, suffix in listed([place], seen):
                    sub = path.relative_to(place).parent.as_posix()
                    saves.append(Save(path, stem, suffix, core=core, system=system, sub=sub.removeprefix(".").casefold(),
                                      called=place.name))
    for root, directory, _label, place, only in roots:
        if root != "ROMS":
            continue
        place = Path(place)
        # Loose files are sorted by their ending, so only the top of the folder counts.
        try:
            found = listed([place], seen) if only is None else [
                (p, *cut(p.name)) for p in sorted(place.iterdir()) if p.is_file() and not p.name.startswith(".") and cut(p.name)[0]]
        except OSError:
            continue
        for path, stem, suffix in found:
            if only is not None and not 0 < path.stat().st_size <= LIMIT:
                continue
            # DraStic has a folder of its own, often in the games' folder.
            saves.append(Save(path, stem, suffix, system=directory, beside=None if suffix == ".dsv" else path.parent,
                              called=place.name))
    return saves


class Game:
    def __init__(self, directory, inside, path, rest):
        """inside: .sd2/sfc/Shelf/Zelda.sfc, how the menu has it. path: on the card."""
        self.directory, self.path = directory, Path(path)
        self.address = f"{directory}/{inside}"
        self.title = f"{directory}/{rest}"
        self.sub = os.path.dirname(rest).casefold()
        self.names = {ios.nfc(self.path.stem).casefold(), ios.nfc(self.path.name).casefold()}


def config(tops, unread):
    """The emulators the old system's own settings name, by console and by game."""
    systems, games = {}, {}
    for top in tops:
        for name in CONFIGS:
            try:
                more = ios.read_config(Path(top)/name)
            except OSError:                 # as with a card that has no settings
                unread()
                continue
            systems.update(more[0])
            games.update(more[1])
    return systems, games


class Finder:
    """index: the library index module. games: a list of (directory, inside, path, rest), known
    only after the card's games have been compared with the first card's."""

    def __init__(self, index, data, second, run=Path("/run/bird"), roms=Path("/storage/roms"), routes=ROUTES, scope=SCOPE):
        self.index, self.data, self.second, self.run = index, data, second, run
        self.roms, self.routes, self.scope = roms, routes, scope
        self.tops, self.roots = second["tops"], second["roots"]
        self.saves = collect(index, self.tops, self.roots)
        def taken(rows):
            return isinstance(rows, dict) and all(isinstance(row, list) and len(row) == 3 for row in rows.values())
        self.ledger, damaged = index.read_record(data/LEDGER, lambda note: isinstance(note, dict)
                                                 and isinstance(note.get("cards"), dict) and taken(note.get("taken")))
        self.ledger = self.ledger or {"cards": {}, "taken": {}}
        if damaged:                         # what is whole of it: a save deleted here must not come back
            self.ledger["taken"] = {dest: row for dest, row in index.whole_rows(damaged).items() if len(row) == 3}
        self.todo, self.said, self.copied, self.doubt, self.again = [], [], 0, False, False

    def look(self, names):
        """Is there anything new since this card was last seen? names: its games' folders."""
        facts = json.dumps([VERSION, sorted(s.facts for s in self.saves), names], sort_keys=True, ensure_ascii=False)
        self.mark = hashlib.sha256(facts.encode("utf-8", "surrogateescape")).hexdigest()
        return bool(self.saves) and self.ledger["cards"].get(self.second["id"]) != self.mark

    def system_name(self):
        found = {name for top in self.tops for path, name in NAMES if (Path(top)/path).exists()}
        return found.pop() if len(found) == 1 else "CARD 2"

    def left(self, save, why):
        self.said.append(f"left      {self.on_card(save.path)}  ({why})")

    def unread(self):
        """Something on the card could not be read, or didn't say what it should: it, or the whole
        card? Once the card is out, nothing may count as seen."""
        self.doubt = True
        check(self.index.card_there(self.second), "the second card was taken out")

    def on_card(self, path):
        top = next((t for t in self.tops if str(path).startswith(t + "/")), None)
        return os.path.relpath(path, top) if top else str(path)

    def plan(self, games):
        """Which saves could go to which game, by their names alone: no save is opened here."""
        routes = ios.read_routes(self.routes)
        usual = {place: ios.canonical(core) for place, (core, _owner) in routes.items()}
        systems, by_game = config(self.tops, self.unread)
        games = [Game(*game) for game in games]
        titles = {}
        for game in games:
            titles.setdefault(ios.nfc(game.title).casefold(), []).append(game)
        # The old system went by the file's name too, so all of one name in one folder had this save.
        by_name = {}
        for game in games:
            if len(titles[ios.nfc(game.title).casefold()]) > 1:
                continue            # one title, two files: whose the save would be, nobody can say
            for name in game.names:
                by_name.setdefault(name, []).append(game)
        wanted = {}
        for save in self.saves:
            core = save.core and ios.canonical(save.core)
            if save.suffix == ".dsv":
                consoles = {"NDS"}
            elif save.system:
                consoles = {save.system}
            else:
                consoles = {f for f, c in usual.items() if c == core} | set(ios.PLAYS.get(core, "").split())
            found = [g for g in by_name.get(save.stem, ()) if g.directory in consoles]
            if save.beside:
                found = [g for g in found if g.path.parent == save.beside]
            elif len({(g.directory, g.path.parent) for g in found}) > 1:
                found = [g for g in found if save.sub and g.sub == save.sub]
                if len({(g.directory, g.path.parent) for g in found}) != 1:
                    self.left(save, "more than one game has this name")
                    continue
            if not found:
                self.left(save, "no game on the card that it surely belongs to")
            for game in found:
                if game.directory == "NDS" and save.suffix != ".dsv":
                    self.left(save, "not a save of DraStic")
                    continue
                if game.directory != "NDS" and game.directory not in routes:
                    self.left(save, f"saves of {game.directory} games can't be taken over")
                    continue
                # By the folder's own name only: genesis and megadrive have settings of their own.
                said = core or by_game.get((save.called, ios.nfc(game.path.name))) or systems.get(save.called)
                suffix = ".srm" if save.suffix == ".sav" else save.suffix
                ours = said is not None and ios.canonical(said) == usual.get(game.directory) and save.suffix != ".sav"
                wanted.setdefault((game.address, suffix), (game, []))[1].append((save, said, ours))
        for (address, suffix), (game, saves) in sorted(wanted.items(), key=lambda item: (item[0][0], item[0][1] == ".rtc")):
            # A clock is worth nothing without its save.
            battery = wanted.get((address, ".srm"), (game, []))[1]
            if suffix == ".rtc" and not battery:
                continue
            stem = Path(game.title).stem
            dest = (f"ROMS/NDS/{stem}.dsv" if suffix == ".dsv" else
                    f"Saves/{routes[game.directory][1]}/{game.title}/{stem}{suffix}")
            self.todo.append((game, saves, suffix, dest, battery))

    def pick(self, game, saves, suffix):
        """The save to take and its sum, or None with the reasons said. This opens the files,
        so it is part of copy() and its time."""
        good = []
        for save, said, ours in saves:
            try:
                if suffix == ".dsv":
                    if self.drastic(save.path):
                        good.append((save.path, True))
                    else:
                        self.left(save, "not a save of DraStic")
                elif ours or ios.readable(game.directory, suffix, save.path, game.path):
                    good.append((save.path, ours))
                else:
                    self.left(save, f"written by {said}, not sure to work here" if said else "not sure which emulator wrote it")
                    self.unread()           # the game is read for this too
            except OSError:                 # only this one: the others go on
                self.unread()
                self.left(save, "can't be read")
        at = {save.path: save for save, _, _ in saves}
        try:
            take, others, sums = ios.which(good)
            blank = take and ios.blank(take[0])
            ios.safe(self.data, f"Saves/{game.title}")
        except (OSError, ValueError) as error:
            self.unread()
            for path, _ in good:
                self.left(at[path], "can't be read" if isinstance(error, OSError) else f"can't be taken over: {error}")
            return None
        for path in others:
            self.left(at[path], "two different saves of one game")
        return (at[take[0]], sums[take[0]]) if take and not blank else None

    @staticmethod
    def drastic(path):
        with path.open("rb") as file:
            file.seek(max(0, path.stat().st_size - len(FOOTER)))
            return file.read() == FOOTER

    def has_progress(self, game, dest):
        """A save state counts as one too, and so does any emulator's."""
        if dest.startswith("ROMS/NDS/"):
            stem = Path(dest).stem
            slot = re.compile(re.escape(stem) + r"(_[0-9]+)?\.dss", re.I)
            with os.scandir(self.data/"ROMS/NDS") as entries:
                if any(e.name.casefold() == Path(dest).name.casefold() for e in entries):
                    return True
            slots = self.data/"ROMS/savestates/nds"
            return slots.is_dir() and any(slot.fullmatch(name) for name in os.listdir(slots))
        return any(True for owner in (self.data/"States").glob("[!.]*") for _ in self.files(owner/game.title))

    @staticmethod
    def files(top):
        return (path for path in top.rglob("*") if path.is_file()) if top.is_dir() else ()

    def copy(self, wait, until=None):
        """Until the time is over or nothing is left. True: nothing is left."""
        while True:
            try:
                return self.copy_all(wait, until)
            except OSError as error:
                if not self.todo or error.errno in FULL:
                    raise
                self.not_here(error)

    def not_here(self, error):
        """This card can't take or show the save of one game. The others go on, and the next look tries again."""
        self.unread()                       # or is the other card out?
        _, saves, *_ = self.todo.pop(0)
        for save, _, _ in saves:
            self.left(save, f"this card: {getattr(error, 'strerror', None) or error}")
        self.again = True

    def copy_all(self, wait, until):
        profile(self.data)
        report = ios.Report()
        while self.todo:
            if until is not None and time.monotonic() >= until:
                return False
            wait()
            game, saves, suffix, dest, battery = self.todo[0]
            where = self.on_card(saves[0][0].path)
            clock = dest.endswith(".rtc")
            # The last game is still being saved: the menu's list doesn't wait for that.
            if until is not None and ((self.run/"content-runner-closing.state").exists()
                                      or any(self.run.glob("unsaved-*/job"))):
                return False
            here = self.there(dest)
            if dest in self.ledger["taken"]:
                when = self.ledger["taken"][dest][2]
                self.said.append(f"copied    {where} -> {dest}  ({when})" if here else
                                 f"left      {where}  (copied {when}, and deleted here since)")
                self.todo.pop(0)
                continue
            if here and self.has_same(game, saves, suffix, dest):
                # A cut came between this copy and its note.
                self.taken(dest, digest(self.data/dest), where)
                self.said.append(f"copied    {where} -> {dest}")
                self.todo.pop(0)
                continue
            if here or self.has_progress(game, dest):
                for save, _, _ in saves:
                    self.left(save, "this game has a save here")
                self.todo.pop(0)
                continue
            picked = self.pick(game, saves, suffix)
            if picked is None:
                self.todo.pop(0)
                continue
            save, sha = picked
            where = self.on_card(save.path)
            code = subprocess.run([self.scope, "claim", str(self.roms/game.address)], stdin=subprocess.DEVNULL).returncode
            if code:
                self.unread()
                self.said.append(f"left      {where}  (" + ("another game here has this name" if code == 3
                                                             else "the game can't be read") + ")")
                self.todo.pop(0)
                continue
            with ios.saves_still(self.run):
                # A game that began meanwhile has its saves to itself.
                if any(self.run.glob("content-runner-*.state")):
                    continue
                # Its state can have reached the card while this waited.
                if self.has_progress(game, dest):
                    self.said.append(f"left      {where}  (this game has a save here)")
                    self.todo.pop(0)
                    continue
                # A clock belongs to the save it came with, whether that was copied just now or
                # before a cut. Once the game has gone on here, it has a clock of its own.
                if clock and not self.has_same(game, battery, ".srm", dest.removesuffix(suffix) + ".srm"):
                    self.left(save, "its save isn't the one here")
                    self.todo.pop(0)
                    continue
                check(shutil.disk_usage(self.data).free > save.size + (8 << 20), "the first card is full")
                try:
                    done = ios.apply_one(self.data, save.path, sha, dest, report, lambda: None)
                except (OSError, ValueError) as error:
                    if self.same(save.path, sha):
                        if getattr(error, "errno", None) in FULL:
                            raise           # it is the first card's fault, and the others' too
                        self.not_here(error)
                        continue
                    self.unread()
                    self.said.append(f"left      {where}  (can't be read)")
                    self.todo.pop(0)
                    continue
            self.todo.pop(0)
            if done:
                self.copied += not clock
                self.taken(dest, sha, where)
                self.said.append(f"copied    {where} -> {dest}")
            else:
                self.said.append(f"left      {where}  (this game has a save here)")
        if self.doubt:
            if until is not None:
                return False                # the menu's list doesn't wait for this
            time.sleep(PULLED)
        check(self.index.card_there(self.second), "the second card was taken out")
        return True

    def taken(self, dest, sha, where):
        self.ledger["taken"][dest] = [sha.hex(), where, time.strftime("%Y-%m-%d")]

    def has_same(self, game, saves, suffix, dest):
        """Is the save here the one that would be taken from the card?"""
        target, n = self.data/dest, len(self.said)
        if not target.is_file() or target.is_symlink() or target.stat().st_size not in {save.size for save, _, _ in saves}:
            return False
        picked = self.pick(game, saves, suffix)
        del self.said[n:]
        return picked is not None and self.same(target, picked[1])

    @staticmethod
    def same(path, sha):
        try:
            return digest(path) == sha
        except OSError:
            return False

    def there(self, dest):
        target = self.data/dest
        if os.path.lexists(target) and not ios.blank(target):
            return True
        return dest.startswith("Saves/") and ios.existing(self.data, dest, b"") is not None

    def note(self, write, done=True):
        """Keep what was taken over, so that a save deleted here on purpose never comes back.
        done: this card needs no further look until something on it changes."""
        if done and not self.again:
            self.ledger["cards"][self.second["id"]] = self.mark
            while len(self.ledger["cards"]) > 16:
                self.ledger["cards"].pop(next(iter(self.ledger["cards"])))
        try:
            ledger = json.dumps(self.ledger, ensure_ascii=False).encode("utf-8", "surrogateescape")
        except UnicodeEncodeError:  # a damaged list can name half a character: write it as \u
            ledger = json.dumps(self.ledger).encode("ascii")
        write(self.data/LEDGER, ledger)
        text = [f"Saves on the card in the second slot ({self.system_name()}). It is only read.", "", *self.said]
        text = "\n".join(text) + "\n"
        try:
            text = text.encode("utf-8", "surrogateescape")
        except UnicodeEncodeError:  # as above, such as the date of an earlier copy
            text = text.encode("utf-8", "replace")
        write(self.data/LIST, text)
