#!/usr/bin/env python3
"""The saves of a device that runs another system, in the places and under the
names its own emulators use. docs/SYNC.md#other-systems has the table and sources.

A person shares that device's folder of saves with this handheld. Syncthing keeps
a copy of the save files in it, and this module says which of ours each one is,
where a new one belongs, and whether the emulator on the other side can read it.
What isn't certain is listed and never copied. sync_engine.py still decides.
"""
from collections import Counter
from dataclasses import dataclass, field, replace
from pathlib import Path
import re

import import_os_saves as ios
from sync_engine import CD_FOLDER, FOOTER, MAIN, OTHERS, There, blank, read_state, write_state
from sync_things import RIVAL, Mirror

CORE, CONSOLE, BOTH, MINUI, FLAT = "core", "console", "both", "minui", "flat"
BATTERY = (*MAIN, ".sav", ".dsv")       # what is looked at. A clock (.rtc) only beside its save
LIMIT = 4 << 20                         # no such save is larger
# Nothing else of a shared folder comes to this handheld, however much is in it.
IGNORE = ["(?d).bird*", *(f"!(?i)*{suffix}" for suffix in (*ios.BATTERY, ".sav", ".dsv")), "*"]

# RetroArch names a folder after what the core calls itself (retro_get_system_info).
CORE_FOLDERS = {
    "beetle_ngp": "Beetle NeoPop", "beetle_pce_fast": "Beetle PCE Fast", "beetle_supergrafx": "Beetle SuperGrafx",
    "beetle_vb": "Beetle VB", "beetle_wswan": "Beetle WonderSwan", "gambatte": "Gambatte", "gearsystem": "Gearsystem",
    "genesis_plus_gx": "Genesis Plus GX", "handy": "Handy", "mgba": "mGBA", "mupen64plus_next": "Mupen64Plus-Next",
    "nestopia": "Nestopia", "pcsx_rearmed": "PCSX-ReARMed", "picodrive": "PicoDrive", "pokemini": "PokeMini", "snes9x": "Snes9x",
}
# The console folders of Batocera and Knulli, where a device has none for a console yet.
CONSOLES = {
    "32X": "sega32x", "FC": "nes", "GB": "gb", "GBA": "gba", "GBC": "gbc", "GG": "gamegear", "LYNX": "lynx", "MD": "megadrive",
    "MS": "mastersystem", "N64": "n64", "NGP": "ngp", "PCE": "pcengine", "PCECD": "pcenginecd", "POKEMINI": "pokemini",
    "PS": "psx", "SG1000": "sg1000", "SGB": "sgb", "SNES": "snes", "SUPERGRAFX": "supergrafx", "VB": "virtualboy", "WS": "wswan",
}
# MinUI's, the tag in "Game Boy (GB)".
TAGS = {"FC": "FC", "GB": "GB", "GBA": "GBA", "GBC": "GBC", "GG": "GG", "MD": "MD", "MS": "SMS", "PCE": "PCE", "POKEMINI": "PKM",
        "PS": "PS", "SGB": "SGB", "SNES": "SFC", "VB": "VB"}
BY_ENDING = {(CONSOLE, ".fds"): "fds", (CONSOLE, ".ngc"): "ngpc", (CONSOLE, ".wsc"): "wswanc"}
# One handheld's Game Boy Color game can lie in the other's Game Boy folder.
KIN = {"GB": ("GBC",), "GBC": ("GB",)}
# Every emulator of these reads a whole save (ios.readable) as it is. For a Mega Drive,
# Master System or Game Gear each writes another length (docs/SAVE_CARRY.md), so those
# only go between two of the same emulator.
FOR_ALL = {"GB", "GBC", "SGB", "GBA", "SNES", "FC", "PS", "N64", "PCE", "PCECD", "NGP", "WS", "VB", "POKEMINI", "32X"}
# Where a folder of saves lies below what somebody shared.
TOPS = ("", "file", "save/file", "MUOS/save/file", "saves", "CurrentProfile/saves", "Saves/CurrentProfile/saves", "Saves",
        "RetroArch/saves", "roms")
KNOWN = {ios.canonical(core) for core in (*CORE_FOLDERS, *ios.PLAYS)}


@dataclass
class Layout:
    kind: str
    top: str = ""

    def __str__(self):
        return f"{self.kind}:{self.top}"


@dataclass
class File:
    """A save there, and what its place and name say about it."""
    path: Path
    rel: str
    stem: str
    kind: str                   # .srm, also for a .sav
    core: str = ""              # the emulator, if a folder names it
    console: str = ""           # our folder for the console, if one names that


@dataclass
class Spot:
    """Where one save of ours is or would be there."""
    key: str
    path: Path
    ours: bool                  # the same emulator reads it there
    seen: dict = field(default_factory=dict)        # {place: MD5} of the game's saves there


def console(index, name):
    return index.system_for(name) or ios.SYSTEM_ALIASES.get(name.lower())


def is_core(name):
    return ios.canonical(name) in KNOWN


def with_ending(index, name):
    """Game.gba: MinUI keeps the game's ending before its own."""
    return Path(name).suffix.lower() in {e for s in index.CATALOG.SYSTEMS for e in s.extensions}


def read_place(index, rel):
    """(core folder's depth, console folder's depth), counted from 1, 0 for none."""
    parts, core, system = rel.split("/")[:-1], 0, 0
    for n, name in enumerate(parts, 1):
        if is_core(name):
            core = n
        if console(index, name) in CONSOLES or console(index, name) == "NDS":
            system = n
    return core, system


def recognize(index, files, tree=(), games=()):
    """The Layout that the saves there show, or None when they don't.
    `tree`: every folder there. `games`: every other file."""
    seen = Counter()
    for rel in files:
        if rel.lower().endswith((".dsv", ".rtc")):
            continue
        core, system = read_place(index, rel)
        top = rel.split("/")[:-1]
        if core and core == system:
            continue                    # PokeMini is both
        if rel.lower().endswith(".sav") and system and not core and with_ending(index, rel[:-4]):
            seen[MINUI, "/".join(top[:system - 1])] += 1
        elif core and system and system < core:
            seen[BOTH, "/".join(top[:system - 1])] += 1
        elif core:
            seen[CORE, "/".join(top[:core - 1])] += 1
        elif system:
            seen[CONSOLE, "/".join(top[:system - 1])] += 1
        else:
            seen[FLAT, "/".join(top)] += 1
    flat = {place: n for place, n in seen.items() if place[0] == FLAT}
    if len(flat) < len(seen):
        for place in flat:
            del seen[place]             # a stray file beside sorted ones
    if seen:
        (first, n), *rest = seen.most_common(2)
        # Two ways side by side say nothing about which one the emulators there use.
        return Layout(*first) if not rest or rest[0][1]*4 <= n else None
    for name in tree:
        if is_core(name.rpartition("/")[2]) and not console(index, name.rpartition("/")[2]) and not any(is_core(p) for p in name.split("/")[:-1]):
            seen[CORE, name.rpartition("/")[0]] += 1
    for rel in games:
        _, system = read_place(index, rel)
        if system:
            seen[CONSOLE, "/".join(rel.split("/")[:system - 1])] += 1
    kinds = {kind for kind, _ in seen}
    return Layout(*seen.most_common(1)[0][0]) if len(kinds) == 1 else None


def chosen(kind, tree):
    """The Layout for what the person said, in the folder that looks like it."""
    have = {name.casefold(): name for name in tree}
    if kind != FLAT:
        for top in reversed(TOPS):
            if top and top.casefold() in have:
                return Layout(kind, have[top.casefold()])
    return Layout(kind)


class Theirs(Mirror):
    """A folder of saves laid out by another system, as a store."""

    def __init__(self, files, me, folder, layout, device, home, tree=(), games=()):
        super().__init__(files, me)
        self.layout, self.device, self.home = layout, device, home
        # Another layout means other files: nothing of what was agreed counts.
        self.identity = f"syncthing|{me}|{folder}|{layout}"
        self.tree, self.games = list(tree), list(games)
        self.record = home/"places.json"
        record = read_state(self.record, {})
        # Another layout means other files here too.
        self.places = record.get("places", {}) if record.get("layout") == str(layout) else {}
        self.left = record.get("left", [])

    # -- what is there
    def file(self, index, path):
        suffix = next((s for s in BATTERY if path.name.lower().endswith(s)), None)
        if not suffix:
            return None
        rel = path.relative_to(self.files).as_posix()
        core, system = read_place(index, rel)
        parts = rel.split("/")
        return File(path, rel, ios.nfc(path.name[:-len(suffix)]), ".srm" if suffix == ".sav" else suffix,
                    parts[core - 1] if core else "", console(index, parts[system - 1]) if system else "")

    def scan(self, index):
        for path in ios.walk(self.files) if self.files.is_dir() else ():
            if not RIVAL.search(path.name) and 0 < path.stat().st_size <= LIMIT and (file := self.file(index, path)):
                yield file

    @staticmethod
    def game(card, title):
        """The game's own file."""
        card.titles(title.split("/")[0])
        return card.second.get(title) or card.library.places.get(title) or ios.safe(card.data, "ROMS/" + title)

    def whose(self, card, file):
        """(title, suffix, does our own emulator of that suffix write this?) or None."""
        core = ios.canonical(file.core) if file.core else ""
        if file.kind == ".dsv":
            folders = ["NDS"]
        elif file.console:
            folders = [file.console, *KIN.get(file.console, ())]
        elif core:
            folders = [f for f, (usual, _) in sorted(card.routes.items())
                       if core in map(ios.canonical, (usual, *card.more.get(f, ()))) or f in ios.PLAYS.get(core, "").split()]
        else:
            folders = sorted(card.routes)
        found = []
        for folder in folders:
            if folder not in card.routes or folder in OTHERS and file.kind != ".dsv" or folder == CD_FOLDER:
                continue
            stem, dot, ending = file.stem.rpartition(".")
            if self.layout.kind == MINUI and file.kind != ".dsv":
                known = (*card.library.extensions.get(folder, ()), ".zip", ".7z", ".m3u")
                titles = [t for t in card.named(folder, stem) if dot + ending.lower() in known]
            else:
                titles = card.named(folder, file.stem)
            found += [t for t in titles if not card.in_place(t)]
            if titles and file.console:
                break
        if len(found) != 1:
            return None                 # none, or nobody can say which
        title, folder = found[0], found[0].split("/")[0]
        if folder == "NDS":
            return title, ".dsv", True
        if core == ios.canonical(card.routes[folder][0]):
            return title, file.kind, True
        for other in card.more.get(folder, ()):
            if ios.canonical(other) == core:
                # The one people play here gets it, if it can. Who chose the other here has a save of it.
                mine = title, f".{other}{file.kind}"
                if mine in self.here or folder not in FOR_ALL or file.path.is_file() and not self.fits(card, title, file):
                    return *mine, True
        return title, file.kind, False

    def fits(self, card, title, file):
        return ios.readable(title.split("/")[0], file.kind, file.path, self.game(card, title))

    def reads(self, card, title, file, ours):
        """Why this handheld's emulator can't surely read that file, or nothing."""
        if file.kind == ".dsv":
            return "" if file.path.read_bytes().endswith(FOOTER) else f"The file on {self.device} is not a save of DraStic."
        if ours or title.split("/")[0] in FOR_ALL and self.fits(card, title, file):
            return ""
        return (f"{file.core} on {self.device} wrote its save there. The emulator here may not read it." if file.core else
                f"Nothing says which emulator on {self.device} wrote its save there, and the one here may not read it.")

    # -- a run
    def attach(self, card, items, titles):
        self.here = {key for key, item in items.items() if item.here}
        there, self.found = {}, Counter()
        for file in self.scan(card.index):
            owner = self.whose(card, file)
            if not owner:
                continue
            title, suffix, ours = owner
            if file.core:
                self.found[title.split("/")[0], file.rel.rpartition("/")[0]] += 1
            if titles is None or title in titles:
                there.setdefault((title, suffix), []).append((file, ours))
        for key in there:
            if key not in items and not card.shut(key[0].split("/")[0]):
                items[key] = card.look(card.item(*key))
        for key, item in items.items():
            self.meet(card, item, there.get(key, ()))
        # What can't go there is no reason to turn Wi-Fi on after a game.
        left = set(self.left) - {f"{t}|{s}" for t, s in items}
        self.left = sorted(left | {f"{i.title}|{i.suffix}" for i in items.values() if i.remote is None})
        self.save_places()
        return [item for _, item in sorted(items.items())]

    def save_places(self):
        new = {"layout": str(self.layout), "places": self.places, "left": self.left}
        if read_state(self.record, {}) != new:
            write_state(self.record, new)

    def meet(self, card, item, files):
        """Which file there is this save, or where it would go."""
        item.remote = item.there = None
        if item.system in OTHERS and item.system != "NDS" or item.system == CD_FOLDER or item.kind not in (*MAIN, ".dsv"):
            item.note = f"Its format is not one that {self.device} has."
            return
        if card.in_place(item.title):
            item.note = "Two games here have this name."
            return
        key = f"{item.title}|{item.suffix}"
        known, seen = self.places.get(key, {}), {}
        good, bad, empty = [], [], set()
        for file, ours in files:
            if blank(file.path.read_bytes()):
                empty.add(file.rel)
            elif why := self.reads(card, item.title, file, ours):
                bad.append(why)
            else:
                good.append((file, ours, *self.look(file.path)))
                seen[file.rel] = good[-1][2]
        was = known.get("seen", {})
        # Somebody plays it with another emulator there since then.
        fresh = [g for g in good if g[2] not in (item.here, was.get(g[0].rel)) and g[0].rel != known.get("at")]
        pick, doubt = next((g for g in good if g[0].rel == known.get("at")), None), False
        if known and fresh:
            pick, doubt = fresh[0], True
            # One that isn't shown now comes next time.
            seen = {rel: got if rel == pick[0].rel or got == item.here else was.get(rel, "?") for rel, got in seen.items()}
        elif not known and good:
            pick = next((g for g in good if g[2] == item.here), None) or next((g for g in good if g[1]), good[0])
            doubt = pick[2] != item.here and len({g[2] for g in good}) > 1
        if pick:
            file, ours, got, when, size = pick
            clock = file.path.with_suffix(".rtc")
            spot = Spot(key, file.path, ours, seen)
            # What is in it fits, whoever wrote it, so for the engine it is our emulator's.
            item.there = There(str(file.path), got, when, core=item.core, size=size, rival=doubt,
                               device=f"{self.device}, {file.core}" if file.core else self.device,
                               clock=(spot, clock if ours and item.kind != ".dsv" and clock.is_file() else None))
        elif bad:
            item.note = bad[0]
            return
        elif known:
            spot = Spot(key, self.files/known["at"], known["ours"], seen)       # deleted there
            if known["at"] not in empty and spot.path.is_file() and spot.path.stat().st_size:
                item.note = f"On {self.device} another save has its place."      # mGBA's own, since it was chosen here
                return
        else:
            path, item.note = self.new_place(card, item)
            if not path:
                return
            rel = path.relative_to(self.files).as_posix()
            owner = self.whose(card, self.file(card.index, path))
            # A file that says nothing to us, such as one far too large, is never written over either.
            there = path.is_file() and path.stat().st_size and rel not in empty
            if not owner or owner[:2] != (item.title, item.suffix) or rel in self.taken(key) or there:
                item.note = f"On {self.device} another save has its place."
                return
            spot = Spot(key, path, owner[2], seen)
        if item.here and not self.can_send(card, item, spot):
            item.there, item.note = None, f"The emulator on {self.device} may not read this save."
            return
        item.remote = spot
        if item.there is None or item.there.digest == item.here:
            file = self.file(card.index, spot.path)
            for other in reversed(self.versions(spot.path.parent.relative_to(self.files).as_posix(), spot.path.stem, spot.path.suffix)):
                got, when, size = self.look(other)
                if got != item.here and not blank(other.read_bytes()) and \
                        not self.reads(card, item.title, replace(file, path=other), spot.ours):
                    item.there = There(str(other), got, when, core=item.core, size=size, rival=True, device=self.device, clock=(spot, None))
                    return

    def taken(self, key):
        return {place["at"] for other, place in self.places.items() if other != key}

    def refresh(self, item):
        """Nothing changes in a paused folder."""

    def can_send(self, card, item, spot):
        return spot.ours or not item.other and item.system in FOR_ALL and \
            ios.readable(item.system, item.kind, card.data/item.path, self.game(card, item.title))

    # -- a save that isn't there yet
    def folders(self, index, system):
        """The folders there for a console, those with the most files first."""
        count, top = Counter(), self.layout.top
        for rel in (*self.tree_dirs(), *self.games, *(p.relative_to(self.files).as_posix() for p in ios.walk(self.files))):
            parts = rel.split("/")
            below = parts[len(top.split("/")) if top else 0:]
            if (not top or rel.startswith(top + "/")) and below and console(index, below[0]) == system:
                count["/".join([*([top] if top else []), below[0]])] += 1
        return [name for name, _ in count.most_common()]

    def tree_dirs(self):
        return [name + "/" for name in self.tree]

    def new_place(self, card, item):
        """(path, "") or (None, why not)"""
        index, layout, game = card.index, self.layout, Path(item.title)
        nowhere = None, f"There is no place for this game's saves on {self.device}."
        if item.system == "NDS":
            places = Counter(p.parent for p in ios.walk(self.files) if p.name.lower().endswith(".dsv") and not RIVAL.search(p.name))
            return (places.most_common(1)[0][0]/f"{game.stem}.dsv", "") if places else nowhere
        if item.other and layout.kind not in (CORE, BOTH):
            return None, "Only the save of this console's usual emulator goes there."
        name, own = game.stem + item.kind, ios.canonical(item.core)
        if layout.kind == FLAT:
            return self.free(layout.top, name), ""
        if layout.kind == CORE:
            # What plays this console there, as its other games show.
            used = [where for (folder, where), _ in self.found.most_common() if folder == item.system]
            where = next((w for w in used if ios.canonical(w.rpartition("/")[2]) == own), None) or \
                (used[0] if used and not item.other else self.core_folder(item.core))
            return (self.free(where, name), "") if where else nowhere
        homes = self.folders(index, item.system)
        if layout.kind == CONSOLE:
            stem, endings = ios.nfc(game.stem).casefold(), card.library.extensions.get(item.system, ())
            shown = [rel for rel in self.games if any(rel.startswith(home + "/") for home in homes) and Path(rel).suffix.lower() in endings]
            if shown:                       # the games are there too, and a save lies beside its own
                beside = {rel.rpartition("/")[0] for rel in shown if ios.nfc(Path(rel).stem).casefold() == stem}
                if len(beside) != 1:
                    return None, f"{self.device} has {'two games of this name' if beside else 'no game of this name'}."
                return self.free(beside.pop(), name), ""
        if not homes:
            style = TAGS if layout.kind == MINUI else CONSOLES
            new = BY_ENDING.get((layout.kind, game.suffix.lower())) or style.get(item.system)
            homes = [f"{layout.top}/{new}".lstrip("/")] if new else []
        if not homes or layout.kind == MINUI and item.kind != ".srm" or layout.kind == BOTH and item.core not in CORE_FOLDERS:
            return nowhere
        if layout.kind == MINUI:
            return self.free(homes[0], game.name + ".sav"), ""
        return self.free(f"{homes[0]}/{CORE_FOLDERS[item.core]}" if layout.kind == BOTH else homes[0], name), ""

    def core_folder(self, core):
        want = ios.canonical(core)
        for name in sorted(self.tree):
            if ios.canonical(name.rpartition("/")[2]) == want and name.rpartition("/")[0] == self.layout.top:
                return name
        new = CORE_FOLDERS.get(core)
        return f"{self.layout.top}/{new}".lstrip("/") if new else None

    def free(self, where, name):
        """That place, in the letters a folder there already has."""
        have = {n.casefold(): n for n in (*self.tree, *(p.parent.relative_to(self.files).as_posix() for p in ios.walk(self.files)))}
        return self.files/have.get(where.casefold(), where)/name

    # -- after the engine decided
    def describe(self, item):
        return self.device

    def get_clock(self, there):
        clock = there.clock[1]
        return (clock.read_bytes(), clock.stat().st_mtime) if clock and clock.is_file() else None

    def agreed(self, spot, got):
        rel = spot.path.relative_to(self.files).as_posix()
        self.places[spot.key] = {"at": rel, "ours": spot.ours, "seen": {**spot.seen, rel: got}}
        self.save_places()

    def have(self, there, digest):
        spot = there.clock[0]
        path = Path(there.key)
        if RIVAL.search(path.name):
            self.write(spot.path, path.read_bytes(), path.stat().st_mtime)
            path.unlink()
        self.agreed(spot, digest)

    def put(self, item, data, when, clock, over):
        spot = item.remote
        if clock and spot.ours:
            self.write(spot.path.with_suffix(".rtc"), clock, when)
        self.write(spot.path, data, when)
        if over and item.there and RIVAL.search(Path(item.there.key).name):
            Path(item.there.key).unlink(missing_ok=True)    # the engine kept a copy
        self.agreed(spot, item.here)
