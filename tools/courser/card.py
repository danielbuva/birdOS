#!/usr/bin/env python3
"""What Courser's film wants on its made-up card besides: a list of hundreds of
games, to ride a long line, and art for a few games and none for the rest. Every
title and picture is invented. usage: card.py STORAGE (run by tools/look/demo.py).
Needs Pillow."""
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def main(card):
    # Lyrebird's card.py has the writer of the art files; its own main is left out.
    source = (HERE.parent / "lyrebird" / "card.py").read_text().replace("\nmain(pathlib.Path(sys.argv[1]))\n", "\n")
    space = {"__file__": str(HERE.parent / "lyrebird" / "card.py")}
    exec(compile(source, "lyrebird-card", "exec"), space)
    first = ["Amber", "Birch", "Cloud", "Delta", "Echo", "Fable", "Glass", "Harbor", "Ivory", "Juniper",
             "Kite", "Lumen", "Maple", "North", "Opal", "Pine", "Quartz", "River", "Slate", "Thistle"]
    second = ["Atlas", "Bridge", "Circuit", "Drifter", "Engine", "Frontier", "Garden", "Hollow",
              "Island", "Journey", "Keeper", "Lantern", "Meadow", "Nomad", "Outpost"]
    folder = card / "roms/FC"
    folder.mkdir(parents=True)
    for a in first:
        for b in second:
            (folder / f"{a} {b}.nes").write_bytes(b"\0" * 512)
    subprocess.run([sys.executable, "-B", ROOT / "bird-library-index.py", "--no-normalize", card / "bird-data"],
                   check=True, stdout=subprocess.DEVNULL)
    data = card / "bird-data"
    art = data / "Bird/app-files/scraper"
    art.mkdir(parents=True)
    (data / "Bird/apps").mkdir(parents=True, exist_ok=True)
    (data / "Bird/apps/installed.tsv").write_text(
        "bird-apps 1\napp\tscraper\t1\t1.0\t1\tSCRAPER\nrow\tscraper\ttools\tSCRAPER\nend\t2\n")
    picture, write = space["picture"], space["write_art"]
    write(art, "FC", [
        ("/storage/roms/FC/Amber Atlas.nes", picture((28, 24, 70), (90, 60, 120), (255, 150, 90), 140)),
        ("/storage/roms/FC/Amber Bridge.nes", picture((110, 190, 200), (40, 120, 80), (255, 236, 150), 60)),
        ("/storage/roms/FC/Amber Drifter.nes", picture((16, 50, 46), (50, 100, 60), (190, 255, 200), 110))])


main(pathlib.Path(sys.argv[1]))
