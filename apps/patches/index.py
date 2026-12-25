#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Makes patch-index.tsv: which translations and hacks are known for which game.

    index.py LIBRETRO_DATABASE OUT      a checkout with metadat/hacks, no-intro and redump

libretro-database (CC BY-SA 4.0) lists patched games by the No-Intro or Redump
name of their original, with the patched file's size and CRC32 and a page. The
original's size and CRC32 come from the same repository, so the handheld can
match by content and send nothing anywhere. No patch and no game is in the file.

A line, tab separated: the original's CRC32 and size, ROMS folder, what it is,
by whom and which version, the page, the patched file's CRC32 and size.
"""
import pathlib
import re
import sys

SYSTEMS = {
    "Bandai - WonderSwan": "WS", "Bandai - WonderSwan Color": "WS", "Microsoft - MSX2": "MSX",
    "NEC - PC Engine - TurboGrafx 16": "PCE", "Nintendo - Game Boy": "GB", "Nintendo - Game Boy Color": "GBC",
    "Nintendo - Game Boy Advance": "GBA", "Nintendo - Nintendo 64": "N64", "Nintendo - Nintendo DS": "NDS",
    "Nintendo - Nintendo Entertainment System": "FC", "Nintendo - Super Nintendo Entertainment System": "SNES",
    "SNK - Neo Geo Pocket Color": "NGP", "Sega - 32x": "32X", "Sega - Game Gear": "GG",
    "Sega - Master System - Mark III": "MS", "Sega - Mega Drive - Genesis": "MD", "Sega - Saturn": "SATURN",
    "Sony - PlayStation": "PS", "Sony - PlayStation Portable": "PSP",
}
# In the order a person is likely to look for one.
KINDS = ((r"\[T-En\b|English translation", "ENGLISH TRANSLATION"),
         (r"\[T-[A-Za-z]|translation", "TRANSLATION"), (r"", "HACK"))


def blocks(path):
    """(name, description, roms, page) for each game of a clrmamepro file."""
    text = path.read_text(encoding="utf-8", errors="replace")
    for block in re.split(r"^game \(", text, flags=re.M)[1:]:
        name = re.search(r'^\s*name "(.*)"\s*$', block, re.M)
        said = re.search(r'^\s*(?:description|comment) "(.*)"\s*$', block, re.M)
        page = re.search(r'^\s*patch "(.*)"\s*$', block, re.M)
        roms = [(n, int(size), crc.lower()) for n, size, crc in re.findall(
            r'rom \( name "(.*?)" size (\d+) crc ([0-9A-Fa-f]{8})', block)]
        if name and roms:
            yield name[1], said[1] if said else "", roms, page[1] if page else ""


def data_of(roms):
    """The file a patch goes into: the largest one that is not a disc's list."""
    return max((r for r in roms if not r[0].lower().endswith((".cue", ".gdi"))), key=lambda r: r[1], default=None)


def plain(name):
    """"Gleylancer - (Japan)" and "Gley Lancer (Japan)" are one name."""
    return re.sub(r"[^a-z0-9()]", "", name.lower())


def originals(database, system):
    """name, its plain form, and name without its brackets -> [(size, crc)]."""
    exact, near, loose = {}, {}, {}
    for folder in ("no-intro", "redump"):
        path = database / "metadat" / folder / f"{system}.dat"
        if not path.is_file():
            continue
        for name, _, roms, _ in blocks(path):
            data = data_of(roms)
            if data:
                exact.setdefault(name, []).append(data[1:])
                near.setdefault(plain(name), []).append(data[1:])
                loose.setdefault(re.sub(r"\s*\([^)]*\)", "", name), []).append(data[1:])
    return exact, near, loose


def clean(text, most):
    text = " ".join(text.encode("ascii", "replace").decode().split())
    return text if len(text) <= most else text[:most - 3] + "..."


def build(database):
    lines, unmatched, total = [], 0, 0
    for path in sorted((database / "metadat/hacks").glob("*.dat")):
        folder = SYSTEMS.get(path.stem)
        if not folder:
            continue
        exact, near, loose = originals(database, path.stem)
        for name, said, roms, page in blocks(path):
            patched = data_of(roms)
            if not patched:
                continue
            total += 1
            base = re.sub(r"\s*\[[^\]]*\]", "", name).strip()
            found = exact.get(base) or near.get(plain(base)) or loose.get(base)
            if not found:
                unmatched += 1
                continue
            kind = next(label for pattern, label in KINDS if re.search(pattern, f"{name} {said}", re.I))
            said = re.sub(r"^(English|[A-Za-z]+) translation by ", "by ", said)
            tag = " ".join(re.findall(r"\[([^\]]*)\]", name))
            about = said or tag or name
            for size, crc in sorted(set(found)):
                lines.append("\t".join((crc, str(size), folder, kind, clean(about, 90),
                                        clean(re.sub(r"^https?://(www\.)?", "", page), 90),
                                        patched[2], str(patched[1]))))
    return sorted(set(lines)), total, unmatched


if __name__ == "__main__":
    lines, total, unmatched = build(pathlib.Path(sys.argv[1]))
    pathlib.Path(sys.argv[2]).write_text("".join(line + "\n" for line in lines), encoding="ascii")
    print(f"{total - unmatched} of {total} patched games matched to an original, {len(lines)} lines")
