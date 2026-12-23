#!/usr/bin/env python3
"""Take the first screen out of the full packs, for the early archive.

usage: split.py PACK_DIR OUT_DIR [selected cartridge, default 0] [--light]
--light keeps five of eight bits of the wood's colours (40.8 dB, not visible side by side at twice
the size). The archive shrinks by 270 KB and the program does nothing extra.
Writes slot-first.pack (pictures the first screen and a first step need) and slot-carts.pack
(the whole list, with the pictures of the selected cartridge and its two neighbours).
"""
import re
import struct
import sys
import zlib
from pathlib import Path

light = "--light" in sys.argv
if light:
    sys.argv.remove("--light")
src, out = Path(sys.argv[1]), Path(sys.argv[2])
pick = int(sys.argv[3]) if len(sys.argv) > 3 else 0
names = re.findall(r"^\tP_(\w+),", (src / "slot-pack.h").read_text(), re.M)
d = (src / "ui.pack").read_bytes()
n = struct.unpack_from("<I", d, 4)[0]
assert n == len(names)
first = re.compile(r"GROUND|SLOT_EMPTY|BOLT|HEART|G16_.*|SHADOW_.*|T_GAME.*|T_FAV.*")
head, body = bytearray(d[:16]), bytearray()
for i, name in enumerate(names):
    at, wh, fmt, xa = struct.unpack_from("<4I", d, 16 + 16 * i)
    size = (wh & 65535) * (wh >> 16) * (1 if fmt == 2 else 4)
    if first.fullmatch(name):
        body += bytes(-len(body) % 16)
        pos, base = len(body), 16 + 16 * n
        px = d[base + at:base + at + size]
        if light and name == "GROUND":
            px = px.translate(bytes(min(255, (v + 4) >> 3 << 3) for v in range(256)))
        body += px
        at = pos
    else:
        at = 0xFFFFFFFF
    head += struct.pack("<4I", at, wh, fmt, xa)
(out / "slot-first.pack").write_bytes(head + body)

c = (src / "carts.pack").read_bytes()
count = struct.unpack_from("<I", c, 4)[0]
recs = [bytearray(c[16 + 128 * i:144 + 128 * i]) for i in range(count)]
row = [i for i in range(count) if recs[i][0] == recs[pick][0]]
at = row.index(pick)
near = {row[(at + k) % len(row)] for k in (-1, 0, 1)}
pos, data = 16 + 128 * count, bytearray()
for i, r in enumerate(recs):
    size = (312 * 337 if r[1] else 360 * 212) * 4
    face = struct.unpack_from("<I", r, 8)[0]
    if i in near:
        data += bytes(-(pos + len(data)) % 16)
        struct.pack_into("<3I", r, 8, pos + len(data), 0, 0)
        data += c[face:face + size]
    else:
        struct.pack_into("<3I", r, 8, 0, 0, 0)
(out / "slot-carts.pack").write_bytes(c[:16] + b"".join(recs) + data)
for f in ("slot-first.pack", "slot-carts.pack"):
    b = (out / f).read_bytes()
    print(f"{f:16} {len(b):9} bytes, packed {len(zlib.compress(b, 9)):8}")
