#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise both launchers and both versions of the catalog on generated cards.

Run on an Apple silicon Mac. Leave the inputs and per-run CSV under the
printed temporary folder. Standard output has the medians.
"""
import argparse
import csv
import hashlib
from pathlib import Path
import runpy
import statistics
import struct
import subprocess
import sys
import tempfile

import cards

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = "8d7e9b6cfe4d7089bf4aee9988cad87adbcd2e19"
GENERATOR = "generate-launcher-catalog.py"
HEAD = struct.Struct("<QQQII")
ENTRY = struct.Struct("<QQIHHB3xI")
HEADER = ("games", "phase", "version", "instructions", "peak_kib", "opens", "read_calls",
          "read_bytes", "write_calls", "write_bytes")


def build(work, base):
    old = work / "before"
    (old / "launcher").mkdir(parents=True)
    (old / "apps/scraper").mkdir(parents=True)
    paths = subprocess.check_output(["git", "ls-tree", "--name-only", base, "launcher/"],
                                    cwd=ROOT, text=True).splitlines()
    for name in [GENERATOR, "apps/scraper/bird-art.h", "launcher/bird-launcher.c",
                 *(path for path in paths if path.endswith(".h"))]:
        (old / name).write_bytes(subprocess.check_output(["git", "show", f"{base}:{name}"], cwd=ROOT))
    for source, version in ((old, "before"), (ROOT, "after")):
        subprocess.run(["clang", "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror",
                        "-Wno-unused-function", "-Wno-unused-variable", "-Wno-macro-redefined",
                        "-I", source / "launcher", "-I", source / "apps/scraper",
                        HERE / "menu.c", "-o", work / f"menu-{version}"],
                       check=True)
    return runpy.run_path(str(old / GENERATOR)), runpy.run_path(str(ROOT / GENERATOR))


def mix(value, word):
    return ((value ^ word) * 1099511628211) & ((1 << 64) - 1)


def pictures(folder, name, paths, first):
    """A box, its thumbnail and a shared sector of facts. One gap and one short read."""
    offset = 14695981039346656037
    rows = []
    with (folder / f"{name}.pix").open("wb") as pixels:
        pixels.write(bytes(512))
        pixels.write(struct.pack("<HBB508x", 1992, 2, 0))
        for i, path in enumerate(paths):
            game = offset
            for byte in path.encode():
                game = mix(game, byte)
            side = 0 if i == 11 else 8
            sector = len(paths) + 2 if i == 12 else i + 2
            rows.append((game, i + 1, sector, side, side, ord("B"), 1))
            pixels.write(struct.pack("<H6x", first + i + 1) * 5 + bytes(472))
    body = b"".join(ENTRY.pack(*row) for row in sorted(rows))
    total = offset ^ 1 ^ (len(rows) << 32)
    for (word,) in struct.iter_unpack("<Q", body):
        total = mix(total, word)
        total ^= total >> 32
    (folder / f"{name}.a").write_bytes(HEAD.pack(0x3154524144524942, 1, total, len(rows), 0) + body)


def fixture(folder, size, old, new):
    cards.create(folder, size)
    systems = new["discover"](folder / "ROMS", None)
    previous = old["discover"](folder / "ROMS", None)
    assert [(s.directory, rows) for s, rows in systems] == [(s.directory, rows) for s, rows in previous]
    assert [s.directory for s, _ in systems] == ["GB", "GBA", "PS"]
    paths = [path for _, rows in systems for _, path, _ in rows]
    assert len(paths) == size and set(paths) == {f"/storage/roms/{name}" for name, _ in cards.files(size)}
    (folder / "old.catalog").write_bytes(old["render_binary"](previous, []))
    binary = new["render_binary"](systems, [])
    (folder / "new.catalog").write_bytes(binary)
    # A v1 catalog written before the indexer checked the order of initials.
    legacy = bytearray(binary)
    legacy[64:81] = bytes(17)
    legacy[64:80] = hashlib.sha256(legacy).digest()[:16]
    (folder / "legacy.catalog").write_bytes(legacy)
    # Another name with no ASCII letters sorts before the selected result.
    relative = "GB/Names/一.gb"
    extra = new["display_name"](Path(relative)), f"/storage/roms/{relative}", relative
    gb, items = systems[0]
    grown = [(gb, sorted([*items, extra])), *systems[1:]]
    (folder / "grown.catalog").write_bytes(new["render_binary"](grown, []))
    first = 0
    for system, entries in systems:
        addresses = [p for _, p, _ in entries]
        pictures(folder, system.directory, addresses, first)
        if system.directory == "GB":
            pictures(folder, "GB.snap", addresses, 32768)
        first += len(entries)
    # The scrolling test uses GBA. Put those games within the 512 displayed rows.
    gb_count = len(systems[0][1])
    finished = paths[gb_count:] + paths[:gb_count]
    for name, items in (("favorites", paths[:9]), ("recent", paths[:36]),
                        ("Trip", paths), ("Finished", finished)):
        (folder / f"{name}.txt").write_text("".join(p + "\n" for p in items), encoding="utf-8")
    return paths


def run(work, size, generators, samples, raw, result):
    folder = work / str(size)
    paths = fixture(folder, size, *generators)
    trip_bytes = (folder / "Trip.txt").stat().st_size
    original = "".join(p + "\n" for p in paths[:9]).encode()
    starred = original + (paths[10] + "\n").encode()
    exe = {version: work / f"menu-{version}" for version in ("before", "after")}
    # Each version must also work with the other one's files.
    for version, catalog in (("before", "new"), ("after", "old"), ("after", "legacy")):
        subprocess.run([exe[version], str(size), catalog], cwd=folder, stdout=subprocess.DEVNULL, check=True)
    rows = {}
    for repeat in range(samples):
        for version in (("after", "before") if repeat % 2 else ("before", "after")):
            name = "old" if version == "before" else "new"
            output = subprocess.check_output([exe[version], str(size), name], cwd=folder, text=True)
            assert (folder / "edited.tmp").read_bytes() == starred
            assert (folder / "partial.tmp").stat().st_size == 3
            assert (folder / "favorites.txt").read_bytes() == original
            for line in output.splitlines():
                phase, *values = line.split()
                values = tuple(map(int, values))
                row = (size, phase, version, *values)
                if phase == "membership-last":
                    assert row[HEADER.index("read_bytes")] == trip_bytes
                raw.writerow(row)
                rows.setdefault((phase, version), []).append(values)
    for (phase, version), trials in rows.items():
        assert len(trials) == samples and len({t[2:] for t in trials}) == 1
        result.writerow((size, phase, version, *(statistics.median(c) for c in zip(*trials))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default=BASE)
    parser.add_argument("--samples", type=int, default=5)
    parser.add_argument("--sizes", type=int, nargs="+", default=cards.SIZES, choices=cards.SIZES)
    args = parser.parse_args()
    if sys.platform != "darwin" or args.samples < 1:
        parser.error("Use an Apple silicon Mac and at least one sample.")
    work = Path(tempfile.mkdtemp(prefix="bird-menu-"))
    print(work, file=sys.stderr, flush=True)
    generators = build(work, args.base)
    result = csv.writer(sys.stdout, lineterminator="\n")
    result.writerow(HEADER)
    with (work / "trials.csv").open("w") as out:
        raw = csv.writer(out)
        raw.writerow(HEADER)
        for size in args.sizes:
            run(work, size, generators, args.samples, raw, result)
            out.flush()
            sys.stdout.flush()


if __name__ == "__main__":
    main()
