#!/usr/bin/env python3
"""Play history on the film's made-up card: about sixty hours over ten games.
TREECREEPER_NEW=1 leaves the card without one, to film a new card."""
import os
import pathlib
import sys

card = pathlib.Path(sys.argv[1])
if not os.environ.get("TREECREEPER_NEW"):
    folder = card / ".config/bird-apps/playtime"
    folder.mkdir(parents=True, exist_ok=True)
    games = ["GBA/Anchor Bay.gba", "GBA/Copper Comet.gba", "GBA/Ember Trail.gba", "SNES/Lantern Keep.sfc",
             "SNES/Mosslight.sfc", "SNES/Night Ferry.sfc", "GB/Pebble Quest.gb", "GB/Reed Runner.gb",
             "MD/Signal Peak.md", "MD/Tin Falcon.md"]
    lines = ["bird-playtime 1"]
    for n, game in enumerate(games):
        lines.append(f"t {720000 - n} {20 - n} 1798000000 /storage/roms/{game}")
    (folder / "playtime-totals").write_text("\n".join(lines) + "\n")
