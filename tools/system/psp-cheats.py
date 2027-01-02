#!/usr/bin/env python3
"""Make PPSSPP's cheat.db from libretro-database's PSP cheats (CC BY-SA 4.0).

usage: psp-cheats.py CHECKOUT OUT.xz

CHECKOUT is https://github.com/libretro/libretro-database at COMMIT. The result is
kept in the repository (psp-cheats.db.xz): the whole database is a 188 MB download
for 19 MB of PSP files, too much for each build and its source bundle.
"""
import lzma
import os
import re
import sys

COMMIT = "ebd053693daaf0b355afad39ef9a0d4d0c892f2f"
FOLDER = "cht/Sony - PlayStation Portable"
HEAD = f"""# PSP cheats from libretro-database, https://github.com/libretro/libretro-database
# (commit {COMMIT}), by its contributors.
# License: CC BY-SA 4.0, https://creativecommons.org/licenses/by-sa/4.0/
# Changed by birdOS: converted from RetroArch's .cht files to PPSSPP's cheat.db.
"""
# A file names its game: "Title [US] [ULUS-10080].cht". One without a disc or store
# number can't be matched to a game by PPSSPP.
NAME = re.compile(r"^(.*?)\s*\[([A-Z]{4})-?(\d{5})\s*\]\.cht$")
ENTRY = re.compile(r'^cheat(\d+)_(desc|code)\s*=\s*"((?:[^"\\]|\\.)*)"', re.M)
LINE = re.compile(r"_L\s+(\S+)\s+(\S+)")
WORD = re.compile(r"0x[0-9A-Fa-f]{1,8}$")


def cheats(text):
    """(name, code lines) for each cheat whose code is complete."""
    rows = {}
    for number, key, value in ENTRY.findall(text):
        rows.setdefault(int(number), {})[key] = value
    for number in sorted(rows):
        row = rows[number]
        name = " ".join(row.get("desc", "").split())
        lines = LINE.findall(row.get("code", ""))
        # A line like 0x000000XX is a form to fill in, and a lone zero line a heading.
        if name and lines and all(WORD.match(a) and WORD.match(b) for a, b in lines) \
                and any(int(a, 16) or int(b, 16) for a, b in lines):
            yield name, lines


def convert(files):
    """files: (name, text) pairs. One block for each game number."""
    games = {}
    for name, text in sorted(files):
        match = NAME.match(name)
        if not match:
            continue
        title, letters, digits = match.groups()
        game = games.setdefault(f"{letters}-{digits}", (re.sub(r"\s*\[[^\]]*\]", "", title), {}))
        for cheat, lines in cheats(text):
            game[1].setdefault(cheat, lines)
    out = [HEAD]
    for serial, (title, found) in sorted(games.items()):
        if not found:
            continue
        out.append(f"_S {serial}\n_G {title}\n")
        for cheat, lines in found.items():
            out.append(f"_C0 {cheat}\n" + "".join(f"_L {a} {b}\n" for a, b in lines))
    return "".join(out)


def main():
    folder = os.path.join(sys.argv[1], FOLDER)
    files = []
    for name in os.listdir(folder):
        with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as stream:
            files.append((name, stream.read()))
    with open(sys.argv[2], "wb") as stream:
        stream.write(lzma.compress(convert(files).encode(), preset=9 | lzma.PRESET_EXTREME))


if __name__ == "__main__":
    main()
