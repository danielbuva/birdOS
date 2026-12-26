#!/usr/bin/env python3
"""Draws good and damaged packs with the real program, under the compiler's checks.
usage: hostile.py PACKS   PACKS is what tools/es-theme/test.mjs wrote.
No pack may crash it, read past the end, hold it up or have more drawn in a frame than PL_WORK. Needs clang."""
import pathlib
import runpy
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
WALK = "500 .\n300 r\n300 l\n300 a\n300 d\n300 a\n300 r\n300 r\n300 a\n900 d\n100 p\n100 y\n200 b\n200 b\n200 b\n200 l\n400 a\n300 .\n"
LIMIT = 18 * 720 * 480  # PL_WORK in launcher/plumage/paint.h, and the last thing that went over
CHECKS = ["-fsanitize=address,undefined", "-fno-sanitize=function,shift,alignment,pointer-overflow", "-fno-sanitize-recover=all"]


def main():
    packs = sorted(pathlib.Path(sys.argv[1]).resolve().glob("*/theme.bird"))
    demo = runpy.run_path(str(HERE / "demo.py"), run_name="hostile")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        subprocess.run(["clang", "-std=gnu11", "-O1", "-g", "-w", *CHECKS, '-DBIRD_LOOK="plumage/look.h"', "-DPL_MEASURE", "-DPL_COMPARE",
                        "-o", tmp / "film", HERE.parent / "look/film.c"], check=True)
        demo["make_card"].__globals__.update(PACK=packs[0].parent, SMALL=True)
        demo["make_card"](tmp / "card/storage")
        (tmp / "card/run/bird").mkdir(parents=True)
        (tmp / "card/run/bird/application-contract-ready").touch()
        (tmp / "walk").write_text(WALK)

        def one(pack):
            root = tmp / f"root-{pack.parent.name}"
            shutil.copytree(tmp / "card", root)
            for name, to in (("theme.bird", "storage/bird-data/Bird/app-files/plumage"), ("start.bird", "opt/bird/theme")):
                shutil.copy(pack.parent / name, root / to / name)
            try:
                run = subprocess.run([tmp / "film", root, tmp / "walk"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, timeout=40)
                bad = "" if run.returncode == 0 else run.stderr[-1500:]
                most = max((int(m) for m in re.findall(r"^m drawn \d+ (\d+)", run.stderr, re.M)), default=0)
                if not bad and most > LIMIT:
                    bad = f"{most} pixels of work in one frame"
                if not bad and "m WRONG" in run.stderr:
                    bad = "a part of the screen differs from the whole of it"
                return pack.parent.name, bad, run.stderr.count("m frame")
            except subprocess.TimeoutExpired:
                return pack.parent.name, "held up for 40 s", 0
            finally:
                shutil.rmtree(root)

        with ThreadPoolExecutor(4) as pool:
            rows = list(pool.map(one, packs))
    wrong = [r for r in rows if r[1]]
    for name, bad, _ in wrong[:5]:
        print(f"{name}: {bad}")
    if not dict((r[0], r[2]) for r in rows).get("good"):
        sys.exit("the good pack was not drawn")
    print(f"{len(rows)} packs, {sum(1 for r in rows if r[2])} drawn, {len(wrong)} wrong")
    sys.exit(bool(wrong))


if __name__ == "__main__":
    main()
