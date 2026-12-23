#!/usr/bin/env python3
"""Index any birdOS card's library: sort files into birdOS folders, then
write the runtime catalogue the launcher reads.

birdOS used to compile one person's library into the launcher. This tool makes
the library a property of the card instead:

1. Normalize (optional, on by default). Files and folders that other firmware
   layouts use (``roms/sfc``, ``roms/megadrive``, ``Music``, a loose ``.gba``
   in ``ROMS``) are renamed into the canonical folders the content dispatcher
   understands (``ROMS/SNES``, ``ROMS/MD``, ``MEDIA/LISTEN``, ``ROMS/GBA``).
   Only same-filesystem renames are used, nothing is ever overwritten or
   deleted, and every move is appended to ``Bird/library/moves.tsv``.
2. Scan incrementally. ``Bird/library/index-state.json`` remembers each
   folder's modification time and matching names. A folder whose mtime is
   unchanged is not listed again, so an unchanged library costs one stat per
   folder. Adding or removing a file changes its folder's mtime, so only that
   folder is re-listed.
3. Write ``Bird/state/library.catalog`` atomically, and only when its content
   identity changed. The launcher compares that identity with the catalogue
   compiled into it and reads nothing more when they match.

The catalogue model, display names, ordering and binary format all come from
``generate-launcher-catalog.py``; this tool only replaces its full-tree walk.
It runs on the device (in the background after boot, see supervisor.sh) and on
a Mac against a mounted card: ``./bird-library-index.py /Volumes/BIRD-DATA``.
"""

from __future__ import annotations

import argparse
import errno
import hashlib
import importlib.util
import json
import os
import pathlib
import struct
import sys
import time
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
    raise SystemExit("birdOS catalogue generator not found beside the indexer")


CATALOG = load_generator()

STATE_VERSION = 2
# A folder modified this close to the scan start may change again within the
# filesystem's timestamp granularity (10 ms on exFAT, 2 s on FAT). Never trust
# such an mtime for the next run.
RACY_MTIME_NS = 2_000_000_000

# Folder names other layouts use, matched case-insensitively. Ambiguous names
# ("arcade", "atari", "pc") and tool folders ("PortMaster", "bios") are
# deliberately absent: they stay exactly where they are.
ROM_ALIASES: dict[str, tuple[str, ...]] = {
    "32X": ("sega32x", "sega 32x", "32x"),
    "A2600": ("atari2600", "atari 2600", "2600"),
    "A5200": ("atari5200", "atari 5200", "5200"),
    "A7800": ("atari7800", "atari 7800", "7800"),
    "AMIGA": ("commodore amiga",),
    "ATOMISWAVE": ("atomiswave", "awave"),
    "C64": ("commodore 64", "commodore64"),
    "COLECO": ("colecovision",),
    "CPC": ("amstradcpc", "amstrad cpc", "amstrad"),
    "CPS1": ("cps-1", "capcom cps1", "capcom cps i"),
    "CPS2": ("cps-2", "capcom cps2", "capcom cps ii"),
    "CPS3": ("cps-3", "capcom cps3", "capcom cps iii"),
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
    "MAME": ("mame2003", "mame2003plus", "mame2003-plus", "mame 2003 plus"),
    "MD": ("megadrive", "mega drive", "genesis", "sega genesis", "smd"),
    "MS": ("sms", "mastersystem", "master system", "sega master system"),
    "MSX": ("msx1", "msx2"),
    "N64": ("nintendo 64", "nintendo64"),
    "NAOMI": (),
    "NDS": ("ds", "nintendo ds"),
    "NEOCD": ("neogeocd", "neo geo cd", "neo-geo cd"),
    "NEOGEO": ("neo geo", "neo-geo"),
    "NGP": ("ngpc", "neo geo pocket", "neogeo pocket", "neo geo pocket color"),
    "OPENBOR": (),
    "PCE": ("pcengine", "pc engine", "tg16", "tg-16", "turbografx16", "turbografx-16"),
    "PCECD": ("pcenginecd", "pc engine cd", "tg16cd", "turbografx-cd", "turbografx cd"),
    "PICO": ("pico8", "pico-8"),
    "POKEMINI": ("pokemon mini", "pokémon mini"),
    "PS": ("psx", "ps1", "playstation", "sony playstation"),
    "PSP": ("playstation portable",),
    "Ports": (),
    "SATURN": ("sega saturn",),
    "SEGACD": ("sega cd", "megacd", "mega cd", "mega-cd"),
    "SG1000": ("sg-1000", "sega sg-1000"),
    "SGB": ("super game boy", "supergameboy"),
    "SNES": ("sfc", "super nintendo", "super famicom", "supernintendo"),
    "SUPERVISION": ("supa", "watara", "watara supervision"),
    "TIC80": ("tic-80",),
    "VB": ("virtualboy", "virtual boy"),
    "VECTREX": (),
    "WS": ("wonderswan", "wsc", "wonderswan color"),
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


ROM_ROUTES = unique_extension_routes(
    # A loose Game Boy game belongs in GB. SGB is a folder people choose.
    [(system.directory, system.extensions if system.directory != "SGB" else (".sgb",))
     for system in CATALOG.SYSTEMS]
)
MEDIA_ROUTES = unique_extension_routes(
    [(kind.directory, kind.extensions) for kind in CATALOG.MEDIA_KINDS]
)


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
        self.keep_layout = self.library / "keep-layout"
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
    except FileNotFoundError:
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
            target.parent.mkdir(parents=True, exist_ok=True)
            # A rename inside one filesystem is atomic and never copies data.
            os.rename(source, target)
        self.moves.append((self.relative(source), self.relative(target)))
        return True

    def merge_folder(self, source: pathlib.Path, target: pathlib.Path) -> None:
        if not os.path.lexists(target):
            self.move(source, target)
            return
        for entry in list_dir(source):
            self.move(pathlib.Path(entry.path), target / entry.name)
        if not self.dry_run:
            try:
                source.rmdir()
            except OSError:
                pass

    def normalize_root(
        self,
        root: pathlib.Path,
        canonical: list[str],
        aliases: dict[str, tuple[str, ...]],
        routes: dict[str, str],
    ) -> None:
        entries = list_dir(root)
        if not entries:
            return
        by_alias: dict[str, str] = {}
        for directory in canonical:
            for alias in aliases.get(directory, ()):
                by_alias[alias.casefold()] = directory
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
                directory = by_alias.get(folded)
                if directory is not None:
                    existing = find_child(entries, directory)
                    target = root / directory
                    if not target.exists() and existing:
                        target = root / existing.name
                    self.merge_folder(pathlib.Path(entry.path), target)
                else:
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
            ROM_ALIASES,
            ROM_ROUTES,
        )
        self.normalize_root(
            self.paths.media,
            [kind.directory for kind in CATALOG.MEDIA_KINDS],
            MEDIA_ALIASES,
            MEDIA_ROUTES,
        )


class Scanner:
    """Walk the canonical folders, re-listing only folders whose mtime moved."""

    def __init__(self, cache: dict, gate: ContentGate, started_ns: int) -> None:
        self.old = cache
        self.new: dict[str, list] = {}
        self.gate = gate
        self.started_ns = started_ns
        self.listed = 0
        self.reused = 0

    def walk(
        self,
        root: pathlib.Path,
        key: str,
        extensions: tuple[str, ...],
        recursive: bool,
    ) -> Iterator[pathlib.Path]:
        """Check every folder now, but construct file paths only on a rebuild."""

        found = []
        pending = [(root, key)]
        while pending:
            directory, directory_key = pending.pop()
            self.gate.wait()
            try:
                status = os.stat(directory)
            except FileNotFoundError:
                continue
            mtime = status.st_mtime_ns
            cached = self.old.get(directory_key)
            if (isinstance(cached, list) and len(cached) == 3 and cached[0] == mtime
                    and isinstance(cached[1], list) and isinstance(cached[2], list)):
                subdirectories, files = cached[1], cached[2]
                self.reused += 1
            else:
                subdirectories, files = [], []
                for entry in list_dir(directory):
                    if hidden(entry.name):
                        continue
                    if entry.is_dir():
                        subdirectories.append(entry.name)
                    elif entry.is_file():
                        if os.path.splitext(entry.name)[1].lower() in extensions:
                            files.append(entry.name)
                subdirectories.sort()
                files.sort()
                self.listed += 1
            trusted = mtime if self.started_ns - mtime > RACY_MTIME_NS else None
            self.new[directory_key] = [trusted, subdirectories, files]
            found.append((directory, files))
            if recursive:
                for name in subdirectories:
                    pending.append((directory / name, f"{directory_key}/{name}"))

        def paths() -> Iterator[pathlib.Path]:
            for folder, names in found:
                self.gate.wait()
                for name in names:
                    yield folder / name

        return paths()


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


def build_model(paths: Paths, game_files, media_files):
    systems = []
    for system in CATALOG.SYSTEMS:
        root = paths.roms / system.directory
        entries = []
        for path in game_files[system.directory]:
            relative_path = pathlib.PurePosixPath(
                CATALOG.composed(
                    pathlib.PurePosixPath(system.directory, *path.relative_to(root).parts)
                    .as_posix()
                )
            )
            relative = relative_path.as_posix()
            catalog_relative = relative
            if system.directory == "Ports":
                catalog_relative = pathlib.PurePosixPath(
                    "ports", *relative_path.parts[1:]
                ).as_posix()
            catalog_path = CATALOG.checked_catalog_path(
                f"/storage/roms/{catalog_relative}", f"game entry {relative!r}"
            )
            entries.append((CATALOG.display_name(path), catalog_path, relative))
        entries.sort(key=lambda entry: (entry[0], entry[1]))
        if entries:
            systems.append((system, entries))

    categories = []
    for kind in CATALOG.MEDIA_KINDS:
        root = paths.media / kind.directory
        grouped: dict[str, list] = {}
        for path in media_files[kind.directory]:
            relative_to_kind = path.relative_to(root)
            category_name = (
                CATALOG.display_name(pathlib.Path(relative_to_kind.parts[0]))
                if len(relative_to_kind.parts) > 1
                else "ALL"
            )
            relative = CATALOG.composed(
                pathlib.PurePosixPath(kind.directory, *relative_to_kind.parts).as_posix()
            )
            catalog_path = CATALOG.checked_catalog_path(
                f"/storage/media/{relative}", f"media entry {relative!r}"
            )
            grouped.setdefault(category_name, []).append(
                CATALOG.MediaEntry(CATALOG.display_name(path), catalog_path, relative)
            )
        for category_name in sorted(grouped):
            entries = tuple(
                sorted(grouped[category_name], key=lambda entry: (entry.name, entry.path))
            )
            categories.append(CATALOG.MediaCategory(kind, category_name, entries))
    return systems, categories


def read_catalog_summary(path: pathlib.Path) -> tuple[bytes, int, int, int] | None:
    try:
        with open(path, "rb") as handle:
            header = handle.read(CATALOG.CATALOG_BINARY_HEADER_BYTES)
            size = os.fstat(handle.fileno()).st_size
    except OSError:
        return None
    if len(header) != CATALOG.CATALOG_BINARY_HEADER_BYTES or not header.startswith(
        CATALOG.CATALOG_BINARY_MAGIC
    ):
        return None
    version, header_bytes, total, systems, games, _, media = struct.unpack_from("<7I", header, 8)
    if (version, header_bytes, total) != (CATALOG.CATALOG_BINARY_VERSION, len(header), size):
        return None
    return CATALOG.catalog_binary_id(header), systems, games, media


def load_state(paths: Paths, force: bool, schema: str) -> dict:
    if force:
        return {}
    try:
        state = json.loads(paths.state.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if (not isinstance(state, dict) or state.get("version") != STATE_VERSION
            or state.get("schema") != schema):
        return {}
    return state if isinstance(state.get("dirs"), dict) else {}


def append_moves(paths: Paths, moves: list[tuple[str, str]]) -> None:
    if not moves:
        return
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    new_file = not paths.moves.exists()
    with open(paths.moves, "a", encoding="utf-8") as handle:
        if new_file:
            handle.write("utc\tfrom\tto\n")
        for source, target in moves:
            handle.write(f"{stamp}\t{source}\t{target}\n")
        handle.flush()
        os.fsync(handle.fileno())


def write_report(paths: Paths, normalizer: Normalizer | None, summary: str,
                 changed: bool) -> None:
    lines = [summary]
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
    if not changed and normalizer is None and paths.report.exists():
        return
    if not changed and not (normalizer and normalizer.moves):
        try:
            if paths.report.read_text(encoding="utf-8").splitlines()[1:] == lines[1:]:
                return
        except (OSError, UnicodeError):
            pass
    CATALOG.write_atomic(paths.report, ("\n".join(lines) + "\n").encode("utf-8"))


def acquire_lock(paths: Paths):
    import fcntl

    handle = open(paths.lock, "a+")
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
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
        lock = acquire_lock(paths)
        if lock is None:
            print("library index already running")
            return 0
        held.append(lock)
    gate = ContentGate(args.pause_while)

    normalizer = None
    if args.normalize and not paths.keep_layout.exists():
        normalizer = Normalizer(paths, args.dry_run)
        normalizer.run()
        if not args.dry_run:
            append_moves(paths, normalizer.moves)

    schema = schema_digest()
    state = load_state(paths, args.force, schema)
    scanner = Scanner(state.get("dirs", {}), gate, started_ns)
    sources = scan_folders(paths, scanner)
    previous = read_catalog_summary(paths.catalog)
    # Comparing the complete folder set also catches deleted roots. The
    # state is committed last, so an interrupted update cannot pair old
    # folder data with another catalogue and skip the rebuild.
    inventory_missing = not paths.inventory.is_file()
    if (previous and state.get("catalog_id") == previous[0].hex()
            and scanner.new == scanner.old and not inventory_missing and not args.header_output):
        new_id, system_count, games, media = previous
        changed = False
    else:
        systems, categories = build_model(paths, *sources)
        gate.wait()
        binary = CATALOG.render_binary(systems, categories)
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

    gate.wait()
    if changed:
        CATALOG.write_atomic(paths.catalog, binary)
    # A previous run could have stopped after publishing the binary, before
    # its inventory and final state. Bring those files forward together.
    if changed or inventory_missing or state.get("catalog_id") != new_id.hex():
        CATALOG.write_atomic(
            paths.inventory,
            CATALOG.render_inventory(systems, categories).encode("utf-8"),
        )
    if changed or scanner.new != scanner.old or state.get("catalog_id") != new_id.hex():
        CATALOG.write_atomic(
            paths.state,
            json.dumps(
                {"version": STATE_VERSION, "schema": schema,
                 "catalog_id": new_id.hex(), "dirs": scanner.new},
                separators=(",", ":"),
                ensure_ascii=False,
            ).encode("utf-8"),
        )
    write_report(paths, normalizer, summary, changed)
    if args.header_output:
        args.header_output.write_text(
            CATALOG.render(systems, categories), encoding="utf-8", newline="\n"
        )
    print(f"library index {summary}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "data_root",
        type=pathlib.Path,
        nargs="?",
        default=pathlib.Path("/storage/bird-data"),
        help="the card's data volume (holds ROMS/, MEDIA/ and Bird/)",
    )
    parser.add_argument("--catalog", type=pathlib.Path, help="catalogue file to write")
    parser.add_argument(
        "--no-normalize",
        dest="normalize",
        action="store_false",
        help="index in place without moving anything into birdOS folders",
    )
    parser.add_argument("--dry-run", action="store_true", help="report only, write nothing")
    parser.add_argument("--force", action="store_true", help="ignore the folder cache")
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
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
