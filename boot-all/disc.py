#!/usr/bin/env python3
"""BIRD-TEST.ISO, a PSP disc of our own: it fills the screen with colored stripes and counts pictures.

    disc.py REPO OUT.iso

The disc is the one of tools/cloud/check-psp-resume.py (code ULUS99999), with the stripes added."""
import struct, sys
from pathlib import Path

text = (Path(sys.argv[1]) / "tools/cloud/check-psp-resume.py").read_text()
start, end = text.index("def iso_entry"), text.index("EXE = str(")
old = "        struct.pack(\"<7I\", 0x3C040000 | P >> 16, 0x34840000 | P & 0xFFFF, 0x240501FF, 0x0C000000 | S >> 2, 0,\n"
new = old.replace("<7I", "<14I") + "                    0x3C044400, 0x3C054408, 0x000441C0, 0xAC880000, 0x24840004, 0x1485FFFC, 0,   # word at a0 = a0 << 7, 0x44000000 to 0x44080000\n"
if text.count(old) != 1:
    raise SystemExit("the disc is made in another way now")
made = {"struct": struct}
exec(text[start:end].replace(old, new), made)
Path(sys.argv[2]).write_bytes(made["disc"](made["elf"]))
