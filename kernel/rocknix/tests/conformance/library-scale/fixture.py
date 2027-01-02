"""Original deterministic address-only game library; files are not executable."""
from dataclasses import dataclass
import hashlib
import struct
from pathlib import Path
import zlib

COUNTS = (500, 2000, 5000, 20000)
DEFAULT_SEED = "bird-fictional-library-01"
FIXED_TIME_NS = 1_577_836_800_000_000_000  # 2020-01-01 UTC, reproducible input mtime

# Original invented titles, not commercial content. A pure non-Latin stem
# is deliberately used so no ASCII suffix disguises display-label folding.
WRITING_SYSTEMS = (
    ("Greek", "Φεγγαρόφωτο"),
    ("Cyrillic", "Тихая долина"),
    ("Arabic", "وادي القمر"),
    ("Hebrew", "עמק הירח"),
    ("Devanagari", "चाँद की घाटी"),
    ("Thai", "หุบเขาจันทร์"),
    ("Japanese", "星の谷"),
    ("Han", "月光山谷"),
    ("Hangul", "달빛 계곡"),
    ("Latin with accents", "Fábula do céu"),
)
DUPLICATE_TITLE = "Fictional Glass Valley"
LONG_WORDS = "Fictional Chronicle of the Lantern Keepers across the Silent Valleys "


@dataclass(frozen=True)
class Entry:
    relative: str
    writing_system: str
    has_art: bool


def plan(count, seed):
    if count not in COUNTS:
        raise ValueError("count must be one of the four declared fixture sizes")
    result = [Entry(f"ROMS/GBA/{name}.gba", "Latin", False)
              for name in ("Apple", "Banana", "Cherry")]
    for i in range(3, count):
        token = hashlib.sha256(f"{seed}:{i}".encode("utf-8")).hexdigest()[:8]
        group = f"Shelf {i // 100:03d}"
        slot = i % 20
        if slot < len(WRITING_SYSTEMS):
            writing, stem = WRITING_SYSTEMS[slot]
            # The directory supplies the unique address even if the
            # presentation name is shared by many games.
            path = f"{group}/Edition {i:05d}/{stem}.gba"
        elif slot in (10, 11):
            writing = "Latin"
            path = f"{group}/Edition {i:05d}/{DUPLICATE_TITLE}.gba"
        elif slot in (12, 13):
            writing = "Latin"
            stem = LONG_WORDS * 2 + f"Episode {i:05d} {token}"
            path = f"{group}/{stem}.gba"
        else:
            writing = "Latin"
            path = f"{group}/Fictional Adventure {i:05d} {token}.gba"
        # Only a sparse subset has original art. Most games have no
        # optional artwork, description or other catalog detail.
        result.append(Entry("ROMS/GBA/" + path, writing, i % 23 == 0))
    assert len(result) == count
    assert len({entry.relative for entry in result}) == count
    assert all(len(Path(entry.relative).name.encode("utf-8")) <= 220
               for entry in result)
    return tuple(result)


def payload(entry, seed):
    # Two editions may contain the same original bytes. The menu must
    # not conflate their distinct addresses just because title/content
    # match. Keep these as address-only placeholders.
    identity = (DUPLICATE_TITLE if Path(entry.relative).stem == DUPLICATE_TITLE
                else entry.relative)
    return f"Original address-only fixture ({seed}): {identity}\n".encode("utf-8")


def png(entry):
    """A real original 2×2 RGB PNG: solid color chosen by address digest."""
    color = hashlib.sha256(entry.relative.encode("utf-8")).digest()[:3]

    def chunk(name, data):
        body = name + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    # Unfiltered RGBA is unnecessary; use two rows of two RGB pixels.
    rows = (b"\0" + color * 2) * 2
    return (b"\x89PNG\r\n\x1a\n" +
            chunk(b"IHDR", struct.pack(">2I5B", 2, 2, 8, 2, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(rows, level=0)) + chunk(b"IEND", b""))


def files(entries, seed):
    """The expected source paths and exact bytes, independent of indexer."""
    for entry in entries:
        yield entry.relative, payload(entry, seed)
        if entry.has_art:
            game = Path(entry.relative)
            art = game.parent / "images" / (game.stem + ".png")
            yield art.as_posix(), png(entry)


def make_card(card, entries, seed):
    import os

    card.mkdir(parents=True, exist_ok=False)
    for name, data in files(entries, seed):
        path = card / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(data)
        os.utime(path, ns=(FIXED_TIME_NS, FIXED_TIME_NS))
    # Ordinary completed generated inputs; stable directories make the
    # repeat scan meaningful without requesting any fault/interrupt.
    for directory, _, _ in os.walk(card / "ROMS", topdown=False):
        os.utime(directory, ns=(FIXED_TIME_NS, FIXED_TIME_NS))
