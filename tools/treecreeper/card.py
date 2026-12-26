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
    games = ["GBA/Apotris.gba", "GBA/Blind Jump.gba", "GBA/Goodboy Galaxy.gba", "SNES/Super Boss Gaiden.sfc",
             "SNES/N-Warp Daisakusen.sfc", "SNES/Skipp and Friends.sfc", "GB/Tobu Tobu Girl.gb", "GB/uCity.gb",
             "MD/Miniplanets.md", "MD/Old Towers.md"]
    lines = ["bird-playtime 1"]
    for n, game in enumerate(games):
        lines.append(f"t {720000 - n} {20 - n} 1798000000 /storage/roms/{game}")
    (folder / "playtime-totals").write_text("\n".join(lines) + "\n")
