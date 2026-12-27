# SPDX-License-Identifier: GPL-2.0-or-later
"""Disposable game libraries. All names and bytes are made up here."""
from pathlib import Path
import os


STAMP = 1_700_000_000  # well outside the two-second folder recheck
SIZES = (100, 1_000, 10_000, 30_000)
DISC = "Trial Set"
LANGUAGES = ("夕空", "하늘", "السماء", "🌦️", "Sun 夕空", "Wind 하늘", "Rain السماء", "Cloud 🌦️")


def amber(i: int) -> str:
    return f"GBA/Flat/Amber Trail {i:05}.gba"


def files(n: int):
    """Yield relative paths under ROMS and their bytes, independent of the indexer."""
    if n < 100:
        raise ValueError("the fixture needs at least 100 games")
    gba = n * 4 // 5
    flat = min(10_000, n // 2)
    for i in range(flat):
        # A group of same-size but distinguishable files for rename checks.
        yield amber(i), i.to_bytes(4, "little") if i < 32 else b""
    yield "GBA/Twin Signal.zip", b"first system"
    yield "GBA/" + "level/" * 24 + "Deep Sample.gba", b""
    yield "GBA/" + "Long " * 47 + "Needle.gba", b""
    for i in range(gba - flat - 3):
        title = ("Beacon River", "Creek", "Delta", "Eagle River", "Foxtrot", "Grove")[i % 6]
        if i % 100 == 99:
            title = "Long " * 46 + title
        yield f"GBA/Shelf {i // 500:02}/{title} {i:05}.gba", b""

    yield "GB/Twin Signal.zip", b"other system"
    for title in LANGUAGES:
        yield f"GB/Names/{title}.gb", b""
    for i in range(n - gba - 3 - 1 - len(LANGUAGES)):
        yield f"GB/Row {i // 500:02}/Sample {i:05}.gb", b""

    discs = [f"{DISC} (Disc {i}).chd" for i in (1, 2)]
    yield f"PS/Set/{DISC}.m3u", "".join(name + "\n" for name in discs).encode()
    for i, name in enumerate(discs):
        yield f"PS/Set/{name}", bytes([i])


def create(root: Path, n: int) -> None:
    """Write exactly n entries into a new or empty temporary folder."""
    root.mkdir(parents=True, exist_ok=True)
    if any(root.iterdir()):
        raise ValueError("use an empty temporary folder")
    roms = root / "ROMS"
    directories = set()
    for name, data in files(n):
        path = roms / name
        if path.parent not in directories:
            path.parent.mkdir(parents=True, exist_ok=True)
            directories.add(path.parent)
        with path.open("xb") as handle:
            if data:
                handle.write(data)
        if data:
            os.utime(path, (STAMP, STAMP))
    # Include intermediate directories that have no files of their own.
    for directory in tuple(directories):
        for parent in directory.parents:
            if parent == root:
                break
            directories.add(parent)
    for directory in directories:
        os.utime(directory, (STAMP, STAMP))
