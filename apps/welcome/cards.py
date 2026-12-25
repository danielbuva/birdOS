#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""cards.h from cards.tsv, talk.tsv and the menu's tree: python3 -I apps/welcome/cards.py [--check]"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
# The places the quail names, by their ids in the menu's own tree, so a moved or
# renamed row is named right.
TRAILS = {"TRAIL_WIFI": "manage.network.wifi", "TRAIL_SHARING": "manage.network.sharing",
          "TRAIL_STORE": "manage.software.applications"}


def labels():
    menu = (HERE.parents[1] / "launcher/menu.tsv").read_text()
    return dict(line.split("\t")[:2] for line in menu.splitlines() if "\t" in line and not line.startswith("#"))


def trail(identity, names):
    parts = identity.split(".")
    return " > ".join(names[".".join(parts[:n + 1])] for n in range(len(parts)))


def rows():
    for line in (HERE / "cards.tsv").read_text().splitlines():
        if line and not line.startswith("#"):
            card, needs, text, source = line.split("\t")
            assert card in ("can", "new", "foot") and text.isascii() and '"' not in text, line
            yield card, needs, text, source


def said():
    for line in (HERE / "talk.tsv").read_text().splitlines():
        if line and not line.startswith("#"):
            name, text = line.split("\t")
            assert text.isascii() and '"' not in text and "\\" not in text, line
            yield name, text


def header():
    out = ["/* Made by cards.py from cards.tsv and talk.tsv. Don't edit. */"]
    for card in ("can", "new", "foot"):
        out.append(f"static const struct card_line {card}_lines[] = {{")
        out += [f'    {{ "{"" if needs == "-" else needs}", "{text}" }},'
                for kind, needs, text, _ in rows() if kind == card]
        out.append("};")
    names = labels()
    out += [f'#define {name} "{trail(identity, names)}"' for name, identity in TRAILS.items()]
    out += [f'#define SAY_{name} "{text}"' for name, text in said()]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    target = HERE / "cards.h"
    if "--check" in sys.argv:
        sys.exit(0 if target.read_text() == header() else "cards.h is stale: run apps/welcome/cards.py")
    target.write_text(header())
