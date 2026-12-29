#!/usr/bin/env python3
"""The rules every way to sync shares: what moves, what waits for the person,
and how a save is replaced. docs/SYNC.md explains them.

A store (sync_romm.py) only lists, fetches and sends. It never decides. For
each game there are three facts: the save here, the save there, and the one
both sides last agreed on. Clocks never decide, because a handheld's clock
can be wrong. Dates are only shown.
"""
from dataclasses import dataclass, field
import errno
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import time

import import_os_saves as ios
import sync_cards as cards
from sync_cards import md5

# The one battery file of a game. A clock (.rtc) alone is no progress, and it
# changes at every start, so it only travels along with its save.
MAIN = tuple(s for s in ios.BATTERY if s != ".rtc")
# Systems whose saves lie elsewhere: {folder: (suffix, emulator)}.
OTHERS = {"NDS": (".dsv", "drastic"), "PSP": (".zip", "ppsspp"), "DREAMCAST": (".dci", "flycast")}
# Genesis GX names a Sega CD's memory by the console's region, not by the game. The
# three are one save, Game.brm in a store. A backup cartridge is another: Game.4Mbit_cart.brm.
CD_CORE, CD_FOLDER, CD = "genesis_plus_gx", "SEGACD", ".brm"
REGIONS = ("scd_U.brm", "scd_E.brm", "scd_J.brm")
CARTS = tuple(f".{size}bit_cart.brm" for size in ("128K", "256K", "512K", "1M", "2M", "4M"))
CD_FORMAT = b"RAM_CARTRIDGE___"  # ends the 64 bytes that format such a memory
KINDS = MAIN + tuple(suffix for suffix, _ in OTHERS.values()) + (CD,)
VMU = "ROMS/bios/dc/vmu_save_A1.bin"
PSP_SAVES = "ROMS/PSP/PSP/SAVEDATA"      # ms0:/PSP/SAVEDATA, its memory stick being ROMS/PSP
DRASTIC = Path("/storage/.config/drastic/backup")
FOOTER = b"|-DESMUME SAVE-|"        # ends the 122 bytes DraStic puts after a DS cartridge
# The emulators a person can choose instead (docs/MENU.md), as the menu's Start
# page calls them. Their saves are Game.mgba.srm in a store.
EMULATORS = {"arq_gba": "arqGBA", "fbneo": "FBNeo", "gambatte": "Gambatte", "gearsystem": "Gearsystem", "genesis_plus_gx": "Genesis GX",
             "mame2003_plus": "MAME 2003+", "mgba": "mGBA", "picodrive": "PicoDrive"}
NOBODY = "?"                    # in bird-carry's note
KEEP = 20                       # replaced saves kept for each game
PAST = 100                      # earlier common saves remembered for each game
LARGEST = cards.MOST            # only PSP saves come near this
RUN = Path("/run/bird")
# Another game of one name has a place of its own (docs/SECOND_CARD.md): Zelda.sfc@04552b55,
# and Pair@04552b55.dsv for a DS game. Its save is Zelda@04552b55.srm in a store. NAME@was, what
# lay under a name before another game took it, stays on the handheld: it is nobody's progress.
OWN = re.compile(r"(.+)(@[0-9a-f]{8})")

SEND, FETCH, ASK, SAME, REST = "send", "fetch", "ask", "same", "rest"


# What one bad file gives. Anything else, such as a full or a pulled card, is for the whole run.
ONE_FILE = (errno.EIO, errno.EISDIR, errno.ENOTDIR, errno.EACCES, errno.EPERM, errno.EEXIST, errno.ENAMETOOLONG)


def wrong(error):
    """For the person, about one save."""
    return "The card can't read it." if isinstance(error, OSError) else str(error)


class Busy(Exception):
    """A game is open or its save is still being written."""


def suffixes(folder):
    return (OTHERS[folder][0],) if folder in OTHERS else MAIN + ((*CARTS, CD) if folder == CD_FOLDER else ())


def leaf(stem, kind):
    """The file's name on the card."""
    return REGIONS[0] if kind == CD else kind[1:] if kind in CARTS else stem + kind


def suffix_of(folder, name):
    """The suffix of a save of this system in a store, or None."""
    found = next((s for s in suffixes(folder) if name.endswith(s) and len(name) > len(s)), None)
    return found and (found if folder in OTHERS or found.endswith(CD) else ios.save_suffix(name))


def split_suffix(suffix):
    """(another emulator's core or "", ".srm") of ".mgba.srm" or ".srm"."""
    for kind in CARTS:
        if suffix.endswith(kind):
            return suffix.removesuffix(kind)[1:], kind
    core, _, kind = suffix[1:].rpartition(".")
    return core, "." + kind


def emulator(core):
    return EMULATORS.get(core, core.replace("_", " "))


def which(suffix):
    """What tells it from the game's other saves, for the person."""
    core, kind = split_suffix(suffix)
    return ", ".join(filter(None, (core and emulator(core), kind in CARTS and "cartridge")))


def other_cores(path):
    """{folder: (core, ...)} a person can choose beside the usual one, from
    run-content.sh. A birdOS from before there was a choice has none."""
    head, found, rest = path.read_text().partition("\nother_cores() {\n")
    body, out = rest.partition("\n}\n")[0], {}
    rows = re.findall(r"^\s*([A-Z0-9|]+)\)\s+echo '?([a-z0-9_ ]+?)'? ;;$", body, re.M)
    ios.check(not found or rows and len(rows) == body.count(";;"), "no list of emulators in run-content.sh")
    for folders, cores in rows:
        out.update((folder, tuple(cores.split())) for folder in folders.split("|"))
    return out


def digest(suffix, data):
    """What tells two saves apart. A packed one counts by what is in it."""
    if suffix == ".zip":
        try:
            return cards.tree_digest(cards.unpack(data))
        except ValueError:
            pass            # damaged: unlike any save, and refused when it is fetched
    return md5(data)


def blank(data):
    """Unused cartridge memory, or a Sega CD's that is only formatted. A game opened once without its save leaves it."""
    if data[-16:] == FOOTER:
        data = data[:-122]
    elif data[-16:] == CD_FORMAT:
        data = data[:-64]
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
    suffix: str                 # .srm, or .mgba.srm of an emulator that isn't the usual one
    path: str                   # Saves/mgba_p2/GBA/Folder/Game.gba/Game.srm
    core: str
    here: str | None = None     # MD5, or None without a save or with a blank one
    when: float = 0.0
    size: int = -1
    there: There | None = None
    action: str = REST
    why: str = ""
    remote: object = None       # the store's own handle on this game
    note: str = ""              # why a store can't take it
    label: str = ""             # what a person calls it, where the name is a code
    unsure: bool = False        # several files here, and any could be the last played
    person: object = None       # whose it is, when several share the handheld
    space: str = ""             # which of several stores it was compared with

    @property
    def name(self):
        """The save's name in a store. A PSP or Dreamcast one has no ending to drop."""
        last = self.title.rpartition("/")[2]
        if self.system in ("PSP", "DREAMCAST"):
            return last
        own = self.system not in OTHERS and OWN.fullmatch(last)
        return Path(own[1]).stem + own[2] if own else Path(last).stem

    @property
    def other(self):
        """The core, when it isn't the usual one of this system."""
        return split_suffix(self.suffix)[0]

    @property
    def kind(self):
        """What its file on the card ends in."""
        return split_suffix(self.suffix)[1]

    @property
    def tag(self):
        """mgba of .mgba.srm, 4Mbit_cart of .4Mbit_cart.brm, nothing for .srm."""
        return self.suffix[1:].rpartition(".")[0]

    @property
    def clock(self):
        """.rtc or .mgba.rtc, the clock beside it in a store."""
        return self.suffix.removesuffix(self.kind) + ".rtc"

    @property
    def said(self):
        return (f"{self.person.name}: " if self.person else "") + (self.label or self.name) + \
            (f" ({which(self.suffix)})" if which(self.suffix) else "")

    @property
    def system(self):
        return self.title.split("/")[0]


def earlier(new, old, past):
    """The saves before `new`, the last one first, as the start of each digest."""
    return [d for d in dict.fromkeys([*([old[:12]] if old else []), *past]) if d != new[:12]][:PAST]


def decide(here, there, base, other_core=False, older=False):
    """(action, why) from three digests. None means there is no save.

    Only the side that did not change since both agreed may be replaced
    without asking. Nothing is ever deleted on either side.
    `older`: the save there may be from before the one here. That side was
    put back to an older copy, so its save is no progress."""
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
    if here is not None and here == base and older:
        return ASK, "older"
    if here is None or here == base:
        return FETCH, ""
    return ASK, "both changed" if base else "both have one"


# ---- the card ----
def texts(value):
    return isinstance(value, list) and all(isinstance(text, str) for text in value)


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


def write_record(path, data):
    """The app holds its lock. A rename on ext4 publishes the whole file."""
    tmp = path.with_name("." + path.name + ".new")
    write_new(tmp, data, mode=0o600)
    os.replace(tmp, path)
    sync_dir(path.parent)


def write_state(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    write_record(path, json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode())


def put_aside(path, data):
    """What a damaged record held, once, beside the one that will replace it."""
    if not data:
        return
    aside = path.with_name(path.name + ".damaged")
    try:
        aside.lstat()
    except FileNotFoundError:
        write_record(aside, data)


def read_state(path, default, damaged=put_aside, good=lambda value: True):
    """A record, or `default` without one and for a damaged one. OSError for one
    that is there and can't be read: whoever went on would write over it."""
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return default
    try:
        value = json.loads(data.decode("utf-8-sig"))
        # JSON accepts a lone escaped surrogate, which would stop the next
        # write of the whole record. A complete pair is one valid character.
        if b"\\ud" in data or b"\\uD" in data:
            json.dumps(value, ensure_ascii=False).encode()
        if (default is None or isinstance(value, type(default))) and good(value):
            return value
    except (ValueError, RecursionError):
        pass
    damaged(path, data)
    return default


def read_cache(path, default, good=lambda value: True):
    """The same for what a server or the card can tell again: any trouble means none."""
    try:
        return read_state(path, default, lambda path, data: None, good)
    except OSError:
        return default


def dicts(*names):
    """For read_state: these parts, if there are any, are {text: ...}."""
    return lambda value: all(isinstance(value.get(name, {}), dict) for name in names)


def playing(run=RUN, own=()):
    """A game is open, or its save is still on the way to the card. `own` is
    the lease of the app that asks."""
    try:
        names = os.listdir(run)
    except FileNotFoundError:
        return False
    return any((n.startswith("content-runner-") and n not in own) or
               (n.startswith("unsaved-") and os.path.exists(run/n/"job")) for n in names)


# Where another player's part of these lies in their own folder (docs/PLAYERS.md).
THEIRS = {"ROMS/NDS": "nds", PSP_SAVES: "SAVEDATA", VMU: "dc/vmu_save_A1.bin", "Bird/sync/kept": "sync/kept",
          "Bird/sync/stage": "sync/stage"}


class Card:
    """The games on the birdOS card, and one person's saves."""

    def __init__(self, data, routes, index, home, run=RUN, own=(), drastic=DRASTIC, person=None, more=None,
                 shared=None):
        ios.profile(data)
        self.own, self.drastic, self.person = own, drastic, person
        self.routes = {**routes, **{f: (core, None) for f, (_, core) in OTHERS.items()}}
        # {folder: the cores a person can choose instead of the usual one}
        self.more = {f: tuple(c for c in cores if c != routes[f][0]) for f, cores in (more or {}).items()
                     if f in routes and f not in OTHERS}
        self.data, self.index, self.home, self.run = data, index, home, run
        self.trouble = {}       # {system or title: why its saves stay as they are}
        self._games = None
        self.library = ios.Library(data, index)
        self.kept = data/self.at("Bird/sync/kept")
        self.stage = data/self.at("Bird/sync/stage")
        # Every app that syncs has the same one, as they share the stage: whichever
        # runs next ends what another left, and none clears what another needs.
        within = f"players/{person.key}/replacing.json" if person and person.folder else "replacing.json"
        self.journal = (shared or home)/within
        # Until 2026-12-25 each app had its own. One not updated yet still has.
        self.older = (home.parent, "*/" + within) if shared else None
        self._titles = None
        self.second = {}        # {title: where a game on the second card is}
        self._places = {}

    def at(self, place):
        """Where this person's part of a place is."""
        return f"{self.person.folder}/{THEIRS.get(place, place)}" if self.person and self.person.folder else place

    # -- games
    def titles(self, folder):
        """{stem: [title]} from the list birdOS already made, else from the card."""
        if self._titles is None:
            self._titles = {}
            try:
                *lines, last = (self.data/"Bird/library/inventory.tsv").read_text().split("\n")
                # A damaged one would make games without a save's place of those it lacks: then the card is read.
                header = "section\tcategory\tdisplay_name\trelative_path\tlauncher\tcore"
                if last or not lines or lines[0] != header or any(line.count("\t") != 5 or "\0" in line for line in lines[1:]):
                    lines = []
                else:
                    lines = lines[1:]
            except (OSError, ValueError):
                lines = []
            for line in lines:
                row = line.split("\t")
                if len(row) == 6:
                    path = ios.plain_title(row[3].removeprefix("ROMS/"))
                    if path != row[3].removeprefix("ROMS/"):
                        self.second.setdefault(path, Path("/storage/roms", row[3].removeprefix("ROMS/")))
                    top, _, rest = path.partition("/")
                    if rest and top in self.routes:
                        found = self._titles.setdefault(top, {}).setdefault(ios.nfc(Path(path).stem), [])
                        if path not in found:
                            found.append(path)
        if folder not in self._titles:
            self._titles[folder] = self.library.games(folder)
        return self._titles[folder]

    def named(self, folder, stem):
        """Every game with this name."""
        table = self.titles(folder)
        found = table.get(ios.nfc(stem))
        if found is None:
            want = ios.nfc(stem).casefold()
            found = [t for k, v in table.items() if k.casefold() == want for t in v]
        return found

    def find(self, folder, stem):
        """The one game with this name, or None without one or with several."""
        found = self.named(folder, stem)
        return found[0] if len(found) == 1 else None

    @staticmethod
    def in_place(title):
        """Matches a game that has a place of its own: [1] is its name without the mark."""
        return OWN.fullmatch(Path(title).stem if title.startswith("NDS/") else title)

    def places(self, folder):
        """The places of their own that games of a system have saves in."""
        if folder not in self._places:
            top = self.data/self.at("Saves")
            owners = {f"{core}_p2" if before else self.routes[folder][1] for before, core in self.writers(folder)}
            found = set()
            if folder == "NDS":
                top = self.data/self.at("ROMS/NDS")
                found = {f"NDS/{p.stem}.nds" for p in top.glob("*@*.dsv") if OWN.fullmatch(p.stem)}
            elif folder not in OTHERS:
                found = {p.parent.relative_to(top/owner).as_posix() for owner in owners if (top/owner/folder).is_dir()
                         for p in ios.walk(top/owner/folder) if OWN.fullmatch(p.parent.name)}
            self._places[folder] = found
        return self._places[folder]

    def own_place(self, folder, stem):
        """The title that Zelda@04552b55 stands for, or None: the one there is, or that of
        the one game called Zelda, whose saves of this mark are not on this handheld yet."""
        own = OWN.fullmatch(stem)
        if not own:
            return None
        if folder == "NDS":
            return f"NDS/{stem}.nds" if self.named(folder, own[1]) else None
        want = ios.nfc(stem).casefold()
        found = [t for t in self.places(folder) if ios.nfc(Item(t, "", "", "").name).casefold() == want]
        game = self.find(folder, own[1])
        return found[0] if len(found) == 1 else game + own[2] if game and not found else None

    def entry(self, folder, name):
        """The save a file in a store belongs to, or None. PSP saves carry the
        disc's code and Dreamcast ones a name of their own, so those need no game."""
        if folder == "PSP":
            title = f"PSP/{name}" if cards.DISC.fullmatch(name) else None
        elif folder == "DREAMCAST":
            title = f"DREAMCAST/{name}" if cards.vmu_raw(name) else None
        else:
            title = self.find(folder, name) or self.own_place(folder, name)
        return None if self.shut(folder) or title in self.trouble else title

    def save_of(self, folder, name):
        """(title, suffix) of the save that a file in a store is, or None.
        Game.mgba.srm is mGBA's, unless a game here is called Game.mgba."""
        kind = suffix_of(folder, name)
        if not kind:
            return None
        stem, suffix = name.removesuffix(kind), kind
        game, _, core = stem.rpartition(".")
        if game and core in self.more.get(folder, ()) and not self.named(folder, stem):
            stem, suffix = game, f".{core}{kind}"
        title = self.entry(folder, stem)
        return (title, suffix) if title else None

    def alone(self, item):
        """Its name in a store means this save and no other."""
        return self.save_of(item.system, item.name + item.suffix) == (item.title, item.suffix)

    def slots(self, title):
        """The suffix of every save this game can have."""
        folder = title.split("/")[0]
        return [before + kind for before, core in self.writers(folder) for kind in self.kinds(folder, core)]

    def writers(self, folder):
        """[(".mgba" or "", core)], the usual one first."""
        return [("", self.routes[folder][0]), *(("." + core, core) for core in self.more.get(folder, ()))]

    @staticmethod
    def kinds(folder, core):
        return [k for k in suffixes(folder) if not k.endswith(CD) or core == CD_CORE]

    def entries(self, game):
        """The saves a game may have changed while it ran. Who plays from a place of its
        own is not told apart here, so those are looked at as well."""
        folder = game.split("/")[0]
        if folder not in OTHERS or folder == "NDS":
            self._places.pop(folder, None)
            name = Path(game).stem if folder == "NDS" else game
            return [game, *sorted(t for t in self.places(folder) if self.in_place(t)[1].casefold() == name.casefold())]
        if self.shut(folder):
            return []
        if folder == "PSP":
            self.titles(folder)
            disc = cards.disc_id(self.second.get(game) or ios.safe(self.data, "ROMS/" + game))
            if disc and self.folders().get(disc):
                return [f"PSP/{disc}"]
            return [f"PSP/{disc}" for disc in self.folders()] or ([f"PSP/{disc}"] if disc else [])
        return self.vmu_titles()

    def psp_games(self):
        """{game on the card: its disc's code}. Each file is opened once."""
        if self._games is None:
            old, new = read_cache(self.home/"psp-games.json", {}, lambda value: all(
                isinstance(row, list) and len(row) == 3 for row in value.values())), {}
            for title in (t for found in self.titles("PSP").values() for t in found):
                known = old.get(title)
                try:
                    path = self.second.get(title) or ios.safe(self.data, "ROMS/" + title)
                    info = path.stat()
                except (OSError, ValueError):
                    if known and title in self.second:
                        new[title] = known      # a backup has the card just now
                    continue
                mark = [info.st_size, int(info.st_mtime)]
                new[title] = known if known and known[:2] == mark else mark + [cards.disc_id(path)]
            if new != old:
                write_state(self.home/"psp-games.json", new)
            self._games = {title: known[2] for title, known in new.items() if known[2]}
        return self._games

    def shut(self, folder):
        """Why the saves of a whole system can't be touched, or None."""
        if folder not in self.trouble:
            why = None
            try:
                if folder == "DREAMCAST":
                    self.vmu()
                elif folder == "NDS" and not self.at("") and os.path.lexists(self.drastic):
                    top = self.data/"ROMS/NDS"
                    ios.check(top.is_dir() and self.drastic.is_dir() and os.path.samefile(top, self.drastic) or
                              not any(p.suffix == ".dsv" for p in self.drastic.glob("*")),
                              "DraStic keeps its saves in another folder here")
                elif folder == "PSP":
                    # A save that was cut off is half new until PPSSPP finishes it from this
                    # note (bird-psp.h), over whatever is there then. A finished one is zeros.
                    note = self.data/self.at(PSP_SAVES)/".bird-save-note"
                    if os.path.lexists(note):
                        with open(note, "rb") as file:
                            begun = any(file.read(8))
                        # It is written once more, beside what is there.
                        full = shutil.disk_usage(note.parent).free < note.stat().st_size + (1 << 20)
                        ios.check(not begun, "The card is full. Free some space, then start any PSP game to finish the save."
                                  if full else "A PSP game was cut off while it saved. Start any PSP game to finish the save.")
            except (OSError, ValueError) as error:
                why = str(error)
            if folder not in OTHERS:
                return None
            self.trouble[folder] = why
        return self.trouble[folder]

    def item(self, title, suffix):
        folder, _, name = title.partition("/")
        core, owner = self.routes[folder]
        other, kind = split_suffix(suffix) if suffix else ("", "")
        if other:
            ios.check(other in self.more.get(folder, ()), f"this birdOS has no {emulator(other)} for these games")
            core, owner = other, f"{other}_p2"
        path = {"NDS": f"{self.at('ROMS/NDS')}/{Path(title).stem}{suffix}", "PSP": f"{self.at(PSP_SAVES)}/{name}",
                "DREAMCAST": self.at(VMU)}.get(
                    folder, f"{self.at('Saves')}/{owner}/{title}/{leaf(Path(title).stem, kind)}")
        return Item(title, suffix, path, core, person=self.person)

    # -- PSP: every folder of a game
    def folders(self):
        """{disc code: [folder]}. A folder counts when it says it is a save, so
        games, homebrew and data a game installed are left out."""
        out, top = {}, self.data/self.at(PSP_SAVES)
        for path in sorted(top.iterdir()) if top.is_dir() else ():
            code = path.name[:9]
            if not cards.DISC.fullmatch(code) or path.is_symlink() or not path.is_dir():
                continue
            try:
                about = cards.sfo((path/"PARAM.SFO").read_bytes()[:1 << 16])
            except (OSError, ValueError):
                continue
            if about.get("CATEGORY") == "MS":
                out.setdefault(code, []).append((path, about.get("TITLE") or ""))
        return out

    def tree(self, code, only=None):
        """{"ULUS10064DATA00/PARAM.SFO": (bytes, date)} and the game's name."""
        files, label, room = {}, "", LARGEST
        for path, called in self.folders().get(code, ()):
            if only and path.name not in only:
                continue
            label = label or " ".join(called.split())
            for part in sorted(path.iterdir()):
                if part.name.startswith(".") or part.is_symlink() or not part.is_file():
                    continue
                info = part.stat()
                room -= info.st_size
                ios.check(room >= 0, "the saves of this game are too big")
                files[f"{path.name}/{part.name}"] = (part.read_bytes(), info.st_mtime)
        return files, label

    # -- Dreamcast: one card for all games
    def vmu(self):
        try:
            return cards.Vmu(ios.safe(self.data, self.at(VMU)).read_bytes())
        except FileNotFoundError:
            return cards.Vmu(cards.vmu_blank())

    def vmu_titles(self):
        # The icon file is the console's, and no progress.
        return ["DREAMCAST/" + cards.vmu_name(raw) for raw in sorted(self.vmu().files) if raw != b"ICONDATA_VMS"]

    def current(self, item):
        """(the save's bytes or None, its date) as a store has it."""
        if item.system == "PSP":
            files, item.label = self.tree(item.name)
            return (cards.pack(files), max(when for _, when in files.values())) if files else (None, 0.0)
        if item.system == "DREAMCAST":
            card, raw = self.vmu(), cards.vmu_raw(item.name)
            if raw not in card.files:
                return None, 0.0
            data = card.get(raw)
            item.label = cards.vmu_title(data)
            return data, cards.vmu_when(data)
        if item.suffix == CD:
            return self.cd_memory(item)
        path = ios.safe(self.data, item.path)
        try:
            info = path.lstat()
        except FileNotFoundError:
            return None, 0.0
        ios.check(path.is_file() and info.st_size <= LARGEST, "unexpected save file")
        return path.read_bytes(), info.st_mtime

    # -- Sega CD: a file for each region
    def regions(self, item):
        """[(bytes, date)] of those with something in them."""
        out = []
        for name in REGIONS:
            path = ios.safe(self.data, f"{item.path.rpartition('/')[0]}/{name}")
            if path.is_file():
                ios.check(path.stat().st_size <= LARGEST, "unexpected save file")
                data = path.read_bytes()
                if not blank(data):
                    out.append((data, path.stat().st_mtime))
        return out

    def cd_memory(self, item):
        """The one played last. A sync and bird-carry write all three alike, because
        the region is only known once the game runs. So one that differs from two
        equal ones was played since, whatever its date. Otherwise it is a guess, the
        newest: two alike beside an empty or missing one say that the one played
        last is gone. A guess never goes over another save unasked (Sync.judge)."""
        found = self.regions(item)
        item.unsure = False
        if not found:
            return None, 0.0
        if len(found) == 3:
            odd = [f for f in found if sum(f[0] == other[0] for other in found) == 1]
            if len(odd) == 1:
                return odd[0]
        item.unsure = len(found) == 2 or len({data for data, _ in found}) > 1
        return max(found, key=lambda f: f[1])

    # -- saves
    def look(self, item):
        """Fill in the save here. A blank one counts as none."""
        item.here, item.when, item.size = None, 0.0, -1
        data, when = self.current(item)
        if data and not blank(data):
            item.here, item.when, item.size = digest(item.suffix, data), when, len(data)
        return item

    def seen(self, title, suffix):
        """The save as look() has it. None for one that can't be read, which is
        said, and which nothing goes over: the others go on."""
        try:
            return self.look(self.item(title, suffix))
        except (OSError, ValueError) as error:
            self.trouble[title] = wrong(error)
            return None

    def saved(self):
        """Every game with a battery file, in the folders birdOS uses today, one for
        each emulator that has one. Saves/.cores is a note and no emulator."""
        for folder, (_, owner) in sorted(self.routes.items()):
            if folder in OTHERS:
                yield from self.others(folder)
                continue
            for before, core in self.writers(folder):
                saves = self.data/self.at("Saves")/(f"{core}_p2" if before else owner)
                top = saves/folder
                if not top.is_dir():
                    continue
                for path in ios.walk(top):
                    title = path.parent.relative_to(saves).as_posix()
                    for kind in self.kinds(folder, core):
                        name = leaf(Path(title).stem, kind)
                        if kind == CD:          # once, whichever of the three there are
                            name = next(n for n in (*REGIONS, "") if not n or (path.parent/n).is_file())
                        if path.name != name:
                            continue
                        if item := self.seen(title, before + kind):
                            yield item

    def others(self, folder):
        if self.shut(folder):
            return
        suffix, titles = OTHERS[folder][0], []
        try:
            if folder == "NDS":
                top = self.data/self.at("ROMS/NDS")
                for path in sorted(top.iterdir()) if top.is_dir() else ():
                    if path.name.endswith(suffix) and path.name[0] != "." and path.is_file():
                        stem = path.name.removesuffix(suffix)
                        titles.append(self.find(folder, stem) or f"NDS/{stem}.nds")
            elif folder == "PSP":
                titles = [f"PSP/{code}" for code in self.folders()]
            else:
                titles = self.vmu_titles()
        except OSError as error:
            self.trouble[folder] = wrong(error)     # nothing of this system is sent or fetched then
            return
        for title in titles:
            if item := self.seen(title, suffix):
                yield item

    def read(self, item, clock=False):
        """(bytes or None, date) of the save, or of the clock beside it."""
        if item.system in OTHERS:
            return (None, 0.0) if clock else self.current(item)
        if item.suffix == CD:
            return (None, 0.0) if clock else self.cd_memory(item)
        path = ios.safe(self.data, item.path.removesuffix(item.kind) + ".rtc" if clock else item.path)
        try:
            return path.read_bytes(), path.stat().st_mtime
        except FileNotFoundError:
            return None, 0.0

    @staticmethod
    def replaced(path):
        """When a kept save was replaced: the third part of its name. The file's own
        date is the save's. Names from before 2026-12-24 lack it and count as older."""
        parts = path.stem.split("-")
        return int(parts[2]) if len(parts) == 5 and parts[2].isdecimal() else 0

    @staticmethod
    def kept_suffix(name):
        """.srm or .mgba.srm: what follows the eight digits at the end."""
        return name.rpartition("-")[2][8:]

    def keep(self, item, suffix, data, when, who):
        """A copy of a save that is about to stop being the current one."""
        folder = self.kept/item.title
        folder.mkdir(parents=True, exist_ok=True)
        mark = md5(data)[:8]
        there = list(folder.iterdir())
        # A clock set back must not make this one older than the last.
        now = max(int(time.time()), *(self.replaced(p) + 1 for p in there), 0)
        stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(when or time.time()))
        path = folder/f"{stamp}-{now}-{who}-{mark}{suffix}"
        # Named by its content, so doing it twice keeps one.
        for tmp in there:
            if tmp.name.endswith(f"-{mark}{suffix}") and tmp.read_bytes() == data:
                break
        else:
            tmp = folder/".new"
            write_new(tmp, data, when)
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
            if path.suffix in KINDS:
                title = path.parent.relative_to(self.kept).as_posix()
                when[title] = max(when.get(title, (0, 0)), (self.replaced(path), path.stat().st_ctime))
        return sorted((t for t in when if t.split("/")[0] in self.routes), key=when.get, reverse=True)

    def copies(self, title):
        """[(name, date, "here" or "there")] of one game, newest first."""
        found = [(p.name, p.stat().st_mtime, p.stem.split("-")[-2]) for p in ios.walk(ios.safe(self.kept, title))
                 if p.suffix in KINDS]
        return sorted(found, key=lambda c: c[1], reverse=True)

    def called(self, title):
        """A game's name for the person, also when only older saves are left."""
        item = Item(title, "", "", "")
        if item.system == "PSP":
            _, item.label = self.tree(item.name)
        elif item.system == "DREAMCAST":
            item.label = cards.vmu_title(self.current(item)[0] or b"")
        return item.said

    def restore(self, title, name):
        """An older save becomes the current one, and the current one is kept."""
        ios.check("/" not in name, "bad name")
        path = ios.safe(self.kept, f"{title}/{name}")
        item = self.look(self.item(title, self.kept_suffix(name)))
        self.replace(item, path.read_bytes(), path.stat().st_mtime)

    def prune(self, item):
        """Old copies go only after the new ones are on the card: those replaced
        longest ago, however old the saves in them are."""
        folder = self.kept/item.title
        if folder.is_dir():
            for suffix in (item.suffix, item.clock):
                files = sorted((p for p in folder.iterdir() if p.name[0] != "." and self.kept_suffix(p.name) == suffix),
                               key=lambda p: (self.replaced(p), p.stat().st_mtime_ns))
                for path in files[:-KEEP]:
                    path.unlink()

    def copying(self):
        """Old saves are being copied aside (tools/system/bird-owner.h), and must be
        the ones that were there. Asked with save-adopt.lock, under which such a copy
        begins. Never waits: a start that waits for the copy holds that lock too."""
        with open(self.run/"save-was.lock", "a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return True
        return False

    def replace(self, item, data, when, clock=None):
        """Make `data` the save of this game, if the save is still the one seen.

        exFAT can't swap two files in one step. So the old save is copied
        first, the new one is complete under another name, and a note on ext4
        says what is going on. finish() ends it after a power cut."""
        ios.check(data and len(data) <= LARGEST and not blank(data), "not a usable save")
        with open(self.run/"save-adopt.lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if playing(self.run, self.own) or self.copying():
                raise Busy
            self.unfinished()
            self.trouble.pop(item.system, None)         # a game may have been cut off since the sync began
            ios.check(not self.shut(item.system), self.trouble.get(item.system))
            before = item.here
            if self.look(item).here != before:
                raise Busy
            parts = self.parts(item, data, when)        # refuses before anything is written
            for suffix in (item.suffix, item.clock) if clock else (item.suffix,):
                old, old_when = self.read(item, suffix == item.clock)
                if old:
                    self.keep(item, suffix, old, old_when, "here")
            if clock:
                parts.append((item.path.removesuffix(item.kind) + ".rtc", *clock))
            self.place(parts)
        self.look(item)
        self.prune(item)

    def place(self, parts, *stay):
        """Everything complete under another name, then a note, then settle().
        `stay`: a resume point stays, because it goes with what is written."""
        self.stage.mkdir(parents=True, exist_ok=True)
        note = []
        for n, (dest, new, stamp) in enumerate(parts):
            staged = self.stage/f"{n}"
            self.clear(staged)
            if isinstance(new, dict):
                staged.mkdir()
                for name, (content, at) in new.items():
                    write_new(staged/name, content, at)
                sync_dir(staged)
            else:
                write_new(staged, new, stamp)
            note.append([str(n), dest, self.state(staged), self.state(ios.safe(self.data, dest)), *stay])
        sync_dir(self.stage)
        write_state(self.journal, note)
        self.settle(note, self.journal)

    def parts(self, item, data, when):
        """[(path, bytes or a folder's files, date)] that make `data` the save."""
        if item.system == "PSP":
            folders = {}
            for name, (content, at) in cards.unpack(data, when).items():
                folder, _, name = name.partition("/")
                ios.check(folder.startswith(item.name), "the save of another game")
                ios.safe(self.data, f"{self.at(PSP_SAVES)}/{folder}/{name}")
                if not name.startswith("."):
                    folders.setdefault(folder, {})[name] = (content, at or when)
            ios.check(folders and all("PARAM.SFO" in files for files in folders.values()), "not a PSP save")
            # A folder only this handheld has stays, and goes along next time.
            old, _ = self.tree(item.name)
            for folder in folders:
                self.keep_odd(item, folder, old)
            old = {f: {n.partition("/")[2]: d for n, (d, _) in old.items() if n.startswith(f + "/")} for f in folders}
            return [(f"{self.at(PSP_SAVES)}/{f}", files, when) for f, files in sorted(folders.items())
                    if {n: d for n, (d, _) in files.items()} != old[f]]
        if item.system == "DREAMCAST":
            ios.check(data[4:16] == cards.vmu_raw(item.name), "the save of another game")
            card, _ = self.whole(item)
            if card:            # the whole card too: it is every game's progress
                all_ = Item("DREAMCAST/card", ".bin", "", "")
                self.keep(all_, ".bin", card, time.time(), "here")
                self.prune(all_)
            return [(item.path, cards.with_save(card or cards.vmu_blank(), data), time.time())]
        if item.suffix == CD:
            for old, old_when in self.regions(item):    # each that differs, not only the last played
                if old != data:
                    self.keep(item, CD, old, old_when, "here")
            return [(f"{item.path.rpartition('/')[0]}/{name}", data, when) for name in REGIONS]
        return [(item.path, data, when)]

    def keep_odd(self, item, folder, known):
        """A folder in the place of a save that doesn't say it is one: its PARAM.SFO may be
        damaged, and the rest somebody's last progress. It is kept as an older save."""
        there = ios.safe(self.data, f"{self.at(PSP_SAVES)}/{folder}")
        if not there.is_dir() or any(name.startswith(folder + "/") for name in known):
            return
        files, room = {}, LARGEST
        for part in sorted(there.iterdir()):
            if not part.is_symlink() and part.is_file():
                info = part.stat()
                room -= info.st_size
                ios.check(room >= 0, "the saves of this game are too big")
                files[f"{folder}/{part.name}"] = (part.read_bytes(), info.st_mtime)
        if files:
            self.keep(item, item.suffix, cards.pack(files), max(when for _, when in files.values()), "here")

    def whole(self, item):
        try:
            path = ios.safe(self.data, item.path)
            return path.read_bytes(), path.stat().st_mtime
        except FileNotFoundError:
            return None, 0.0

    @staticmethod
    def state(path):
        """What is at a place: a file, a folder with files, or nothing."""
        if path.is_dir():
            return cards.tree_digest({p.name: (p.read_bytes(), 0) for p in path.iterdir() if p.is_file()}) or "empty"
        try:
            return md5(path.read_bytes()) if path.stat().st_size else None
        except FileNotFoundError:
            return None

    @staticmethod
    def clear(path):
        if path.is_dir():
            shutil.rmtree(path)
        elif path.exists():
            path.unlink()

    def resume_aside(self, dest):
        """A resume point holds a Sega CD's memory, and RetroArch doesn't know these
        files: it would put the older memory back. So it moves to a free slot, as
        bird-carry does. A copy first, because exFAT can lose a file in a rename."""
        owner, _, title = dest.removeprefix(self.at("Saves") + "/").rpartition("/")[0].partition("/")
        for folder in sorted((self.data/self.at("States")).glob(f"{owner}_s*")):
            place = folder/title
            state = place/f"{Path(title).stem}.state.auto"
            if not state.is_file():
                continue
            for path in (state, Path(f"{state}.png")):
                if not path.is_file():
                    continue
                data = path.read_bytes()
                if path == state:
                    # After a cut the copy may be there already.
                    slot = next(s for n in range(1, 10000) for s in [place/f"{Path(title).stem}.state{n}"]
                                if not os.path.lexists(s) or s.is_file() and s.read_bytes() == data)
                target = slot if path == state else Path(f"{slot}.png")
                if not os.path.lexists(target):
                    tmp = place/".bird-sync-new"
                    write_new(tmp, data, path.stat().st_mtime)
                    os.rename(tmp, target)
                    sync_dir(place)
            Path(f"{state}.png").unlink(missing_ok=True)
            state.unlink()              # last: while it is there, a cut starts over
            sync_dir(place)

    def alike(self, item):
        """The person said which Sega CD file counts: write it to the other regions, so
        nobody has to guess again. The resume point goes with it and stays. Half of it
        would look like another file played last, so it is one change, as any other."""
        with open(self.run/"save-adopt.lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            before = item.here
            if playing(self.run, self.own) or self.copying():
                return
            self.unfinished()
            if self.look(item).here != before:
                return
            data, when = self.cd_memory(item)
            self.place(self.parts(item, data, when), "resume point stays")
        self.look(item)
        self.prune(item)

    def note_newer(self, title):
        """The game opens its usual emulator's save, though the newer one that came
        here is another's. So leave bird-carry's note (docs/SAVE_CARRY.md), which
        else says who ran last, with a name no emulator has: nobody knows. The next
        start then asks, whichever emulator it is, and other games' stay as they
        are. A note that is there knows better, if its emulator has a save here."""
        path = ios.safe(self.data, f"{self.at('Saves')}/.cores/{title}")
        saves = [i for i in (self.look(self.item(title, suffix)) for suffix in self.slots(title)) if i.here]
        others, usual = [i for i in saves if i.other], [i for i in saves if not i.other]
        if not others:
            return False
        last = max(others, key=lambda i: i.when)
        # A server may date saves by when they were sent, one just after the other.
        if any(i.here == last.here or i.when > last.when + 3600 for i in usual):
            return False
        with open(self.run/"save-adopt.lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if playing(self.run, self.own):
                return False
            try:
                known = path.read_text(errors="replace").split("\n")[0]
            except FileNotFoundError:
                known = ""
            if known == NOBODY or known in {i.core for i in saves}:
                return False
            self.stage.mkdir(parents=True, exist_ok=True)
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.stage/"note"
            write_new(tmp, f"{NOBODY}\n".encode())
            os.rename(tmp, path)
            at = path.parent
            while at != self.data:
                sync_dir(at)
                at = at.parent
        return True

    def settle(self, note, journal):
        """Put staged saves in place. The staged copy goes last, so a cut at any
        point leaves either the old save or everything needed to do it again."""
        for name, dest, new, before, *stay in note:
            staged, target, old = self.stage/name, ios.safe(self.data, dest), self.stage/(name + "-old")
            now = self.state(target)
            # Cut between the two renames, and the new folder is damaged: the old one is the save.
            if not target.exists() and old.is_dir() and self.state(staged) != new and self.state(old) == before:
                os.rename(old, target)
                sync_dir(target.parent)
                continue
            # Played on after the cut: that is newer progress, so leave it. The
            # next comparison sees both and asks.
            if (now not in (None, new, before) and (target.is_dir() or not blank(target.read_bytes()))) or \
                    self.state(staged) != new:
                continue
            if now != new and dest.endswith(CD) and not stay:
                self.resume_aside(dest)
            if staged.is_dir():
                # A folder is swapped whole. A cut in between leaves no folder
                # for a moment, never one with files of both saves.
                if now != new:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if target.is_dir():
                        if old.exists():
                            self.set_aside([old])
                        os.rename(target, old)
                        sync_dir(target.parent)
                    os.rename(staged, target)
            elif now != new:
                tmp = target.with_name(".bird-sync-new")
                target.parent.mkdir(parents=True, exist_ok=True)
                write_new(tmp, staged.read_bytes(), staged.stat().st_mtime)
                os.replace(tmp, target)
            at = target.parent
            while at != self.data:
                sync_dir(at)
                at = at.parent
        # Only what is this note's: another app's may use the same names.
        for name, dest, new, before, *_ in note:
            staged, old = self.stage/name, self.stage/(name + "-old")
            if self.state(ios.safe(self.data, dest)) == new and self.state(old) == before:
                self.clear(old)
            if self.state(staged) == new:
                self.clear(staged)
        journal.unlink(missing_ok=True)
        sync_dir(journal.parent)

    def set_aside(self, paths):
        """What only a person can judge: whole, and never deleted by us. The next
        app on the screen says so (App.unfinished), as a game may now lack its save."""
        folder = self.kept/"unfinished"
        folder.mkdir(parents=True, exist_ok=True)
        day, n = time.strftime("%Y%m%d-%H%M%S"), 1
        while (place := folder/f"{day}-{n}").exists():
            n += 1
        place.mkdir()
        told = self.journal.with_name("unfinished.json")
        write_state(told, read_state(told, [], good=texts) + [place.relative_to(self.data).as_posix()])
        for path in paths:
            os.rename(path, place/path.name)
        at = place
        while at != self.data:
            sync_dir(at)
            at = at.parent
        sync_dir(self.stage)

    def journals(self):
        """Every note of a begun change to this person's saves, the older apps' own first."""
        older = sorted(self.older[0].glob(self.older[1])) if self.older else []
        return [p for p in older if p != self.journal] + [self.journal]*self.journal.exists()

    def begun(self, journal):
        """What a note says, or None if it can't be read."""
        note = read_state(journal, None, lambda path, data: None)      # unfinished() keeps a damaged one
        try:
            ios.check(isinstance(note, list) and note, "bad note")
            for name, dest, new, before, *_ in note:
                ios.check(name.isdecimal() and isinstance(new, str) and isinstance(before, (str, type(None))), "bad note")
                ios.safe(self.data, dest)
        except (TypeError, ValueError, AttributeError):
            return None
        return note

    def finish(self):
        """The first thing every run does: end a replacement a power cut left."""
        if self.journals() or self.stage.is_dir() and any(self.stage.iterdir()):
            with open(self.run/"save-adopt.lock", "a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                if playing(self.run, self.own) or self.copying():
                    raise Busy
                self.unfinished()

    def unfinished(self):
        """With save-adopt.lock held. A staged copy that no note names is left over from
        a cut before the note or after the last step. bird-carry would take it for a
        half-done change, so it goes. A person's old folder never does."""
        notes = [(journal, self.begun(journal)) for journal in self.journals()]
        for journal, note in notes:
            if note is not None:
                self.settle(note, journal)
        left = list(self.stage.iterdir()) if self.stage.is_dir() else []
        damaged = [journal for journal, note in notes if note is None]
        old = left if damaged else [p for p in left if p.name.endswith("-old")]
        if old:
            self.set_aside(old)
        for journal in damaged:
            os.replace(journal, journal.with_suffix(".damaged"))
            sync_dir(journal.parent)
        for path in left:
            self.clear(path)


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

    def add(self, other):
        for name in ("sent", "fetched", "asked", "failed", "left"):
            getattr(self, name).extend(getattr(other, name))
        self.same += other.same


def agreed(home, item):
    """What this game's save was when both sides last had the same, or None."""
    return read_state(home/"agreed.json", {}, good=dicts("saves", "past")).get("saves", {}).get(item.title + "|" + item.suffix)


class Sync:
    def __init__(self, card, store, home):
        self.card, self.store, self.home = card, store, home
        self.path = home/"agreed.json"
        # {"GBA/Game.gba|.srm": MD5}. It belongs to one server and one sign-in.
        record = read_state(self.path, {}, good=lambda value: dicts("saves", "past")(value) and
                            texts(list(value.get("saves", {}).values())) and all(map(texts, value.get("past", {}).values())))
        self.base = record.get("saves", {}) if record.get("server") == store.identity else {}
        # Those before it. One that turns up again comes from an older copy.
        self.past = record.get("past", {}) if self.base else {}
        self.trusted = read_state(home/"cores.json", [])

    def agree(self, item, both):
        key = item.title + "|" + item.suffix
        if self.base.get(key) == both:
            return False
        self.past[key] = earlier(both, self.base.get(key), self.past.get(key, ()))
        self.base[key] = both
        write_state(self.path, {"server": self.store.identity, "saves": self.base, "past": self.past})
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
        item.action, item.why = decide(item.here, there and (there.digest or "?"), base, other, self.older(item))
        if item.unsure and there and item.action == SEND:
            item.action, item.why = ASK, "both changed"
        return item

    def older(self, item):
        """Is the save there one that this handheld had and went on from?"""
        return bool(item.there and item.there.digest) and item.there.digest[:12] in self.past.get(item.title + "|" + item.suffix, ())

    def same_core(self, item):
        """Written by birdOS's own core, or by one the person said yes to for
        this system, as long as the size matches the save here."""
        wrote = ios.canonical(item.there.core)
        if wrote == ios.canonical(item.core):
            return True
        # That yes was for the usual emulator's place.
        return not item.other and [item.system, wrote] in self.trusted and (item.suffix == ".zip" or item.size in (-1, item.there.size))

    def plan(self, titles=None, note=lambda text: None):
        """Every game either side has a save for. One game after playing it."""
        self.card.finish()
        items = {}
        if titles is None:
            for item in self.card.saved():
                items[item.title, item.suffix] = item
        else:
            titles = [t for game in titles if game.split("/")[0] in self.card.routes for t in self.card.entries(game)]
            for title in titles:
                if not self.card.shut(title.split("/")[0]):
                    for suffix in self.card.slots(title):
                        item = self.card.seen(title, suffix)
                        if item and item.here:
                            items[title, suffix] = item
        note("compare")
        for item in self.store.attach(self.card, items, titles):
            yield self.judge(item)

    def fetch(self, item):
        data = self.store.get(item.there)
        got = digest(item.suffix, data)
        ios.check(item.there.digest in (None, got), "the save arrived damaged")
        clock = self.store.get_clock(item.there)
        self.card.replace(item, data, item.there.when, clock)
        self.agree(item, got)
        self.store.have(item.there, got)

    def send(self, item, over=False):
        """`over`: the person chose this save. Keep a copy of the other one."""
        if over and item.there:
            data = self.store.get(item.there)
            self.card.keep(item, item.suffix, data, item.there.when, "there")
        data, when = self.card.read(item)
        ios.check(data and digest(item.suffix, data) == item.here, "the save changed meanwhile")
        clock = self.card.read(item, clock=True)
        self.store.put(item, data, when, clock[0], over)
        self.agree(item, item.here)

    def answer(self, item, mine):
        """The person looked at both. The other one is kept either way."""
        if mine:
            self.send(item, over=True)
            if item.unsure:
                self.card.alike(item)
        else:
            if item.why == "other core" and not item.other:
                self.trusted.append([item.system, ios.canonical(item.there.core)])
                write_state(self.home/"cores.json", self.trusted)
            self.fetch(item)
            if item.system not in OTHERS:
                self.card.note_newer(item.title)

    def run(self, titles=None, note=lambda *a: None):
        result = Result()
        items = list(self.plan(titles, note))
        for what, why in self.card.trouble.items():
            if why:
                result.failed.append((Item(what if "/" in what else f"{what}/{what}", "", "", ""), why))
        work, bad = [i for i in items if i.action in (SEND, FETCH)], None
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
            note(item.action, n, len(work), item.said)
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
            except OSError as error:
                if error.errno not in ONE_FILE:
                    raise
                bad = error
                result.failed.append((item, "The card gave an error for it."))
        if bad and bad.errno == errno.EIO and not (result.sent or result.fetched or result.same):
            raise bad               # not one worked: that is the card
        # All of them, not only what came just now: a run may have been cut.
        for title in sorted({item.title for item in items if item.other}):
            if title not in self.card.trouble:
                self.card.note_newer(title)
        return result


class Moved(Exception):
    """The store has something newer than what was compared."""
