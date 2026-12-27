#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The real Bunting game-grid title must stay visible under the Select pill."""
import importlib.util
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("text_review", ROOT / "tools/cloud/theme-text-review.py")
review = importlib.util.module_from_spec(spec)
spec.loader.exec_module(review)


def capture(exe, base, work):
    card = work / "run"
    shutil.rmtree(card, ignore_errors=True)
    shutil.copytree(base, card, symlinks=True)
    plan = work / "plan"
    plan.write_text("2000 .\n0 v long-game\n1200 p grid\n0 q\n")
    result = subprocess.run([str(exe), str(card), str(plan)], check=True, capture_output=True, timeout=90)
    log = result.stderr.decode()
    match = re.search(r"^TEXT_STATE grid 3 \d+ 0 9 0 0 ", log, re.M)
    assert match and len(result.stdout) == review.FRAME, log
    return Image.frombytes("RGB", review.SIZE, result.stdout, "raw", "BGRX")


def main():
    with tempfile.TemporaryDirectory(prefix="bird-bunting-clip-") as tmp:
        work = Path(tmp)
        languages = review.language_files(ROOT, work)
        source = review.adapter(ROOT, work, languages[-1])
        base = work / "base"
        review.make_card(ROOT, base, "bunting", languages[-3])
        header = work / "launcher/basics/basics.h"
        normal = header.read_text()
        anchor = "    else bs_main(s, bs_front());"
        assert normal.count(anchor) == 1
        # A comparison frame with the same content and no Select pill.
        reference = normal.replace(anchor, anchor + "\n    return;")
        for width, left in ((720, 0), (640, 40)):
            pictures = []
            for text in (normal, reference):
                header.write_text(text)
                exe = work / "film"
                subprocess.run([os.environ.get("CC", "clang"), "-std=gnu11", "-O2", "-w",
                                '-DBIRD_LOOK="bunting/look.h"', f"-DINK_SW={width}",
                                f"-DINK_SX={left}", "-o", str(exe), str(source)],
                               check=True, timeout=180)
                pictures.append(capture(exe, base, work))
            x = left + (width - 4 * 122 - 3 * 40) // 2
            diff = ImageChops.difference(*pictures)
            assert not diff.crop((x + 4, 386, x + 118, 416)).getbbox(), "Select covers the third-row title"
            assert diff.crop((left + 10, 416, left + 152, 438)).getbbox(), "Select control is missing"
            assert not diff.crop((0, 440, 720, 480)).getbbox(), "Select covers the footer"
            print(f"Bunting clipped title control: {width} pixels")


if __name__ == "__main__":
    main()
