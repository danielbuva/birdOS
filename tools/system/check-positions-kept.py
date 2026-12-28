#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Positions made by one build and kept, so that every later build can be tried on them.

usage: check-positions-kept.py make BUILD GAMES SET [--frames N] [--bios FOLDER] [--host FILE] [CORE...]
       check-positions-kept.py open BUILD SET [--games GAMES] [--bios FOLDER] [--host FILE] [CORE...]

GAMES holds a folder for each emulator and in it its games: a file, or a folder with a disc's
files. BUILD is a folder with the cores (*_libretro.so) or an unpacked SYSTEM of this machine's
kind. `make` plays each game, keeps the position and the in-game save, and writes down what the
next 120 pictures and the memory look like after opening it: SET/CORE/GAME. The game goes along
unless --without-games. `open` does the same with another build's emulator and compares.

  the same     every picture and both memories
  alike        it goes on, the last picture looks the same, something in between differs
  DIFFERENT    it goes on, but shows something else: look at both
  refused      the emulator says no. The game starts from its in-game save then
               (check-positions.py tries that part, with RetroArch)
  FAILED       the emulator ends, hangs or can't open the game

This is the emulator alone. The program it runs in is check-positions-core.c, built here if
--host names none; it needs the headers and libraries of EGL, OpenGL ES (not with --no-gl)
and zlib.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import lzma
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
DISC = ".m3u", ".cue", ".gdi", ".chd", ".ccd", ".toc"
AFTER, WARM = 120, 3        # pictures compared; pictures before a position is put in, as in RetroArch


class Build:
    """A folder with the cores, or an unpacked SYSTEM, whose programs run with its own C library."""
    def __init__(self, folder, host=None):
        self.folder = Path(folder).resolve()
        cores = self.folder / "usr/lib/libretro"
        self.system = cores.exists()
        self.cores = cores if self.system else self.folder / "cores" if (self.folder / "cores").exists() else self.folder
        loader = next(iter(sorted((self.folder / "usr/lib").glob("ld-linux-*"))), None)
        libraries = f"{self.folder}/usr/lib:{self.folder}/usr/lib/pulseaudio"
        self.run = [str(loader), "--library-path", libraries] if loader else []
        options = self.folder / "usr/config/retroarch/retroarch-core-options.cfg"
        self.options = options if options.exists() else "-"
        self.host = host

    def core(self, name):
        return self.cores / f"{name}_libretro.so"

    def play(self, core, game, bios, *steps):
        """The program's last word, or None and why."""
        with tempfile.TemporaryDirectory(prefix="positions-") as folder:
            for file in bios.iterdir() if bios else ():
                os.symlink(file.resolve(), Path(folder, file.name))
            try:
                p = subprocess.run([*self.run, self.host, self.core(core), game, folder, self.options, *map(str, steps)], cwd=folder,
                                   env=dict(os.environ, EGL_PLATFORM="surfaceless"), stdin=subprocess.DEVNULL,
                                   capture_output=True, text=True, errors="replace", timeout=900)
            except subprocess.TimeoutExpired:
                return None, "no end after 15 minutes"
        said = [line for line in p.stdout.splitlines() if line in ("loaded", "refused") or line.startswith("saved ")]
        if p.returncode or not said:
            return None, (p.stderr.strip().splitlines() or [f"ended with {p.returncode}"])[-1][:200]
        return said[-1], ""


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def start_file(game):
    """The file an emulator opens."""
    if game.is_file():
        return game
    files = sorted(p for p in game.iterdir() if p.is_file())
    return next((p for ending in DISC for p in files if p.suffix.lower() == ending), files[0])


def opened(build, core, game, bios, state, save, folder, name):
    after = folder / name
    word, why = build.play(core, game, bios, "bring", save, "run", WARM, "load", state, "watch", AFTER, after)
    if word is None:
        return "FAILED", why, None
    text = after.read_text().splitlines()
    return word, "", dict(pictures=text[:AFTER], dots=text[AFTER][5:], memory=text[AFTER + 1], save=text[AFTER + 2])


def distance(a, b):
    a, b = bytes.fromhex(a), bytes.fromhex(b)
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a)


def verdict(one, other):
    if one == other:
        return "the same", ""
    parts = [k for k in ("memory", "save") if one[k] != other[k]]
    pictures = sum(a != b for a, b in zip(one["pictures"], other["pictures"]))
    far = distance(one["dots"], other["dots"])
    why = f"{pictures} of {AFTER} pictures differ, the last by {far:.1f} of 255" + "".join(f", {p} differs" for p in parts)
    return ("alike" if far < 4 else "DIFFERENT"), why


def make(ask, build, core, game):
    folder = ask.set / core / game.name
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix="positions-") as scratch:
        state, save = Path(scratch, "state"), folder / "save"
        word, why = build.play(core, start_file(game), ask.bios, "run", ask.frames, "save", state, "keep", save)
        if word is None:
            shutil.rmtree(folder)
            return "FAILED", why
        seen = [opened(build, core, start_file(game), ask.bios, state, save, Path(scratch), f"after{i}") for i in range(2)]
        if any(word != "loaded" for word, _, _ in seen):
            shutil.rmtree(folder)
            return "FAILED", f"its own position: {seen[0][0]} {seen[0][1]}"
        (folder / "state.xz").write_bytes(lzma.compress(state.read_bytes(), preset=6))
        size = state.stat().st_size
    steady, how = verdict(seen[0][2], seen[1][2])
    (folder / "after.json").write_text(json.dumps(dict(
        seen[0][2], core=digest(build.core(core)), frames=ask.frames, size=size, steady=steady == "the same",
        moves=len(set(seen[0][2]["pictures"])), start=start_file(game).name, game=digest(start_file(game))), indent=1) + "\n")
    if not ask.without_games:
        copy = folder / "game"
        shutil.copytree(game, copy) if game.is_dir() else (copy.mkdir(), shutil.copy(game, copy))
    note = f"{size} bytes, {len(set(seen[0][2]['pictures']))} different pictures"
    return "made", note + ("" if steady == "the same" else f"; not the same twice: {how}")


def try_open(ask, build, core, folder):
    kept = json.loads((folder / "after.json").read_text())
    own = folder / "game" / kept["start"]
    game = own if own.exists() else ask.games and start_file(ask.games / core / folder.name)
    if not game or not game.exists():
        return "NOT TESTED", "the game isn't here"
    if digest(game) != kept["game"]:
        return "NOT TESTED", "another version of the game"
    same = digest(build.core(core)) == kept["core"]
    with tempfile.TemporaryDirectory(prefix="positions-") as scratch:
        state = Path(scratch, "state")
        state.write_bytes(lzma.decompress((folder / "state.xz").read_bytes()))
        word, why, now = opened(build, core, game, ask.bios, state, folder / "save", Path(scratch), "after")
    if word == "loaded":
        word, why = verdict({k: kept[k] for k in now}, now)
        if word != "the same" and not kept["steady"]:
            why += "; it wasn't the same twice when it was made either"
    return word, ", ".join(filter(None, (why, "the same emulator as then" if same else "")))


def main():
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("what", choices=("make", "open"))
    ask.add_argument("--host", type=Path)
    ask.add_argument("--bios", type=Path)
    ask.add_argument("--games", type=Path)
    ask.add_argument("--without-games", action="store_true")
    ask.add_argument("--no-gl", action="store_true", help="only emulators that draw themselves")
    ask.add_argument("--frames", type=int, default=900)
    ask.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    ask.add_argument("build")
    ask.add_argument("rest", nargs="+")
    ask = ask.parse_args()
    if ask.what == "make":
        ask.games, ask.rest = Path(ask.rest[0]), ask.rest[1:]
    if not ask.rest:
        raise SystemExit("which set?")
    ask.set, cores = Path(ask.rest[0]).resolve(), ask.rest[1:]
    source = ask.games if ask.what == "make" else ask.set
    work = [(c.name, game) for c in sorted(source.iterdir()) if c.is_dir() and (not cores or c.name in cores)
            for game in sorted(c.iterdir()) if not game.name.startswith(".")]
    if not work:
        raise SystemExit("nothing to do")
    with tempfile.TemporaryDirectory(prefix="positions-host-") as folder:
        if not ask.host:
            ask.host = Path(folder, "host")
            gl = ["-DNO_GL"] if ask.no_gl else ["-lEGL", "-lGLESv2"]
            subprocess.run([os.environ.get("CC", "cc"), "-O2", "-std=gnu11", HERE / "check-positions-core.c", "-o", ask.host,
                            *gl, "-ldl", "-lz"], check=True)
        build = Build(ask.build, ask.host.resolve())

        def job(one):
            core, game = one
            if not build.core(core).exists():
                return "NOT TESTED", "this build doesn't have the emulator"
            return (make if ask.what == "make" else try_open)(ask, build, core, game.resolve())
        count = {}
        with ThreadPoolExecutor(ask.jobs) as pool:
            for (core, game), (word, why) in zip(work, pool.map(job, work)):
                count[word] = count.get(word, 0) + 1
                print(f"{core:18} {game.name[:40]:40} {word}{': ' + why if why else ''}", flush=True)
    print(", ".join(f"{n} {word}" for word, n in sorted(count.items())))
    raise SystemExit(any(word in count for word in ("FAILED", "DIFFERENT", "refused", "NOT TESTED")))


if __name__ == "__main__":
    main()
