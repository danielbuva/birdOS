#!/usr/bin/env python3
"""Index any birdOS card's library: sort files into birdOS folders, then
write the runtime catalogue the launcher reads.

birdOS used to compile one person's library into the launcher. This tool makes
the library a property of the card instead:

1. Sort loose files (optional, on by default): a ``.gba`` dropped straight
   into ``ROMS`` goes into ``ROMS/GBA``. No folder is ever renamed. A folder
   of another name (``megadrive``, ``psx``, ``Music``) is listed as it is,
   under the folder birdOS knows it by (``as_folders``). Only same-filesystem
   renames are used, nothing is ever overwritten or deleted, and every move is
   appended to ``Bird/library/moves.tsv``.
2. Scan incrementally. ``Bird/library/index-state.json`` remembers each
   folder's modification time and matching names. A folder whose mtime is
   unchanged is not listed again, so an unchanged library costs one stat per
   folder. Adding or removing a file changes its folder's mtime, so only that
   folder is re-listed.
3. Write ``Bird/state/library.catalog`` atomically, and only when its content
   identity changed. The launcher compares that identity with the catalogue
   compiled into it and reads nothing more when they match.
4. Follow renamed files in the lists a person keeps (favorites, recent and
   collections): see ``follow_renames``.
5. Make a game of its own from a patch dropped beside a game (docs/PATCHES.md,
   ``bird-patch.py``). Only a folder that is listed is looked at, so an
   unchanged library pays nothing.
6. Choose mGBA, once, for a Game Boy cartridge with a tilt sensor: see
   ``cart_cores``.

The catalogue model, display names, ordering and binary format all come from
``generate-launcher-catalog.py``; this tool only replaces its full-tree walk.
It runs on the device (in the background after boot, see supervisor.sh) and on
a Mac against a mounted card: ``./bird-library-index.py /Volumes/BIRD-DATA``.
"""

from __future__ import annotations

import argparse
import contextlib
import errno
import hashlib
import importlib.util
import json
import operator
import os
import pathlib
import re
import stat
import struct
import sys
import time
import typing
import unicodedata
from collections.abc import Iterator

HERE = pathlib.Path(__file__).resolve().parent


def load_generator():
    for candidate in (
        HERE / "generate-launcher-catalog.py",
        HERE / "bird-catalog-format.py",
    ):
        if candidate.is_file():
            spec = importlib.util.spec_from_file_location(
                "bird_catalog_generator", candidate
            )
            if spec is None or spec.loader is None:
                break
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
            return module
    raise SystemExit("birdOS catalog generator not found beside the indexer")


CATALOG = load_generator()

STATE_VERSION = 3
# A folder modified this close to the scan start may change again within the
# filesystem's timestamp granularity (10 ms on exFAT, 2 s on FAT). Never trust
# such an mtime for the next run.
RACY_MTIME_NS = 2_000_000_000

# Folder names other layouts use, matched case-insensitively. Ambiguous names
# ("arcade", "atari", "pc") and tool folders ("PortMaster", "bios") are
# deliberately absent: they stay exactly where they are.
ROM_ALIASES: dict[str, tuple[str, ...]] = {
    "32X": ("sega32x", "sega 32x", "32x", "sega32xjp", "sega32xna"),
    "A2600": ("atari2600", "atari 2600", "2600"),
    "A5200": ("atari5200", "atari 5200", "5200"),
    "A7800": ("atari7800", "atari 7800", "7800"),
    "AMIGA": ("commodore amiga", "amiga500", "amiga1200"),
    "ARDUBOY": (),
    "ATARI800": ("atari 800", "a800", "atari 8-bit", "eighthundred", "xegs"),
    "ATARIST": ("atari st", "atari-st"),
    "ATOMISWAVE": ("atomiswave", "awave"),
    "C64": ("commodore 64", "commodore64"),
    "CAVESTORY": ("cave story",),
    "SCUMMVM": ("scumm",),
    "EASYRPG": ("rpg maker", "rpgmaker"),
    "CHANNELF": ("channel f", "fairchild"),
    "PC88": ("pc-8800", "pc8800", "pc 88"),
    "PC98": ("pc-9800", "pc9800", "pc-9801"),
    "X1": ("sharp x1", "sharpx1"),
    "VIC20": ("vic20", "vic-20", "commodore vic-20"),
    "PLUS4": ("plus4", "c16", "commodore plus4"),
    "C128": ("commodore 128", "commodore128"),
    "PET": ("commodore pet",),
    "3DO": ("panasonic 3do", "3do interactive"),
    "J2ME": ("java", "j2me phone"),
    "WOLF": ("wolfenstein", "wolf3d", "wolfenstein 3d"),
    "OUTRUN": ("out run", "cannonball"),
    "ONSCRIPTER": ("onscripter", "nscripter"),
    "APPLE2": ("apple ii", "apple 2", "apple-ii"),
    "DAPHNE": ("daphne", "laserdisc", "hypseus"),
    "CHIP8": ("chip-8", "chip 8", "chai", "schip"),
    "COLECO": ("colecovision",),
    "CPC": ("amstradcpc", "amstrad cpc", "amstrad"),
    "CPS1": ("cps-1", "capcom cps1", "capcom cps i"),
    "CPS2": ("cps-2", "capcom cps2", "capcom cps ii"),
    "CPS3": ("cps-3", "capcom cps3", "capcom cps iii"),
    "DOOM": ("prboom",),
    "DOS": ("msdos", "ms-dos", "dosbox"),
    "DREAMCAST": ("dc", "sega dreamcast"),
    "FBNEO": ("fba", "finalburn", "finalburn neo", "fbalpha", "fb neo"),
    "FC": ("nes", "famicom", "fds", "nintendo entertainment system"),
    "GB": ("gameboy", "game boy"),
    "GBA": ("gameboy advance", "game boy advance"),
    "GBC": ("gameboy color", "game boy color"),
    "GG": ("gamegear", "game gear", "sega game gear"),
    "GW": ("gameandwatch", "game and watch", "game & watch"),
    "HBMAME": (),
    "INTV": ("intellivision",),
    "LYNX": ("atarilynx", "atari lynx"),
    "MAME": ("mame2003", "mame2003plus", "mame2003-plus", "mame 2003 plus",
             "varcade"),    # Anbernic: upright arcade games, the same sets as in its MAME folder
    "MD": ("megadrive", "mega drive", "genesis", "sega genesis", "smd", "megadrivejp"),
    "MEGADUCK": ("mega duck", "duck"),
    "MS": ("sms", "mastersystem", "master system", "sega master system", "mark3"),
    "MSX": ("msx1", "msx2", "msx2+", "msxturbor"),
    "N64": ("nintendo 64", "nintendo64"),
    "NAOMI": (),
    "NDS": ("ds", "nintendo ds"),
    "NEOCD": ("neogeocd", "neo geo cd", "neo-geo cd", "neogeocdjp"),
    "NEOGEO": ("neo geo", "neo-geo"),
    "NGP": ("ngpc", "neo geo pocket", "neogeo pocket", "neo geo pocket color"),
    "ODYSSEY2": ("odyssey", "o2em", "videopac", "magnavox odyssey 2"),
    "OPENBOR": (),
    "PCE": ("pcengine", "pc engine", "tg16", "tg-16", "turbografx16", "turbografx-16", "turbografx"),
    "PCECD": ("pcenginecd", "pc engine cd", "tg16cd", "turbografx-cd", "turbografx cd",
              "turbografxcd", "tgcd", "tg-cd"),
    "PICO": ("pico8", "pico-8"),
    "POKEMINI": ("pokemon mini", "pokémon mini", "poke", "pkm"),
    "PS": ("psx", "ps1", "playstation", "sony playstation"),
    "PSP": ("playstation portable",),
    "Ports": (),
    "QUAKE": ("tyrquake",),
    "SATURN": ("sega saturn", "saturnjp"),
    "SEGACD": ("sega cd", "megacd", "mega cd", "mega-cd", "mdcd", "megacdjp"),
    "SEGAPICO": ("sega pico",),
    "SG1000": ("sg-1000", "sega sg-1000"),
    "SGB": ("super game boy", "supergameboy"),
    "SNES": ("sfc", "super nintendo", "super famicom", "supernintendo",
             "satellaview", "snes-msu1", "snesna"),
    "SUPERGRAFX": ("super grafx", "sgfx", "sgx"),
    "SUPERVISION": ("supa", "watara", "watara supervision"),
    "TIC80": ("tic-80",),
    "UZEBOX": (),
    "VB": ("virtualboy", "virtual boy"),
    "VECTREX": (),
    "VIRCON32": (),
    "WASM4": ("wasm-4",),
    "WS": ("wonderswan", "wsc", "wonderswan color", "wonderswancolor", "wswan", "wswanc"),
    "X68000": ("sharp x68000", "x68k"),
    "ZX81": ("zx-81", "sinclair zx81"),
    "ZXS": ("zxspectrum", "zx spectrum", "spectrum"),
}
MEDIA_ALIASES: dict[str, tuple[str, ...]] = {
    "LISTEN": ("music", "audio", "songs", "podcasts", "audiobooks"),
    "READ": ("books", "ebooks", "e-books"),
    "WATCH": ("video", "videos", "movies", "films", "tv", "shows"),
}
# Extensions that look like content but are too generic to place by suffix.
ROUTING_EXCLUDED_EXTENSIONS = frozenset((".png", ".sh"))


def unique_extension_routes(
    groups: list[tuple[str, tuple[str, ...]]],
) -> dict[str, str]:
    owners: dict[str, set[str]] = {}
    for directory, extensions in groups:
        for extension in extensions:
            owners.setdefault(extension, set()).add(directory)
    return {
        extension: next(iter(directories))
        for extension, directories in owners.items()
        if len(directories) == 1 and extension not in ROUTING_EXCLUDED_EXTENSIONS
    }


# Folders people choose: of their endings only these place a loose file, so a
# shared ending keeps its usual home (.pak OpenBOR, .pce PC Engine, .tzx ZX).
ROUTE_ONLY = {
    # A loose Game Boy game belongs in GB.
    "SGB": (".sgb",), "SUPERGRAFX": (".sgx",), "QUAKE": (), "CAVESTORY": (),
    "SEGAPICO": (), "EASYRPG": (".easyrpg",), "ATARI800": (".atr", ".xex", ".xfd", ".atx"),
    "X68000": (".xdf", ".hdf", ".2hd"), "ATARIST": (".msa", ".stx"),
    # A loose Commodore 64 or X68000 game stays one; the other machines take only what is theirs.
    "VIC20": (".20", ".40", ".60", ".a0", ".b0"), "PLUS4": (), "C128": (".d71", ".d81"), "PET": (".d80", ".d82"),
    "PC88": (".u88", ".t88", ".cmt"), "PC98": (".d98", ".98d", ".fdi", ".fdd", ".hdi", ".thd", ".nhd", ".hdd"),
    "X1": (".dx1", ".2d", ".dup"), "DAPHNE": (), "APPLE2": (".do", ".nib", ".woz", ".2mg"),
}
ROM_ROUTES = unique_extension_routes(
    [(system.directory, ROUTE_ONLY.get(system.directory, system.extensions))
     for system in CATALOG.SYSTEMS]
)
MEDIA_ROUTES = unique_extension_routes(
    [(kind.directory, kind.extensions) for kind in CATALOG.MEDIA_KINDS]
)

# ---- a card made for another system, or by hand (docs/SECOND_CARD.md) ----
DEVICE_DATA = pathlib.Path("/storage/bird-data")
DEVICE_ROMS = pathlib.Path("/storage/roms")    # the games' own mount, which every address names
DEVICE_MEDIA = pathlib.Path("/storage/media")
SECOND_CARD = pathlib.Path("/run/bird/second-card.json")
GAME_ROOTS = ("roms", "games", "retropie/roms", "batocera/roms")
MAKERS = re.compile(r"^(?:nintendo|sega|sony|nec|atari|snk|bandai|commodore|sinclair|mattel|gce|coleco|amstrad)"
                    r"(?: - | )")
ROM_NAMES = {alias.casefold(): directory for directory, aliases in ROM_ALIASES.items()
             for alias in (directory, *aliases)}
MEDIA_NAMES = {alias.casefold(): directory for directory, aliases in MEDIA_ALIASES.items()
               for alias in (directory, *aliases)}


def system_for(name: str) -> str | None:
    """The birdOS folder for a system folder of any other card."""

    folded = unicodedata.normalize("NFC", name).casefold().strip()
    if folded in ROM_NAMES:
        return ROM_NAMES[folded]
    tag = re.search(r"\(([^()]+)\)$", folded)      # MinUI: Game Boy (GB)
    if tag and tag[1] in ROM_NAMES:
        return ROM_NAMES[tag[1]]
    return ROM_NAMES.get(MAKERS.sub("", folded))   # No-Intro: Nintendo - Game Boy


class Found(typing.NamedTuple):
    root: str                               # ROMS or MEDIA
    directory: str                          # the birdOS folder
    label: str                              # what it is called over there
    path: pathlib.Path
    extensions: tuple[str, ...] | None      # loose files only: these, not deeper


def find_libraries(top: pathlib.Path) -> list[Found]:
    """Every folder of games or media on a card, as it is. Nothing is moved.
    Ports are left out: they are programs that write beside themselves."""

    def look(path: pathlib.Path) -> list[os.DirEntry]:
        try:
            return list_dir(path)
        except OSError as error:
            if path == top:
                raise
            print(f"library index: left out {path}: {error.strerror}")    # and only that folder
            return []

    def folders(path: pathlib.Path) -> list[os.DirEntry]:
        return sorted((e for e in look(path) if not hidden(e.name) and e.is_dir(follow_symlinks=False)),
                      key=lambda e: e.name)

    def below(path: pathlib.Path, name: str) -> list[pathlib.Path]:
        places = [path]
        for part in name.split("/"):
            places = [pathlib.Path(e.path) for p in places for e in folders(p) if e.name.casefold() == part]
        return places

    found: list[Found] = []
    games = [place for name in GAME_ROOTS for place in below(top, name)]
    for root, places, name_of, routes in (
        ("ROMS", games + [top], system_for, ROM_ROUTES),
        ("MEDIA", below(top, "media") + [top], lambda n: MEDIA_NAMES.get(n.casefold()), MEDIA_ROUTES),
    ):
        for place in places:
            for entry in folders(place):
                directory = name_of(entry.name)
                if directory is None and root == "ROMS" and place != top and entry.name.casefold() == "arcade":
                    directory = "FBNEO"     # its owner can't rename it for us
                if directory not in (None, "Ports"):
                    found.append(Found(root, directory, entry.name.casefold(), pathlib.Path(entry.path), None))
            loose: dict[str, set[str]] = {}
            for entry in look(place):
                suffix = os.path.splitext(entry.name)[1].lower()
                if suffix in routes and not hidden(entry.name) and entry.is_file(follow_symlinks=False):
                    loose.setdefault(routes[suffix], set()).add(suffix)
            found += [Found(root, directory, "files", place, tuple(sorted(suffixes)))
                      for directory, suffixes in sorted(loose.items())]
    return found


def named_file(path: pathlib.Path, text: bytes, tracks: list | None = None) -> pathlib.Path | None:
    """The first file a disc's list names, as named_file() in bird-owner.h reads it."""

    text = text.split(b"\0")[0].removeprefix(b"\xef\xbb\xbf")
    if path.suffix.lower() == ".cue":
        found = re.search(rb"(?:^|[\r\n])[ \t]*FILE[ \t]+(?:\"([^\"\r\n]+)|([^\" \t\r\n]+))", text, re.I)
    elif path.suffix.lower() == ".m3u":
        found = re.search(rb"(?:^|[\r\n])([^#|\r\n][^|\r\n]*)", text)
    else:
        return None
    if not found or (name := found[1] or found[2]).startswith(b"/"):
        return None
    named = path.parent / os.fsdecode(name.replace(b"\\", b"/"))
    beside = [path.with_suffix(suffix) for suffix in (".bin", ".img", ".iso")]
    for file in [named, *beside]:
        if file.is_file():
            return file
        if tracks is not None:
            # A later copy here would take precedence over the fallback.
            tracks.append((file, None))
    return None


def fingerprint(path: pathlib.Path, depth: int = 0, tracks: list | None = None) -> bytes:
    """A game's size and eight pieces of it, and the same of the first file a
    disc's list names: the lists of two discs can read the same. bird-owner.h
    judges a save's owner by the same facts."""

    with open(path, "rb", buffering=0) as file:
        status = os.fstat(file.fileno())
        size = status.st_size
        if depth and tracks is not None:
            tracks.append((path, status))
        pieces = [struct.pack("<Q", size)]
        span = max(0, size - 4096)
        last = -1
        for piece in range(8):
            offset = span * piece // 7
            # Short lists and cue sheets have eight identical samples.
            if offset != last:
                if offset:
                    file.seek(offset)
                sample = file.read(4096)
                if len(sample) != min(size, 4096):
                    raise OSError(errno.EIO, "short read", str(path))
                last = offset
            pieces.append(sample)
    if depth < 2 and (other := named_file(path, pieces[1], tracks)):
        pieces.append(fingerprint(other, depth + 1, tracks))
    return b"".join(pieces)


class SecondCard:
    """What is attached now. Its folders are read again each time: Windows
    leaves a folder's time alone when a file is copied into it on such a card."""

    PAIR_VERSION = 2

    def __init__(self, source: pathlib.Path | None, state: dict, gate, started_ns: int) -> None:
        self.id, self.roots = None, []
        try:
            facts = json.loads(source.read_text(encoding="utf-8")) if source else {}
        except (OSError, ValueError):
            facts = {}
        if facts.get("roots"):
            self.id, self.roots = facts["id"], facts["roots"]
        old = state.get("second") if isinstance(state.get("second"), dict) else {}
        self.same_id = old.get("id") == self.id
        old = old if self.same_id else {}
        self.old = old.get("dirs", {})
        self.scanner = Scanner({}, gate, started_ns)
        self.scanner.links = False
        self.gate = gate
        # Keep comparisons until one of the files changes.
        self.compared = old.get("compared", {})
        # Older indexes could omit an unreadable pair or check only
        # one of several copies. Even an empty table may need one pass.
        if not isinstance(self.compared, dict) or (self.id and old.get("pair_version") != self.PAIR_VERSION):
            self.compared, self.same_id = {}, False
        self.twins: dict[str, list] = {}
        self.stale: set[str] | None = None
        self.unlisted: list[str] = old.get("unlisted", [])
        self.listed, self.said = 0, old.get("said")
        self.row = source and source.with_suffix(".txt")
        self.trouble = [] if facts.get("readable", True) else [
            "everything: only exFAT, FAT32 and ext4 cards can be read"]
        self.facts = facts
        self.unread = False                     # a game could not be read: it, or the whole card?
        self.own_games: list[tuple] = []        # for other_saves.py
        self.addressed: list[tuple] = []        # for other_lists.py
        self.found = []
        for root, directory, label, path, only in self.roots:
            kinds = CATALOG.SYSTEMS if root == "ROMS" else CATALOG.MEDIA_KINDS
            extensions = next(kind.extensions for kind in kinds if kind.directory == directory)
            self.found.append((root, directory, label, pathlib.Path(path), self.scanner.walk(
                pathlib.Path(path), f"{root}/{directory}/{label}", tuple(only or extensions), not only)))
        self.trouble += [f"{key.split('/', 2)[2]}/ (can't be read)" for key in sorted(self.scanner.unread)]
        self.unread = bool(self.scanner.unread)

        if self.said == "same":  # Older caches said this for empty folders too.
            self.sum_up()
        self.previous_said = self.said

    def names(self) -> dict:
        return {key: names for key, (_, *names) in self.scanner.new.items()}

    def state(self) -> dict | None:
        return self.id and {"id": self.id, "dirs": self.names(), "unlisted": self.unlisted, "said": self.said,
                            "compared": self.twins, "pair_version": self.PAIR_VERSION}

    def sum_up(self) -> None:
        """What the row in Settings > System > Storage says."""
        if self.unlisted and self.unlisted[0].startswith("everything"):
            self.said = "full"
        elif self.listed or self.unlisted:
            self.said = f"{'some' if self.unlisted else 'files'} {self.listed}"
        else:
            # The iterators in self.found are always truthy, even if empty.
            self.said = "same" if any(files for _, _, files in self.scanner.new.values()) else "empty"

    def tell(self) -> None:
        if self.id and self.said:
            data = f"{self.said}\n".encode()
            # The status in /run can be missing or back to "reading" even
            # when the result on the card is unchanged.
            if self.said == self.previous_said and len(data) < 32:
                try:
                    with self.row.open("rb", buffering=0) as current:
                        if current.read(len(data) + 1) == data:
                            return
                except OSError:
                    pass
            CATALOG.write_atomic(self.row, data)

    @staticmethod
    def marks(top: pathlib.Path, files: list) -> list:
        """Keep only names within the current library, including any disc tracks."""
        marks = []
        for path, status in files:
            try:
                relative = path.relative_to(top)
            except ValueError:
                return []
            # Even "folder/../track" needs that folder to exist. A shorter
            # spelling cannot prove that a disc list can still open the file.
            if ".." in relative.parts:
                return []
            name = relative.as_posix()
            marks.append([name, None, None] if status is None else [name, status.st_size, status.st_mtime_ns])
        return marks

    def current(self, pair, first: pathlib.Path, other: pathlib.Path, rest: str,
                by_name: bool = False) -> bool:
        # Older caches lack the original spelling and the disc tracks. Compare
        # those pairs once more, even if the folders still have the same names.
        if not (isinstance(pair, list) and len(pair) == 3 and isinstance(pair[2], bool)):
            return False
        for files, top, expected, group in ((pair[0], first, None, by_name), (pair[1], other, rest, False)):
            # Either the files with one name or a disc and up to four
            # candidates at each of two levels.
            limit = CATALOG.CATALOG_ENTRY_INDEX_CAPACITY if group else 9
            if not isinstance(files, list) or not 1 <= len(files) <= limit:
                return False
            for i, mark in enumerate(files):
                if i and i % 256 == 0:
                    self.gate.wait()
                if not isinstance(mark, list) or len(mark) != 3:
                    return False
                name, size, stamp = mark
                if not isinstance(name, str) or any(p in ("", ".", "..") for p in name.split("/")):
                    return False
                if i == 0 and expected is not None and name != expected:
                    return False
                try:
                    if i and not group and size is None and stamp is None:
                        if (top / name).is_file():
                            return False
                        continue
                    status = os.stat(top / name)
                except (OSError, ValueError):
                    return False
                if status.st_size != size or status.st_mtime_ns != stamp:
                    return False
        return True

    def named_copies(self, mine: list[pathlib.Path], theirs: pathlib.Path, size: int) -> tuple[list, bool]:
        """One equal file proves a match. A difference needs every copy."""
        checked = []
        failed = sample = None
        for i, path in enumerate(mine):
            if i and i % 256 == 0:
                self.gate.wait()
            try:
                status = os.stat(path)
                checked.append((path, status))
                if status.st_size != size:
                    continue
                local = fingerprint(path)
            except OSError as error:
                failed = error
                continue
            if sample is None:
                sample = fingerprint(theirs)
            if local == sample:
                return [(path, status)], True
        if failed:
            raise failed
        return checked, False

    def same_game(self, key: str, first: pathlib.Path, other: pathlib.Path,
                  mine: pathlib.Path | list[pathlib.Path], theirs: pathlib.Path) -> bool:
        group = isinstance(mine, list)
        old = self.compared.get(key)
        if old:
            if self.stale is None:
                current = self.current(old, first, other, theirs.relative_to(other).as_posix(), group)
            else:
                current = key not in self.stale
            if current:
                # Another folder can now supply a copy under the same name.
                if group and old[2]:
                    current = (first / old[0][0][0]) in mine
                elif group:
                    current = len(old[0]) == len(mine) and all(
                        m[0] == p.relative_to(first).as_posix() for m, p in zip(old[0], mine))
                else:
                    current = old[0][0][0] == mine.relative_to(first).as_posix()
            if current:
                self.twins[key] = old
                return old[2]
        self.gate.wait()
        # An interrupted read must leave the pair due for another check.
        self.twins[key] = []
        b = os.stat(theirs)
        right = [(theirs, b)]
        if group:
            left, same = self.named_copies(mine, theirs, b.st_size)
        else:
            a = os.stat(mine)
            left = [(mine, a)]
            same = (a.st_size == b.st_size and
                    fingerprint(mine, tracks=left) == fingerprint(theirs, tracks=right))
        self.twins[key] = [self.marks(first, left), self.marks(other, right), same]
        return same

    def unchanged(self, paths: "Paths") -> bool:
        now = self.scanner.new
        if not self.same_id or not isinstance(self.old, dict) or len(now) != len(self.old):
            return False
        # The first folder to supply a second-card name wins. Comparing
        # dictionaries alone would miss a change in that order.
        for (key, entry), (before, names) in zip(now.items(), self.old.items()):
            if key != before or entry[1:] != names:
                return False
        if self.compared:
            roots = {(root, directory, label): top for root, directory, label, top, _ in self.found}
            # Finish the pass after a change. On a rebuild we can reuse
            # the other pairs without asking the cards for their times again.
            self.stale = set()
            for i, (key, pair) in enumerate(self.compared.items()):
                if i % 256 == 0:
                    self.gate.wait()
                parts = key.split("/", 3)
                top = roots.get(tuple(parts[:3]))
                first = paths.roms if parts[0] == "ROMS" else paths.media
                if (len(parts) != 4 or top is None
                        or not self.current(pair, first, top, parts[3], parts[1] in BY_NAME)):
                    self.stale.add(key)
            return not self.stale
        return True

    @staticmethod
    def key(name: str, by_name: bool = False) -> str:
        name = unicodedata.normalize("NFC", name).casefold()
        return os.path.splitext(name.rsplit("/", 1)[-1])[0] if by_name else name

    def overlap_keys(self, root, directory, first, shown, by_name=False) -> set[str] | None:
        """If the other card has fewer files here, keep just its possible
        matches. Otherwise the first card already has the shorter list."""
        other = [(top, files) for r, d, _, top, files in self.found if (r, d) == (root, directory)]
        local = [first, *(files for _, files in shown)]
        if not all(isinstance(files, ScannedFiles) for files in local) or not all(
                isinstance(files, ScannedFiles) for _, files in other):
            return None  # An ordinary iterator can be read only once.
        if sum(files.count for _, files in other) >= sum(files.count for files in local):
            return None
        return {self.key(rest, by_name) for top, files in other for _, rest in relative_files(files, top)}

    def files(self, root: str, directory: str, first_root: pathlib.Path,
              first: dict[str, pathlib.Path | list[pathlib.Path]], by_name: bool = False):
        """(file, path inside the birdOS folder). A game that is on both cards
        is there once. by_name: this system's saves go by file name alone."""

        prefix = f"/storage/{root.lower()}/{directory}/"
        second: set[str] = set()
        for at_root, at_directory, label, top, files in self.found:
            if (at_root, at_directory) != (root, directory):
                continue
            for path, rest in relative_files(files, top):
                name = self.key(rest, by_name)
                inside = f".sd2/{label}/{rest}"
                try:
                    CATALOG.checked_catalog_path(prefix + inside, "second card")
                    if name in second:
                        self.unlisted.append(f"{label}/{rest} (this card has it twice)")
                        continue
                    if name in first:
                        if by_name:
                            # Only the first folder on this card can claim
                            # the name. Compare that game with each local copy.
                            second.add(name)
                        pair = f"{root}/{directory}/{label}/{rest}"
                        if self.same_game(pair, first_root, top, first[name], path):
                            if root == "ROMS":
                                self.own_games.append((directory, f".sd2/{label}/{rest}", path, rest))
                                mine = first[name]
                                if by_name:     # several games of the name: the one that matched
                                    matched = self.twins[pair][0]
                                    mine = first_root / matched[0][0] if matched else mine[0]
                                self.addressed.append((directory, path, mine, inside))
                            continue
                        if by_name:
                            self.unlisted.append(f"{label}/{rest} (another game on the first card has its name)")
                            continue
                except (OSError, UnicodeError, SystemExit) as error:
                    self.unread |= isinstance(error, OSError)
                    self.unlisted.append(f"{label}/{rest!a} (can't be read)")
                    continue
                second.add(name)
                if root == "ROMS" and name not in first:
                    self.own_games.append((directory, f".sd2/{label}/{rest}", path, rest))
                if root == "ROMS":
                    self.addressed.append((directory, path, None, inside))
                self.listed += 1
                yield path, inside, name in first


def schema_digest() -> str:
    """Changing what the generator indexes invalidates every cached folder."""

    material = repr(
        (
            # Display-name and ordering rules affect the catalogue even when
            # no folder or extension changed since the previous release.
            hashlib.sha256(pathlib.Path(CATALOG.__file__).read_bytes()).digest(),
            [
                (s.directory, s.name, s.extensions, s.launcher, s.core)
                for s in CATALOG.SYSTEMS
            ],
            [(k.directory, k.extensions, k.launcher, k.core) for k in CATALOG.MEDIA_KINDS],
            sorted(CATALOG.IGNORED_DIRECTORY_NAMES),
            STATE_VERSION,
        )
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:16]


class Paths:
    def __init__(self, data_root: pathlib.Path, catalog: pathlib.Path | None) -> None:
        self.data_root = data_root
        self.roms = data_root / "ROMS"
        self.media = data_root / "MEDIA"
        self.library = data_root / "Bird" / "library"
        self.state = self.library / "index-state.json"
        self.inventory = self.library / "inventory.tsv"
        self.report = self.library / "report.txt"
        self.moves = self.library / "moves.tsv"
        self.lock = self.library / ".index.lock"
        self.catalog = catalog or data_root / "Bird" / "state" / "library.catalog"


class ContentGate:
    """Pause while a game or app runs: launch latency beats indexing."""

    def __init__(self, pattern: str | None) -> None:
        self.pattern = pattern
        self.paused_seconds = 0.0

    def wait(self) -> None:
        if not self.pattern:
            return
        directory, _, glob = self.pattern.rpartition("/")
        root = pathlib.Path(directory)
        while any(True for _ in root.glob(glob)):
            started = time.monotonic()
            time.sleep(1.0)
            self.paused_seconds += time.monotonic() - started


def hidden(name: str) -> bool:
    return (name.startswith(".") or name.casefold() in CATALOG.IGNORED_DIRECTORY_NAMES
            or name.casefold() in {"system volume information", "$recycle.bin"})


def list_dir(path: pathlib.Path) -> list[os.DirEntry]:
    try:
        with os.scandir(path) as iterator:
            return list(iterator)
    except (FileNotFoundError, NotADirectoryError):
        return []


def find_child(entries: list[os.DirEntry], name: str) -> os.DirEntry | None:
    folded = name.casefold()
    exact = [entry for entry in entries if entry.name == name]
    if exact:
        return exact[0]
    for entry in entries:
        if entry.name.casefold() == folded:
            return entry
    return None


class Normalizer:
    def __init__(self, paths: Paths, dry_run: bool) -> None:
        self.paths = paths
        self.dry_run = dry_run
        self.moves: list[tuple[str, str]] = []
        self.conflicts: list[str] = []
        self.unsorted: list[str] = []

    def relative(self, path: pathlib.Path) -> str:
        return path.relative_to(self.paths.data_root).as_posix()

    def move(self, source: pathlib.Path, target: pathlib.Path) -> bool:
        if os.path.lexists(target):
            self.conflicts.append(
                f"{self.relative(source)} -> {self.relative(target)} (target exists)"
            )
            return False
        if not self.dry_run:
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                # A rename inside one filesystem is atomic and never copies data.
                os.rename(source, target)
            except OSError as error:        # a file has the folder's name, say
                self.conflicts.append(f"{self.relative(source)} -> {self.relative(target)} ({error.strerror})")
                return False
        self.moves.append((self.relative(source), self.relative(target)))
        return True

    def normalize_root(
        self,
        root: pathlib.Path,
        canonical: list[str],
        names: typing.Callable[[str], str | None],
        routes: dict[str, str],
    ) -> None:
        try:
            entries = list_dir(root)
        except OSError as error:
            print(f"library index: can't read {self.relative(root)}: {error.strerror}")
            return
        for entry in entries:
            if hidden(entry.name):
                continue
            folded = entry.name.casefold()
            if entry.is_dir(follow_symlinks=False):
                if any(folded == name.casefold() for name in canonical):
                    # Same name in another case. Case-insensitive filesystems
                    # (exFAT, macOS) already resolve it; only a case-sensitive
                    # one needs the rename.
                    directory = next(n for n in canonical if n.casefold() == folded)
                    if entry.name != directory:
                        source, target = pathlib.Path(entry.path), root / directory
                        if not target.exists():
                            self.move(source, target)
                        elif not source.samefile(target):
                            self.conflicts.append(
                                f"{self.relative(source)} -> {self.relative(target)} (target exists)"
                            )
                    continue
                # A folder of another name stays as it is and is listed from there.
                if names(entry.name) is None:
                    self.unsorted.append(self.relative(pathlib.Path(entry.path)) + "/")
                continue
            if entry.is_file():
                suffix = os.path.splitext(entry.name)[1].lower()
                directory = routes.get(suffix)
                if directory is None:
                    self.unsorted.append(self.relative(pathlib.Path(entry.path)))
                    continue
                existing = find_child(entries, directory)
                folder = root / directory
                if not folder.exists() and existing:
                    folder = root / existing.name
                self.move(pathlib.Path(entry.path), folder / entry.name)

    def run(self) -> None:
        self.normalize_root(
            self.paths.roms,
            [system.directory for system in CATALOG.SYSTEMS] + ["bios", "ports"],
            rom_folder,
            ROM_ROUTES,
        )
        self.normalize_root(
            self.paths.media,
            [kind.directory for kind in CATALOG.MEDIA_KINDS],
            media_folder,
            MEDIA_ROUTES,
        )


PATCHER = pathlib.Path("/usr/share/bird/bird-patch.py")
PATCH_SUFFIXES = (".ips", ".bps", ".ups", ".xdelta", ".vcdiff", ".ppf")


class Patcher:
    """Calls bird-patch.py for a folder that holds a patch, and keeps what it
    said in Bird/library/patches.tsv, for the screens that show it."""

    def __init__(self, paths, gate: ContentGate) -> None:
        self.paths, self.gate = paths, gate
        self.table = paths.library / "patches.tsv"
        self.said: dict[str, list] = {}
        self.module = None

    def __call__(self, directory: pathlib.Path, key: str, files: list[str], patches: list[str],
                 extensions: tuple[str, ...]) -> tuple[list[str], bool]:
        parts = key.split("/")
        if parts[0] != "ROMS" or parts[-1] == "patches":
            return files, False
        if self.module is None:
            # In SYSTEM on a handheld, beside this file in the source tree.
            program = next((p for p in (HERE / "bird-patch.py", PATCHER) if p.is_file()), None)
            if program is None:
                return files, False
            spec = importlib.util.spec_from_file_location("bird_patch", program)
            self.module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.module)
        if parts[1] in self.module.NOT_PATCHED:
            return files, False
        made, rows, again = self.module.folder(
            directory, files, patches, extensions, len(parts) > 2, self.gate.wait,
            parts[1])
        self.said[key] = rows
        return sorted(files + made), again or bool(made)

    def save(self) -> None:
        """A patch that was moved away keeps its row, as long as its folder is there."""
        if not self.said:
            return
        rows, damaged = {}, False
        before = self.table.read_bytes() if os.path.lexists(self.table) else b""
        for line in before.decode("utf-8", "surrogateescape").splitlines():
            fields = line.split("\t")
            if len(fields) != 5 or "\0" in line:
                damaged |= bool(line)
            elif os.path.isdir(self.paths.data_root / fields[0]):
                rows[fields[0], fields[1]] = fields[2:]
        if damaged:
            keep_damaged(self.table, before)
        for key, said in self.said.items():
            for patch, state, game, sentence in said:
                if not any(c in patch + game for c in "\t\r\n"):
                    old = rows.get((key, patch))
                    if (state == "asks" and old and old[0].startswith("refused:")
                            and old[0] == self.module.stamp(self.paths.data_root / key / patch)):
                        continue            # already unpacked once: it does not fit
                    rows[key, patch] = [state, game, sentence]
        text = "".join("\t".join((*key, *value)) + "\n" for key, value in sorted(rows.items()))
        CATALOG.write_atomic(self.table, text.encode("utf-8", "surrogateescape"))


class ScannedFiles:
    """Revisit the folder lists already in the cache without holding every Path."""

    def __init__(self, folders, gate: ContentGate) -> None:
        self.folders, self.gate = folders, gate

    @property
    def count(self) -> int:
        return sum(len(names) for _, names in self.folders)

    def __iter__(self) -> Iterator[pathlib.Path]:
        for folder, names in self.folders:
            self.gate.wait()
            for name in names:
                yield folder / name


def relative_files(files, top: pathlib.Path) -> Iterator[tuple[pathlib.Path, str]]:
    """A model can also be built from an ordinary list of paths."""
    if isinstance(files, ScannedFiles):
        for folder, names in files.folders:
            files.gate.wait()
            prefix = "" if folder == top else folder.relative_to(top).as_posix() + "/"
            for name in names:
                yield folder / name, prefix + name
    else:
        for path in files:
            yield path, path.relative_to(top).as_posix()


class Scanner:
    """Walk the canonical folders, re-listing only folders whose mtime moved."""

    def __init__(self, cache: dict, gate: ContentGate, started_ns: int) -> None:
        self.old = cache
        self.new: dict[str, list] = {}
        self.gate = gate
        self.started_ns = started_ns
        self.listed = 0
        self.reused = 0
        self.unread: set[str] = set()   # the folders the card would not show us
        self.links = True       # off for another system's card: ext4 can link in circles
        self.patcher = None     # only for this card's own games

    def walk(
        self,
        root: pathlib.Path,
        key: str,
        extensions: tuple[str, ...],
        recursive: bool,
    ) -> ScannedFiles:
        """Check every folder now, but construct file paths only on a rebuild."""

        found = []
        pending = [(root, key)]
        while pending:
            directory, directory_key = pending.pop()
            self.gate.wait()
            cached = self.old.get(directory_key)
            if not (isinstance(cached, list) and len(cached) == 3
                    and isinstance(cached[1], list) and isinstance(cached[2], list)):
                cached = None
            try:
                mtime = os.stat(directory).st_mtime_ns
                entries = None if cached and cached[0] == mtime else list_dir(directory)
            except (FileNotFoundError, NotADirectoryError):
                continue
            except OSError as error:
                # What it held last time stays in the menu until it can be read again.
                print(f"library index: can't read {directory_key}: {error.strerror}")
                self.unread.add(directory_key)
                mtime, entries = self.started_ns, None
                cached = cached or [None, [], []]
            if entries is None:
                subdirectories, files = cached[1], cached[2]
                self.reused += 1
            else:
                subdirectories, files, patches = [], [], []
                for entry in entries:
                    if hidden(entry.name) or not (self.links or entry.name.isprintable()):
                        continue
                    if entry.is_dir(follow_symlinks=self.links):
                        subdirectories.append(entry.name)
                    elif entry.is_file(follow_symlinks=self.links):
                        suffix = os.path.splitext(entry.name)[1].lower()
                        if suffix in extensions:
                            files.append(entry.name)
                        elif suffix in PATCH_SUFFIXES:
                            patches.append(entry.name)
                subdirectories.sort()
                files.sort()
                if patches and self.patcher:
                    files, again = self.patcher(directory, directory_key, files, sorted(patches), extensions)
                    if again:           # it wrote here: the time read above is old
                        mtime = self.started_ns
                self.listed += 1
            trusted = mtime if self.started_ns - mtime > RACY_MTIME_NS else None
            self.new[directory_key] = [trusted, subdirectories, files]
            if files:
                found.append((directory, files))
            if recursive:
                for name in subdirectories:
                    pending.append((directory / name, f"{directory_key}/{name}"))

        return ScannedFiles(found, self.gate)

    def same_files(self) -> bool:
        """Compare the folders and their names without their timestamps."""
        if self.old.keys() != self.new.keys():
            return False
        for key, current in self.new.items():
            previous = self.old[key]
            if not isinstance(previous, list) or previous[1:] != current[1:]:
                return False
        return True


def is_wolfenstein(names: set) -> bool:
    return any(f"vswap.{game}" in names for game in ("wl1", "wl6", "sod", "sdm", "n3d"))


# A game that is a folder of files, of which the menu lists none: system, the
# ending of the empty file that stands for it, and which folder is one.
HOOKS = (
    ("SCUMMVM", ".scummvm", bool),           # the core finds out what the game is (scummvm-hook.patch)
    ("WOLF", ".ecwolf", is_wolfenstein),     # ecwolf-marker.patch
    ("OUTRUN", ".game", lambda names: "epr-10380b.133" in names),
    ("ONSCRIPTER", ".ons", lambda names: bool(names & {"0.txt", "00.txt", "nscript.dat", "nscript.___", "onscript.nt2"})),
)


def folder_hooks(paths: Paths, scanner: Scanner, kept: list) -> int:
    """Leave the empty file in a game folder that has none. Only folders without
    one are looked into, and nothing that exists is written over."""

    made = 0
    places = [(system, ending, is_game, f"ROMS/{system}", paths.roms / system)
              for system, ending, is_game in HOOKS]
    places += [(system, ending, is_game, f"ROMS/{system}/{AS_MARK}/{name}", paths.roms / name)
               for system, ending, is_game in HOOKS
               for root, directory, name, _ in kept if (root, directory) == ("ROMS", system)]
    for system, ending, is_game, key, top in places:
        _, subfolders, listed = scanner.new.get(key, [None, [], []])
        # Out Run is one game: its files may lie in the system's folder itself.
        games = [(name, name) for name in subfolders]
        if system == "OUTRUN" and not listed:
            games.append(("", "Out Run"))
        for below, name in games:
            path = f"{key}/{below}" if below else key
            if below and any(files for folder, (_, _, files) in scanner.new.items()
                             if folder == path or folder.startswith(f"{path}/")):
                continue
            folder = top / below
            try:
                entries = [e for e in list_dir(folder) if not hidden(e.name)]
                # An archive often unpacks as a folder inside a folder of the same game.
                for _ in range(3 if below else 0):
                    if len(entries) != 1 or not entries[0].is_dir(follow_symlinks=False):
                        break
                    folder = folder / entries[0].name
                    entries = [e for e in list_dir(folder) if not hidden(e.name)]
            except OSError:
                continue                    # it can't be read: the next run looks again
            if not is_game({e.name.lower() for e in entries if e.is_file(follow_symlinks=False)}):
                continue
            try:
                with open(folder / f"{name}{ending}", "xb"):
                    made += 1
            except OSError:
                pass                        # there already, or a name too long
    return made


# A folder keeps its own name (ES-DE's "megadrive", say). Its games are listed
# in place as MD/.as/megadrive/..., and bird-scope or the run below mounts the
# folder there, so that every launch rule and save name sees an ordinary system
# folder (docs/LIBRARY_INDEX.md). Case differences need none of this.
AS_MARK = ".as"


def rom_folder(name: str) -> str | None:
    """The birdOS folder a folder in ROMS is listed under, or None."""
    folded = name.casefold()
    if folded == "arcade":
        return "FBNEO"
    return system_for(name)


def media_folder(name: str) -> str | None:
    return MEDIA_NAMES.get(unicodedata.normalize("NFC", name).casefold())


def shown_as(root: str, name: str) -> str | None:
    """The folder a folder of another name is listed under, or None for one
    of birdOS's own names and for one that isn't listed."""
    folded = name.casefold()
    own = ([system.directory for system in CATALOG.SYSTEMS] + ["bios", "ports"] if root == "ROMS"
           else [kind.directory for kind in CATALOG.MEDIA_KINDS])
    if any(folded == one.casefold() for one in own):
        return None
    directory = rom_folder(name) if root == "ROMS" else media_folder(name)
    return None if directory == "Ports" else directory


# Folders beside the games that hold none, whatever lies in them.
NOT_GAMES = frozenset(("bios", "ports", "portmaster", "saves", "states", "savestates", "screenshots",
                       "images", "media", "covers", "manuals", "videos", "bezels", "downloaded_images",
                       "downloaded_media", "es-de", "backup", "backups", "old", "trash"))


class AsFolder(typing.NamedTuple):
    root: str                       # ROMS or MEDIA
    directory: str                  # the birdOS folder
    name: str                       # what the folder is called on the card
    extensions: tuple[str, ...]     # which of its files are listed there


# Folders only the player can name, for Settings > Games > Unknown folders
# (bird-store-screen.h reads the first file and writes the second).
UNKNOWN_FOLDERS = "unknown-folders"       # in Bird/library: name, choice, "SYSTEM=NAME;..."
FOLDER_CHOICES = "Bird/state/folder-consoles"   # name, a tab, a system, or - for no games
# The console a folder's files gave it, "name, system" a line. Not in the index
# state, which a new build or --force throws away.
FOLDER_KEPT = "Bird/state/folder-systems"
TOLD_FOLDERS = "Bird/state/folders-told"  # names the menu was told about, one a line
NOTICE_FILE = pathlib.Path("/run/bird/menu-notice")     # bird-notice.h
NOTICE_SOCKET = "\0bird-menu-level"
MENU_GLYPHS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 !&'()*,./:>?-"


class Unknown(typing.NamedTuple):
    name: str
    choice: str                     # a system, - or nothing yet
    candidates: tuple[str, ...]     # the systems that play a file in it


def keep_damaged(path: pathlib.Path, data: bytes) -> None:
    """Before a damaged file is written anew: what it held stays beside it, once."""
    if not data:
        return
    aside = path.with_name(path.name + ".damaged")
    try:
        info = aside.lstat()
    except FileNotFoundError:
        CATALOG.write_atomic(aside, data)
    else:
        if not stat.S_ISREG(info.st_mode):
            raise OSError(errno.EINVAL, os.strerror(errno.EINVAL), str(aside))
    # The catalog writer tolerates a failed directory sync. A copy that has
    # to survive the next write cannot, even on a retry after the rename.
    folder = os.open(aside.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(folder)
    finally:
        os.close(folder)


RECORD_LIMIT = 32 << 20         # a note for every game the menu's list can hold is smaller


def whole_list(path: pathlib.Path) -> bytes:
    """A list that a person keeps. OSError for one that would fill the memory."""
    with open(path, "rb", opener=lambda name, flags: os.open(name, flags | os.O_NONBLOCK)) as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise OSError(errno.EINVAL, os.strerror(errno.EINVAL), str(path))
        if info.st_size > RECORD_LIMIT:
            raise OSError(errno.EFBIG, os.strerror(errno.EFBIG), str(path))
        data = f.read(info.st_size + 1)
        if len(data) != info.st_size:
            raise OSError(errno.EIO, os.strerror(errno.EIO), str(path))
        return data


RECORD_ROW = re.compile(r'[{,] ?"([^"\\]*(?:\\.[^"\\]*)*)": ?(\[[^][{}]*\])')


def read_record(path: pathlib.Path, good) -> tuple[typing.Any, str | None]:
    """(what one of birdOS's own notes says, None), (None, None) without one, or
    (None, its text) for a damaged one, which stays beside the new one: the
    reader takes what is whole in it. OSError for one that is there and can't
    be read, which nobody may write over."""
    try:
        data = whole_list(path)
    except FileNotFoundError:
        return None, None
    with contextlib.suppress(ValueError, RecursionError):
        value = json.loads(data.decode("utf-8"))
        if good(value):
            return value, None
    print(f"library index: {path.name} is damaged")
    keep_damaged(path, data)
    return None, data.decode("utf-8", "surrogateescape")


def as_record(value) -> bytes:
    return json.dumps(value, ensure_ascii=False).encode("utf-8", "surrogatepass")


def whole_rows(text: str) -> dict[str, list]:
    """The rows "name": [...] of a damaged note that still read."""
    rows = {}
    for row in RECORD_ROW.finditer(text):
        with contextlib.suppress(ValueError):
            rows[json.loads(f'"{row[1]}"')] = json.loads(row[2])
    return rows


def folder_choices(paths: Paths, file: str = FOLDER_CHOICES) -> dict[str, str]:
    """OSError for a file that is there and can't be read: whoever asks must
    not take that for no choice."""
    try:
        text = whole_list(paths.data_root / file).decode("utf-8", "surrogateescape").replace("\r", "\n")
    except FileNotFoundError:
        return {}
    systems = {system.directory for system in CATALOG.SYSTEMS} | {"-"}
    pairs = (line.split("\t") for line in text.split("\n"))
    return {pair[0]: pair[1] for pair in pairs if len(pair) == 2 and pair[1] in systems}


def places_before(scanner: Scanner) -> dict[str, str]:
    """The console each folder of an unknown name was under in the last list."""
    systems = {system.directory for system in CATALOG.SYSTEMS}
    places: dict[str, set] = {}
    for key in scanner.old:
        parts = key.split("/", 4)
        if len(parts) == 3 and parts[0] == "ROMS" and parts[1] == "?":
            places.setdefault(parts[2], set())
        elif len(parts) == 4 and parts[0] == "ROMS" and parts[2] == AS_MARK:
            places.setdefault(parts[3], set()).add(parts[1])
    # Go by the files again if more than one console was named or an old
    # index without a sum holds a name we don't know.
    return {name: next(iter(found), "-") for name, found in places.items() if len(found) < 2 and found <= systems}


def as_folders(paths: Paths, scanner: Scanner | None = None,
               unknown: list[Unknown] | None = None,
               kept: dict[str, str] | None = None,
               choices: dict[str, str] | None = None) -> list[AsFolder]:
    """Each folder to show as it is. A folder of a known name has all of that
    system's files. One whose name says nothing goes by what is in it: a file
    whose ending only one system has names that system. With one system named,
    all of that system's files count (a .zip beside them too). With more (an
    "atari" folder), each gets the files only it can be. What the player chose
    for such a folder goes before all of that; with nothing to go by and games
    in it, it is put in `unknown`.

    A folder once given one system keeps it for the endings systems share, as
    long as a file that system plays is in it: another console's file added
    later, or its own one removed, must not move those games and their saves.
    `kept` gets what to note for the next run. `choices` stand in for a file of
    the player's choices that can't be read."""
    scanner = scanner or Scanner({}, ContentGate(None), time.time_ns())
    all_games = {system.directory: system.extensions for system in CATALOG.SYSTEMS}
    all_media = {kind.directory: kind.extensions for kind in CATALOG.MEDIA_KINDS}
    every = tuple(sorted({suffix for directory, extensions in all_games.items() if directory != "Ports"
                          for suffix in extensions} | set(ROM_ROUTES)))
    noted = {} if choices is not None else folder_choices(paths, FOLDER_KEPT)
    choices = folder_choices(paths) if choices is None else choices
    found = []
    for root, top, own in (("ROMS", paths.roms, all_games), ("MEDIA", paths.media, all_media)):
        try:
            entries = list_dir(top)
        except OSError:
            if root == "ROMS":
                raise                       # nothing is known then: the menu's list stays
            entries = []
        for entry in sorted(entries, key=lambda e: e.name):
            if hidden(entry.name) or not entry.is_dir(follow_symlinks=False):
                continue
            if directory := shown_as(root, entry.name):
                found.append(AsFolder(root, directory, entry.name, own[directory]))
                continue
            folded = entry.name.casefold()
            if (root != "ROMS" or folded in NOT_GAMES or rom_folder(entry.name) is not None
                    or any(folded == name.casefold() for name in own)):
                continue
            files = list(scanner.walk(top / entry.name, f"ROMS/?/{entry.name}", every, True))
            suffixes = {path.suffix.lower() for path in files}
            candidates = tuple(directory for directory, extensions in all_games.items()
                               if directory != "Ports" and suffixes.intersection(extensions))
            choice = choices.get(entry.name, "")
            if choice:
                # What the files had said stays noted, under the choice.
                if kept is not None and noted.get(entry.name) in candidates:
                    kept[entry.name] = noted[entry.name]
                if choice != "-":
                    found.append(AsFolder(root, choice, entry.name, all_games[choice]))
                if unknown is not None:
                    unknown.append(Unknown(entry.name, choice, candidates))
                continue
            named: dict[str, set[str]] = {}
            for suffix in suffixes.intersection(ROM_ROUTES):
                named.setdefault(ROM_ROUTES[suffix], set()).add(suffix)
            named.pop("Ports", None)
            given = noted.get(entry.name)
            if given not in candidates:
                given = next(iter(named)) if len(named) == 1 else None
            if given:
                named.setdefault(given, set())
                if kept is not None:
                    kept[entry.name] = given
            for directory, endings in sorted(named.items()):
                found.append(AsFolder(root, directory, entry.name,
                                      own[directory] if directory == given else tuple(sorted(endings))))
            if not named and candidates and unknown is not None:
                unknown.append(Unknown(entry.name, "", candidates))
    return found


def keep_systems(paths: Paths, kept: dict[str, str]) -> None:
    file = paths.data_root / FOLDER_KEPT
    data = "".join(f"{name}\t{system}\n" for name, system in sorted(kept.items())
                   if "\t" not in name and "\n" not in name).encode("utf-8", "surrogateescape")
    before = file.read_bytes() if file.is_file() else b""
    if before == data:
        return
    if any(line and not re.fullmatch(rb"[^\t\0]+\t[A-Za-z0-9]+\r?", line) for line in before.split(b"\n")):
        keep_damaged(file, before)
    file.parent.mkdir(parents=True, exist_ok=True)
    CATALOG.write_atomic(file, data)


# What ES-DE kept, when its folder or what is in it was copied over
# (~/ES-DE/{gamelists,downloaded_media}/<system>): box art for the scraper, which
# reads it where it lies, and favorites.
ES_BASES = ("ES-DE", "")
ES_MEDIA = "es-media"                   # in Bird/library: a system, a tab, its media folder
ES_IMPORTED = "Bird/state/es-de-imported.json"
ES_PATH = re.compile(r"<path>([^<]*)</path>")
ES_FAVORITE = re.compile(r"<favorite>\s*true\s*</favorite>")
ES_LIST_LIMIT = 16 << 20


def es_games(text: str) -> Iterator[str]:
    """Each game of a gamelist.xml. One that has lost its end doesn't lend its
    path to the next, and a list without any end is read once, not once a game."""
    at = 0
    while (end := text.find("</game>", at)) >= 0:
        start = max(text.rfind("<game>", at, end), text.rfind("<game ", at, end))
        if start >= 0:
            yield text[start:end]
        at = end + len("</game>")


def es_favorites(text: str) -> Iterator[str]:
    """The path of each favorite of a gamelist.xml, as it is written there."""
    import html

    for game in es_games(text):
        path = ES_PATH.search(game)
        if path and ES_FAVORITE.search(game):
            with contextlib.suppress(ValueError):       # &#9999...: Python reads no number that long
                yield html.unescape(path[1])


def es_systems(paths: Paths, kind: str) -> Iterator[tuple[str, pathlib.Path]]:
    """Each system folder of one of ES-DE's two trees, with our system for it."""
    for base in ES_BASES:
        for entry in sorted(list_dir(paths.data_root / base / kind), key=lambda e: e.name):
            if hidden(entry.name) or not entry.is_dir(follow_symlinks=False):
                continue
            folded = entry.name.casefold()
            directory = next((s.directory for s in CATALOG.SYSTEMS if s.directory.casefold() == folded),
                             None) or rom_folder(entry.name)
            if directory and directory != "Ports":
                yield directory, pathlib.Path(entry.path)


def note_es_media(paths: Paths) -> None:
    data = "".join(f"{directory}\t{folder}\n" for directory, folder in es_systems(paths, "downloaded_media")
                   ).encode("utf-8", "surrogateescape")
    listed = paths.library / ES_MEDIA
    if not data:
        listed.unlink(missing_ok=True)
    elif not listed.is_file() or listed.read_bytes() != data:
        CATALOG.write_atomic(listed, data)


def es_key(relative: str) -> str:
    """The same game in another spelling or folder has the same saves."""
    if relative.startswith(AS_MARK + "/"):
        relative = relative.partition("/")[2].partition("/")[2]
    return CATALOG.composed(relative).casefold()


def es_names(names: list[str], parent: str, wanted: dict[str, str]) -> Iterator[str]:
    """For a few favorites try their spelling in the sorted names first.
    A different case or accent needs a pass over the folder."""
    if len(wanted) * 16 < len(names):
        from bisect import bisect_left

        for key, name in wanted.items():
            if key.rpartition("/")[0] != parent:
                continue
            at = bisect_left(names, name)
            if at == len(names) or names[at] != name:
                break
            yield name
        else:
            return
    yield from names


def es_addresses(scanner: Scanner, directory: str, text: str, done: set[str]) -> Iterator[str]:
    """Keep the order of the favorites and the spelling of the menu. The
    scanner visits the system's own folder before any of its other names,
    in the same order as build_model. No card lookup per favorite."""
    wanted: dict[str, str] = {}
    for path in es_favorites(text):
        relative = path.strip().removeprefix("./")
        if all(part and not part.startswith(".") for part in relative.split("/")):
            wanted[es_key(relative)] = relative.rpartition("/")[2]
    if not wanted:
        return
    prefix = f"/storage/roms/{directory}/"
    for address in done:
        if address.startswith(prefix):
            wanted.pop(es_key(address[len(prefix):]), None)
    found: dict[str, str] = {}
    parents = {name.rpartition("/")[0] for name in wanted}
    root = f"ROMS/{directory}"
    for folder, (_, _, names) in scanner.new.items():
        if len(found) == len(wanted):
            break
        if not names or not (folder == root or folder.startswith(root + "/")):
            continue
        inside = folder[len(root) + 1:] + "/" if folder != root else ""
        parent = es_key(inside).rstrip("/")
        if parent not in parents:
            continue
        scanner.gate.wait()
        lead = parent + "/" if parent else ""
        for name in es_names(names, parent, wanted):
            key = lead + CATALOG.composed(name).casefold()
            if key in wanted and key not in found:
                found[key] = CATALOG.composed(prefix + inside + name)
                if len(found) == len(wanted):
                    break
    for key in wanted:
        if key in found and listed_path(found[key], None, ()):
            yield found[key]


def add_lines(path: pathlib.Path, addresses: list[str]) -> int | None:
    """Add to a list a person keeps what it lacks. None: it changed each time."""
    wanted = [a.encode("utf-8", "surrogateescape") for a in addresses]
    for _ in range(3):
        data = whole_list(path) if path.is_file() else None
        have = set((data or b"").split(b"\n"))
        new = [line for line in wanted if line not in have]
        if not new:
            return 0
        joined = data + b"\n" if data and not data.endswith(b"\n") else data or b""
        # Only over the list as it was read: the menu writes it too.
        if CATALOG.write_atomic(path, joined + b"".join(line + b"\n" for line in new), data):
            return len(new)
    return None


def import_es_favorites(paths: Paths, scanner: Scanner) -> int:
    """Add ES-DE's favorites to the first player's, each once: one taken off
    here stays off. A gamelist is read again only when it or a folder changed."""
    games_moved = scanner.new != scanner.old
    store = paths.data_root / ES_IMPORTED
    old, damaged = read_record(store, lambda old: (
        isinstance(old, dict) and isinstance(old.get("lists"), dict) and isinstance(old.get("added"), list)
        and all(isinstance(address, str) for address in old["added"])))
    seen, done = (old["lists"], set(old["added"])) if old else ({}, set())
    lists, found = {}, []
    for directory, folder in es_systems(paths, "gamelists"):
        gamelist = folder / "gamelist.xml"
        key = str(gamelist.relative_to(paths.data_root))
        try:
            status = gamelist.stat()
            mark = [status.st_size, status.st_mtime_ns]
            lists[key] = mark
            if status.st_size > ES_LIST_LIMIT or (seen.get(key) == mark and not games_moved):
                continue
            text = gamelist.read_text(encoding="utf-8", errors="replace")
        except OSError:
            lists.pop(key, None)  # A failed read says nothing about the favorites.
            continue
        for address in es_addresses(scanner, directory, text, done):
            # With a damaged note nobody knows which ones were taken off
            # here since. None of today's may come back.
            if damaged is None:
                found.append(address)
            done.add(address)
    added = 0
    if found:
        favorites = paths.data_root / "Bird/state/favorites.txt"
        favorites.parent.mkdir(parents=True, exist_ok=True)
        added = add_lines(favorites, found)
        if added is None:
            return 0    # nothing is noted, so the next run tries again
    if (lists or seen) and (found or lists != seen):
        store.parent.mkdir(parents=True, exist_ok=True)
        CATALOG.write_atomic(store, json.dumps({"lists": lists, "added": sorted(done)}).encode("utf-8"))
    return added


def menu_name(name: str) -> str:
    """A folder's name in the letters the menu has."""
    plain = unicodedata.normalize("NFKD", name)
    shown = "".join(c if c in MENU_GLYPHS else "?" for c in plain.upper() if not unicodedata.combining(c))
    return shown[:30].strip() or "?"


def tell_menu(name: str, notice: pathlib.Path = NOTICE_FILE, kind: str = "unknown-folder") -> bool:
    """bird_notice (bird-notice.h) from here: one line, and a word to the menu."""
    import socket

    try:
        if notice.exists() and notice.read_bytes()[:1] == b"w":
            return False    # a warning nobody has read yet stays
        temp = notice.with_name(f"{notice.name}.{os.getpid()}")
        temp.write_text(f"notice 6000 {kind} {menu_name(name)}\n", encoding="ascii")
        temp.replace(notice)
    except OSError:
        return False
    with contextlib.suppress(OSError), socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as menu:
        menu.setblocking(False)
        menu.sendto(b"Notice", NOTICE_SOCKET)
    return True


def tell_unknown(paths: Paths, unknown: list[Unknown], notice: pathlib.Path | None) -> None:
    """Keep the list the menu's row and screen go by, and have the menu name a
    folder it has not named before: one a run, each once."""
    names = {system.directory: system.name for system in CATALOG.SYSTEMS}
    listed = paths.library / UNKNOWN_FOLDERS
    text = "".join(
        f"{u.name}\t{u.choice}\t" + ";".join(sorted((f"{d}={names[d]}" for d in u.candidates),
                                                     key=lambda pair: pair.split("=")[1])) + "\n"
        for u in unknown if "\t" not in u.name and "\n" not in u.name)
    data = text.encode("utf-8", "surrogateescape")
    if not data:
        listed.unlink(missing_ok=True)
    elif not listed.is_file() or listed.read_bytes() != data:
        CATALOG.write_atomic(listed, data)
    if notice is None:
        return
    told_file = paths.data_root / TOLD_FOLDERS
    try:
        told = told_file.read_text(encoding="utf-8", errors="surrogateescape").split("\n")
    except FileNotFoundError:
        told = []
    for folder in unknown:
        if folder.choice or folder.name in told:
            continue
        if tell_menu(folder.name, notice):
            told_file.parent.mkdir(parents=True, exist_ok=True)
            told = [line for line in told if line] + [folder.name]
            CATALOG.write_atomic(told_file, ("\n".join(told) + "\n").encode("utf-8", "surrogateescape"))
        break


def scan_as(paths: Paths, scanner: Scanner, folders: list[AsFolder]) -> dict:
    return {(root, directory, name): scanner.walk(
                (paths.roms if root == "ROMS" else paths.media) / name,
                f"{root}/{directory}/{AS_MARK}/{name}", extensions, True)
            for root, directory, name, extensions in folders}


def show_as(paths: Paths, listed: dict, kernel=None, roms: pathlib.Path = DEVICE_ROMS,
            media: pathlib.Path = DEVICE_MEDIA) -> None:
    """Mount each folder with listed files where the list says they are, for
    whoever reads them before a game has started (a launch mounts its own,
    bird-owner.h). Read-only, and under the games' own mount only: deleting a
    system's folder by file sharing, the terminal or SFTP must never reach into
    the folder shown there."""
    for (root, directory, name), files in listed.items():
        if not files:
            continue
        source = (paths.roms if root == "ROMS" else paths.media) / name
        target = (roms if root == "ROMS" else media) / directory / AS_MARK / name
        try:
            target.mkdir(parents=True, exist_ok=True)
            if kernel is None:
                import ctypes
                kernel = ctypes.CDLL(None, use_errno=True)
            if not os.path.samefile(source, target):
                if kernel.mount(os.fsencode(source), os.fsencode(target), None, 4096, None):    # MS_BIND
                    print(f"library index: cannot show {name} as {directory}")
                    continue
            elif os.statvfs(target).f_flag & os.ST_RDONLY:
                continue
            # MS_RDONLY | MS_NOSUID | MS_NODEV | MS_REMOUNT | MS_NOATIME | MS_BIND
            if kernel.mount(b"none", os.fsencode(target), None, 1 | 2 | 4 | 32 | 1024 | 4096, None):
                kernel.umount2(os.fsencode(target), 2)                                        # MNT_DETACH
                print(f"library index: cannot show {name} as {directory} read-only")
        except OSError as error:
            print(f"library index: cannot show {name} as {directory}: {error}")


def scan_folders(paths: Paths, scanner: Scanner):
    games, media = {}, {}
    for system in CATALOG.SYSTEMS:
        games[system.directory] = scanner.walk(
            paths.roms / system.directory,
            f"ROMS/{system.directory}",
            system.extensions,
            recursive=system.directory != "Ports",
        )
    for kind in CATALOG.MEDIA_KINDS:
        media[kind.directory] = scanner.walk(
            paths.media / kind.directory, f"MEDIA/{kind.directory}", kind.extensions, True
        )
    return games, media


# Saves in one folder for all games, named after the game's file.
BY_NAME = ("NDS", "OPENBOR")


def same_names(paths: Paths, files: list[pathlib.Path], gate: ContentGate, complete: bool) -> bool:
    """DS games of one file name in different folders would share one save. Bird/library/same-name
    lists those names, and at its first start each of the games gets a place of its own
    (bird-owner.h). Each file says where the games of its name lie, a line for each. Written
    before the menu's list, so no such game can be chosen earlier."""

    def spelled(path: pathlib.Path) -> str:
        return CATALOG.composed(path.stem) + ".dsv"

    groups: dict[str, list[pathlib.Path]] = {}
    for path in files:
        groups.setdefault(spelled(path).casefold(), []).append(path)
    folder = paths.library / "same-name/NDS"
    try:
        listed = {entry.name for entry in folder.iterdir()} if folder.is_dir() else set()
    except OSError as error:        # none is taken away then, and each that is needed is written
        print(f"library index: same-name: {error}")
        listed = set()
        complete = False
    wanted: dict[str, bytes] = {}
    for group in groups.values():
        if len(group) < 2:
            continue
        names = {spelled(path) for path in group}
        try:
            gate.wait()
            # The same game twice may share its save.
            if len({path.stat().st_size for path in group}) == 1 and len({fingerprint(path) for path in group}) == 1:
                continue
        except OSError:
            # Copies may share a save only after a successful comparison.
            complete = False
        places = b"".join(sorted(os.fsencode(path.relative_to(paths.roms)) + b"\n" for path in group))
        wanted |= dict.fromkeys(names, places)
    if complete:
        for name in sorted(listed - wanted.keys()):
            (folder / name).unlink()
    for name, places in sorted(wanted.items()):
        before = (folder / name).read_bytes() if name in listed else None
        if not complete and before:
            # Another folder may still hold one of the earlier games.
            rows = set(before.split(b"\n")) | set(places.split(b"\n"))
            places = b"".join(row + b"\n" for row in sorted(rows) if row)
        if before != places:
            for place in (folder.parent, folder):
                # A file in its place: a card's damage, as nothing makes one.
                if place.is_file() and not os.path.lexists(f"{place}.damaged"):
                    os.rename(place, f"{place}.damaged")
            folder.mkdir(parents=True, exist_ok=True)
            CATALOG.write_atomic(folder / name, places)
    return complete


CART_SYSTEMS = ("GB", "GBC")
NAMELESS = " (its name can't be in a list)"


def listed_path(path: str, note, key: tuple) -> str | None:
    """The address a list has for a file, or None for a name that a list can't
    hold: a damaged folder can give one with a line end or half a letter in it.
    Such a file is left out and said so, and the others go on."""
    try:
        return CATALOG.checked_catalog_path(path, "library")
    except (SystemExit, UnicodeError):
        if note is not None:
            note[key] = ascii(path.split("/", 3)[3])[1:-1] + NAMELESS
        return None


def once(entries: list, address, note, directory: str) -> list:
    """Sorted entries without a second one of the same address: exFAT can hold two
    names that differ only in how an accent is written, and a list can't."""
    if len(set(map(address, entries))) == len(entries):
        return entries
    out = entries[:1]
    for entry in entries[1:]:
        if address(entry) != address(out[-1]):
            out.append(entry)
        elif note is not None:
            note[directory, address(entry)] = f"{address(entry).split('/', 3)[3]} (this card has it twice)"
    return out


def build_model(paths: Paths, game_files, media_files, second: SecondCard, as_files=None,
                twice_named: dict | None = None, *, cartridges_only: bool = False):
    # Keep names for comparison only where another folder can overlap.
    other = {(root, directory) for root, directory, *_ in second.found}
    aliases: dict = {}
    for (root, directory, name), files in (as_files or {}).items():
        aliases.setdefault((root, directory), []).append((name, files))
    systems = []
    for system in CATALOG.SYSTEMS:
        directory = system.directory
        if cartridges_only and directory not in CART_SYSTEMS:
            continue
        root = paths.roms / directory
        destination = "ports" if directory == "Ports" else directory
        shown = aliases.get(("ROMS", directory), ())
        compare = ("ROMS", directory) in other
        by_name = directory in BY_NAME
        if compare:
            possible = second.overlap_keys("ROMS", directory, game_files[directory], shown, by_name)
        entries = []
        taken, names = {}, {}
        for path, rest in relative_files(game_files[directory], root):
            rest = CATALOG.composed(rest)
            if compare:
                key = second.key(rest, by_name)
                if possible is None or key in possible:
                    if by_name:
                        taken.setdefault(key, []).append(path)
                    else:
                        taken[key] = path
            if shown:
                names[rest.casefold()] = directory
            relative = f"{directory}/{rest}"
            catalog_path = listed_path(f"/storage/roms/{destination}/{rest}", twice_named, (directory, path))
            if catalog_path is None:
                continue
            entries.append((CATALOG.display_name(path), catalog_path, relative))
        # A game under both folder names is listed once, from birdOS's own:
        # the two would share their saves.
        for name, files in shown:
            top = paths.roms / name
            for path, rest in relative_files(files, top):
                folded = CATALOG.composed(rest).casefold()
                if folded in names:
                    if twice_named is not None:
                        twice_named[directory, path] = f"ROMS/{name}/{rest} (also in ROMS/{names[folded]})"
                    continue
                names[folded] = name
                if compare:
                    key = second.key(rest, by_name) if by_name else folded
                    if possible is None or key in possible:
                        if by_name:
                            taken.setdefault(key, []).append(path)
                        else:
                            taken[key] = path
                relative = CATALOG.composed(f"{directory}/{AS_MARK}/{name}/{rest}")
                if at := listed_path(f"/storage/roms/{relative}", twice_named, (directory, path)):
                    entries.append((CATALOG.display_name(path), at, relative))
        if compare:
            for path, inside, twice in second.files("ROMS", directory, paths.roms, taken, by_name):
                relative = f"{directory}/{inside}"
                entries.append((CATALOG.display_name(path) + (" (CARD 2)" if twice else ""),
                                f"/storage/roms/{relative}", relative))
        entries.sort(key=lambda entry: (entry[0], entry[1]))
        entries = once(entries, operator.itemgetter(1), twice_named, directory)
        if entries:
            systems.append((system, entries))

    if cartridges_only:
        return systems, []
    categories = []
    for kind in CATALOG.MEDIA_KINDS:
        directory = kind.directory
        root = paths.media / directory
        shown = aliases.get(("MEDIA", directory), ())
        compare = ("MEDIA", directory) in other
        if compare:
            possible = second.overlap_keys("MEDIA", directory, media_files[directory], shown)
        grouped: dict[str, list] = {}
        taken, names = {}, {}
        for path, rest in relative_files(media_files[directory], root):
            rest = CATALOG.composed(rest)
            if compare:
                key = rest.casefold()
                if possible is None or key in possible:
                    taken[key] = path
            if shown:
                names[rest.casefold()] = directory
            category_name = CATALOG.display_name(pathlib.Path(rest.split("/", 1)[0])) if "/" in rest else "ALL"
            relative = f"{directory}/{rest}"
            catalog_path = listed_path(f"/storage/media/{relative}", twice_named, (directory, path))
            if catalog_path is None:
                continue
            grouped.setdefault(category_name, []).append(
                CATALOG.MediaEntry(CATALOG.display_name(path), catalog_path, relative)
            )
        for name, files in shown:
            top = paths.media / name
            for path, rest in relative_files(files, top):
                folded = CATALOG.composed(rest).casefold()
                if folded in names:
                    if twice_named is not None:
                        twice_named[directory, path] = f"MEDIA/{name}/{rest} (also in MEDIA/{names[folded]})"
                    continue
                names[folded] = name
                if compare and (possible is None or folded in possible):
                    taken[folded] = path
                relative = CATALOG.composed(f"{directory}/{AS_MARK}/{name}/{rest}")
                if at := listed_path(f"/storage/media/{relative}", twice_named, (directory, path)):
                    grouped.setdefault(
                        CATALOG.display_name(pathlib.Path(rest.split("/", 1)[0])) if "/" in rest else "ALL", []
                    ).append(CATALOG.MediaEntry(CATALOG.display_name(path), at, relative))
        if compare:
            for path, inside, twice in second.files("MEDIA", directory, paths.media, taken):
                parts = inside.split("/")[2:]
                relative = f"{directory}/{inside}"
                grouped.setdefault(
                    CATALOG.display_name(pathlib.Path(parts[0])) if len(parts) > 1 else "ALL", []
                ).append(CATALOG.MediaEntry(CATALOG.display_name(path) + (" (CARD 2)" if twice else ""),
                                            f"/storage/media/{relative}", relative))
        for category_name in sorted(grouped):
            entries = tuple(once(
                sorted(grouped[category_name], key=lambda entry: (entry.name, entry.path)),
                operator.attrgetter("path"), twice_named, directory))
            categories.append(CATALOG.MediaCategory(kind, category_name, entries))
    return systems, categories


def read_catalog_summary(path: pathlib.Path, whole: bool = False) -> tuple[bytes, int, int, int] | None:
    """None for a list that has to be written again. whole: look at all of it,
    as damage behind a good header would stay in the menu for good."""
    try:
        with open(path, "rb") as handle:
            header = handle.read(CATALOG.CATALOG_BINARY_HEADER_BYTES)
            size = os.fstat(handle.fileno()).st_size
            body = handle.read(min(size, CATALOG.CATALOG_BINARY_MAX_BYTES)) if whole else b""
    except OSError:
        return None
    if len(header) != CATALOG.CATALOG_BINARY_HEADER_BYTES or not header.startswith(
        CATALOG.CATALOG_BINARY_MAGIC
    ):
        return None
    version, header_bytes, total, systems, games, _, media = struct.unpack_from("<7I", header, 8)
    if (version, header_bytes, total) != (CATALOG.CATALOG_BINARY_VERSION, len(header), size):
        return None
    name = CATALOG.catalog_binary_id(header)
    if whole:
        at = CATALOG.CATALOG_BINARY_ID_OFFSET
        digest = hashlib.sha256(header[:at] + bytes(16) + header[at + 16:])
        digest.update(body)
        if digest.digest()[:16] != name:
            return None
    return name, systems, games, media


# The state's last member is the SHA-256 of what stands before it. A name in it that
# the card changed would otherwise be the menu's until its folder changes.
SUM = b',"sum":"'
SUM_BYTES = len(SUM) + 64 + 2


def with_sum(data: bytes) -> bytes:
    return data[:-1] + SUM + hashlib.sha256(data[:-1]).hexdigest().encode() + b'"}'


def usable_state(state) -> bool:
    """For a state without a sum: is every part of the kind the index works with?"""

    def names(value) -> bool:
        return isinstance(value, list) and set(map(type, value)) <= {str}

    second = state.get("second")
    return (isinstance(state.get("dirs"), dict)
            and all(isinstance(entry, list) and len(entry) == 3 and names(entry[1]) and names(entry[2])
                    for entry in state["dirs"].values())
            and (second is None or isinstance(second, dict) and isinstance(second.get("dirs"), dict)
                 and names(second.get("unlisted", []))))


def load_state(paths: Paths, force: bool, schema: str) -> dict:
    """What the last run saw, or nothing: then every folder is listed again."""
    if force:
        return {}
    try:
        data = paths.state.read_bytes()
        summed = data[-SUM_BYTES:].startswith(SUM)
        if summed and data != with_sum(data[:-SUM_BYTES] + b"}"):
            return {}
        state = json.loads(data.decode("utf-8", "surrogateescape"))
    except (OSError, ValueError, RecursionError):
        return {}
    if (not isinstance(state, dict) or state.get("version") != STATE_VERSION
            or state.get("schema") != schema):
        return {}
    return state if summed or usable_state(state) else {}


def append_moves(paths: Paths, moves: list[tuple[str, str]]) -> None:
    if not moves:
        return
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    new_file = not paths.moves.exists()
    with open(paths.moves, "a", encoding="utf-8", errors="surrogateescape") as handle:
        if new_file:
            handle.write("utc\tfrom\tto\n")
        for source, target in moves:
            handle.write(f"{stamp}\t{source}\t{target}\n")
        handle.flush()
        os.fsync(handle.fileno())


# The lists that hold addresses, under Bird/state and each Bird/players/ID.
ADDRESS_LISTS = ("favorites.txt", "recent.txt", "collections/*.txt")
ADDRESS_ROOTS = (("/storage/roms/", "roms"), ("/storage/media/", "media"))
MARK_BLOCK = 1 << 20
MARK_WHOLE = 64 << 20   # every cartridge game; larger are disc images and films
MARK_SAMPLES = 32


def address_file(paths: Paths, address: str) -> pathlib.Path | None:
    """Where on this card an address's file would be."""
    if "\0" in address:         # what a damaged card leaves in a list
        return None
    for prefix, root in ADDRESS_ROOTS:
        if address.startswith(prefix):
            parts = address[len(prefix):].split("/")
            if parts[0] == "ports" and root == "roms":
                parts[0] = "Ports"
            if any(part in ("", ".", "..") for part in parts):
                return None
            if len(parts) > 3 and parts[1] == AS_MARK:
                parts = parts[2:]
            return getattr(paths, root).joinpath(*parts)
    return None


def file_digest(path: pathlib.Path, size: int, gate: ContentGate) -> str:
    """The whole file, or for a very large one evenly spaced blocks of it."""
    digest = hashlib.sha256()
    if size <= MARK_WHOLE:
        offsets = range(0, size, MARK_BLOCK)
    else:
        offsets = [(size - MARK_BLOCK) * index // (MARK_SAMPLES - 1) for index in range(MARK_SAMPLES)]
    with open(path, "rb") as handle:
        for offset in offsets:
            gate.wait()
            handle.seek(offset)
            block = handle.read(MARK_BLOCK)
            if len(block) != min(MARK_BLOCK, size - offset):
                raise OSError(errno.EIO, "short read", str(path))
            digest.update(block)
            del block  # Release this block before reading the next one.
    return digest.hexdigest()


def renamed_files(paths: Paths, missing: dict, files, gate: ContentGate,
                  unlisted: dict) -> Iterator[tuple[str, str]]:
    """Match every missing address in a single pass over each root.

    A folder can be a walk we can read only once. Group the missing files
    before reading it. Only a unique match may take over a list entry.
    """
    for (prefix, root), folders in zip(ADDRESS_ROOTS, files):
        wanted: dict[int, dict[str, str | None]] = {}
        for address, (size, _, digest) in missing.items():
            if address.startswith(prefix):
                wanted.setdefault(size, {})[digest] = None
        if not wanted:
            continue
        top = getattr(paths, root)
        for key, folder in folders.items():
            if not wanted:
                break
            for i, path in enumerate(folder):
                if i % 256 == 0:
                    gate.wait()
                size = path.stat().st_size
                if size not in wanted:
                    continue
                digest = file_digest(path, size, gate)
                matches = wanted[size]
                if digest not in matches:
                    continue
                # A second match rules out this content. So does a file
                # whose address is hidden by a folder listed ahead of it.
                if matches[digest] is not None or (key[1] if isinstance(key, tuple) else key, path) in unlisted:
                    del matches[digest]
                    if not matches:
                        del wanted[size]
                        if not wanted:
                            break
                    continue
                parts = list(path.relative_to(top).parts)
                if isinstance(key, tuple):
                    parts = [key[1], AS_MARK, *parts]
                if parts[0] == "Ports" and root == "roms":
                    parts[0] = "ports"
                matches[digest] = prefix + CATALOG.composed("/".join(parts))
        for address, (size, _, digest) in missing.items():
            if address.startswith(prefix) and (target := wanted.get(size, {}).get(digest)):
                yield address, target


def with_new_names(data: bytes, moved: dict[bytes, bytes], log: bool = False) -> bytes:
    """One list with the new names. Without a renamed file it stays as it is. A log
    of launches keeps every line."""
    lines, seen = [], set()
    if not any(line.rstrip(b"\r") in moved for line in data.split(b"\n")):
        return data
    for line in data.split(b"\n"):
        bare = line.rstrip(b"\r")
        new = moved.get(bare, bare)
        # The new name may be in the list already.
        if not log:
            if new and new in seen:
                continue
            seen.add(new)
        lines.append(line if new == bare else new + line[len(bare):])
    return b"\n".join(lines)


def follow_renames(paths: Paths, files, gate: ContentGate, unlisted: dict) -> int | None:
    """Lists keep a file's path, so a file renamed on a computer would drop out
    of them. Each listed file's size and digest are noted while it is there;
    when it is gone, the one file that matches takes over its lines. `files`
    (games, media) is None when no folder changed, so nothing can have moved.
    Return None to leave the previous marks and folder cache for a retry.
    """
    bird = paths.data_root / "Bird"
    lists = []
    # The first player's, then everybody else's (docs/PLAYERS.md).
    for folder in [bird / "state", *sorted((bird / "players").glob("*/"))]:
        for path in sorted(found for pattern in ADDRESS_LISTS for found in folder.glob(pattern)):
            if path.name.startswith("."):
                continue
            try:
                lists.append((path, whole_list(path)))
            except (FileNotFoundError, IsADirectoryError):
                pass
            except OSError as error:
                if error.errno != errno.EFBIG:
                    return None
    store = paths.library / "address-marks.json"
    try:
        old, damaged = read_record(store, lambda old: isinstance(old, dict))
    except OSError:
        return None
    old = whole_rows(damaged) if damaged else old or {}
    marks: dict = {}
    missing: dict = {}
    moved: dict[bytes, bytes] = {}
    for _path, data in lists:
        for line in data.split(b"\n"):
            try:
                address = line.rstrip(b"\r").decode("utf-8")
            except UnicodeError:
                continue
            if address in marks:
                continue
            source = address_file(paths, address)
            if source is None:
                continue
            mark = old.get(address)
            if not (isinstance(mark, list) and len(mark) == 3
                    and isinstance(mark[0], int) and isinstance(mark[2], str)):
                mark = None
            try:
                status = source.stat()
                if mark is None or mark[:2] != [status.st_size, status.st_mtime_ns]:
                    mark = [status.st_size, status.st_mtime_ns,
                            file_digest(source, status.st_size, gate)]
                marks[address] = mark
                continue
            except (FileNotFoundError, NotADirectoryError):
                pass
            except OSError:
                if mark:
                    if files:
                        # We cannot tell whether this listed file moved.
                        # Keep the folder change pending for another scan.
                        return None
                    marks[address] = mark
                continue
            if mark is None:
                continue
            marks[address] = mark
            if files:
                missing[address] = mark
    if missing:
        try:
            for address, target in renamed_files(paths, missing, files, gate, unlisted):
                moved[address.encode("utf-8")] = target.encode("utf-8")
                del marks[address]
                marks.setdefault(target, missing[address])
        except OSError:
            # An unreadable file could be a second match. Keep every
            # address in place until the whole search can finish. What
            # was noted about the other listed files is kept.
            marks.update(missing)
            if marks != old:
                CATALOG.write_atomic(store, as_record(marks))
            return None
    for path, data in lists if moved else ():
        # Recent is a launch log, newest last. A collection called "recent" is
        # an ordinary list.
        log = path.name == "recent.txt" and path.parent.name != "collections"
        for _ in range(3):
            written = with_new_names(data, moved, log)
            if written == data:
                break
            try:
                if CATALOG.write_atomic(path, written, data):
                    break
                data = path.read_bytes()    # the menu changed it meanwhile
            except OSError:
                return None
        else:
            return None
    if marks != old or damaged is not None:
        CATALOG.write_atomic(store, as_record(marks))
    append_moves(paths, [(a.decode(), b.decode()) for a, b in moved.items()])
    return len(moved)


def tilt_cartridge(path: pathlib.Path) -> bool:
    """A Game Boy cartridge with a tilt sensor (MBC7, type 0x22 in its header)."""
    try:
        if path.suffix.lower() != ".zip":
            with open(path, "rb") as file:
                return file.read(0x148)[0x147:] == b"\x22"
        import zipfile

        with zipfile.ZipFile(path) as packed:
            name = next((n for n in packed.namelist() if n.lower().endswith((".gb", ".gbc"))), None)
            if name is None:
                return False
            with packed.open(name) as file:
                return file.read(0x148)[0x147:] == b"\x22"
    except Exception:       # a damaged archive is the emulator's to refuse, not ours
        return False


def cartridge_rows(paths: Paths, sources, second: SecondCard):
    """Keep the cartridge check after a folder time change on two cards.

    A game could have changed in place in a different folder. Use the
    same visible copies as the catalog without rebuilding other systems
    or replacing the report and comparison records with a partial set.
    """
    from copy import copy

    subset = copy(second)
    subset.found = [] if second.said == "full" else [
        item for item in second.found if item[0] == "ROMS" and item[1] in CART_SYSTEMS]
    if not subset.found and not any(sources[0][name].count for name in CART_SYSTEMS):
        return []
    subset.twins, subset.unlisted = {}, []
    # The copy must not add to what the save and list takeover goes by.
    subset.own_games, subset.addressed = [], []
    return build_model(paths, *sources, subset, cartridges_only=True)[0]


def cart_cores(paths: Paths, systems, gate: ContentGate) -> bool:
    """The usual Game Boy emulator, Gambatte, can't run a cartridge with a
    tilt sensor. Such a game gets mGBA as its own choice (docs/MENU.md,
    Emulator and power), so it opens like any chosen emulator and nothing is
    looked up when a game starts. Once per game: whatever the person chooses
    afterwards stays, and a choice they had made already counts. False if the
    choices changed while we wrote, for the next run to try again."""
    store = paths.library / "cart-cores.json"
    try:
        old, damaged = read_record(store, lambda old: isinstance(old, dict))
    except OSError as error:
        print(f"library index: can't read {store.name}: {error}")
        return False
    old = whole_rows(damaged) if damaged else old or {}
    known, chosen = dict(old), []
    for system, entries in systems:
        if system.directory not in CART_SYSTEMS:
            continue
        for _name, address, _relative in entries:
            # [size, time, whether mGBA was chosen for it]; a game once chosen is left alone.
            mark = old.get(address)
            if isinstance(mark, list) and len(mark) == 3 and mark[2]:
                continue
            source = address_file(paths, address)
            try:
                status = source.stat()
            except (OSError, AttributeError):
                continue
            if isinstance(mark, list) and mark[:2] == [status.st_size, status.st_mtime_ns]:
                continue
            gate.wait()
            tilt = tilt_cartridge(source)
            known[address] = [status.st_size, status.st_mtime_ns, tilt]
            if tilt:
                chosen.append(address.encode("utf-8"))
    if chosen:
        choices = paths.data_root / "Bird" / "state" / "play-choices"

        def current() -> bytes:
            try:
                return whole_list(choices)
            except FileNotFoundError:
                return b""

        before = current()
        own = {line.split(b"\t")[0] for line in before.split(b"\n")}
        lines = b"".join(address + b"\tmgba\t-\n" for address in chosen if address not in own)
        if lines:
            if before and not before.endswith(b"\n"):
                lines = b"\n" + lines
            # The menu reads no more than this (CHOICES_BYTES, bird-choices.h).
            if len(before) + len(lines) >= 32767 or current() != before:
                return False
            choices.parent.mkdir(parents=True, exist_ok=True)
            CATALOG.write_atomic(choices, before + lines)
    if known != old or damaged is not None:
        CATALOG.write_atomic(store, as_record(known))
    return True


def write_report(paths: Paths, normalizer: Normalizer | None, summary: str, changed: bool,
                 unlisted: typing.Collection[str] = (), twice_named: typing.Collection[str] = ()) -> None:
    lines = [summary]
    nameless = [line for line in twice_named if line.endswith(NAMELESS)]
    if twice_named := [line for line in twice_named if line not in nameless]:
        lines += ["", "Not listed, a file of the same name is listed:", *(f"  {line}" for line in twice_named)]
    if nameless:
        lines += ["", "Not listed, rename them on a computer:", *(f"  {line}" for line in nameless)]
    if unlisted:
        lines += ["", "On the second card but not in the menu:", *(f"  {line}" for line in unlisted)]
    if normalizer is not None:
        if normalizer.conflicts:
            lines.append("")
            lines.append("Not moved because the destination already exists:")
            lines.extend(f"  {line}" for line in sorted(normalizer.conflicts))
        if normalizer.unsorted:
            lines.append("")
            lines.append(
                "Not indexed: put these in a system folder (for example ROMS/SNES):"
            )
            lines.extend(f"  {line}" for line in sorted(normalizer.unsorted))
    # A newly copied unknown folder need not change the catalogue. Refresh
    # its diagnostics even then, but do not rewrite an unchanged report.
    if not changed and not (normalizer and normalizer.moves):
        try:
            if paths.report.read_text(encoding="utf-8", errors="surrogateescape").splitlines()[1:] == lines[1:]:
                return
        except (OSError, UnicodeError):
            pass
    CATALOG.write_atomic(paths.report, ("\n".join(lines) + "\n").encode("utf-8", "surrogateescape"))


BLOCKS = pathlib.Path("/sys/dev/block")


def card_there(facts: dict) -> bool:
    """Is the second card, as it was when facts were read, still in? A pulled card's folders
    stay mounted for a moment and only fail to be read, and another card can take its number."""
    try:
        now = json.loads(SECOND_CARD.read_text(encoding="utf-8"))
        if (now["id"], now.get("seq")) != (facts["id"], facts.get("seq")):
            return False
        for top in facts["tops"]:
            device = os.stat(top).st_dev
            if "seq" in facts:
                block = (BLOCKS / f"{os.major(device)}:{os.minor(device)}").resolve(strict=True)
                disk = block if (block / "diskseq").exists() else block.parent
                if (disk / "diskseq").read_text().strip() != facts["seq"]:
                    return False
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return True


# In SYSTEM, as every start reads and checks what lies in bird/.
OTHER_SAVES = pathlib.Path("/usr/lib/bird-saves/other_saves.py")


def other_saves(second: SecondCard, paths: Paths):
    """The saves another system left on the second card, when that card or what is on it is
    new (docs/SECOND_CARD.md). None otherwise, and for anybody but the first player,
    whose card it is taken to be."""
    if not second.id or not second.facts.get("tops") or os.path.lexists("/run/bird/player") or not OTHER_SAVES.is_file():
        return None
    try:
        sys.path.insert(0, str(OTHER_SAVES.parent))
        import other_saves as module

        finder = module.Finder(sys.modules[__name__], paths.data_root, second.facts)
        return finder if finder.look(second.names()) else None
    except Exception as error:      # noqa: BLE001 a strange card must not cost the list
        print(f"library index: saves on the second card: {error}")
        return None


def take_saves(finder, second: SecondCard, gate, until: float | None = None) -> bool:
    """True once there is nothing left to do. Whatever goes wrong, the menu gets its list."""
    try:
        if until is not None:
            finder.plan(second.own_games)
            finder.doubt |= second.unread
        done = finder.copy(gate.wait, until)
        if not done:
            return False
        finder.note(CATALOG.write_atomic)
    except Exception as error:      # noqa: BLE001 a strange card must not cost the list
        print(f"library index: saves on the second card: {error}")
        with contextlib.suppress(OSError):
            finder.note(CATALOG.write_atomic, done=False)
    if finder.copied:
        print(f"library index took over {finder.copied} saves from the second card")
        tell_menu(finder.system_name(), kind="saves-copied")
    return True


def other_lists(second: SecondCard, paths: Paths):
    """The same for its favorites, collections and box art."""
    if not second.id or not second.facts.get("tops") or os.path.lexists("/run/bird/player") or not OTHER_SAVES.is_file():
        return None
    try:
        sys.path.insert(0, str(OTHER_SAVES.parent))
        import other_lists as module

        lists = module.Lists(sys.modules[__name__], paths.data_root, second.facts)
        return lists if lists.look(second.names()) else None
    except Exception as error:      # noqa: BLE001 a strange card must not cost the list
        print(f"library index: lists on the second card: {error}")
        return None


def take_lists(lists, second: SecondCard, paths: Paths) -> bool:
    """True when it still has to settle whether the card is done with."""
    done = False
    try:
        lists.know(second.addressed, paths.roms)
        lists.doubt = second.unread
        lists.add()
        lists.art()
        done = lists.whole
    except Exception as error:      # noqa: BLE001 a strange card must not cost the list
        print(f"library index: lists on the second card: {error}")
    try:
        lists.note(done and not lists.doubt)
    except OSError as error:
        print(f"library index: lists on the second card: {error}")
    if lists.count:
        print(f"library index added {lists.count} rows to lists from the second card")
    return done and lists.doubt


def apart(what: str, call, *args, otherwise=None):
    """A part of the run that the menu's list doesn't wait for or need. What goes
    wrong in it is said, and the rest goes on."""
    try:
        return call(*args)
    except (OSError, ValueError, TypeError, KeyError, RecursionError) as error:
        print(f"library index: {what}: {error}")
        return otherwise


def acquire_lock(paths: Paths, wait: bool = False):
    import fcntl

    handle = open(paths.lock, "a+")
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
    except OSError as error:
        handle.close()
        if error.errno in (errno.EAGAIN, errno.EACCES, errno.EWOULDBLOCK):
            return None
        raise
    return handle


def run(args: argparse.Namespace) -> int:
    lock: list = []
    try:
        return run_locked(args, lock)
    finally:
        for handle in lock:
            handle.close()


def run_locked(args: argparse.Namespace, held: list) -> int:
    started = time.monotonic()
    started_ns = time.time_ns()
    paths = Paths(args.data_root, args.catalog)
    if not paths.roms.is_dir() and not paths.media.is_dir():
        # A fresh card may not have the folders yet. Create them so the user
        # has an obvious place to copy files to, then index an empty library.
        if not args.dry_run:
            paths.roms.mkdir(parents=True, exist_ok=True)
            paths.media.mkdir(parents=True, exist_ok=True)
    if not args.dry_run:
        paths.library.mkdir(parents=True, exist_ok=True)
        paths.catalog.parent.mkdir(parents=True, exist_ok=True)
        lock = acquire_lock(paths, args.wait)
        if lock is None:
            print("library index already running")
            return 0
        held.append(lock)
    gate = ContentGate(args.pause_while)

    normalizer = None
    if args.normalize:
        normalizer = Normalizer(paths, args.dry_run)
        normalizer.run()
        if not args.dry_run:
            apart("moves.tsv", append_moves, paths, normalizer.moves)

    schema = schema_digest()
    state = load_state(paths, args.force, schema)
    scanner = Scanner(state.get("dirs", {}), gate, started_ns)
    patcher = None
    if not args.dry_run and args.patches and not (paths.library / "keep-patches").exists():
        patcher = scanner.patcher = Patcher(paths, gate)
    sources = scan_folders(paths, scanner)
    unknown: list[Unknown] = []
    kept: dict[str, str] = {}
    try:
        as_shown = as_folders(paths, scanner, unknown, kept)
    except OSError as error:
        # A note about folders can't be read, or the games' folder itself, which raises again.
        print(f"library index: can't read which console a folder is for: {error}")
        unknown, kept = None, None      # nothing is told or noted: every file stays as it is
        as_shown = as_folders(paths, scanner, choices=places_before(scanner))
    if not args.dry_run and kept is not None and not scanner.unread:     # else a folder's note could be lost
        apart("folder-systems", keep_systems, paths, kept)
    as_sources = scan_as(paths, scanner, as_shown)
    if patcher:
        apart("patches.tsv", patcher.save)
    if normalizer and not args.dry_run and folder_hooks(paths, scanner, as_shown):
        unread = scanner.unread
        scanner = Scanner(scanner.old, gate, time.time_ns())
        scanner.unread |= unread
        sources = scan_folders(paths, scanner)
        as_sources = scan_as(paths, scanner, as_shown)
    second_file = args.second
    if second_file is None and args.data_root == DEVICE_DATA:
        second_file = SECOND_CARD
    second = SecondCard(second_file, state, gate, started_ns)
    finder = other_saves(second, paths) if args.data_root == DEVICE_DATA and not args.dry_run else None
    lists = other_lists(second, paths) if args.data_root == DEVICE_DATA and not args.dry_run else None
    # Only behind the menu, which has just read it: not in a run that somebody waits for.
    previous = read_catalog_summary(paths.catalog, whole=bool(args.pause_while))
    files = None
    twice_named: dict[tuple[str, pathlib.Path], str] = {}
    # Comparing the complete folder set also catches deleted roots. The
    # state is committed last, so an interrupted update cannot pair old
    # folder data with another catalogue and skip the rebuild.
    inventory_missing = not paths.inventory.is_file()
    # Only older catalogs with alternate folders need to revisit which
    # copy of an accented name is visible. Keep that decision for the
    # report, even when we never build a new list of files.
    conflicts = state.get("folder_conflicts", None if as_sources else [])
    folders_changed = (scanner.new != scanner.old or not isinstance(conflicts, list)
                       or not all(isinstance(note, str) for note in conflicts))
    # A rename search or list edit that did not finish last time.
    folders_changed = folders_changed or bool(state.get("lists_pending"))
    # A recheck of a recent timestamp or a file outside the list need
    # not rebuild the catalog. Keep all checks that compare file contents.
    same_names_in_folders = not folders_changed or (
        previous is not None and not as_sources and "ROMS/NDS" not in scanner.new
        and scanner.same_files())
    same_second = (same_names_in_folders or not second.found) and second.unchanged(paths)
    if (previous and state.get("catalog_id") == previous[0].hex()
            and not inventory_missing and not args.header_output and not finder and not lists
            and state.get("same_names") and state.get("cart_cores")
            and same_names_in_folders and same_second):
        new_id, system_count, games, media = previous
        # A new folder timestamp may need writing even without a new model.
        second.twins = second.compared
        changed = False
    else:
        # The same names can supply the model, a retry with only one card
        # and a rename search, without keeping a separate path for each game.
        files = [{**part, **{key: found for key, found in as_sources.items() if key[0] == root}}
                 for root, part in zip(("ROMS", "MEDIA"), sources)]
        second.unlisted, second.listed = [], 0
        try:
            systems, categories = build_model(paths, *sources, second, as_sources, twice_named)
            gate.wait()
            binary = CATALOG.render_binary(systems, categories)
        except SystemExit as error:
            if not second.id:
                raise
            second.found, second.own_games, second.addressed = [], [], []
            second.unlisted = [f"everything: both cards together are too much ({error})"]
            twice_named.clear()
            systems, categories = build_model(paths, *sources, second, as_sources, twice_named)
            binary = CATALOG.render_binary(systems, categories)
        second.sum_up()
        conflicts = list(twice_named.values())
        new_id = CATALOG.catalog_binary_id(binary)
        changed = previous is None or previous[0] != new_id
        if args.force and not changed:
            # An explicit repair also catches damage beyond an intact header.
            changed = paths.catalog.read_bytes() != binary
        system_count = len(systems)
        games = sum(len(entries) for _system, entries in systems)
        media = sum(len(category.entries) for category in categories)
    summary = (
        f"games={games} systems={system_count} media={media} "
        f"catalog={'written' if changed else 'unchanged'} id={new_id.hex()} "
        f"folders_listed={scanner.listed} folders_reused={scanner.reused} "
        f"moves={len(normalizer.moves) if normalizer else 0} "
        f"conflicts={len(normalizer.conflicts) if normalizer else 0} "
        f"unsorted={len(normalizer.unsorted) if normalizer else 0} "
        f"paused_s={gate.paused_seconds:.1f} "
        f"elapsed_ms={int((time.monotonic() - started) * 1000)}"
    )
    if args.dry_run:
        if normalizer:
            for source, target in normalizer.moves:
                print(f"would move {source} -> {target}")
        print(f"dry run: {summary}")
        return 0

    # Even an incomplete scan can publish two games that need separate saves.
    names_complete = not scanner.unread
    if files:
        one_each = {path.relative_to(paths.roms / name).as_posix().casefold(): path
                    for (root, directory, name), found in reversed(as_sources.items())
                    if (root, directory) == ("ROMS", "NDS") for path in found}
        one_each |= {path.relative_to(paths.roms / "NDS").as_posix().casefold(): path for path in files[0]["NDS"]}
        names_complete = same_names(paths, list(one_each.values()), gate, names_complete)
    # Before the menu lists the games, so that nobody starts one over. A card with very many
    # saves doesn't hold the list up for longer than this.
    if finder and take_saves(finder, second, gate, time.monotonic() + 2):
        finder = None
    gate.wait()
    apart(ES_MEDIA, note_es_media, paths)
    # Before the catalogue: the menu reads the lists again with a new one.
    if imported := apart("favorites from ES-DE", import_es_favorites, paths, scanner):
        print(f"library index added {imported} favorites from ES-DE")
    if lists and not take_lists(lists, second, paths):
        lists = None
    # Replacing the catalog tells the menu to reload every list, so finish
    # their edits first. An edit or a search that could not finish still
    # publishes the catalog, and the next scan looks again.
    # If one of these files can't be written, what comes after it is still done.
    failed: list[OSError] = []

    def publish(path: pathlib.Path, data: bytes) -> None:
        try:
            CATALOG.write_atomic(path, data)
        except OSError as error:
            failed.append(error)

    # A run the menu waits for has a time limit and no menu to tell, so its
    # catalog goes out first: a search that is cut off must not cost it.
    if changed and not args.pause_while:
        publish(paths.catalog, binary)
    # A file that seems gone may lie in a folder that can't be read, so then nothing is looked for.
    renamed = apart("renamed files", follow_renames, paths,
                    (files or sources) if folders_changed and not scanner.unread else None, gate, twice_named)
    pending = renamed is None or bool(scanner.unread)
    if pending:
        print("library index will retry the lists on the next scan")
    if renamed:
        print(f"library index followed {renamed} renamed files in lists")
    if changed and args.pause_while:
        publish(paths.catalog, binary)
    # A previous run could have stopped after publishing the binary, before
    # its inventory and final state. Bring those files forward together.
    if not failed and (changed or inventory_missing or state.get("catalog_id") != new_id.hex()):
        publish(paths.inventory, CATALOG.render_inventory(systems, categories).encode("utf-8"))
    if finder:
        take_saves(finder, second, gate)
    # After the catalogue: new games never wait for the Game Boy headers to be read.
    seeded = True
    if files:
        seeded = apart("emulators for cartridges", cart_cores, paths, systems, gate, otherwise=False)
    elif folders_changed and second.found:
        if rows := cartridge_rows(paths, sources, second):
            seeded = apart("emulators for cartridges", cart_cores, paths, rows, gate, otherwise=False)
    if not failed and (
            changed or folders_changed or not same_second or pending != bool(state.get("lists_pending"))
            or state.get("catalog_id") != new_id.hex() or bool(state.get("same_names")) != names_complete
            or state.get("cart_cores") != seeded):
        publish(paths.state, with_sum(json.dumps(
            {"version": STATE_VERSION, "schema": schema,
             "catalog_id": new_id.hex(), "dirs": scanner.new,
             "second": second.state(), "same_names": names_complete, "cart_cores": seeded,
             **({"folder_conflicts": conflicts} if as_sources or conflicts else {}),
             **({"lists_pending": True} if pending else {})},
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8", "surrogateescape")))
    if normalizer:
        # Known by their files, if not by their names.
        read = {f"{folder.root}/{folder.name}/" for folder in as_shown}
        normalizer.unsorted = [line for line in normalizer.unsorted if line not in read]
    if normalizer or files or not paths.report.exists():
        apart("report.txt", write_report, paths, normalizer, summary, changed, second.trouble + second.unlisted,
              conflicts)
    if unknown is not None:
        apart(UNKNOWN_FOLDERS, tell_unknown, paths, unknown, NOTICE_FILE if args.data_root == DEVICE_DATA else None)
    if args.data_root == DEVICE_DATA:
        apart("folders shown in place", show_as, paths, as_sources)
    apart("the second card's row", second.tell)
    if lists:                       # last, as it waits
        try:
            lists.settle()
        except OSError as error:    # the next look tries again
            print(f"library index: lists on the second card: {error}")
    if args.header_output:
        args.header_output.write_text(
            CATALOG.render(systems, categories), encoding="utf-8", newline="\n"
        )
    print(f"library index {summary}")
    if failed:
        raise failed[0]
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "data_root",
        type=pathlib.Path,
        nargs="?",
        default=DEVICE_DATA,
        help="the card's data volume (holds ROMS/, MEDIA/ and Bird/)",
    )
    parser.add_argument("--catalog", type=pathlib.Path, help="catalog file to write")
    parser.add_argument(
        "--no-normalize",
        dest="normalize",
        action="store_false",
        help="index in place without moving anything into birdOS folders",
    )
    parser.add_argument("--dry-run", action="store_true", help="report only, write nothing")
    parser.add_argument("--second", type=pathlib.Path, metavar="FILE",
                        help="what bird-second-card.py attached (on the handheld: known)")
    parser.add_argument("--wait", action="store_true", help="wait for another run to end")
    parser.add_argument("--force", action="store_true", help="ignore the folder cache")
    parser.add_argument("--no-patches", dest="patches", action="store_false",
                        help="do not make games from patches")
    parser.add_argument(
        "--pause-while",
        metavar="GLOB",
        help="sleep while any file matches this path glob (content running)",
    )
    parser.add_argument(
        "--header-output",
        type=pathlib.Path,
        help="also write an embeddable launcher header for this library",
    )
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")   # a name can hold what no log takes
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
