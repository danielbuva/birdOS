#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Letters for the restyle trial (launcher/restyle), made with tools/flock/fonts.py's
own maker from the same fonts. usage: tools/restyle/fonts.py"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "flock"))
import fonts

SPEC = (("paper_title", 34, "eb-garamond-500", None),
        ("paper_text", 25, "eb-garamond-500", None),
        ("paper_note", 20, "eb-garamond-500", None),
        ("poster_title", 30, "archivo-black-400", None),
        ("poster_text", 20, "space-grotesk-700", None),
        ("poster_note", 17, "space-grotesk-700", None))

(HERE.parents[1] / "launcher/restyle/fonts.generated.h").write_text(
    "/* Made by tools/restyle/fonts.py. Do not edit. EB Garamond, Archivo Black and\n"
    " * Space Grotesk, SIL Open Font License (tools/flock/fonts). */\n\n" + fonts.font_data("rs", SPEC) + "\n")
