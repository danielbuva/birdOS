#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline scraper comparison on macOS. Run with python3 -B tools/large-library/scraper.py.

Report medians from fresh, single-threaded processes. Keep each run in trials.csv
in the printed temporary folder. Each pair uses the same catalog, reference index
and local pictures. Read and write counts are calls that transferred bytes and
the bytes transferred, including the catalog. The separate mapped size is the
picture index, opened before counting instructions. Directory reads, metadata,
physical card traffic and time spent waiting for the card are not measured.
The Mac counts instructions in the kernel too. All four library sizes use
the same 30,000-title reference index, with no downloads.
Missing lists run at the end of the preceding process and share its mapped index
and peak RSS. Counting stops when the list reaches the screen, before verification.
"""
import argparse
import collections
import csv
import filecmp
import os
from pathlib import Path
import re
import runpy
import statistics
import struct
import subprocess
import sys
import tempfile
import zlib

from cards import SIZES, STAMP, amber

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = "8d7e9b6cfe4d7089bf4aee9988cad87adbcd2e19"
PHASES = ("requests", "covers", "missing-new", "reopen", "missing-old", "likeness")
COLUMNS = ("games", "phase", "version", "instructions", "peak_kib", "read_calls",
           "read_bytes", "write_calls", "write_bytes", "index_mapped_bytes")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def programs(work, base):
    """Compile the identical driver against the old source and this worktree."""
    build = runpy.run_path(str(ROOT / "kernel/rocknix/tests/test-scraper-library.py"))["build"]
    old, current = work / "before", work / "after"
    old.mkdir()
    current.mkdir()
    headers = ["launcher/bird-notice.h", "apps/kit/bird-kit.h", "apps/kit/bird-look.h",
               "tools/phone/bird-online.h", "tools/phone/bird-wifi-ask.h"]
    files = git("ls-tree", "-r", "--name-only", base, "--", "apps/scraper").decode().splitlines()
    for path in headers + [f for f in files if f.endswith((".h", "/bird-scraper.c"))]:
        dest = old / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(git("show", f"{base}:{path}"))
    driver = HERE / "scraper.c"
    return {"before": build(old, driver, old), "after": build(current, driver)}


def reference(work):
    # Use the real offline picture index writer, with invented titles only.
    app = ROOT / "apps/scraper"
    index = runpy.run_path(str(app / "picture-index.py"))
    collection = re.search(r'\{ "GBA", \{ "([^"]+)"', (app / "match.h").read_text())[1]
    titles = {Path(amber(i)).stem: ("B", Path(amber(i)).stem) for i in range(max(SIZES))}
    data = index["build"]({collection: titles}, {collection: b"0" * 40}, work / "empty", index["Tool"](work))
    (work / "picture-index.bin").write_bytes(data)


def png(color):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    header = struct.pack(">IIBBBBB", 8, 8, 8, 2, 0, 0, 0)
    # Give each cover a distinct solid RGB565 color, even after compression.
    rgb = bytes(((color >> 11) * 255 // 31, (color >> 5 & 63) * 255 // 63, (color & 31) * 255 // 31))
    pixels = (b"\0" + rgb * 8) * 8
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) +
            chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b""))


def library(work, n, catalog):
    folder = work / str(n)
    images = folder / "local/GBA/images"
    images.mkdir(parents=True)
    system = next(s for s in catalog["SYSTEMS"] if s.directory == "GBA")
    rows = [(Path(amber(i)).stem, "/storage/roms/" + amber(i), Path(amber(i)).name) for i in range(n)]
    (folder / "library.catalog").write_bytes(catalog["render_binary"]([(system, rows)], []))
    (folder / "favorites.txt").write_text("".join(path + "\n" for _, path, _ in rows[::10]))
    (folder / "recent.txt").write_text("".join(path + "\n" for _, path, _ in rows[-36:]))
    broken = png(0)[:11]
    image_bytes = 0
    for i, (stem, _, _) in enumerate(rows):
        path = images / (stem + ".png")
        image_bytes += path.write_bytes(png(i + 1) if i % 10 else broken)
        os.utime(path, (STAMP, STAMP))
    return folder, image_bytes


def verify(folder, n):
    """Check the on-card table and all five blocks per cover against the generated colors."""
    table = (folder / "GBA.a").read_bytes()
    pixels = (folder / "GBA.pix").read_bytes()
    assert len(table) == 32 + n * 32 and struct.unpack_from("<I", table, 24)[0] == n
    entries = {game: (at, width, height) for game, at, width, height
               in struct.iter_unpack("<Q8xIHH8x", table[32:])}
    assert len(entries) == n
    for i in range(n):
        game = 14695981039346656037
        for byte in ("/storage/roms/" + amber(i)).encode():
            game = ((game ^ byte) * 1099511628211) & ((1 << 64) - 1)
        at, width, height = entries[game]
        if i % 10:
            assert at and (width, height) == (8, 8)
            expected = struct.pack("<HH4x", i + 1, i + 1) * 5
            assert pixels[at * 512:at * 512 + 40] == expected
        else:
            assert (at, width, height) == (0, 0, 0)


def compare(exes, folder, image_bytes, n, runs, writer, raw):
    data = collections.defaultdict(list)
    catalog = sum((folder / name).stat().st_size for name in ("library.catalog", "favorites.txt", "recent.txt"))
    table, good = 32 * (1 + n), n - n // 10
    traffic = {
        "requests": (3, catalog, 0, 0),
        "covers": (3 + n, catalog + image_bytes, good + 1, table + good * 40),
        "reopen": (4, catalog + table, 0, 0),
    }
    for trial in range(runs):
        outputs = []
        for version in (reversed(exes) if trial % 2 else exes):
            # Keep both output paths the same length.
            out = folder / f"{trial}-{version:_<6}"
            out.mkdir()
            (out / "queue").mkdir()
            outputs.append(out)
            for phase in ("requests", "covers", "reopen", "likeness"):
                target = f"{out.name}/queue" if phase == "requests" else out.name
                result = subprocess.check_output([exes[version], phase, str(n), target], cwd=folder, text=True)
                for line in result.splitlines():
                    name, *numbers = line.split()
                    sample = tuple(map(int, numbers))
                    assert sample[2:6] == traffic.get(name, (0, 0, 0, 0))
                    raw.writerow((trial, n, name, version, *sample))
                    data[version, name].append(sample)
        verify(outputs[0], n)
        for name in ("GBA.a", "GBA.pix"):
            assert filecmp.cmp(outputs[0] / name, outputs[1] / name, shallow=False)
    for phase in PHASES:
        for version in exes:
            samples = data[version, phase]
            assert len(samples) == runs
            # The same number of calls and bytes in every trial and both versions.
            assert all(row[2:] == data["before", phase][0][2:] for row in samples)
            writer.writerow((n, phase, version, *(statistics.median(c) for c in zip(*samples))))
    sys.stdout.flush()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default=BASE)
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--sizes", type=int, nargs="+", choices=SIZES, default=SIZES)
    args = parser.parse_args()
    if sys.platform != "darwin":
        sys.exit("This comparison needs the macOS instruction counter.")
    if args.runs < 1:
        parser.error("Choose at least one run.")
    base = git("rev-parse", "--verify", args.base + "^{commit}").decode().strip()
    work = Path(tempfile.mkdtemp(prefix="bird-scraper-"))
    print(f"Comparing {args.runs} runs per version against {base}, using {work}", file=sys.stderr)
    exes = programs(work, base)
    reference(work)
    catalog = runpy.run_path(str(ROOT / "generate-launcher-catalog.py"))
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(COLUMNS)
    with (work / "trials.csv").open("w") as out:
        raw = csv.writer(out)
        raw.writerow(("trial", *COLUMNS))
        for n in args.sizes:
            folder, image_bytes = library(work, n, catalog)
            compare(exes, folder, image_bytes, n, args.runs, writer, raw)
            out.flush()


if __name__ == "__main__":
    main()
