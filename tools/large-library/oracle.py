#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the index and lists against a fresh walk of two generated cards.

Run python3 -B tools/large-library/oracle.py. The printed temporary folder
holds all fixtures, including those from any failed comparison.
"""
import contextlib
import io
import json
import os
from pathlib import Path
import random
import runpy
import struct
import tempfile

import cards

ROOT = Path(__file__).resolve().parents[2]
FOLDERS = (("ROMS", "GB", "GB", "zip"), ("ROMS", "GBA", "GBA", "zip"),
           ("ROMS", "MD", "MD", "md"), ("ROMS", "MD", "megadrive", "md"),
           ("MEDIA", "LISTEN", "LISTEN", "flac"))


def visible(first, second):
    """Compare the full bytes. A standard folder takes priority over its alias."""
    found = {}
    for root, system, folder, suffix in FOLDERS:
        prefix = f"/storage/{root.lower()}/{system}/"
        for path in (first / root / folder).glob(f"*.{suffix}"):
            address = prefix if folder == system else prefix + f".as/{folder}/"
            found.setdefault((prefix, path.name), (address + path.name, path.read_bytes()))
    # Track each listed file by its bytes within its root, regardless of its path.
    names = {(addr.split("/")[2], data): addr for addr, data in found.values()}
    paths = [addr for addr, _ in found.values()]
    for root, system, folder, suffix in FOLDERS:
        if folder != system:
            continue
        prefix = f"/storage/{root.lower()}/{system}/"
        for path in (second / root / system).glob(f"*.{suffix}"):
            copy = found.get((prefix, path.name))
            if not copy or path.read_bytes() != copy[1]:
                paths.append(prefix + ".sd2/slot/" + path.name)
    return sorted(paths), names


def addresses(data):
    """Read the v1 game and media path offsets, including four-byte padding."""
    magic, version, start, size, systems, games, groups, media, pool = struct.unpack_from("<8s8I", data)
    assert (magic, version, start, size) == (b"BIRDCAT\0", 1, 128, len(data))

    def padded(n):
        return (n + 3) // 4 * 4

    game_paths = start + 16 * systems + padded(systems) + 4 * games
    categories = game_paths + 4 * games + padded(games) + padded(2 * games)
    media_paths = categories + 16 * groups + 2 * padded(groups) + 4 * media
    for at, count in ((game_paths, games), (media_paths, media)):
        for offset in struct.unpack_from(f"<{count}I", data, at):
            pos = size - pool + offset
            yield data[pos:data.index(0, pos)].decode()


def trial(index, work, seed):
    rng = random.Random(seed)
    first, second = work / "first", work / "second"
    roots, pairs = [], []
    titles = [*cards.LANGUAGES[:4], "Long " * 45 + "Leaf",
              *(f"Leaf {i}" for i in range(rng.randrange(3, 12)))]
    # A game and a song deliberately have the same bytes.
    tags = {"GB": 1, "GBA": 2, "MD": 3, "LISTEN": 2}
    for root, system, folder, suffix in FOLDERS:
        home, away = first / root / folder, second / root / system
        home.mkdir(parents=True)
        if folder == system:
            away.mkdir(parents=True)
            roots.append([root, system, "slot", str(away), []])
        for i, title in enumerate(titles):
            # One hidden copy. The other titles in this system come from the alias.
            if folder == "MD" and i:
                continue
            path = home / f"{title}.{suffix}"
            data = b"--" if folder == "megadrive" and i == 0 else bytes((tags[system], i))
            path.write_bytes(data)
            if i:
                other = away / path.name
                other.write_bytes(rng.choice((data, b"xx")))
                pairs.append((path, other))
        os.utime(home, (cards.STAMP,) * 2)

    facts = work / "slot.json"
    facts.write_text(json.dumps({"id": "sample", "roots": roots}))
    bird = first / "Bird"
    _, original = visible(first, second)
    stars = sorted(original)
    assert len(stars) == 4 * len(titles)
    rng.shuffle(stars)
    lists = {"state/favorites.txt": stars, "state/recent.txt": stars + stars[::-1],
             "state/collections/Walk.txt": stars[::2], "players/2/collections/Walk.txt": stars[1::2]}
    for name, keys in lists.items():
        (bird / name).parent.mkdir(parents=True, exist_ok=True)
        (bird / name).write_text("".join(original[key] + "\n" for key in keys), encoding="utf-8")

    def check(*extra):
        expected, current = visible(first, second)
        with contextlib.redirect_stdout(io.StringIO()) as log:
            result = index([str(first), "--second", str(facts), "--no-patches", *extra])
        assert result == 0 and "games=" in log.getvalue(), (seed, log.getvalue())
        actual = sorted(addresses((bird / "state/library.catalog").read_bytes()))
        assert actual == expected, (seed, set(actual) ^ set(expected))
        for name, keys in lists.items():
            rows = (bird / name).read_text(encoding="utf-8").splitlines()
            assert rows == [current[k] for k in keys], (seed, name)

    check()
    check()
    for path, other in rng.sample(pairs, len(pairs) // 2):
        data = path.read_bytes()
        other.write_bytes(b"xx" if other.read_bytes() == data else data)
        os.utime(other, (cards.STAMP + 10,) * 2)
    check()
    for path, _ in rng.sample(pairs, len(pairs) // 2):
        path.rename(path.with_name("New " + path.name))
        os.utime(path.parent, (cards.STAMP + 20,) * 2)
    check()
    check("--force")


if __name__ == "__main__":
    folder = Path(tempfile.mkdtemp(prefix="bird-walk-"))
    print(folder, flush=True)
    indexer = runpy.run_path(str(ROOT / "bird-library-index.py"))["main"]
    for seed in range(24):
        trial(indexer, folder / str(seed), seed)
    print("ok - 24 pairs of cards, five scans each")
