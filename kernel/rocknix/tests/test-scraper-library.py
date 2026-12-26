#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The scraper's library operations on generated data, without Linux or a network."""
import contextlib
import pathlib
import random
import runpy
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def host_compiler():
    compiler = shutil.which("clang") or shutil.which("gcc")
    if not compiler:
        print("SKIP: the scraper needs a C compiler")
        sys.exit(77)
    return compiler


def build(work, driver=HERE / "scraper-library-host.c", source=ROOT):
    compiler = host_compiler()
    flags = ["-std=gnu11", "-O2", "-Wno-parentheses", "-ffunction-sections",
             "-I", source / "apps/kit", "-I", source / "tools/phone", "-I", source / "apps/scraper"]
    link = ["-lm", "-lpthread", "-lcurl", "-lpng", "-ljpeg", "-lz"]
    if sys.platform == "darwin":
        # Only the unused Linux entry point needs this include.
        (work / "sys").mkdir(exist_ok=True)
        (work / "sys/eventfd.h").touch()
        flags.extend(["-I", work, "-Wno-deprecated-declarations"])
        link += ["-Wl,-dead_strip"]
        for base in ("/opt/homebrew/opt", "/usr/local/opt"):
            for lib in ("libpng", "jpeg-turbo"):
                if not (pathlib.Path(base) / lib).is_dir():
                    continue
                flags.append(f"-I{base}/{lib}/include")
                link.append(f"-L{base}/{lib}/lib")
    else:
        link += ["-Wl,--gc-sections"]
    probe = "#include <curl/curl.h>\n#include <png.h>\n#include <stdio.h>\n#include <jpeglib.h>\n#include <zlib.h>\n"
    if subprocess.run([compiler, *flags, "-E", "-x", "c", "-"], input=probe, text=True, capture_output=True).returncode:
        print("SKIP: the scraper needs the development headers for curl, PNG, JPEG and zlib")
        sys.exit(77)
    exe = work / "scraper-library"
    subprocess.run([compiler, *flags, driver, "-o", exe, *link], check=True)
    return exe


def priorities(work, exe):
    catalog = runpy.run_path(str(ROOT / "generate-launcher-catalog.py"))
    rng = random.Random(214)
    folder = work / "library.catalog"
    for size in (1, 2, 37, 1099):
        systems = []
        for system in catalog["SYSTEMS"]:
            if system.directory not in ("GB", "GBA", "GBC"):
                continue
            entries = []
            for i in range(size):
                stem = ["空", "달", "قمر", "🌕"][i % 4] + str(i)
                name = rng.choice(["", ".sd2/extra/", "trees/" * 12]) + stem + ".zip"
                path = f"/storage/roms/{system.directory}/{name}"
                entries.append((stem, path, name))
            systems.append((system, sorted(entries)))
        binary = catalog["render_binary"](systems, [])
        folder.write_bytes(binary)
        paths = [entry[1] for _, entries in systems for entry in entries]
        favorites = rng.choices(paths, k=size)
        recent = rng.choices(paths, k=9)
        (work / "favorites.txt").write_bytes(("\r\n".join(favorites) + "\r\n/storage/roms/GB/absent.zip\r\n").encode())
        (work / "recent.txt").write_bytes("\n".join(f"1\t{p}\t2" for p in recent).encode())
        priority = set(favorites + recent)
        for case in ("all", "one"):
            found = subprocess.check_output([exe, case], cwd=work).decode().splitlines()
            assert found == [p for p in paths if p in priority and (case == "all" or p.startswith("/storage/roms/GBA/"))]
    # A damaged range must not make the second system reuse the first system's rows.
    bad = bytearray(binary)
    struct.pack_into("<I", bad, 128 + 8 * len(systems) + 4, 0)
    folder.write_bytes(bad)
    subprocess.run([exe, "invalid"], cwd=work, check=True)
    print("ok - Favorites and Recent by exact path")


def selected(work, exe):
    catalog = runpy.run_path(str(ROOT / "generate-launcher-catalog.py"))
    systems = []
    for system in catalog["SYSTEMS"]:
        size = {"A2600": 4097, "GB": 5, "GBA": 97, "GG": 12}.get(system.directory)
        if size:
            systems.append((system, [(str(i), f"/storage/roms/{system.directory}/{i}.zip", str(i))
                                     for i in range(size)]))
    (work / "library.catalog").write_bytes(catalog["render_binary"](systems, []))
    for wanted in ("GB", "gone"):
        found = subprocess.check_output([exe, wanted], cwd=work).decode().splitlines()
        assert found == [path for system, entries in systems if wanted in ("gone", system.directory)
                         for _, path, _ in entries]
    print("ok - One system after a longer name, then a missing choice")


def run(work):
    match = work / "scraper-match"
    subprocess.run([host_compiler(), "-std=c11", "-O2", "-I", ROOT / "apps/scraper",
                    HERE / "scraper-match-host.c", "-lm", "-o", match], check=True)
    subprocess.run([match], check=True, cwd=work)
    exe = build(work)
    for case in ("sharing", "completed", "allocations", "local-memory", "queue", "missing",
                 "blocked", "short", "capacity"):
        subprocess.run([exe, case], check=True, cwd=work)
        print("ok -", case)
    priorities(work, exe)
    selected(work, exe)


if __name__ == "__main__":
    keep = "--keep" in sys.argv
    with (contextlib.nullcontext(tempfile.mkdtemp()) if keep else tempfile.TemporaryDirectory()) as folder:
        if keep:
            print("Working directory", folder)
        run(pathlib.Path(folder).resolve())
