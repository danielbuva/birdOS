#!/usr/bin/env python3
"""Favorites, collections and box art another system left on the card in the second slot
(docs/SECOND_CARD.md#favorites-collections-and-box-art-from-another-system).

The library index calls this just before it publishes a list with the card's games. The
card is only read. A game is added to a list once: taken out here, it stays out.
"""
import fnmatch
import hashlib
import json
import os
from pathlib import Path
import re
import time
import unicodedata

VERSION = 1                                 # raise it to have every card looked at again
LEDGER = "Bird/state/other-lists.json"      # what was added, and each card as it was last seen
ART = "Bird/library/card-art"               # for the scraper: a system, a tab, a folder of pictures
SPOKEN = "Bird/library/other-lists.txt"
LIMIT = 16 << 20
PULLED = 2                                  # seconds in which the kernel lets go of a card that was pulled
MOST = 32                                   # collections the menu reads (docs/COLLECTIONS.md)

GAMELISTS = ("system/configs/emulationstation/gamelists", ".config/emulationstation/gamelists")
CUSTOM = ("system/configs/emulationstation/collections", ".config/emulationstation/collections")
PLAIN = ("Collections",)
MUOS = ("MUOS/info/collection", "MUOS/info/favourite")
CATALOGUE = "MUOS/info/catalogue"
FAVORITES = ("", "favorites", "favourites")


def fold(name):
    return unicodedata.normalize("NFC", name).casefold()


def collection_name(name):
    """As the menu can read it: up to 63 bytes, no letter exFAT refuses, no leading dot."""
    name = re.sub(r'[\x00-\x1f"*/:<>?\\|]', "_", unicodedata.normalize("NFC", name)).strip(" .")
    while len(name.encode("utf-8", "surrogateescape")) > 63:
        name = name[:-1].rstrip(" .")
    return name


def files(top, name, pattern):
    """Below a folder of the card, without links and what computers leave behind."""
    folder = top/name
    if not folder.is_dir() or folder.is_symlink():
        return
    # os.walk passes over a folder that can't be read, where rglob ends.
    for path in sorted(Path(at, file) for at, _, names in os.walk(folder) for file in fnmatch.filter(names, pattern)):
        if path.is_file() and not path.is_symlink() and not any(p.startswith(".") for p in path.relative_to(folder).parts):
            yield path


ROW = re.compile(r'\["[^"\\]*(?:\\.[^"\\]*)*", ?"[^"\\]*(?:\\.[^"\\]*)*"\]')
TOLD = 100                                  # lines about one list


def pairs(value):
    return isinstance(value, list) and all(isinstance(pair, list) and len(pair) == 2
                                           and all(isinstance(part, str) for part in pair) for pair in value)


def whole(row):
    try:
        return [json.loads(row)]
    except ValueError:
        return []


class Lists:
    """index: the library index module. second: what bird-second-card.py wrote."""

    def __init__(self, index, data, second):
        self.index, self.data, self.second = index, data, second
        self.tops = [Path(top) for top in second["tops"]]
        self.found = []                     # (what, file, the games' folder on that card or a name)
        for top in self.tops:
            for name in GAMELISTS:
                for path in files(top, name, "gamelist.xml"):
                    self.found.append(("es", path, path.parent.name))
            for name in CUSTOM:
                for path in files(top, name, "custom-*.cfg"):
                    self.found.append(("paths", path, path.stem.removeprefix("custom-")))
            for name in PLAIN:
                for path in files(top, name, "*.txt"):
                    self.found.append(("minui", path, path.stem))
            for name in MUOS:
                for path in files(top, name, "*.cfg"):
                    self.found.append(("one", path, " - ".join(path.relative_to(top/name).parts[:-1])))
        for root, _directory, _label, place, only in second["roots"]:
            path = Path(place)/"gamelist.xml"
            if root == "ROMS" and only is None and path.is_file() and not path.is_symlink():
                self.found.append(("es", path, Path(place)))
        self.sets = [entry for top in self.tops for entry in self.folders(top/CATALOGUE)]
        self.ledger, damaged = index.read_record(data/LEDGER, lambda note: isinstance(note, dict)
                                                 and isinstance(note.get("cards"), dict) and pairs(note.get("added")))
        self.ledger = self.ledger or {"cards": {}, "added": []}
        if damaged:                         # what is whole of it: a game taken out here must not come back
            self.ledger["added"] = [pair for row in ROW.findall(damaged) for pair in whole(row)]
        self.added = {(name, address) for name, address in self.ledger["added"]}
        self.said, self.count, self.whole, self.doubt = [], 0, True, False

    @staticmethod
    def folders(top):
        """The box art muOS keeps apart, a folder for each system by a name of its own."""
        if not top.is_dir() or top.is_symlink():
            return []
        try:
            return [path/"box" for path in sorted(top.iterdir()) if (path/"box").is_dir() and not (path/"box").is_symlink()]
        except OSError:                     # the lists don't need the art
            return []

    def look(self, names):
        """Is there anything new since this card was last seen? names: its games' folders."""
        facts = [[what, str(path), (s := path.stat()).st_size, s.st_mtime_ns] for what, path, _ in self.found]
        text = json.dumps([VERSION, facts, [str(s) for s in self.sets], names], sort_keys=True)
        self.mark = hashlib.sha256(text.encode("utf-8", "surrogateescape")).hexdigest()
        if self.ledger["cards"].get(self.second["id"]) != self.mark:
            return bool(self.found or self.sets)
        # The art's list is about the card that was in last.
        return bool(self.sets) and self.ledger.get("art") != self.second["id"]

    def know(self, games, roms):
        """games: (our folder, path on the card, the same game on the first card or None,
        .sd2/...), for every game of the card."""
        self.games, self.stems = {}, {}
        for directory, path, mine, inside in games:
            if mine is None:
                address = f"/storage/roms/{directory}/{inside}"
            else:
                name, rest = mine.relative_to(roms).as_posix().split("/", 1)
                own = "" if name.casefold() == directory.casefold() else f"{self.index.AS_MARK}/{name}/"
                address = f"/storage/roms/{directory}/{own}{self.index.CATALOG.composed(rest)}"
            top = next(t for t in self.tops if path.is_relative_to(t))
            self.games[path] = address
            self.games.setdefault(self.key(path.relative_to(top).as_posix()), address)
            self.stems.setdefault(directory, set()).add(fold(path.stem))

    def key(self, name):
        """gb/game.gb, whatever the card's folder of games is called."""
        name = fold(name)
        for root in self.index.GAME_ROOTS:
            name = name.removeprefix(root + "/")
        return name

    def game(self, name, place=None):
        """The address of what a list means: a path as the old system saw it, such as
        /mnt/union/ROMS/gb/Game.gb, or ./Game.gb beside gamelist.xml. None: not on this card."""
        name = name.strip().replace("\\", "/")
        if (name.startswith("./") or not name.startswith("/")) and place is not None:
            name = name.removeprefix("./")
            if isinstance(place, Path):
                return self.games.get(place/name) or self.games.get(self.key(self.on_card(place/name)))
            return self.games.get(fold(f"{place}/{name}"))
        cut = None
        for cut in re.finditer(r"/roms2?(?=/)", name, re.I):
            pass                            # the last one
        return self.games.get(fold(name[cut.end() + 1:])) if cut else None

    def on_card(self, path):
        return next((path.relative_to(t).as_posix() for t in self.tops if path.is_relative_to(t)), str(path))

    def wanted(self):
        """The lists' names and their games, in the old lists' order."""
        lists = {}
        for what, path, where in self.found:
            shown = self.on_card(path)
            try:
                if path.stat().st_size > LIMIT:
                    self.said.append(f"left      {shown}  (too large)")
                    continue
                text = path.read_text(encoding="utf-8-sig", errors="surrogateescape")
            except OSError:
                self.there()
                self.doubt = True
                self.said.append(f"left      {shown}  (can't be read)")
                continue
            lines = dict.fromkeys(line.strip() for line in text.split("\n") if line.strip())
            place, name = None, where
            if what == "es":
                place, name = where, ""
                lines = self.index.es_favorites(text)
            elif what == "minui":           # from the top of the card
                lines = ["/roms/" + self.key(line.lstrip("/")) for line in lines]
            elif what == "one":             # a small file for one game, its path a line of its own
                lines = [line for line in lines if re.search(r"/roms2?/", line, re.I)][:1]
            name, left = "" if fold(name) in FAVORITES else collection_name(name), 0
            for line in lines:
                address = self.game(line, place)
                if address is None:
                    left += 1
                    if left <= TOLD:
                        self.said.append(f"left      {shown} > {line[:1000]}  (no such game in the list)")
                elif "\n" not in address:
                    lists.setdefault(name, {})[address] = None
            if left > TOLD:
                self.said.append(f"left      {shown} > {left - TOLD} more  (no such game in the list)")
        self.there()
        return lists

    def there(self):
        """One list that can't be read is left. Once the card is out, nothing may count as seen."""
        if not self.index.card_there(self.second):
            raise OSError("the second card was taken out")

    def settle(self):
        """After the menu's list, when something couldn't be read: was it only that file?"""
        time.sleep(PULLED)
        self.there()
        self.note()

    def add(self):
        lists = self.wanted()
        folder = self.data/"Bird/state/collections"
        there = {fold(p.stem): p for p in sorted(folder.glob("[!.]*.txt"))} if folder.is_dir() else {}
        for name, addresses in lists.items():
            key = fold(name)
            new = [a for a in addresses if (key, a) not in self.added]
            if not new:
                continue
            path = there.get(key, folder/f"{name}.txt") if name else self.data/"Bird/state/favorites.txt"
            if name and key not in there:
                if len(there) >= MOST:
                    self.said.append(f"left      {name}  (there are {MOST} collections already)")
                    continue
                there[key] = path
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                count = self.index.add_lines(path, new)
            except OSError as error:        # only this list: the others go on, and the next look tries again
                self.said.append(f"left      {name or 'Favorites'}  ({error.strerror})")
                self.whole = False
                continue
            if count is None:               # nothing is noted, so the next look tries again
                self.said.append(f"left      {name or 'Favorites'}  (it was being changed)")
                self.whole = False
                continue
            self.count += count
            self.said.append(f"added     {count} to {name or 'Favorites'}")
            self.added |= {(key, a) for a in new}

    def art(self):
        """muOS names a system's pictures by a list of its own, so the games say whose they are:
        the system most of them fit. A draw says nothing."""
        if not self.sets:
            return
        rows = []
        for folder in self.sets:
            try:
                pictures = {fold(e.name[:-4]) for e in os.scandir(folder) if e.name.lower().endswith(".png")}
            except OSError:
                self.doubt = True
                self.said.append(f"left      {self.on_card(folder)}  (can't be read)")
                continue
            fits = sorted(((len(pictures & stems), directory) for directory, stems in self.stems.items()), reverse=True)
            if fits and fits[0][0] and (len(fits) == 1 or fits[1][0] < fits[0][0]):
                rows.append(f"{fits[0][1]}\t{folder}\n")
        data, path = "".join(rows).encode("utf-8", "surrogateescape"), self.data/ART
        if not (path.read_bytes() == data if path.is_file() else not data):
            self.index.CATALOG.write_atomic(path, data)
        self.ledger["art"] = self.second["id"]

    def note(self, done=True):
        """Also after a failure: what was added must not be added again."""
        cards = self.ledger["cards"]
        cards.pop(self.second["id"], None)
        if done:
            cards[self.second["id"]] = self.mark
        while len(cards) > 16:
            cards.pop(next(iter(cards)))
        text = json.dumps({"cards": cards, "added": sorted(self.added), "art": self.ledger.get("art")})
        self.index.CATALOG.write_atomic(self.data/LEDGER, text.encode("utf-8"))
        text = ["Favorites and collections on the card in the second slot. It is only read.", "", *self.said]
        self.index.CATALOG.write_atomic(self.data/SPOKEN, ("\n".join(text) + "\n").encode("utf-8", "surrogateescape"))
