#!/usr/bin/env python3
"""Generate the birdOS RG34XX-SP launcher's embedded library catalogue."""

from __future__ import annotations

import argparse
import pathlib
import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class System:
    directory: str
    name: str
    extensions: tuple[str, ...]
    launcher: str
    core: str


@dataclass(frozen=True)
class MediaKind:
    directory: str
    extensions: tuple[str, ...]
    launcher: str
    core: str


@dataclass(frozen=True)
class MediaEntry:
    name: str
    path: str
    relative: str


@dataclass(frozen=True)
class MediaCategory:
    kind: MediaKind
    name: str
    entries: tuple[MediaEntry, ...]


# These provider labels are retained as catalogue metadata for compatibility
# with older indexes. The active birdOS ROCKNIX dispatcher derives its fixed
# platform/emulator/core tuple from the canonical content path rather than
# trusting these historical provider strings.
SYSTEMS = (
    System("A2600", "ATARI 2600", (".a26", ".bin", ".zip"), "RETROARCH", "stella2014_libretro.so"),
    System("A5200", "ATARI 5200", (".zip", ".a52"), "RETROARCH", "a5200_libretro.so"),
    System("A7800", "ATARI 7800", (".zip", ".a78"), "RETROARCH", "prosystem_libretro.so"),
    System("AMIGA", "AMIGA", (".adf", ".lha", ".hdf", ".m3u"), "RETROARCH", "puae2021_libretro.so"),
    System("ATOMISWAVE", "ATOMISWAVE", (".zip",), "RETROARCH", "flycastvl_libretro.so"),
    System("C64", "COMMODORE 64", (".d64", ".t64", ".crt", ".prg", ".tap"), "RETROARCH", "vice_x64_libretro.so"),
    System("COLECO", "COLECOVISION", (".zip", ".col"), "RETROARCH", "gearcoleco_libretro.so"),
    System("CPC", "AMSTRAD CPC", (".dsk", ".cdt", ".sna", ".zip"), "RETROARCH", "cap32_libretro.so"),
    System("ARDUBOY", "ARDUBOY", (".hex", ".zip"), "RETROARCH", "arduous_libretro.so"),
    System("ATARI800", "ATARI 800", (".atr", ".xex", ".xfd", ".dcm", ".atx", ".car", ".rom", ".com", ".bin", ".m3u", ".zip"), "RETROARCH", "atari800_libretro.so"),
    System("CPS1", "CAPCOM CPS I", (".zip",), "RETROARCH", "km_fbneo_xtreme_amped_libretro.so"),
    System("CPS2", "CAPCOM CPS II", (".zip",), "RETROARCH", "km_fbneo_xtreme_amped_libretro.so"),
    System("CPS3", "CAPCOM CPS III", (".zip",), "RETROARCH", "km_fbneo_xtreme_amped_libretro.so"),
    System("DOS", "DOS", (".zip", ".dosz", ".cue", ".iso"), "RETROARCH", "dosbox_pure_libretro.so"),
    System("DREAMCAST", "DREAMCAST", (".chd", ".cdi", ".gdi", ".cue"), "RETROARCH", "flycastvl_libretro.so"),
    System("FBNEO", "FINALBURN NEO", (".zip",), "RETROARCH", "km_fbneo_xtreme_amped_libretro.so"),
    System("FC", "NES FAMICOM", (".zip", ".nes", ".fds"), "RETROARCH", "fceumm_libretro.so"),
    System("GB", "GAME BOY", (".zip", ".gb"), "RETROARCH", "gambatte_libretro.so"),
    System("GBA", "GAME BOY ADVANCE", (".zip", ".gba"), "RETROARCH", "mgba_libretro.so"),
    System("GBC", "GAME BOY COLOR", (".zip", ".gbc"), "RETROARCH", "gambatte_libretro.so"),
    System("GG", "GAME GEAR", (".zip", ".gg"), "RETROARCH", "picodrive_libretro.so"),
    System("GW", "GAME AND WATCH", (".mgw",), "RETROARCH", "gw_libretro.so"),
    System("HBMAME", "HBMAME", (".zip",), "RETROARCH", "km_fbneo_xtreme_amped_libretro.so"),
    System("INTV", "INTELLIVISION", (".zip", ".int"), "RETROARCH", "freeintv_libretro.so"),
    System("LYNX", "ATARI LYNX", (".zip", ".lnx"), "RETROARCH", "handy_libretro.so"),
    System("ATARIST", "ATARI ST", (".st", ".msa", ".stx", ".dim", ".ipf", ".m3u", ".zip"), "RETROARCH", "hatari_libretro.so"),
    System("EASYRPG", "RPG MAKER", (".zip", ".easyrpg"), "RETROARCH", "easyrpg_libretro.so"),
    System("SCUMMVM", "SCUMMVM", (".scummvm",), "RETROARCH", "scummvm_libretro.so"),
    System("CAVESTORY", "CAVE STORY", (".exe",), "RETROARCH", "nxengine_libretro.so"),
    System("CHANNELF", "CHANNEL F", (".bin", ".rom", ".chf", ".zip"), "RETROARCH", "freechaf_libretro.so"),
    System("PC88", "PC-88", (".d88", ".u88", ".m3u", ".t88", ".cmt", ".zip"), "RETROARCH", "quasi88_libretro.so"),
    System("PC98", "PC-98", (".d88", ".88d", ".d98", ".98d", ".fdi", ".fdd", ".hdm", ".xdf", ".2hd", ".tfd", ".hdi", ".thd", ".nhd", ".hdd", ".m3u", ".zip"), "RETROARCH", "np2kai_libretro.so"),
    System("X1", "SHARP X1", (".dx1", ".2d", ".2hd", ".tfd", ".d88", ".88d", ".hdm", ".xdf", ".dup", ".zip"), "RETROARCH", "x1_libretro.so"),
    System("VIC20", "VIC-20", (".d64", ".t64", ".tap", ".prg", ".crt", ".20", ".40", ".60", ".a0", ".b0", ".zip", ".m3u"), "RETROARCH", "vice_xvic_libretro.so"),
    System("PLUS4", "PLUS 4", (".d64", ".t64", ".tap", ".prg", ".crt", ".bin", ".zip", ".m3u"), "RETROARCH", "vice_xplus4_libretro.so"),
    System("C128", "C128", (".d64", ".d71", ".d81", ".t64", ".tap", ".prg", ".crt", ".zip", ".m3u"), "RETROARCH", "vice_x128_libretro.so"),
    System("PET", "COMMODORE PET", (".d64", ".d80", ".d82", ".t64", ".tap", ".prg", ".zip", ".m3u"), "RETROARCH", "vice_xpet_libretro.so"),
    System("3DO", "3DO", (".iso", ".chd", ".cue"), "RETROARCH", "opera_libretro.so"),
    System("J2ME", "JAVA PHONE", (".jar",), "RETROARCH", "nano_j2me_libretro.so"),
    System("WOLF", "WOLFENSTEIN 3D", (".ecwolf",), "RETROARCH", "ecwolf_libretro.so"),
    System("OUTRUN", "OUT RUN", (".game",), "RETROARCH", "cannonball_libretro.so"),
    System("ONSCRIPTER", "ONSCRIPTER", (".ons",), "RETROARCH", "onscripter_libretro.so"),
    System("APPLE2", "APPLE II", (".do", ".dsk", ".po", ".nib", ".woz", ".2mg", ".hdv", ".zip"), "RETROARCH", "applewin_libretro.so"),
    System("DAPHNE", "LASERDISC", (".zip", ".bat"), "RETROARCH", "hypseushw_libretro.so"),
    System("CHIP8", "CHIP-8", (".ch8", ".sc8", ".xo8", ".hc8", ".zip"), "RETROARCH", "jaxe_libretro.so"),
    System("DOOM", "DOOM", (".wad", ".iwad", ".pwad"), "RETROARCH", "prboom_libretro.so"),
    System("MAME", "MAME", (".zip",), "RETROARCH", "km_fbneo_xtreme_amped_libretro.so"),
    System("MD", "MEGA DRIVE", (".zip", ".md", ".bin", ".gen"), "RETROARCH", "genesis_plus_gx_libretro.so"),
    System("32X", "SEGA 32X", (".zip", ".32x"), "RETROARCH", "picodrive_libretro.so"),
    System("MS", "MASTER SYSTEM", (".zip", ".sms"), "RETROARCH", "gearsystem_libretro.so"),
    System("MEGADUCK", "MEGA DUCK", (".bin", ".zip"), "RETROARCH", "sameduck_libretro.so"),
    System("MSX", "MSX", (".zip", ".rom", ".dsk", ".cas"), "RETROARCH", "bluemsx_libretro.so"),
    System("N64", "NINTENDO 64", (".zip", ".z64", ".n64", ".v64"), "RETROARCH", "mupen64plus_next_libretro.so"),
    System("NAOMI", "NAOMI", (".zip",), "RETROARCH", "flycastvl_libretro.so"),
    System("NDS", "NINTENDO DS", (".nds", ".zip"), "DRASTIC", "ext-drastic"),
    System("NEOCD", "NEO GEO CD", (".chd", ".cue"), "RETROARCH", "neocd_libretro.so"),
    System("NEOGEO", "NEO GEO", (".zip",), "RETROARCH", "fbneo_libretro.so"),
    System("NGP", "NEO GEO POCKET", (".zip", ".ngp", ".ngc"), "RETROARCH", "beetle_ngp_libretro.so"),
    System("ODYSSEY2", "ODYSSEY 2", (".bin", ".zip"), "RETROARCH", "o2em_libretro.so"),
    System("OPENBOR", "OPENBOR", (".pak",), "OPENBOR", "ext-openbor7530"),
    System("PCE", "PC ENGINE", (".zip", ".pce"), "RETROARCH", "mednafen_pce_fast_libretro.so"),
    System("PCECD", "PC ENGINE CD", (".chd", ".cue", ".m3u"), "RETROARCH", "beetle_pce_fast_libretro.so"),
    System("PICO", "PICO-8", (".zip", ".p8", ".png"), "RETROARCH", "fake08_libretro.so"),
    System("POKEMINI", "POKEMON MINI", (".zip", ".min"), "RETROARCH", "pokemini_libretro.so"),
    System("PS", "PLAYSTATION", (".chd", ".cue", ".pbp", ".m3u"), "RETROARCH", "pcsx_rearmed_libretro.so"),
    System("PSP", "PSP", (".cso", ".iso", ".pbp"), "PPSSPP", "ext-ppsspp"),
    System("Ports", "PORTS", (".sh",), "PORTMASTER", "external"),
    System("QUAKE", "QUAKE", (".pak",), "RETROARCH", "tyrquake_libretro.so"),
    System("SATURN", "SEGA SATURN", (".chd", ".cue"), "RETROARCH", "yabasanshiro_libretro.so"),
    System("SEGACD", "SEGA CD", (".chd", ".cue", ".m3u"), "RETROARCH", "genesis_plus_gx_libretro.so"),
    System("SEGAPICO", "SEGA PICO", (".md", ".bin", ".zip"), "RETROARCH", "genesis_plus_gx_libretro.so"),
    System("SG1000", "SG-1000", (".zip", ".sg"), "RETROARCH", "gearsystem_libretro.so"),
    System("X68000", "SHARP X68000", (".dim", ".img", ".d88", ".88d", ".hdm", ".dup", ".2hd", ".xdf", ".hdf", ".cmd", ".m3u", ".zip"), "RETROARCH", "px68k_libretro.so"),
    # The same games as in GB, drawn by mGBA as a Super Game Boy with its border.
    System("SGB", "SUPER GAME BOY", (".zip", ".gb", ".gbc", ".sgb"), "RETROARCH", "mgba_libretro.so"),
    System("SNES", "SNES", (".zip", ".sfc", ".smc", ".fig", ".bs"), "RETROARCH", "snes9x_libretro.so"),
    System("SUPERGRAFX", "SUPERGRAFX", (".sgx", ".pce", ".zip"), "RETROARCH", "beetle_supergrafx_libretro.so"),
    System("SUPERVISION", "WATARA SUPERVISION", (".zip", ".sv", ".bin"), "RETROARCH", "potator_libretro.so"),
    System("TIC80", "TIC-80", (".tic",), "RETROARCH", "tic80_libretro.so"),
    System("UZEBOX", "UZEBOX", (".uze", ".zip"), "RETROARCH", "uzem_libretro.so"),
    System("VB", "VIRTUAL BOY", (".zip", ".vb"), "RETROARCH", "beetle_vb_libretro.so"),
    System("VECTREX", "VECTREX", (".zip", ".vec"), "RETROARCH", "vecx_libretro.so"),
    System("VIRCON32", "VIRCON32", (".v32",), "RETROARCH", "vircon32_libretro.so"),
    System("WASM4", "WASM-4", (".wasm", ".zip"), "RETROARCH", "wasm4_libretro.so"),
    System("WS", "WONDERSWAN", (".zip", ".ws", ".wsc"), "RETROARCH", "beetle_wswan_libretro.so"),
    System("ZXS", "ZX SPECTRUM", (".tzx", ".z80", ".zip"), "RETROARCH", "fuse_libretro.so"),
    System("ZX81", "ZX81", (".p", ".t81", ".zip"), "RETROARCH", "81_libretro.so"),
)

# Media is indexed on the Mac alongside games and compiled into the launcher.
# The active dispatcher routes LISTEN/WATCH through the pinned ROCKNIX MPV
# provider and books and comics (book_file in bird-run.h) through the installed fixed KOReader PortMaster app;
# stored labels remain inventory metadata, not launch authority.
MEDIA_KINDS = (
    MediaKind(
        "LISTEN",
        (".aac", ".flac", ".m3u", ".m3u8", ".m4a", ".mp3", ".ogg", ".opus", ".song", ".wav"),
        "MPV",
        "ext-mpv-general",
    ),
    MediaKind("READ", (".cbr", ".cbt", ".cbz", ".epub", ".fb2", ".mobi", ".pdf"), "KOREADER", "ext-koreader"),
    MediaKind(
        "WATCH",
        (".avi", ".m2ts", ".m4v", ".mkv", ".mov", ".mp4", ".mpeg", ".mpg", ".ts", ".webm"),
        "MPV",
        "ext-mpv-general",
    ),
)

IGNORED_DIRECTORY_NAMES = frozenset(("imgs", "images"))

# Linux accepts at most 4095 pathname bytes excluding the terminating NUL.
# Canonical catalog paths are also live paths, so no runtime-prefix expansion
# reserve is necessary. This is the launch-request and persistence contract.
CATALOG_PATH_MAX_BYTES = 4095
CATALOG_ENTRY_INDEX_CAPACITY = 1 << 16
CATALOG_U8_INDEX_CAPACITY = 1 << 8
CATALOG_U32_MAX = (1 << 32) - 1
CATALOG_STRING_POOL_MAX_BYTES = (1 << 32) - 1


def composed(relative: str) -> str:
    """Return the NFC name the device's filesystem stores.

    macOS lists some card names decomposed; the device only opens the composed
    form, so the catalog must not depend on which machine generated it.
    """

    return unicodedata.normalize("NFC", relative)


def checked_catalog_path(value: str, source: str) -> str:
    """Return *value* when it is safe for every launcher path protocol."""

    encoded = value.encode("utf-8")
    if b"\n" in encoded or b"\r" in encoded:
        raise SystemExit(
            f"{source}: catalog path contains a line delimiter and cannot be "
            f"represented by the launch/favorites protocol: {value!r}"
        )
    control = next((byte for byte in encoded if byte < 0x20 or byte == 0x7F), None)
    if control is not None:
        raise SystemExit(
            f"{source}: catalog path contains unsupported control byte "
            f"0x{control:02x}: {value!r}"
        )
    if len(encoded) > CATALOG_PATH_MAX_BYTES:
        raise SystemExit(
            f"{source}: catalog path is {len(encoded)} UTF-8 bytes; maximum is "
            f"{CATALOG_PATH_MAX_BYTES}: {value!r}"
        )
    return value


def checked_game_entry_count(count: int) -> int:
    """Return *count* when every game entry can be named by a u16 index."""

    if count > CATALOG_ENTRY_INDEX_CAPACITY:
        raise SystemExit(
            f"catalog contains {count} game entries; maximum for the u16 "
            f"path lookup index is {CATALOG_ENTRY_INDEX_CAPACITY}"
        )
    return count


def checked_u8_index_count(count: int, label: str) -> int:
    """Return *count* when its zero-based indexes fit in generated u8 data."""

    if count > CATALOG_U8_INDEX_CAPACITY:
        raise SystemExit(
            f"catalog contains {count} {label}; maximum for a u8 index is "
            f"{CATALOG_U8_INDEX_CAPACITY}"
        )
    return count


def checked_u32_count(count: int, label: str) -> int:
    """Return *count* when it fits in a generated u32 range field."""

    if count > CATALOG_U32_MAX:
        raise SystemExit(
            f"catalog contains {count} {label}; maximum for a u32 count is "
            f"{CATALOG_U32_MAX}"
        )
    return count


def checked_string_pool_size(size: int) -> int:
    """Return *size* when every generated string offset fits in a u32."""

    if size > CATALOG_STRING_POOL_MAX_BYTES:
        raise SystemExit(
            f"catalog string pool is {size} bytes; maximum for u32 offsets is "
            f"{CATALOG_STRING_POOL_MAX_BYTES}"
        )
    return size


class CatalogStringPool:
    """Deterministic exact-string interning for generated static catalogue data."""

    def __init__(self) -> None:
        self.data = bytearray()
        self.offsets: dict[bytes, int] = {}
        self.values: list[bytes] = []

    def intern(self, value: str, source: str) -> int:
        encoded = value.encode("utf-8")
        if b"\0" in encoded:
            raise SystemExit(f"{source}: catalog string contains an embedded NUL")
        existing = self.offsets.get(encoded)
        if existing is not None:
            return existing
        offset = len(self.data)
        checked_string_pool_size(offset + len(encoded) + 1)
        self.offsets[encoded] = offset
        self.values.append(encoded)
        self.data.extend(encoded)
        self.data.append(0)
        return offset

    @property
    def size(self) -> int:
        # Empty synthetic catalogues still emit one addressable NUL byte so
        # the generated C array remains valid on every supported compiler.
        return max(1, len(self.data))


def build_catalog_entry_path_order(
    systems: list[tuple[System, list[tuple[str, str, str]]]],
    media_categories: list[MediaCategory],
) -> list[int]:
    """Validate canonical path identity and return game indexes in byte order."""

    game_paths = [
        path
        for _system, entries in systems
        for _name, path, _relative in entries
    ]
    checked_game_entry_count(len(game_paths))

    seen: dict[str, str] = {}
    for game_index, path in enumerate(game_paths):
        source = f"game catalog entry {game_index}"
        checked_catalog_path(path, source)
        previous = seen.get(path)
        if previous is not None:
            raise SystemExit(
                f"duplicate canonical catalog path {path!r}: {previous} and {source}"
            )
        seen[path] = source

    for category_index, category in enumerate(media_categories):
        for entry_index, entry in enumerate(category.entries):
            source = f"media catalog entry {category_index}:{entry_index}"
            checked_catalog_path(entry.path, source)
            previous = seen.get(entry.path)
            if previous is not None:
                raise SystemExit(
                    f"duplicate canonical catalog path {entry.path!r}: "
                    f"{previous} and {source}"
                )
            seen[entry.path] = source

    return sorted(
        range(len(game_paths)),
        key=lambda index: game_paths[index].encode("utf-8"),
    )


def c_bytes(encoded: bytes) -> str:
    output: list[str] = ['"']
    for byte in encoded:
        if byte == 34:
            output.append(r'\"')
        elif byte == 92:
            output.append(r"\\")
        elif byte == 63:
            # Escaping every question mark prevents any valid filename from
            # forming a C trigraph across generated source characters.
            output.append(r"\077")
        elif 32 <= byte <= 126:
            output.append(chr(byte))
        else:
            output.append(f"\\{byte:03o}")
    output.append('"')
    return "".join(output)
def display_name(path: pathlib.Path) -> str:
    normalized = unicodedata.normalize("NFKD", path.stem)
    ascii_name = normalized.encode("ascii", "ignore").decode("ascii").upper()
    return " ".join(ascii_name.split()) or "UNTITLED"


def is_hidden_or_artwork(relative: pathlib.Path) -> bool:
    return any(
        part.startswith(".") or part.startswith("._") or part.casefold() in IGNORED_DIRECTORY_NAMES
        for part in relative.parts
    )


def discover(
    rom_root: pathlib.Path, manifest: pathlib.Path | None
) -> list[tuple[System, list[tuple[str, str, str]]]]:
    requested: set[str] | None = None
    if manifest:
        requested = {
            composed(line.strip())
            for line in manifest.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        }

    systems: list[tuple[System, list[tuple[str, str, str]]]] = []
    for system in SYSTEMS:
        system_root = rom_root / system.directory
        entries: list[tuple[str, str, str]] = []
        if system_root.is_dir():
            # PortMaster's native layout keeps each game's data and its own
            # helper scripts beside the top-level launchers. Only the latter
            # are menu entries; ROM systems may still use nested directories.
            candidates = (
                system_root.iterdir()
                if system.directory == "Ports"
                else system_root.rglob("*")
            )
            for path in candidates:
                if not path.is_file():
                    continue
                relative_path = path.relative_to(rom_root)
                if is_hidden_or_artwork(relative_path):
                    continue
                if path.suffix.lower() not in system.extensions:
                    continue
                relative_path = pathlib.PurePosixPath(composed(relative_path.as_posix()))
                relative = relative_path.as_posix()
                if requested is not None and relative not in requested:
                    continue
                catalog_relative = relative
                if system.directory == "Ports":
                    catalog_relative = pathlib.PurePosixPath(
                        "ports", *relative_path.parts[1:]
                    ).as_posix()
                catalog_path = checked_catalog_path(
                    f"/storage/roms/{catalog_relative}", f"game entry {relative!r}"
                )
                entries.append((display_name(path), catalog_path, relative))
        entries.sort(key=lambda entry: (entry[0], entry[1]))
        if entries:
            systems.append((system, entries))

    if requested is not None:
        discovered = {
            relative
            for _system, entries in systems
            for _display, _path, relative in entries
        }
        missing = sorted(requested - discovered)
        if missing:
            raise SystemExit("manifest entries missing or unsupported:\n" + "\n".join(missing))
    return systems


LAUNCH_KIND_VALUES = {
    "RETROARCH": 1,
    "PPSSPP": 2,
    "PORTMASTER": 3,
    "DRASTIC": 4,
    "OPENBOR": 5,
    "MPV": 6,
    "KOREADER": 7,
}
MEDIA_SECTION_VALUES = {"LISTEN": 1, "READ": 2, "WATCH": 3}

# Runtime catalogue file shared by the on-device indexer and the launcher.
# Layout (little-endian): a fixed 128-byte header, then each table below in
# order, each padded to a 4-byte boundary, then the NUL-terminated string pool.
# The launcher derives every table offset from the header counts, so there is
# no offset table to parse; it only bounds-checks values once after reading.
CATALOG_BINARY_MAGIC = b"BIRDCAT\0"
CATALOG_BINARY_VERSION = 1
CATALOG_BINARY_HEADER_BYTES = 128
CATALOG_BINARY_MAX_BYTES = 16 << 20
CATALOG_ORDERED_INITIALS_OFFSET = 80


@dataclass
class CatalogTables:
    """Every fixed-width catalogue table, shared by the C and binary outputs."""

    pool: CatalogStringPool
    system_count: int
    entry_count: int
    media_category_count: int
    media_entry_count: int
    section_ranges: dict[str, tuple[int, int]]
    system_name_offsets: list[int]
    system_core_offsets: list[int]
    system_firsts: list[int]
    system_counts: list[int]
    system_launch_kinds: list[str]
    entry_name_offsets: list[int]
    entry_path_offsets: list[int]
    entry_systems: list[int]
    entry_path_order_xor: list[int]
    media_category_name_offsets: list[int]
    media_category_core_offsets: list[int]
    media_category_firsts: list[int]
    media_category_counts: list[int]
    media_category_sections: list[str]
    media_category_launch_kinds: list[str]
    media_entry_name_offsets: list[int]
    media_entry_path_offsets: list[int]
    media_entry_categories: list[int]
    ordered_initials: bool = False


def ordered_initials(pool: bytearray, offsets: list[int], counts: list[int]) -> bool:
    """A generated list is sorted by display name. An imported list might not be."""
    first = 0
    for count in counts:
        previous = 0
        for row in range(first, first + count):
            initial = pool[offsets[row]]
            if initial < previous or 97 <= initial <= 122:  # lowercase a to z
                return False
            previous = initial
        first += count
    return True


def build_tables(
    systems: list[tuple[System, list[tuple[str, str, str]]]],
    media_categories: list[MediaCategory],
) -> CatalogTables:
    path_order = build_catalog_entry_path_order(systems, media_categories)
    media_total = sum(len(category.entries) for category in media_categories)
    checked_u8_index_count(len(systems), "systems")
    checked_u8_index_count(len(media_categories), "media categories")
    checked_u32_count(media_total, "media entries")
    section_ranges: dict[str, tuple[int, int]] = {}
    section_cursor = 0
    for kind in MEDIA_KINDS:
        count = sum(
            1
            for category in media_categories
            if category.kind.directory == kind.directory
        )
        section_ranges[kind.directory] = (section_cursor, count)
        section_cursor += count

    pool = CatalogStringPool()
    tables = CatalogTables(
        pool=pool,
        system_count=len(systems),
        entry_count=len(path_order),
        media_category_count=len(media_categories),
        media_entry_count=media_total,
        section_ranges=section_ranges,
        system_name_offsets=[],
        system_core_offsets=[],
        system_firsts=[],
        system_counts=[],
        system_launch_kinds=[],
        entry_name_offsets=[],
        entry_path_offsets=[],
        entry_systems=[],
        entry_path_order_xor=[
            entry_index ^ ordinal for ordinal, entry_index in enumerate(path_order)
        ],
        media_category_name_offsets=[],
        media_category_core_offsets=[],
        media_category_firsts=[],
        media_category_counts=[],
        media_category_sections=[],
        media_category_launch_kinds=[],
        media_entry_name_offsets=[],
        media_entry_path_offsets=[],
        media_entry_categories=[],
    )

    first = 0
    for system_index, (system, entries) in enumerate(systems):
        tables.system_name_offsets.append(
            pool.intern(system.name, f"system {system_index} name")
        )
        tables.system_core_offsets.append(
            pool.intern(system.core, f"system {system_index} core")
        )
        tables.system_firsts.append(first)
        tables.system_counts.append(len(entries))
        tables.system_launch_kinds.append(system.launcher)
        first += len(entries)

    # Keep each system's records in presentation order. In particular, all
    # system labels precede the much larger game corpus, avoiding first-menu
    # page scattering while retaining name/path proximity for launch handoff.
    for system_index, (_system, entries) in enumerate(systems):
        for entry_index, (name, path, _relative) in enumerate(entries):
            tables.entry_name_offsets.append(
                pool.intern(name, f"game entry {system_index}:{entry_index} name")
            )
            tables.entry_path_offsets.append(
                pool.intern(path, f"game entry {system_index}:{entry_index} path")
            )
            tables.entry_systems.append(system_index)

    media_first = 0
    for category_index, category in enumerate(media_categories):
        tables.media_category_name_offsets.append(
            pool.intern(category.name, f"media category {category_index} name")
        )
        tables.media_category_core_offsets.append(
            pool.intern(category.kind.core, f"media category {category_index} core")
        )
        tables.media_category_firsts.append(media_first)
        tables.media_category_counts.append(len(category.entries))
        tables.media_category_sections.append(category.kind.directory)
        tables.media_category_launch_kinds.append(category.kind.launcher)
        media_first += len(category.entries)

    for category_index, category in enumerate(media_categories):
        for entry_index, entry in enumerate(category.entries):
            tables.media_entry_name_offsets.append(
                pool.intern(
                    entry.name,
                    f"media entry {category_index}:{entry_index} name",
                )
            )
            tables.media_entry_path_offsets.append(
                pool.intern(
                    entry.path,
                    f"media entry {category_index}:{entry_index} path",
                )
            )
            tables.media_entry_categories.append(category_index)
    # No need to check the order on a card of short lists. An older file
    # or a hand-ordered inventory keeps the ordinary walk in the launcher.
    if max(tables.system_counts + tables.media_category_counts, default=0) >= 32:
        tables.ordered_initials = ordered_initials(
            pool.data, tables.entry_name_offsets, tables.system_counts
        ) and ordered_initials(
            pool.data, tables.media_entry_name_offsets, tables.media_category_counts
        )
    return tables


def _pad4(data: bytearray) -> None:
    while len(data) % 4:
        data.append(0)


def _binary_without_id(tables: CatalogTables) -> bytearray:
    import struct

    body = bytearray()

    def u32s(values: list[int]) -> None:
        body.extend(struct.pack(f"<{len(values)}I", *values))
        _pad4(body)

    def u16s(values: list[int]) -> None:
        body.extend(struct.pack(f"<{len(values)}H", *values))
        _pad4(body)

    def u8s(values: list[int]) -> None:
        body.extend(bytes(values))
        _pad4(body)

    u32s(tables.system_name_offsets)
    u32s(tables.system_core_offsets)
    u32s(tables.system_firsts)
    u32s(tables.system_counts)
    u8s([LAUNCH_KIND_VALUES[kind] for kind in tables.system_launch_kinds])
    u32s(tables.entry_name_offsets)
    u32s(tables.entry_path_offsets)
    u8s(tables.entry_systems)
    u16s(tables.entry_path_order_xor)
    u32s(tables.media_category_name_offsets)
    u32s(tables.media_category_core_offsets)
    u32s(tables.media_category_firsts)
    u32s(tables.media_category_counts)
    u8s([MEDIA_SECTION_VALUES[section] for section in tables.media_category_sections])
    u8s([LAUNCH_KIND_VALUES[kind] for kind in tables.media_category_launch_kinds])
    u32s(tables.media_entry_name_offsets)
    u32s(tables.media_entry_path_offsets)
    u8s(tables.media_entry_categories)
    pool = bytes(tables.pool.data) or b"\0"
    body.extend(pool)

    total = CATALOG_BINARY_HEADER_BYTES + len(body)
    if total > CATALOG_BINARY_MAX_BYTES:
        raise SystemExit(
            f"catalog file would be {total} bytes; maximum is "
            f"{CATALOG_BINARY_MAX_BYTES}"
        )
    ranges = tables.section_ranges
    header = struct.pack(
        "<8sIIIIIIII6I",
        CATALOG_BINARY_MAGIC,
        CATALOG_BINARY_VERSION,
        CATALOG_BINARY_HEADER_BYTES,
        total,
        tables.system_count,
        tables.entry_count,
        tables.media_category_count,
        tables.media_entry_count,
        len(pool),
        ranges["LISTEN"][0],
        ranges["LISTEN"][1],
        ranges["READ"][0],
        ranges["READ"][1],
        ranges["WATCH"][0],
        ranges["WATCH"][1],
    )
    header += b"\0" * (CATALOG_BINARY_HEADER_BYTES - len(header))
    data = bytearray(header) + body
    data[CATALOG_ORDERED_INITIALS_OFFSET] = int(tables.ordered_initials)
    return data


# The 16-byte content identity lives at this header offset. It is the first
# 16 bytes of SHA-256 over the whole file with the identity field zeroed.
CATALOG_BINARY_ID_OFFSET = 64


def render_binary_tables(tables: CatalogTables) -> bytes:
    import hashlib

    data = _binary_without_id(tables)
    digest = hashlib.sha256(bytes(data)).digest()[:16]
    data[CATALOG_BINARY_ID_OFFSET:CATALOG_BINARY_ID_OFFSET + 16] = digest
    return bytes(data)


def render_binary(
    systems: list[tuple[System, list[tuple[str, str, str]]]],
    media_categories: list[MediaCategory],
) -> bytes:
    return render_binary_tables(build_tables(systems, media_categories))


def catalog_binary_id(data: bytes) -> bytes:
    return bytes(data[CATALOG_BINARY_ID_OFFSET:CATALOG_BINARY_ID_OFFSET + 16])


def render(
    systems: list[tuple[System, list[tuple[str, str, str]]]],
    media_categories: list[MediaCategory],
) -> str:
    tables = build_tables(systems, media_categories)
    pool = tables.pool
    content_id = catalog_binary_id(render_binary_tables(tables))
    id_a = int.from_bytes(content_id[:8], "little")
    id_b = int.from_bytes(content_id[8:], "little")
    total = tables.entry_count
    section_ranges = tables.section_ranges
    launch_constants = {name: f"CATALOG_LAUNCH_{name}" for name in LAUNCH_KIND_VALUES}

    # These are the exact bytes emitted by the fixed-width arrays below. The
    # pool is reported separately because it is immutable string data, while
    # the path-order table remains a distinct binary-search index budget.
    record_bytes = (
        tables.system_count * (4 * 4 + 1)
        + tables.entry_count * (4 * 2 + 1)
        + tables.media_category_count * (4 * 4 + 2)
        + tables.media_entry_count * (4 * 2 + 1)
    )
    path_order_bytes = total * 2
    metadata_bytes = record_bytes + path_order_bytes

    lines = [
        "/* Generated by generate-launcher-catalog.py; do not edit manually. */",
        "#ifndef BIRD_CATALOG_GENERATED_H",
        "#define BIRD_CATALOG_GENERATED_H",
        "",
        "#define CATALOG_LAUNCH_NONE 0",
        "#define CATALOG_LAUNCH_RETROARCH 1",
        "#define CATALOG_LAUNCH_PPSSPP 2",
        "#define CATALOG_LAUNCH_PORTMASTER 3",
        "#define CATALOG_LAUNCH_DRASTIC 4",
        "#define CATALOG_LAUNCH_OPENBOR 5",
        "#define CATALOG_LAUNCH_MPV 6",
        "#define CATALOG_LAUNCH_KOREADER 7",
        "#define CATALOG_MEDIA_SECTION_LISTEN 1",
        "#define CATALOG_MEDIA_SECTION_READ 2",
        "#define CATALOG_MEDIA_SECTION_WATCH 3",
        f"#define CATALOG_SYSTEM_COUNT {tables.system_count}U",
        f"#define CATALOG_ENTRY_COUNT {total}U",
        f"#define CATALOG_MEDIA_CATEGORY_COUNT {tables.media_category_count}U",
        f"#define CATALOG_MEDIA_ENTRY_COUNT {tables.media_entry_count}U",
        *(["#define CATALOG_ORDERED_INITIALS 1U"] if tables.ordered_initials else []),
        f"#define CATALOG_PATH_MAX_BYTES {CATALOG_PATH_MAX_BYTES}U",
        f"#define CATALOG_STRING_POOL_BYTES {pool.size}UL",
        f"#define CATALOG_RECORD_BYTES {record_bytes}UL",
        f"#define CATALOG_PATH_ORDER_BYTES {path_order_bytes}UL",
        f"#define CATALOG_METADATA_BYTES {metadata_bytes}UL",
        "#define CATALOG_STATIC_BYTES \\",
        "    (0UL + CATALOG_STRING_POOL_BYTES + CATALOG_METADATA_BYTES)",
        f"#define CATALOG_LISTEN_CATEGORY_FIRST {section_ranges['LISTEN'][0]}U",
        f"#define CATALOG_LISTEN_CATEGORY_COUNT {section_ranges['LISTEN'][1]}U",
        f"#define CATALOG_READ_CATEGORY_FIRST {section_ranges['READ'][0]}U",
        f"#define CATALOG_READ_CATEGORY_COUNT {section_ranges['READ'][1]}U",
        f"#define CATALOG_WATCH_CATEGORY_FIRST {section_ranges['WATCH'][0]}U",
        f"#define CATALOG_WATCH_CATEGORY_COUNT {section_ranges['WATCH'][1]}U",
        "",
        "/* Identity of the equivalent runtime catalogue file. When the on-card",
        " * index carries this identity the launcher keeps these embedded tables",
        " * and never reads the file body. */",
        f"#define CATALOG_BINARY_VERSION {CATALOG_BINARY_VERSION}U",
        f"#define CATALOG_BINARY_HEADER_BYTES {CATALOG_BINARY_HEADER_BYTES}U",
        f"#define CATALOG_BINARY_MAX_BYTES {CATALOG_BINARY_MAX_BYTES}UL",
        f"#define CATALOG_CONTENT_ID_A 0x{id_a:016x}UL",
        f"#define CATALOG_CONTENT_ID_B 0x{id_b:016x}UL",
        "",
        "/* Exact UTF-8 strings are interned once. Accessors return stable",
        " * pointers directly into this immutable, NUL-terminated pool. */",
        "static const char catalog_string_pool[CATALOG_STRING_POOL_BYTES] =",
    ]

    if pool.values:
        for index, value in enumerate(pool.values):
            # Interior literals carry an explicit terminator. The final C
            # literal supplies its implicit terminator, making sizeof(pool)
            # exactly CATALOG_STRING_POOL_BYTES without a spare byte.
            encoded = value if index + 1 == len(pool.values) else value + b"\0"
            suffix = ";" if index + 1 == len(pool.values) else ""
            lines.append(f"    {c_bytes(encoded)}{suffix}")
    else:
        lines.append(f"    {c_bytes(bytes((0,)))};")

    def append_array(
        c_type: str,
        name: str,
        bound: str,
        values: list[int] | list[str],
    ) -> None:
        # C has no zero-length arrays. An empty table keeps one unused zero
        # element; its count macro stays 0, so nothing ever indexes it.
        if not values:
            lines.extend(["", f"static const {c_type} {name}[1] = {{ 0U }};"])
            return
        lines.extend(["", f"static const {c_type} {name}[{bound}] = {{"])
        for value in values:
            lines.append(f"    {value}U," if isinstance(value, int) else f"    {value},")
        lines.append("};")

    append_array(
        "u32", "catalog_system_name_offsets", "CATALOG_SYSTEM_COUNT",
        tables.system_name_offsets,
    )
    append_array(
        "u32", "catalog_system_core_offsets", "CATALOG_SYSTEM_COUNT",
        tables.system_core_offsets,
    )
    append_array(
        "u32", "catalog_system_firsts", "CATALOG_SYSTEM_COUNT", tables.system_firsts
    )
    append_array(
        "u32", "catalog_system_counts", "CATALOG_SYSTEM_COUNT", tables.system_counts
    )
    append_array(
        "u8", "catalog_system_launch_kinds", "CATALOG_SYSTEM_COUNT",
        [launch_constants[kind] for kind in tables.system_launch_kinds],
    )
    append_array(
        "u32", "catalog_entry_name_offsets", "CATALOG_ENTRY_COUNT",
        tables.entry_name_offsets,
    )
    append_array(
        "u32", "catalog_entry_path_offsets", "CATALOG_ENTRY_COUNT",
        tables.entry_path_offsets,
    )
    append_array(
        "u8", "catalog_entry_systems", "CATALOG_ENTRY_COUNT", tables.entry_systems
    )

    lines.extend(
        [
            "",
            "/* XOR with the ordinal to recover the path-sorted game index. "
            "The permutation is mostly identity, so this keeps the fixed u16 "
            "table while making the early initramfs substantially more "
            "compressible. */",
        ]
    )
    append_array(
        "u16",
        "catalog_entry_path_order_xor",
        "CATALOG_ENTRY_COUNT",
        tables.entry_path_order_xor,
    )
    append_array(
        "u32",
        "catalog_media_category_name_offsets",
        "CATALOG_MEDIA_CATEGORY_COUNT",
        tables.media_category_name_offsets,
    )
    append_array(
        "u32",
        "catalog_media_category_core_offsets",
        "CATALOG_MEDIA_CATEGORY_COUNT",
        tables.media_category_core_offsets,
    )
    append_array(
        "u32",
        "catalog_media_category_firsts",
        "CATALOG_MEDIA_CATEGORY_COUNT",
        tables.media_category_firsts,
    )
    append_array(
        "u32",
        "catalog_media_category_counts",
        "CATALOG_MEDIA_CATEGORY_COUNT",
        tables.media_category_counts,
    )
    append_array(
        "u8",
        "catalog_media_category_sections",
        "CATALOG_MEDIA_CATEGORY_COUNT",
        [f"CATALOG_MEDIA_SECTION_{section}" for section in tables.media_category_sections],
    )
    append_array(
        "u8",
        "catalog_media_category_launch_kinds",
        "CATALOG_MEDIA_CATEGORY_COUNT",
        [launch_constants[kind] for kind in tables.media_category_launch_kinds],
    )
    append_array(
        "u32",
        "catalog_media_entry_name_offsets",
        "CATALOG_MEDIA_ENTRY_COUNT",
        tables.media_entry_name_offsets,
    )
    append_array(
        "u32",
        "catalog_media_entry_path_offsets",
        "CATALOG_MEDIA_ENTRY_COUNT",
        tables.media_entry_path_offsets,
    )
    append_array(
        "u8",
        "catalog_media_entry_categories",
        "CATALOG_MEDIA_ENTRY_COUNT",
        tables.media_entry_categories,
    )

    lines.extend(["", "#endif", ""])
    return "\n".join(lines)


def discover_media(media_root: pathlib.Path | None) -> list[MediaCategory]:
    categories: list[MediaCategory] = []
    if media_root is None or not media_root.is_dir():
        return categories
    for kind in MEDIA_KINDS:
        root = media_root / kind.directory
        if not root.is_dir():
            continue
        grouped: dict[str, list[MediaEntry]] = {}
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            relative_to_media = path.relative_to(media_root)
            if is_hidden_or_artwork(relative_to_media):
                continue
            if path.suffix.lower() not in kind.extensions:
                continue
            relative_to_kind = path.relative_to(root)
            category_name = (
                display_name(pathlib.Path(relative_to_kind.parts[0]))
                if len(relative_to_kind.parts) > 1
                else "ALL"
            )
            relative = composed(relative_to_media.as_posix())
            catalog_path = checked_catalog_path(
                f"/storage/media/{relative}", f"media entry {relative!r}"
            )
            grouped.setdefault(category_name, []).append(
                MediaEntry(
                    display_name(path),
                    catalog_path,
                    relative,
                )
            )
        for category_name in sorted(grouped):
            entries = tuple(
                sorted(grouped[category_name], key=lambda entry: (entry.name, entry.path))
            )
            categories.append(MediaCategory(kind, category_name, entries))
    return categories


def render_inventory(
    systems: list[tuple[System, list[tuple[str, str, str]]]],
    media_categories: list[MediaCategory],
) -> str:
    lines = ["section\tcategory\tdisplay_name\trelative_path\tlauncher\tcore"]
    for system, entries in systems:
        for name, _absolute, relative in entries:
            lines.append(
                f"PLAY\t{system.name}\t{name}\tROMS/{relative}\t"
                f"{system.launcher}\t{system.core}"
            )
    for category in media_categories:
        for entry in category.entries:
            lines.append(
                f"{category.kind.directory}\t{category.name}\t{entry.name}\t"
                f"MEDIA/{entry.relative}\t{category.kind.launcher}\t{category.kind.core}"
            )
    return "\n".join(lines) + "\n"


def load_inventory(
    inventory: pathlib.Path,
) -> tuple[list[tuple[System, list[tuple[str, str, str]]]], list[MediaCategory]]:
    """Rebuild the catalogue model from a previously generated inventory TSV."""

    by_name = {system.name: system for system in SYSTEMS}
    kinds = {kind.directory: kind for kind in MEDIA_KINDS}
    systems: list[tuple[System, list[tuple[str, str, str]]]] = []
    media: dict[tuple[str, str], list[MediaEntry]] = {}
    media_order: list[tuple[str, str]] = []
    lines = inventory.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0] != "section\tcategory\tdisplay_name\trelative_path\tlauncher\tcore":
        raise SystemExit(f"{inventory}: not a birdOS library inventory")
    for number, line in enumerate(lines[1:], start=2):
        fields = line.split("\t")
        if len(fields) != 6:
            raise SystemExit(f"{inventory}:{number}: expected six fields")
        section, category, name, relative, _launcher, _core = fields
        if section == "PLAY":
            system = by_name.get(category)
            if system is None or not relative.startswith("ROMS/"):
                raise SystemExit(f"{inventory}:{number}: unknown system row")
            rom_relative = relative[len("ROMS/"):]
            parts = pathlib.PurePosixPath(rom_relative).parts
            catalog_relative = rom_relative
            if system.directory == "Ports":
                catalog_relative = pathlib.PurePosixPath("ports", *parts[1:]).as_posix()
            if not systems or systems[-1][0] is not system:
                systems.append((system, []))
            systems[-1][1].append((name, f"/storage/roms/{catalog_relative}", rom_relative))
        elif section in kinds:
            if not relative.startswith("MEDIA/"):
                raise SystemExit(f"{inventory}:{number}: media row outside MEDIA/")
            media_relative = relative[len("MEDIA/"):]
            key = (section, category)
            if key not in media:
                media[key] = []
                media_order.append(key)
            media[key].append(
                MediaEntry(name, f"/storage/media/{media_relative}", media_relative)
            )
        else:
            raise SystemExit(f"{inventory}:{number}: unknown section {section!r}")
    categories = [
        MediaCategory(kinds[section], category, tuple(media[(section, category)]))
        for section, category in media_order
    ]
    return systems, categories


def write_atomic(path: pathlib.Path, data: bytes, expected: bytes | None = None) -> bool:
    """Replace *path* so a reader sees either the old or the new file. With
    *expected*, only while it still holds that: someone else may write it too."""

    import os

    temporary = path.with_name(f".{path.name}.tmp")
    handle = open(temporary, "wb")
    try:
        with handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if expected is not None and not (path.exists() and path.read_bytes() == expected):
            temporary.unlink()
            return False
        os.replace(temporary, path)
    except OSError:
        # A nearly full card needs back the space the unfinished copy took.
        # Keep the original error even if the card no longer answers.
        try:
            temporary.unlink()
        except OSError:
            pass
        raise
    try:
        directory = os.open(path.parent, os.O_RDONLY)
    except OSError:
        return True
    try:
        os.fsync(directory)
    except OSError:
        pass
    finally:
        os.close(directory)
    return True


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom_root", type=pathlib.Path, nargs="?")
    parser.add_argument("--manifest", type=pathlib.Path)
    parser.add_argument("--media-root", type=pathlib.Path)
    parser.add_argument(
        "--from-inventory",
        type=pathlib.Path,
        help="rebuild from a generated inventory TSV instead of scanning a card",
    )
    parser.add_argument(
        "--output",
        type=pathlib.Path,
        default=pathlib.Path(__file__).parent / "launcher" / "catalog.generated.h",
    )
    parser.add_argument("--inventory-output", type=pathlib.Path)
    parser.add_argument(
        "--binary-output",
        type=pathlib.Path,
        help="also write the runtime catalogue file the launcher reads from the card",
    )
    parser.add_argument(
        "--allow-empty",
        action="store_true",
        help="emit a valid empty catalogue instead of failing (generic images)",
    )
    args = parser.parse_args()

    if args.from_inventory:
        systems, media_categories = load_inventory(args.from_inventory)
    else:
        if args.rom_root is None:
            parser.error("rom_root is required unless --from-inventory is given")
        systems = discover(args.rom_root, args.manifest)
        media_categories = discover_media(args.media_root)
    if not systems and not args.allow_empty:
        raise SystemExit(f"no supported ROMs found below {args.rom_root}")
    args.output.write_text(
        render(systems, media_categories), encoding="utf-8", newline="\n"
    )
    if args.inventory_output:
        args.inventory_output.write_text(
            render_inventory(systems, media_categories), encoding="utf-8", newline="\n"
        )
    if args.binary_output:
        write_atomic(args.binary_output, render_binary(systems, media_categories))

    game_total = sum(len(entries) for _system, entries in systems)
    print(
        f"generated {game_total} games across {len(systems)} systems: {args.output}"
    )
    for system, entries in systems:
        print(f"  {system.name}: {len(entries)}")
    if media_categories:
        for kind in MEDIA_KINDS:
            count = sum(
                len(category.entries)
                for category in media_categories
                if category.kind.directory == kind.directory
            )
            print(f"  {kind.directory}: {count}")


if __name__ == "__main__":
    main()
