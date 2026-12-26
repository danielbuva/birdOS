#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline scraper comparison on macOS. Run with python3 -B tools/large-library/scraper.py.

Report medians from fresh, single-threaded processes. Each pair uses the same
catalog, reference index and local pictures. Read and write counts are successful
calls and actual bytes, including the catalog. The separate mapped size is the
picture index, opened before counting instructions. Directory reads, metadata,
physical card traffic and time spent waiting for the card are not measured.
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
PHASES = ("requests", "covers", "missing-new", "reopen", "missing-old", "likeness")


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


def png():
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    header = struct.pack(">IIBBBBB", 8, 8, 8, 2, 0, 0, 0)
    pixels = (b"\0" + b"\x80\x40\x10" * 8) * 8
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
    for name, data in (("good", png()), ("broken", png()[:11])):
        (folder / name).write_bytes(data)
        os.utime(folder / name, (STAMP, STAMP))
    for i, (stem, _, _) in enumerate(rows):
        os.link(folder / ("good" if i % 10 else "broken"), images / (stem + ".png"))
    return folder


def compare(exes, folder, n, runs, writer):
    data = collections.defaultdict(list)
    for trial in range(runs):
        outputs = []
        for version in (reversed(exes) if trial % 2 else exes):
            out = folder / f"{trial}-{version}"
            out.mkdir()
            (out / "queue").mkdir()
            outputs.append(out)
            for phase in ("requests", "covers", "reopen", "likeness"):
                target = f"{out.name}/queue" if phase == "requests" else out.name
                result = subprocess.check_output([exes[version], phase, str(n), target], cwd=folder, text=True)
                for line in result.splitlines():
                    name, *numbers = line.split()
                    sample = tuple(map(int, numbers))
                    if name == "covers":
                        assert sample[4] == 1 + n - n // 10  # good pictures and one table
                    else:
                        assert sample[4:6] == (0, 0)
                    data[version, name].append(sample)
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
    parser.add_argument("--base", default="c6799c7a6")
    parser.add_argument("--runs", type=int, default=3)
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
    writer.writerow(("games", "phase", "version", "instructions", "peak_kib",
                     "read_calls", "read_bytes", "write_calls", "write_bytes", "index_mapped_bytes"))
    for n in args.sizes:
        compare(exes, library(work, n, catalog), n, args.runs, writer)


if __name__ == "__main__":
    main()
