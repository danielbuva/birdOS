#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Construct one negative copy of the exact known non-publishing diagnostic.
Not an image builder; refuses all other kernel images and existing outputs.
"""
import argparse
import hashlib
from pathlib import Path

from elftools.elf.elffile import ELFFile

p = argparse.ArgumentParser(description=__doc__)
for arg in ("image", "elf", "output"):
    p.add_argument(arg, type=Path)
p.add_argument("case", choices=("damaged-frame", "missing-frame-zero-fixture",
                                "short-frame-zero-tail", "wrong-expected-digest"))
a = p.parse_args()
b = bytearray(a.image.read_bytes())
assert hashlib.sha256(b).hexdigest() == "f2ef7096217f7ea2b6cfccf0e726ff8f0e344c8e97981c9ba0814450caa6a765"
with a.elf.open("rb") as f:
    e = ELFFile(f)
    s = {x.name: x["st_value"] for x in e.get_section_by_name(".symtab").iter_symbols()}
va = s["_text"]
start, end = s["bird_entry_probe_payload"]-va, s["bird_entry_probe_payload_end"]-va
digest = s["bird_test_sha"]-va
assert 0 <= start < end <= len(b) and 0 <= digest < digest+32 <= len(b)
if a.case == "damaged-frame":
    b[start+(end-start)//2] ^= 1
elif a.case == "missing-frame-zero-fixture":
    b[start:end] = bytes(end-start)
elif a.case == "short-frame-zero-tail":
    b[end-8:end] = bytes(8)
else:
    b[digest] ^= 1
with a.output.open("xb") as f:
    f.write(b)
