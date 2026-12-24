#!/usr/bin/env python3
"""The tour's made-up card: Lorikeet's box art and facts for invented games, and
a long list of invented games without art, to show the folded letters.
usage: card.py STORAGE  (run by tools/look/demo.py). Needs Pillow."""
import pathlib
import runpy
import sys

card = pathlib.Path(sys.argv[1])
first = ["Amber", "Beacon", "Cinder", "Dune", "Ember", "Fable", "Glacier", "Harbor", "Ivory", "Juniper", "Kestrel",
         "Lantern", "Meadow", "Nimbus", "Orchid", "Prairie", "Quartz", "River", "Saffron", "Thistle", "Umber",
         "Violet", "Willow", "Yarrow"]
last = ["Run", "Keep", "Voyage", "Garden", "Summit", "Relay"]
(card / "roms/MD").mkdir(parents=True, exist_ok=True)
for a in first:
    for b in last:
        (card / "roms/MD" / f"{a} {b}.md").write_bytes(b"\0" * 512)
sys.argv = [sys.argv[0], str(card)]
runpy.run_path(str(pathlib.Path(__file__).resolve().parents[1] / "lorikeet/card.py"), run_name="__main__")
