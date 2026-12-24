#!/usr/bin/env python3
"""Every N64 or Dreamcast game of a folder, compared at the same moments. No handheld.

    python3 tools/cloud/check-games.py CORE.so GAMES OUT --headers TREE/libretro-common/include
        [--system n64|dreamcast] [--renderers gln64,glide64,gliden64] [--old OLD.so] [--minutes 2] [--every 6]
        [--jobs 3] [--only WORD] [--with "ld.so --library-path ..."] [option=value ...]

Runs on Linux of the core's own processor, so the very file of a build runs in an arm64
container on an Apple Mac. Needs a C compiler ($CC) and a Mesa that draws on the processor:
libegl-dev libgles2 libegl-mesa0, or our own Mesa built with -Dgallium-drivers=swrast
-Dllvm=disabled -Dplatforms= (24.0.5 tried on x86: gln64 draws 200 simple pictures a second at
320x240, GLideN64 14). LIBGL_DRIVERS_PATH then names its dri folder, and --with the
program loader of our system with the folders of both.
frames.c plays each game with the same presses of Start, A and the d-pad. The game's own time
is counted, so a renderer that is slow here shows the same scene as a fast one.

Dreamcast: --old names the core to be replaced, and that one is the measure.

N64: every renderer in a column. gln64 is what a card uses, with the core's own list of games that go to another renderer.
"gln64!" goes round that list: the game gets a copy with another number in its header.
--old draws with another core as a card would, in a column of its own.
GLideN64 is the most complete one, so the others are held against it. It is the measure for
"something is missing here", not for "this is right": look at the sheet. OUT/<game>.png has a
row for each moment and a column for each renderer. OUT/games.tsv has for each of them:

    black  moments with nothing on the screen while the measure shows a picture
    far    moments with another picture than the measure's
    parts  moments where at least two of 192 fields are far off: a box, letters or a figure
    speed  runs in a second here. It says nothing about the handheld.

OUT holds pictures of games. Keep it where the games are, and delete it after.
"""
import argparse
import concurrent.futures
import os
import shlex
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib
from pathlib import Path

A, START, UP, DOWN, LEFT, RIGHT = 0, 3, 4, 5, 6, 7
WIDE, HIGH = 160, 120                                       # of a picture in the sheet
SYSTEMS = {"n64": ((".z64", ".n64", ".v64", ".zip"), "gliden64"),
           "dreamcast": ((".chd", ".gdi", ".cdi"), "old")}  # files, and what the others are held against


def presses(runs):
    """Start and A in turns, so that menus open and games begin, and now and then a direction."""
    out = []
    for turn, at in enumerate(range(300, runs, 90)):
        key = (START, A, A, (UP, RIGHT, DOWN, LEFT)[turn // 4 % 4])[turn % 4]
        out.append(f"{at}-{at + (45 if key >= UP else 5)}:{key}")
    return ",".join(out)


def small(path):
    """A picture as WIDE x HIGH points, taken from the middle of each field."""
    data = path.read_bytes()
    kind, size, most, pixels = data.split(b"\n", 3)
    wide, high = map(int, size.split())
    assert kind == b"P6" and most == b"255"
    columns = [(2 * x + 1) * wide // (2 * WIDE) * 3 for x in range(WIDE)]
    return b"".join(pixels[row + at:row + at + 3] for y in range(HIGH)
                    for row in [(2 * y + 1) * high // (2 * HIGH) * wide * 3] for at in columns)


def fields(picture):
    """The mean colour of 16 x 12 fields: what is where, without edges and letters."""
    out = []
    for top in range(0, HIGH, 10):
        for left in range(0, WIDE, 10):
            block = b"".join(picture[(y * WIDE + left) * 3:(y * WIDE + left + 10) * 3] for y in range(top, top + 10))
            out += (sum(block[part::3]) / 100 for part in range(3))
    return out


def apart(one, other):
    """How far two pictures are apart as a whole, and in how many fields they are far apart."""
    off = [abs(a - b) for a, b in zip(one, other)]
    return sum(off) / len(off), sum(max(off[at:at + 3]) > 48 for at in range(0, len(off), 3))


def png(path, wide, high, pixels):
    rows = b"".join(b"\0" + pixels[at:at + wide * 3] for at in range(0, wide * high * 3, wide * 3))
    out = b"\x89PNG\r\n\x1a\n"
    for name, data in ((b"IHDR", struct.pack(">IIBBBBB", wide, high, 8, 2, 0, 0, 0)), (b"IDAT", zlib.compress(rows, 6)), (b"IEND", b"")):
        out += struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    path.write_bytes(out)


def unlisted(game, folder):
    """A copy with a number no list knows, in whichever byte order the file has."""
    if game.suffix.lower() == ".zip":
        with zipfile.ZipFile(game) as archive:
            data = bytearray(archive.read(max(archive.infolist(), key=lambda one: one.file_size)))
    else:
        data = bytearray(game.read_bytes())
    turned = {b"\x80\x37": 0, b"\x37\x80": 1, b"\x40\x12": 3}[bytes(data[:2])]
    for at in (0x3C, 0x3D):
        data[at ^ turned] = ord("Z")
    copy = Path(folder) / "game.z64"
    copy.write_bytes(data)
    return copy


def play(start, core, game, renderer, runs, every, more):
    """The game once, with one core and renderer. The small pictures by moment, the speed, or why it failed."""
    with tempfile.TemporaryDirectory(prefix="n64-") as folder:
        if renderer and renderer.endswith("!"):
            game, renderer = unlisted(game, folder), renderer[:-1]
        words = [*start, core, game, folder, runs, every, f"press={presses(runs)}",
                 *([f"parallel-n64-gfxplugin={renderer}"] if renderer else []), *more]
        try:
            done = subprocess.run([str(word) for word in words], env=dict(os.environ, EGL_PLATFORM="surfaceless"), timeout=1800,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            speed = 0.0
            for line in done.stdout.decode().splitlines():
                if " runs in " in line:
                    speed = runs / max(float(line.split()[3]), 0.1)
            failed = "" if done.returncode == 0 else f"stopped with {done.returncode}: " + \
                " / ".join(done.stderr.decode("utf-8", "replace").splitlines()[-2:])
        except subprocess.TimeoutExpired:
            speed, failed = 0.0, "not through after half an hour"
        return {int(path.stem): small(path) for path in sorted(Path(folder).glob("*.ppm"))}, speed, failed


def main():
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("core", type=Path)
    options.add_argument("games", type=Path)
    options.add_argument("out", type=Path)
    options.add_argument("more", nargs="*", help="option=value of the core")
    options.add_argument("--headers", type=Path, required=True)
    options.add_argument("--system", choices=SYSTEMS, default="n64")
    options.add_argument("--renderers", default="gln64,glide64,gliden64")
    options.add_argument("--old", type=Path, help="another core, as a card uses it")
    options.add_argument("--minutes", type=float, default=2)
    options.add_argument("--every", type=float, default=6, help="seconds between two moments")
    options.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 3))
    options.add_argument("--only", default="")
    options.add_argument("--with", dest="start", default="", help="what starts a program of this system")
    word = options.parse_intermixed_args()

    word.out.mkdir(parents=True, exist_ok=True)
    host = word.out / "frames"
    subprocess.run([*shlex.split(os.environ.get("CC", "cc")), "-O2", "-I", word.headers, Path(__file__).with_name("frames.c"), "-o", host, "-lEGL", "-ldl"], check=True)
    games = [path for path in sorted(word.games.iterdir()) if path.suffix.lower() in SYSTEMS[word.system][0]
             and word.only.lower() in path.name.lower()]
    if not games:
        sys.exit(f"no games of this system in {word.games}")
    n64 = word.system == "n64"
    columns = [(renderer, word.core, renderer) for renderer in word.renderers.split(",")] if n64 else [("new", word.core, None)]
    if word.old:
        columns.append(("old", word.old, "gln64" if n64 else None))
    runs, every = int(word.minutes * 3600), int(word.every * 60)

    table = word.out / "games.tsv"
    table.write_text("game\trenderer\tmoments\tblack\tfar\tparts\tspeed\tfailed\n")
    print("columns of each sheet, from the left:", ", ".join(name for name, *_ in columns), flush=True)
    with concurrent.futures.ThreadPoolExecutor(word.jobs) as pool:
        started = [(game, [pool.submit(play, [*shlex.split(word.start), host.resolve()], core.resolve(), game.resolve(), renderer, runs, every, word.more)
                           for _, core, renderer in columns]) for game in games]
        for game, work in started:
            results = [part.result() for part in work]
            names = [name for name, *_ in columns]
            chief = SYSTEMS[word.system][1]
            measure = results[names.index(chief)][0] if chief in names else {}
            wanted = {at: fields(picture) for at, picture in measure.items()}
            moments = list(range(every, runs + 1, every))
            for name, (pictures, speed, failed) in zip(names, results):
                seen = {at: fields(picture) for at, picture in pictures.items()}
                black = [at for at in wanted if max(wanted[at]) > 40 and max(seen.get(at, [0])) < 12]
                off = [apart(wanted[at], seen[at]) for at in wanted if at in seen and at not in black]
                far = sum(whole > 16 for whole, _ in off)
                parts = sum(whole <= 16 and count >= 2 for whole, count in off)
                row = (game.stem, name, len(pictures), len(black), far, parts, round(speed), failed)
                with table.open("a") as out:
                    out.write("\t".join(map(str, row)) + "\n")
                print(*row, sep="\t", flush=True)
            empty = bytes((48, 0, 48)) * WIDE                  # no picture came at this moment
            sheet = b"".join(b"".join((pictures[at][y * WIDE * 3:(y + 1) * WIDE * 3] if at in pictures else empty)
                                      for pictures, *_ in results) for at in moments for y in range(HIGH))
            png(word.out / f"{game.stem}.png", WIDE * len(columns), HIGH * len(moments), sheet)
    shutil.copy(table, word.out / "last.tsv")


if __name__ == "__main__":
    main()
