#!/usr/bin/env python3
"""Bring battery saves over from a muOS, Knulli or ROCKNIX card.

Read-only on the old card. Copies each save into the managed v1 folder of
the core birdOS uses for that game, only when the old card used the same
core. Never replaces a save, only the blank file of a game that never saved:
an identical copy counts as done, anything else is reported as a conflict.
Preview by default, --apply to copy.
Each file is published on its own after a synced, verified copy, so an
interrupted run is resumed by running it again. See docs/DATA_V1.md.
"""
import argparse
import contextlib
from dataclasses import dataclass, field
import errno
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time
import unicodedata

from relocate import check, digest, profile, publish_copy, safe, staged_file, sync_parents

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2] if len(HERE.parents) > 2 else HERE

BATTERY = (".srm", ".rtc", ".flash", ".eep", ".eeprom")
STATE = re.compile(r"\.state([0-9]+|\.auto)?(\.png)?$")
# Names other systems use for a core, after norm(), where they differ from
# norm() of birdOS's own core name. Only true synonyms of one core belong
# here: a different build or fork (stella2014, puae, flycast) is a
# different core and its saves need a review.
CORE_ALIASES = {
    "beetleneopop": "beetlengp", "mednafenngp": "beetlengp",
    "pcefast": "beetlepcefast", "mednafenpcefast": "beetlepcefast",
    "beetlewonderswan": "beetlewswan", "mednafenwswan": "beetlewswan",
    "mednafenvb": "beetlevb",
    "finalburnneo": "fbneo",
    "gamewatch": "gw", "gameandwatch": "gw",
}
# Knulli and ROCKNIX folder names for which bird-library-index has no alias.
SYSTEM_ALIASES = {"famicom": "FC", "wonderswancolor": "WS", "pcenginecd": "PCECD",
                  "zxspectrum": "ZXS", "virtualboy": "VB", "atarilynx": "LYNX"}

# What a file has to be so that this handheld's usual emulator reads it, whichever wrote it
# (docs/DATA_V1.md, "When nobody says which emulator it was"). Sizes in KB: the cartridge's
# whole memory and nothing after it, such as a clock.
CARTRIDGE = {"GB": (2, 8, 32, 64, 128), "GBC": (2, 8, 32, 64, 128), "SGB": (2, 8, 32, 64, 128),
             "GBA": (.5, 8, 32, 64, 128), "SNES": (2, 4, 8, 16, 32, 64, 128), "FC": (8,),
             "MS": (8, 16, 32), "GG": (8, 16, 32), "N64": (290,), "PS": (128,), "PCE": (2,), "PCECD": (2,)}
HEAD = {"PS": b"MC", "PCE": b"HUBM", "PCECD": b"HUBM"}
# RetroArch has one emulator for these, and only its saves have this ending.
ONLY_ONE = {("NGP", ".flash"), ("WS", ".srm"), ("VB", ".srm"), ("POKEMINI", ".eep"), ("32X", ".srm")}

# Which consoles an emulator that isn't ours plays. Its saves count when the file proves itself (readable).
PLAYS = {
    "mgba": "GB GBC SGB GBA", "gpsp": "GBA", "vbanext": "GBA", "vbam": "GB GBC GBA", "gambatte": "GB GBC",
    "tgbdual": "GB GBC", "sameboy": "GB GBC", "gearboy": "GB GBC", "fceumm": "FC", "nestopia": "FC", "quicknes": "FC",
    "mesen": "FC", "snes9x": "SNES", "snes9x2002": "SNES", "snes9x2005": "SNES", "snes9x2005plus": "SNES",
    "snes9x2010": "SNES", "genesisplusgx": "MD MS GG", "picodrive": "MD MS GG 32X", "gearsystem": "MS GG",
    "pcsxrearmed": "PS", "swanstation": "PS", "beetlepsx": "PS", "mupen64plusnext": "N64", "paralleln64": "N64",
    "beetlepce": "PCE PCECD", "beetlepcefast": "PCE PCECD",
}


def norm(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def canonical(core):
    key = norm(core)
    return CORE_ALIASES.get(key, key)


def nfc(text):
    return unicodedata.normalize("NFC", text)


def load_index():
    # The repository's copy on a computer, the card's own copy on the handheld.
    path = REPO/"bird-library-index.py"
    if not path.is_file():
        path = Path("/flash/bird/bird-library-index.py")
    spec = importlib.util.spec_from_file_location("bird_library_index", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_routes(path):
    """folder -> (core, save folder), as the installed release starts its games.

    From core-routes.tsv in a split build, else from run-content.sh, which every
    build has. The launcher's own table names other cores: don't use it."""
    text = path.read_text()
    if path.name == "run-content.sh":
        body = text.partition("\nrocknix_tuple() {\n")[2].partition("\n}\n")[0]
        found = re.findall(r"^\s*/storage/roms/([A-Za-z0-9_-]+)/\*\)\s+printf '%s %s %s\\n' "
                           r"\S+ retroarch ([a-zA-Z0-9_]+) ;;$", body, re.M)
        check(found and len(found) == body.count(" retroarch "), "no launch table in run-content.sh")
        return {folder: (core, f"{core}_p2") for folder, core in found}
    lines = text.split("\n")
    check(lines[0].startswith("bird-core-routes\t1\t") and lines[-1] == "", "not a core route table")
    routes = {}
    for line in lines[1:-1]:
        folder, core, _pack, _archive, binary, info = line.split("\t")
        check(re.fullmatch(r"[A-Za-z0-9_-]+", folder) and re.fullmatch(r"[a-zA-Z0-9_]+", core)
              and all(re.fullmatch("[0-9a-f]{64}", d) for d in (binary, info)), "bad route row")
        routes[folder] = (core, f"{core}_p2")
    return routes


def mega_drive_memory(game):
    """Does the cartridge say that it has plain battery memory? One with a memory chip, which
    each emulator stores in its own way, or a game that can't be read doesn't."""
    import lzma
    import struct
    import zipfile
    import zlib

    try:
        if game.suffix.lower() == ".zip":
            with zipfile.ZipFile(game) as archive:
                name, = (i for i in archive.infolist() if i.filename.lower().endswith((".md", ".gen", ".bin")))
                with archive.open(name) as rom:
                    head = rom.read(0x200)
        elif game.suffix.lower() in (".md", ".gen", ".bin"):
            with game.open("rb") as rom:
                head = rom.read(0x200)
        else:
            return False
    except (OSError, ValueError, RuntimeError, EOFError, zipfile.BadZipFile, zlib.error, lzma.LZMAError, struct.error):
        return False
    return len(head) == 0x200 and head[0x100:0x104] == b"SEGA" and head[0x1B0:0x1B2] == b"RA" and head[0x1B2] != 0xE8


def readable(folder, suffix, save, game):
    """Whichever emulator wrote it: is this a file that ours reads as it is?"""
    if (folder, suffix) in ONLY_ONE:
        return True
    size = save.stat().st_size
    if suffix != ".srm":
        return False
    if folder == "MD":
        return size <= 65536 and mega_drive_memory(game)
    if size not in [kb*1024 for kb in CARTRIDGE.get(folder, ())]:
        return False
    with save.open("rb") as file:
        return file.read(4).startswith(HEAD.get(folder, b""))


@dataclass
class Found:
    source: Path
    system: str          # Knulli or ROCKNIX folder, or the muOS core folder
    stem: str
    suffix: str
    rel: str = ""        # folder under the system, for in-content saves


def save_suffix(name):
    for suffix in BATTERY:
        if name.endswith(suffix) and len(name) > len(suffix):
            return suffix
    return None


def walk(top):
    """Regular files under top, with links and hidden scratch left out."""
    for directory, dirs, files in os.walk(top):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".")
                         and not os.path.islink(os.path.join(directory, d)))
        for name in sorted(files):
            path = Path(directory, name)
            if not name.startswith(".") and not path.is_symlink() and path.is_file():
                yield path


def detect(root):
    kinds = []
    if (root/"MUOS/save/file").is_dir():
        kinds.append("muos")
    if (root/"saves").is_dir() and ((root/"system").is_dir() or (root/"roms").is_dir()):
        kinds.append("knulli")
    if (root/"roms").is_dir() and not (root/"saves").is_dir() and not (root/"MUOS").is_dir():
        kinds.append("rocknix")
    check(len(kinds) == 1, f"can't tell which system {root} came from; pass --from")
    return kinds[0]


def unread(error):
    return f"can't be read: {getattr(error, 'strerror', None) or error}"


def scan(root, kind, report):
    """Return Found battery saves. Count states and other files for the report."""
    found = []
    if kind == "muos":
        base, states = root/"MUOS/save/file", root/"MUOS/save/state"
        top = lambda p: p.relative_to(base).parts
    elif kind == "knulli":
        base, states = root/"saves", None
        top = lambda p: p.relative_to(base).parts
    else:
        base = root/"roms" if (root/"roms").is_dir() else root
        states = base/"savestates"
        top = lambda p: p.relative_to(base).parts
    for path in walk(base):
        parts = top(path)
        if kind == "rocknix" and parts[0] == "savestates":
            continue
        if len(parts) < 2:
            report.other.append(str(path))
            continue
        if STATE.search(path.name):
            report.states += not path.name.endswith(".png")
            continue
        suffix = save_suffix(path.name)
        if suffix is None:
            # ROCKNIX keeps saves beside the games: everything else there is content.
            if kind != "rocknix":
                report.other.append(str(path))
            continue
        try:
            size = path.stat().st_size
        except OSError as error:
            report.add("review", path, unread(error))
            continue
        if size == 0:
            report.add("skipped", path, "empty file")
            continue
        found.append(Found(path, parts[0], path.name[:-len(suffix)], suffix,
                           "/".join(parts[1:-1])))
    if states is not None and states.is_dir():
        report.states += sum(1 for p in walk(states)
                             if STATE.search(p.name) and not p.name.endswith(".png"))
    return found


def read_config(path):
    """<system>.core and <system>["file"].core lines (batocera.conf, system.cfg)."""
    systems, games = {}, {}
    if path is None or not path.is_file():
        return systems, games
    with path.open("rb") as file:
        text = file.read(1 << 20).decode(errors="replace")      # such settings take some kilobytes
    for line in text.splitlines():
        line = line.strip()
        if len(line) > 1000:
            continue
        if m := re.fullmatch(r'([A-Za-z0-9_-]+)\["(.+)"\]\.core=(\S+)', line):
            games[(m[1].lower(), nfc(m[2]))] = m[3]
        elif m := re.fullmatch(r"([A-Za-z0-9_-]+)\.core=(\S+)", line):
            systems[m[1].lower()] = m[2]
    return systems, games


@dataclass
class Report:
    items: dict = field(default_factory=dict)
    states: int = 0
    other: list = field(default_factory=list)

    def add(self, status, source, reason, dest=None, **extra):
        self.items.setdefault(status, []).append(
            {"source": str(source), "reason": reason, **({"dest": dest} if dest else {}), **extra})


def plain_title(path):
    """What a game's saves go by. SNES/.sd2/sfc/Game.sfc lies on the second
    card and is SNES/Game.sfc (docs/SECOND_CARD.md), and so is
    SNES/.as/snesna/Game.sfc (docs/LIBRARY_INDEX.md)."""
    for mark in ("/.sd2/", "/.as/"):
        top, found, rest = path.partition(mark)
        if found:
            return f"{top}/{rest.partition('/')[2]}"
    return path


class Library:
    """Games on this handheld's card and on one attached beside it, by folder and
    stem, read once."""

    second = Path("/run/bird/second-card.json")

    def __init__(self, data, index):
        self.data, self.index, self.cache, self.places = data, index, {}, {}
        self.extensions = {s.directory: s.extensions for s in index.CATALOG.SYSTEMS}

    def folder_for(self, system):
        key = system.lower()
        for folder, aliases in self.index.ROM_ALIASES.items():
            if key == folder.lower() or key in aliases:
                return folder
        return SYSTEM_ALIASES.get(key)

    def games(self, folder):
        if folder not in self.cache:
            table, top = {}, self.data/"ROMS"/folder
            exts = tuple(e.lower() for e in self.extensions.get(folder, ()))
            if top.is_dir() and not top.is_symlink():
                for path in walk(top):
                    if path.suffix.lower() in exts:
                        rel = path.relative_to(self.data/"ROMS").as_posix()
                        self.places[rel] = path
                        table.setdefault(nfc(path.stem), []).append(rel)
            # Folders that keep their own names, whose games go by the
            # system's folder (docs/LIBRARY_INDEX.md).
            paths = self.index.Paths(self.data, None)
            for root, directory, name, listed in self.index.as_folders(paths):
                if (root, directory) != ("ROMS", folder):
                    continue
                other = self.data/"ROMS"/name
                for path in walk(other):
                    rel = f"{folder}/{path.relative_to(other).as_posix()}"
                    if path.suffix.lower() in listed and rel not in table.get(nfc(path.stem), ()):
                        self.places[rel] = path
                        table.setdefault(nfc(path.stem), []).append(rel)
            try:
                roots = json.loads(self.second.read_text())["roots"]
            except (OSError, ValueError, KeyError, TypeError):
                roots = []
            for root, directory, _, place, only in roots:
                if (root, directory) != ("ROMS", folder):
                    continue
                files = walk(place) if only is None else sorted(p for p in Path(place).glob("[!.]*") if p.is_file())
                for path in files:
                    rel = f"{folder}/{path.relative_to(place).as_posix()}"
                    if path.suffix.lower() in (only or exts) and rel not in table.get(nfc(path.stem), ()):
                        self.places[rel] = path
                        table.setdefault(nfc(path.stem), []).append(rel)
            self.cache[folder] = table
        return self.cache[folder]

    def file(self, title):
        return self.places[title]


def which(files):
    """(source, written by our own emulator?) of one game's saves: the ones to take, all the
    same, the ones to leave, and every sum. Of different ones, our own emulator's."""
    sums = {f: digest(f) for f, _ in files}
    for some in ([f for f, _ in files], [f for f, ours in files if ours]):
        if some and len({sums[f] for f in some}) == 1:
            return some, [f for f in sums if f not in some], sums
    return [], list(sums), sums


def choose(titles, rel):
    if len(titles) == 1:
        return titles[0]
    near = [t for t in titles if "/".join(t.split("/")[1:-1]).casefold() == nfc(rel).casefold()]
    return near[0] if len(near) == 1 else None


def plan(data, sources, routes, *, source_cores=None, config=None, index=None):
    index = index or load_index()
    library = Library(data, index)
    report, wanted = Report(), {}
    managed = {folder: owner for folder, (_, owner) in routes.items()}
    source_cores = {k.lower(): v for k, v in (source_cores or {}).items()}
    for root, kind in sources:
        if kind == "knulli":
            conf = config or next((p for p in (root/"system/batocera.conf", root/"system/knulli.conf")
                                   if p.is_file()), None)
        else:
            conf = config
        systems, games = read_config(conf) if kind != "muos" else ({}, {})
        for item in scan(root, kind, report):
            if kind == "muos":
                core = canonical(item.system)
                folders = sorted(f for f, (c, _) in routes.items()
                                 if canonical(c) == core or f in PLAYS.get(core, "").split())
                if not folders:
                    report.add("review", item.source,
                               f"written by {item.system}, which this system doesn't use for any system")
                    continue
                matches = [t for f in folders for t in library.games(f).get(nfc(item.stem), [])]
            else:
                folder = library.folder_for(item.system)
                if folder is None:
                    report.add("skipped", item.source, f"there is no folder here for {item.system}")
                    continue
                if folder not in routes:
                    report.add("skipped", item.source,
                               f"{folder} games don't use a RetroArch core on this system yet")
                    continue
                folders = [folder]
                matches = library.games(folder).get(nfc(item.stem), [])
            title = choose(matches, item.rel)
            if not matches:
                report.add("no-game", item.source,
                           f"no game named {item.stem} in {', '.join(folders)} on this handheld's card")
                continue
            if title is None:
                report.add("ambiguous", item.source, "more than one game has this name: "
                           + ", ".join(sorted(matches)))
                continue
            folder = title.split("/")[0]
            dest_core = routes[folder][0]
            said = item.system
            if kind != "muos":
                rom = title.rsplit("/", 1)[-1]
                said = (games.get((item.system.lower(), nfc(rom)))
                        or source_cores.get(item.system.lower()) or systems.get(item.system.lower()))
            ours = said is not None and canonical(said) == canonical(dest_core)
            try:
                digest(item.source)         # read before anything is planned with it: one bad file is left alone
                fits = ours or readable(folder, item.suffix, item.source, library.file(title))
            except OSError as error:
                report.add("review", item.source, unread(error))
                continue
            if not fits:
                if said is None:
                    report.add("review", item.source,
                               f"the old card doesn't record which {item.system} core wrote it; "
                               f"this handheld uses {dest_core} (--source-core {item.system}={dest_core} "
                               f"if that is the core you used)",
                               system=item.system, core=dest_core, unrecorded=True)
                else:
                    report.add("review", item.source, f"written by {said}, this handheld uses {dest_core}")
                continue
            rom_stem = Path(title).stem
            dest = f"Saves/{managed[folder]}/{title}/{rom_stem}{item.suffix}"
            wanted.setdefault(dest, []).append((item.source, ours))
    imports = []
    for dest, files in sorted(wanted.items()):
        files, others, sums = which(files)
        for f in others:
            report.add("conflict", f, "two different saves on the old card(s) for one game", dest)
        if not files:
            continue
        source, sha = files[0], sums[files[0]]
        for extra in files[1:]:
            report.add("done", extra, "same save as another file on the old card", dest)
        try:
            target = safe(data, dest)
            clash = existing(data, dest, sha)
            here = target.exists() and not blank(target) and (digest(target) if target.is_file() else True)
        except (OSError, ValueError) as error:
            report.add("conflict", source, f"this handheld's card, {unread(error)}", dest)
            continue
        if here:
            if here == sha:
                report.add("done", source, "already on this handheld's card", dest)
            else:
                report.add("conflict", source, "this handheld's card already has a different save for this game", dest)
        elif clash:
            report.add("conflict", source, f"this handheld's card already has a different save for this game in {clash}",
                       dest)
        else:
            imports.append((source, sha, dest))
            report.add("import", source, "", dest)
    return report, imports


def blank(path):
    """The battery of a game that was opened and never saved: all 00 or all FF.
    It is no progress, as in tools/system/bird-adopt.h."""
    if path.is_symlink() or not path.is_file():
        return False
    data = path.read_bytes()
    return not data or data in (b"\0"*len(data), b"\xff"*len(data))


def existing(data, dest, sha):
    """Where birdOS already keeps a different save for this title: another
    emulator, an older build's folder of a core or the legacy unmanaged root."""
    _, owner, title_file = dest.split("/", 2)
    saves = data/"Saves"
    places = [("Saves", saves/title_file)]
    for d in sorted(saves.iterdir()):
        if d.name != owner and re.fullmatch(r"[A-Za-z0-9_]+(_p1_[0-9a-f]{64}_[0-9a-f]{64}|_p2)", d.name):
            places.append((d.name, d/title_file))
    for label, path in places:
        if os.path.lexists(path) and not blank(path) and not (path.is_file() and not path.is_symlink()
                                                               and digest(path) == sha):
            return label
    return None


@contextlib.contextmanager
def saves_still(run, patience=30):
    """On a handheld (`run` is /run/bird) nobody else writes a save meanwhile: the last
    game's is on the card, and a sync that runs behind the menu waits."""
    if run is None:
        yield
        return
    import fcntl

    end = time.monotonic() + patience
    while True:
        with open(run/"save-adopt.lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            # Our own app has a content-runner-* too.
            if not (run/"content-runner-closing.state").exists() and not any(run.glob("unsaved-*/job")):
                yield
                return
        check(time.monotonic() < end, "the last game is still saving, try again in a minute")
        time.sleep(0.1)


def apply(data, imports, report, checkpoint=lambda: None, run=None):
    need = sum(src.stat().st_size for src, _, _ in imports)
    free = shutil.disk_usage(data).free
    check(need + (8 << 20) <= free, f"not enough space on this handheld's card: {need} bytes needed")
    done, trouble = [], None
    for source, sha, dest in imports:
        profile(data)
        with saves_still(run):
            try:
                if apply_one(data, source, sha, dest, report, checkpoint):
                    done.append(dest)
            except (OSError, ValueError) as error:
                # Stopped, or a full card, where no other one would fit either.
                if isinstance(error, InterruptedError) or getattr(error, "errno", None) in (errno.ENOSPC, errno.EROFS):
                    raise
                trouble = trouble or error
                report.add("conflict", source, f"not copied: {getattr(error, 'strerror', None) or error}", dest)
    if trouble and not done:
        raise trouble                       # not one of them: that is no bad file
    return done


def apply_one(data, source, sha, dest, report, checkpoint):
    """True when the save is there."""
    target = safe(data, dest)
    # Check again just before writing. Something may have saved since the preview.
    if (os.path.lexists(target) and not blank(target)) or existing(data, dest, sha):
        if target.is_file() and digest(target) == sha:
            sync_parents(data, target)
            return True
        report.add("conflict", source, "a save appeared on this handheld's card during the import", dest)
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    # Stage beside the title, never inside it, so a cut-off copy is never
    # taken for a save (same rule as import_save.py).
    with staged_file(target.parent.parent, ".bird-import-") as (out, staged):
        with source.open("rb") as inp:
            shutil.copyfileobj(inp, out)
        out.flush()
        os.fsync(out.fileno())
        checkpoint()
        check(digest(source) == sha, f"{source} changed during the import")
        check(not staged.is_symlink() and digest(staged) == sha, "copy failed")
        if blank(target):
            os.replace(staged, target)
            sync_parents(data, target)
        else:
            publish_copy(data, staged, target)
    check(digest(target) == sha, "failed readback")
    return True


def lines(report):
    for status in ("copied", "import", "done", "conflict", "review", "ambiguous", "no-game", "skipped"):
        for item in report.items.get(status, []):
            yield (f"{status:9} {item['source']}" + (f" -> {item['dest']}" if "dest" in item else "")
                   + (f"  ({item['reason']})" if item["reason"] else ""))
    yield f"{report.states} save states stay on the old card: they need the exact same emulator build."


def parse_core(text):
    system, _, core = text.partition("=")
    if not system or not core:
        raise argparse.ArgumentTypeError("expected SYSTEM=CORE, for example gba=mgba")
    return system, core


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("data", type=Path, help="this handheld's card's data volume (ROMS, Saves, Bird)")
    p.add_argument("routes", type=Path, help="the installed release's bird/run-content.sh, "
                   "or bird/core-routes.tsv in a split build")
    p.add_argument("source", type=Path, nargs="+", help="root of the old card, read only")
    p.add_argument("--from", dest="kind", choices=("muos", "knulli", "rocknix"))
    p.add_argument("--config", type=Path, help="the old system's core settings "
                   "(ROCKNIX .config/system/configs/system.cfg); Knulli's is found on the card")
    p.add_argument("--source-core", type=parse_core, action="append", default=[],
                   help="core the old card used for a system, for example gba=mgba")
    p.add_argument("--apply", action="store_true", help="copy (default: preview only)")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    try:
        profile(args.data)
        routes = read_routes(args.routes)
        sources = [(s, args.kind or detect(s)) for s in args.source]
        for s in args.source:
            check(s.resolve() != args.data.resolve(), "the old card and this handheld's card are the same")
        report, imports = plan(args.data, sources, routes, source_cores=dict(args.source_core),
                               config=args.config)
        if args.apply and imports:
            done = set(apply(args.data, imports, report))
            report.items["copied"] = [i for i in report.items.pop("import") if i["dest"] in done]
    except (OSError, ValueError) as error:
        p.exit(1, f"import_os_saves: {error}\n")
    if args.json:
        print(json.dumps({"items": report.items, "states_left": report.states,
                          "other_files": len(report.other)}, indent=1, ensure_ascii=False))
    else:
        print("\n".join(lines(report)))
        if not args.apply and report.items.get("import"):
            print("Preview only. Run again with --apply to copy.")
    left = any(report.items.get(s) for s in ("conflict", "review", "ambiguous"))
    return 3 if left else 0


if __name__ == "__main__":
    sys.exit(main())
