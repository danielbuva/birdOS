#!/usr/bin/env python3
"""What converted themes cost, counted on a computer: start size, card bytes for a
move, memory and instructions for a frame.
usage: cost.py PACK...   PACK is a folder convert.mjs wrote. Needs clang and valgrind.
x86 instructions of the real program (callgrind), not a time on a handheld. The
same count for one whole xmbird frame is 12 million."""
import gzip
import json
import pathlib
import runpy
import statistics
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
# Home, then along the systems at one a second, then a list of games.
WALK = "1500 .\n" + "900 r\n" * 4 + "900 l\n" * 4 + "900 a\n500 d\n900 a\n" + "900 r\n" * 5 + "900 a\n" + "700 d\n" * 3 + "900 .\n"
LIST = sum(int(line.split()[0]) for line in WALK.splitlines()[:-4]) + 500  # later than this only the list moves


def one(pack, program):
    demo = runpy.run_path(str(HERE / "demo.py"), run_name="cost", init_globals={})
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        demo["make_card"].__globals__["PACK"] = pack
        demo["make_card"](tmp / "storage")
        (tmp / "run/bird").mkdir(parents=True)
        (tmp / "run/bird/application-contract-ready").touch()
        (tmp / "walk").write_text(WALK)
        run = subprocess.run(["valgrind", "--tool=callgrind", "--collect-atstart=no", "--toggle-collect=pl_compose",
                              "--dump-before=pl_compose", f"--callgrind-out-file={tmp}/cg", program, tmp, tmp / "walk"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        if run.returncode:
            sys.exit(run.stderr[-2000:])
        frames = []
        for file in sorted(tmp.glob("cg*"), key=lambda f: int(f.suffix[1:] or 1e9)):  # the last one has no number
            for line in file.read_text().splitlines():
                if line.startswith(("summary:", "totals:")) and int(line.split()[1]):
                    frames.append(int(line.split()[1]))
                    break
        said = [line.split() for line in run.stderr.splitlines()]
        times = [int(w[2]) for w in said if w[:2] == ["m", "frame"]]
        drawn = [int(w[2]) for w in said if w[:2] == ["m", "drawn"]]
        if not len(frames) == len(times) == len(drawn):
            sys.exit(f"{pack.name}: {len(frames)} frames counted, {len(times)} said")
        # A frame in which nothing moved by a whole pixel draws nothing and is left out.
        moves = [n for n, ms, area in zip(frames, times, drawn) if ms > times[0] + LIST and area]
        frames = [n for n, area in zip(frames, drawn) if area]
        late = 0  # frames shown before all their pictures were in
        for line in run.stderr.splitlines():
            words = line.split()
            if words[:2] == ["m", "frame"]:
                late += int(words[3]) > 0
    start = (pack / "start.bird").read_bytes()
    step = json.loads((pack / "report.json").read_text())["step"]
    return {"theme": pack.name, "start": len(gzip.compress(start, 9, mtime=0)), "card": (pack / "theme.bird").stat().st_size,
            "frame": statistics.median(frames), "worst": max(frames), "list": statistics.median(moves or [0]), "frames": len(frames),
            "move": step["usual"][0], "most": step["most"][0], "late": late}


def main():
    packs = [pathlib.Path(p).resolve() for p in sys.argv[1:]]
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["sh", ROOT / "tools/look/build.sh", "plumage", tmp], check=True, stdout=subprocess.DEVNULL)
        program = len(gzip.compress((pathlib.Path(tmp) / "bird-launcher-early").read_bytes(), 9, mtime=0))
        subprocess.run(["clang", "-std=gnu11", "-O2", "-g", "-w", '-DBIRD_LOOK="plumage/look.h"', "-DPL_MEASURE",
                        "-o", f"{tmp}/film", ROOT / "tools/look/film.c"], check=True)
        with ThreadPoolExecutor(4) as pool:
            rows = list(pool.map(lambda p: one(p, f"{tmp}/film"), packs))
    print(f"program {program / 1024:.0f} KB packed")
    print("| Theme | Start (program and pack) | On the card | One frame, usual / most | A move in a list | Read for the next system, usual / most | Frames before a picture was in |\n|---|---:|---:|---:|---:|---:|---:|")
    for r in rows:
        print(f"| {r['theme']} | {(program + r['start']) / 1024:.0f} KB | {r['card'] / 1e6:.1f} MB | {r['frame'] / 1e6:.1f} / {r['worst'] / 1e6:.1f} M | {r['list'] / 1e6:.1f} M | "
              f"{r['move'] / 1024:.0f} / {r['most'] / 1024:.0f} KB | {r['late']} of {r['frames']} |")


if __name__ == "__main__":
    main()
