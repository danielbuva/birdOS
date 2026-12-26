#!/usr/bin/env python3
"""The film's made-up sightings: what the Playtime app would have kept.
usage: card.py STORAGE  (run by tools/look/demo.py)"""
import pathlib
import sys

folder = pathlib.Path(sys.argv[1]) / ".config/bird-apps/playtime"
folder.mkdir(parents=True, exist_ok=True)
NOW = 1798143300  # film.c's clock
DAY = 86400
rows = [("GB/Super Mario Land 2.gb", 41, 23400, 214, 0), ("GB/The Legend of Zelda - Link's Awakening.gb", 3, 2100, 38, 12),
        ("GBA/Golden Sun.gba", 12, 15000, 90, 1), ("SNES/Super Mario World.sfc", 7, 8200, 33, 0)]
text = "bird-playtime 1\n"
for name, visits, seconds, first, last in rows:
    path = f"/storage/roms/{name}"
    text += f"t {seconds} {visits} {NOW - last * DAY - 3600} {path}\nf {NOW - first * DAY} {path}\n"
(folder / "playtime-totals").write_text(text)
