#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""What the page's made-up card has for a theme of one's own besides the games:
invented box art for each. usage: card.py STORAGE  (run by tools/look-web). Needs Pillow."""
import os
import pathlib
import runpy
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent


def main(storage):
    argv, sys.argv = sys.argv, ["demo.py", "."]  # demo.py reads its pack from there
    demo = runpy.run_path(str(HERE / "demo.py"), run_name="plumage")
    sys.argv = argv
    demo["write_played"](storage)
    if (storage / "bird-data/Bird/app-files/scraper").exists():
        return  # demo.py has made its own
    games, ext = {}, {}
    for file in sorted((storage / "roms").glob("*/*")):
        games.setdefault(file.parent.name, []).append(file.stem)
        ext[file.parent.name] = file.suffix[1:]
    apps = storage / "bird-data/Bird/apps"
    apps.mkdir(parents=True, exist_ok=True)
    (apps / "installed.tsv").write_text("bird-apps 1\napp\tscraper\t1\t1.0\t1\tSCRAPER\nrow\tscraper\ttools\tSCRAPER\nend\t2\n")
    with tempfile.TemporaryDirectory() as kept:
        os.environ["PLUMAGE_ART"] = kept
        demo["write_art"](storage, games, ext)


main(pathlib.Path(sys.argv[1]).resolve())
