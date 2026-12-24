#!/usr/bin/env python3
"""Two early archives from build 17's own, for one comparison on A from memory.

  swap.py ARCHIVE HAND_OVER TAIL_OLD TAIL_NEW OUT

OUT/control: ARCHIVE plus one gzip piece with its own /init again and the program, unused.
OUT/new: the same size of piece, with /init's end as on main and without the three empty steps.
Linux unpacks the pieces in order, the later /init replaces the earlier one."""
import gzip, sys, zlib
from pathlib import Path

archive, program, old, new, out = map(Path, sys.argv[1:])
STEPS = b"    set_consolefont \\\n    cleanup_flash \\\n    update_bootmenu \\\n"


def files(blob):
    """Every regular file in all pieces, the last one wins."""
    found, plain = {}, b""
    while blob.strip(b"\0"):
        blob = blob.lstrip(b"\0")
        if blob[:2] != b"\x1f\x8b":
            raise SystemExit("a piece that isn't gzip")
        d = zlib.decompressobj(31)
        plain += d.decompress(blob) + d.flush()
        blob = d.unused_data
    at = 0
    while at < len(plain):
        if plain[at:at+4] == b"\0\0\0\0":
            at += 4
            continue
        if plain[at:at+6] != b"070701":
            raise SystemExit(f"no header at {at}")
        n = [int(plain[at+6+8*i:at+14+8*i], 16) for i in range(13)]
        name = plain[at+110:at+110+n[11]-1].decode()
        body = (at + 110 + n[11] + 3) & ~3
        if n[1] >> 12 == 8:
            found[name.removeprefix("./")] = plain[body:body+n[6]]
        at = (body + n[6] + 3) & ~3
    return found


def piece(entries):
    raw = b""
    for i, (name, body) in enumerate([*entries, ("TRAILER!!!", b"")]):
        mode = 0 if name == "TRAILER!!!" else 0o100755
        head = [0x7ffff000 + i, mode, 0, 0, 1, 0, len(body), 0, 0, 0, 0, len(name) + 1, 0]
        raw += b"070701" + b"".join(b"%08X" % x for x in head) + name.encode() + b"\0"
        raw += b"\0" * (-len(raw) % 4) + body
        raw += b"\0" * (-len(raw) % 4)
    return gzip.compress(raw, 9, mtime=0)


base = archive.read_bytes()
init, before, after = files(base)["init"], old.read_bytes(), new.read_bytes()
if not init.endswith(before) or init.count(before) != 1 or init.count(STEPS) != 1:
    raise SystemExit("this /init doesn't end as build 17's does")
changed = init[:-len(before)].replace(STEPS, b"") + after
out.mkdir(parents=True, exist_ok=True)
for name, text in ("control", init), ("new", changed):
    whole = base + piece([("init", text), ("opt/bird/bird-hand-over", program.read_bytes())])
    if files(whole)["init"] != text or set(files(whole)) - set(files(base)) != {"opt/bird/bird-hand-over"}:
        raise SystemExit("the archive doesn't read back")
    (out/name).write_bytes(whole)
    print(name, len(whole))
