#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""cards.h from cards.tsv: python3 -I apps/welcome/cards.py [--check]"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent


def rows():
    for line in (HERE / "cards.tsv").read_text().splitlines():
        if line and not line.startswith("#"):
            card, needs, when, text, source = line.split("\t")
            assert when in ("first", "more"), line
            assert card in ("can", "new", "foot") and text.isascii() and '"' not in text, line
            yield card, needs, when, text, source


def header():
    out = ["/* Made by cards.py from cards.tsv. Don't edit. */"]
    for card in ("can", "new", "foot"):
        out.append(f"static const struct card_line {card}_lines[] = {{")
        out += [f'    {{ "{"" if needs == "-" else needs}", {str(when == "first").lower()}, "{text}" }},'
                for kind, needs, when, text, _ in rows() if kind == card]
        out.append("};")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    target = HERE / "cards.h"
    if "--check" in sys.argv:
        sys.exit(0 if target.read_text() == header() else "cards.h is stale: run apps/welcome/cards.py")
    target.write_text(header())
