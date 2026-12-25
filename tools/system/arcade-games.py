#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Which arcade games stop when an arcade core is replaced by a newer one.

usage: arcade-games.py RELEASED NEW

Both are the core's own list of games, out of its pinned source (cores.lock):
FBNeo         dats/FinalBurn Neo (ClrMame Pro XML, Arcade only).dat
MAME 2003+    metadata/mame2003-plus.xml

It names a few too many: a list doesn't say which small chips a core can do without.
A game's files on a card are the ones the released core asked for, its own and
those of the games it builds on. The new core has to find everything in them by
content (CRC), since it takes a file under another name too. Exit 1 when a game
that could start no longer can. An update that ships such a core has to say so
(docs/ONE_BUILD_UPDATE.md#arcade-games)."""
from pathlib import Path
import sys
import xml.etree.ElementTree as ET


def games(path):
    """{name: (title, game it builds on, {crc: file})}. A chip nobody has read has no CRC."""
    found = {}
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as error:  # MAME 2003+ had one that stopped in the middle, 2026-12-25.
        raise SystemExit(f"{path} is not whole: {error}. Take the one of another commit, or make it with the core") from None
    for game in root.iter("game"):
        files = {(r.get("crc") or "").lower().zfill(8): r.get("name") for r in game.iter("rom")
                 if r.get("crc") and r.get("status") != "nodump"}
        found[game.get("name")] = game.findtext("description") or "", game.get("romof"), files
    if not found:
        raise SystemExit(f"no games in {path}")
    return found


def on_card(listed, name):
    """What the files of a complete game and the games under it hold."""
    held, seen = set(), set()
    while name in listed and name not in seen:
        seen.add(name)
        held |= listed[name][2].keys()
        name = listed[name][1]
    return held


def stopped(released, new):
    """{name: (title, why)}"""
    out = {}
    for name, (title, _, _) in released.items():
        if name not in new:
            out[name] = title, "no longer in the core"
            continue
        held = on_card(released, name)
        if missing := [file for crc, file in new[name][2].items() if crc not in held]:
            out[name] = title, "asks for " + ", ".join(missing[:3]) + (f" and {len(missing)-3} more" if len(missing) > 3 else "")
    return out


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    released, new = (games(Path(p)) for p in sys.argv[1:])
    lost = stopped(released, new)
    for name, (title, why) in sorted(lost.items()):
        print(f"{name}\t{title}\t{why}")
    print(f"{len(lost)} of {len(released)} games stop, {len(new.keys() - released.keys())} are new", file=sys.stderr)
    return 1 if lost else 0


if __name__ == "__main__":
    sys.exit(main())
