#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Damaged patches, and damaged games beside a patch, one at a time.

  patches.py [COUNT] [--seed N] [--only TEXT]

A good patch for another game always lies in the same folder. That one has to
become a game whatever the other file is, both originals have to stay as they
are, and nothing half made may be left."""
import importlib.util
import io
import lzma
import os
from pathlib import Path
import random
import struct
import sys
import tempfile
import zipfile
import zlib

import damage

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("bird_patch", ROOT/"bird-patch.py")
PATCH = importlib.util.module_from_spec(spec)
spec.loader.exec_module(PATCH)

some = random.Random(3)
GAME = some.randbytes(80_000)
CHANGED = GAME[:10] + b"TRANSLATED" + GAME[20:5000] + b"\x55"*600 + GAME[5600:9000] + GAME[100:200] + GAME[9100:] + b"more"*50


def beat(value):
    out = b""
    while True:
        low, value = value & 0x7f, value >> 7
        if not value:
            return out + bytes([low | 0x80])
        out, value = out + bytes([low]), value - 1


def seal(body, before=GAME, after=CHANGED):
    body += struct.pack("<II", zlib.crc32(before), zlib.crc32(after))
    return body + struct.pack("<I", zlib.crc32(body))


def ips():
    def record(at, data):
        return at.to_bytes(3, "big") + len(data).to_bytes(2, "big") + data
    return (b"PATCH" + record(10, CHANGED[10:20]) + (5000).to_bytes(3, "big") + b"\0\0" + (600).to_bytes(2, "big") + b"\x55" +
            record(9000, CHANGED[9000:9100]) + record(len(GAME), CHANGED[len(GAME):]) + b"EOF")


def bps():
    def act(kind, length):
        return beat((length - 1) << 2 | kind)
    return seal(b"BPS1" + beat(len(GAME)) + beat(len(CHANGED)) + beat(4) + b"note" + act(0, 10) + act(1, 10) + CHANGED[10:20] +
                act(0, 4980) + act(1, 1) + b"\x55" + act(3, 599) + beat(5000 << 1) + act(0, 3400) + act(2, 100) + beat(100 << 1) +
                act(0, len(GAME) - 9100) + act(1, len(CHANGED) - len(GAME)) + CHANGED[len(GAME):])


def ups():
    out, padded = b"UPS1" + beat(len(GAME)) + beat(len(CHANGED)), GAME.ljust(len(CHANGED), b"\0")
    at = last = 0
    while at < len(CHANGED):
        if padded[at] == CHANGED[at]:
            at += 1
            continue
        start = at
        while at < len(CHANGED) and padded[at] != CHANGED[at]:
            at += 1
        out += beat(start - last) + bytes(a ^ b for a, b in zip(padded[start:at], CHANGED[start:at])) + b"\0"
        last = at = at + 1
    return seal(out)


def ppf(version, game=GAME):
    wide, head = 4, b"PPF" + b"%d0" % version + bytes([version - 1]) + b"d".ljust(50)
    if version == 2:
        head += struct.pack("<I", len(game)) + game[0x9320:0x9720]
    elif version == 3:
        wide, head = 8, head + bytes([0, 1, 1, 0]) + game[0x9320:0x9720]
    for at, data in ((10, CHANGED[10:20]), (9000, CHANGED[9000:9100])):
        head += at.to_bytes(wide, "little") + bytes([len(data)]) + data + (data if version == 3 else b"")
    return head + (b"@BEGIN_FILE_ID.DIZ" + b"a disc" + b"@END_FILE_ID.DIZ" if version == 3 else b"")


def number(value):
    out = bytes([value & 0x7f])
    while value := value >> 7:
        out = bytes([value & 0x7f | 0x80]) + out
    return out


def window(adds, codes, addresses, size, target, segment=len(GAME), packed=False, flags=5):
    sections, bits = [adds, codes, addresses], 0
    if packed:
        sections = [number(len(s)) + lzma.compress(s) for s in sections]
        bits = 7
    body = number(size) + bytes([bits]) + b"".join(number(len(s)) for s in sections)
    body += struct.pack(">I", zlib.adler32(target)) + b"".join(sections)
    return bytes([flags]) + number(segment) + number(0) + number(len(body)) + body


def vcdiff(packed=False):
    """COPY from the game, ADD, RUN, and a COPY of what was just made."""
    adds = CHANGED[10:20] + b"\x55" + CHANGED[len(GAME):]
    codes = b"\x13" + number(10) + b"\x01" + number(10) + b"\x13" + number(4980) + b"\0" + number(600)
    codes += b"\x13" + number(3400) + b"\x13" + number(100) + b"\x13" + number(len(GAME) - 9100) + b"\x01" + number(200)
    addresses = b"".join(map(number, (0, 20, 5600, len(GAME) + 100, 9100)))
    head = b"\xd6\xc3\xc4\0" + (bytes([5, 2]) if packed else bytes([4])) + number(4) + b"app/"
    return head + window(adds, codes, addresses, len(CHANGED), CHANGED, packed=packed)


FORMATS = {".ips": ips, ".bps": bps, ".ups": ups, "1.ppf": lambda: ppf(1), "2.ppf": lambda: ppf(2), "3.ppf": lambda: ppf(3),
           ".xdelta": vcdiff, "lzma.xdelta": lambda: vcdiff(True)}
EXTENSIONS = (".sfc", ".zip", ".cue", ".bin", ".chd")


def packed_game(method=zipfile.ZIP_DEFLATED):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", method) as box:
        box.writestr("Quest.sfc", GAME)
    return out.getvalue()


def work(rng, count, only=""):
    plain = CHANGED[:9000]
    good = b"PATCH\0\0\x05\0\x05HELLOEOF"
    with tempfile.TemporaryDirectory(prefix="bird-damaged-", dir=damage.MEMORY) as temporary:
        top = Path(temporary, "SNES")

        def tried(case, patch, game=("Quest.sfc", GAME), around=None, result=None, extra=(), seconds=10):
            if only and only not in case:
                return
            damage.place(top, "folder")
            files = {patch[0]: patch[1], game[0]: game[1], "A.sfc": plain, "A.ips": good, "Z.sfc": plain[1:], "Z.ips": good,
                     **dict(extra)}
            for name, data in files.items():
                damage.place(top/name, data)

            def job():
                names = sorted(n for n in files if n.endswith(EXTENSIONS))
                patches = sorted(n for n in files if n.endswith(PATCH.SUFFIXES))
                with around() if around else damage.contextlib.nullcontext():
                    made, rows, _ = PATCH.folder(top, names, patches, EXTENSIONS, False, PATCH.nothing, "SNES")
                assert len(rows) == 3, rows
                assert {"A (Patched).sfc", "Z (Patched).sfc"} <= set(made), rows
                state, sentence = next(r for r in rows if r[0] == patch[0])[1::2]
                assert state in ("made", "unproven") or sentence, rows
                if result:
                    assert state in result, rows

            wrong = damage.run(job, seconds)
            if not wrong:
                for name, data in files.items():
                    if name.startswith("."):
                        continue
                    here = top/name if (top/name).exists() else top/"patches"/name
                    if not here.exists() or isinstance(data, bytes) and here.read_bytes() != data:
                        wrong = f"{name} was changed"
                left = sorted(p.name for p in top.iterdir() if p.name.endswith(".making"))
                size = sum(p.stat().st_size for p in top.rglob("*") if p.is_file())
                wrong = wrong or (f"left over: {left}" if left else None)
                wrong = wrong or (f"{size} bytes were made" if size > 1 << 26 else None)
            yield case, wrong
        for name, make in FORMATS.items():
            data, suffix = make(), "." + name.rpartition(".")[2]
            yield from tried(f"{name}: whole", ("Quest" + suffix, data), result=("made", "unproven"))
            for what, spoiled in damage.spoil(data, rng, count):
                yield from tried(f"{name}: {what}", ("Quest" + suffix, spoiled))
                # Past the file's own sum, into the parser.
                if suffix in (".bps", ".ups") and len(spoiled) > 20:
                    yield from tried(f"{name}: {what}, with its sum", ("Quest" + suffix, spoiled[:-4] +
                                                                    struct.pack("<I", zlib.crc32(spoiled[:-4]))))
            yield from tried(f"{name}: a folder", ("Quest" + suffix, "folder"))
            yield from tried(f"{name}: can't be read", ("Quest" + suffix, data), around=lambda: damage.broken(top/("Quest" + suffix)))
        # Numbers that no damage of this small file would hit upon.
        big = number(1 << 60)
        head = b"\xd6\xc3\xc4\0\0"
        # Exercise a target COPY across two preceding windows at a tiny
        # test limit. The output window itself fits in both cases.
        def small_limit(limit):
            @damage.contextlib.contextmanager
            def change():
                previous, PATCH.WINDOW_LIMIT = PATCH.WINDOW_LIMIT, limit
                try:
                    yield
                finally:
                    PATCH.WINDOW_LIMIT = previous
            return change

        body = GAME[:4]
        piece = window(body, b"\x05", b"", 4, body)
        reuse = head + piece * 2 + window(b"", b"\x14", b"\0", 4, body, segment=8, flags=6)
        for limit, expected in ((8, ("made", "unproven")), (7, ("refused",))):
            yield from tried(f".xdelta: target copy budget {limit}", ("Quest.xdelta", reuse),
                             around=small_limit(limit), result=expected)
        for what, data in (
                ("a place beyond the file", head + b"\2" + number(5) + number(1 << 66) + bytes(12)),
                ("a game beyond the file", head + b"\1" + big + big),
                ("a window of 60 MB", head + b"\0" + number(9) + number(60 << 20) + bytes(12)),
                ("a length of 2^69", head + b"\1" + b"\xff"*10 + b"\0"),
                ("instructions that make nothing", head + b"\0" + number(9) + number(1) + b"\2\0" + number(0) + number(0)),
                ("a header longer than the file", b"\xd6\xc3\xc4\0\4" + big)):
            yield from tried(f".xdelta: {what}", ("Quest.xdelta", data), result=("refused",))
        nothing = lzma.compress(b"\1\0" * (8 << 20))
        nothing = number(16 << 20) + nothing
        yield from tried(".xdelta: millions of instructions that make nothing", ("Quest.xdelta", b"\xd6\xc3\xc4\0\1\2" + (
            lambda b: b"\0" + number(len(b)) + b)(number(1) + b"\2" + number(0) + number(len(nothing)) + number(0) + nothing)),
            result=("refused",))
        # A small patch for a disc's worth of zeros, with little room on the card.
        size = 8 << 20
        grows = head + b"".join(window(b"\0", b"\0" + number(size), b"", size, bytes(size), 0, flags=4)[:1] +
                                window(b"\0", b"\0" + number(size), b"", size, bytes(size), 0, flags=4)[3:] for _ in range(40))

        @damage.contextlib.contextmanager
        def little_room():
            usage = PATCH.shutil.disk_usage

            def left(path):
                here = sum(p.stat().st_blocks * 512 for p in Path(path).iterdir() if p.is_file())
                return usage(path)._replace(free=(100 << 20) - here)
            PATCH.shutil.disk_usage = left
            try:
                yield
            finally:
                PATCH.shutil.disk_usage = usage
        yield from tried(".xdelta: more than there is room for", ("Quest.xdelta", grows), around=little_room, result=("refused",))
        # The game.
        for name, method in (("stored", zipfile.ZIP_STORED), ("deflated", zipfile.ZIP_DEFLATED), ("LZMA", zipfile.ZIP_LZMA),
                             ("bzip2", zipfile.ZIP_BZIP2)):
            box = packed_game(method)
            yield from tried(f"{name} zip: whole", ("Quest.bps", bps()), ("Quest.zip", box), result=("made",))
            for kind in ("ips", "bps"):
                for what, spoiled in [*damage.spoil(box, rng, count), ("a password", box.replace(b"PK\3\4\x14\0\0", b"PK\3\4\x14\0\1").replace(
                        b"PK\1\2\x14\3\x14\0\0", b"PK\1\2\x14\3\x14\0\1")), ("an unknown packing", box.replace(
                            struct.pack("<H", method), b"\x63\0") if method else box)]:
                    yield from tried(f"{name} zip for {kind}: {what}", ("Quest." + kind, FORMATS["." + kind]()), ("Quest.zip", spoiled))
        yield from tried("the game: can't be read", ("Quest.bps", bps()), around=lambda: damage.broken(top/"Quest.sfc"),
                         result=("refused",))
        # A third game that can't be read: the patch is for another one, and is done once.
        yield from tried("another game: can't be read", ("Quest.bps", bps()), extra=[("B.sfc", bytes(len(CHANGED)))],
                         around=lambda: damage.broken(top/"B.sfc"), result=("made",))
        # A disc's list.
        sheet = b'FILE "Quest (Track 1).bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\nFILE "Quest (Track 2).bin" BINARY\n'
        tracks = [("Quest (Track 1).bin", GAME), ("Quest (Track 2).bin", b"music" * 100)]
        yield from tried("a cue: whole", ("Quest.bps", bps()), ("Quest.cue", sheet), extra=tracks, result=("made",))
        for what, spoiled in [*damage.spoil(sheet, rng, count), ("a million empty lines", b"\n" * (1 << 20) + b"x"),
                              ("a very long name", b'FILE "' + b"x" * 5000 + b'" BINARY\n')]:
            yield from tried(f"a cue: {what}", ("Quest.bps", bps()), ("Quest.cue", spoiled), extra=tracks)
        # What a run that was cut off left, and what it says is damaged.
        for what, spoiled in [*damage.spoil(sheet.replace(b"Quest (", b"Quest [EN] ("), rng, count),
                              ("a folder", 'FILE "Quest [EN] 2" BINARY\n'.encode())]:
            yield from tried(f"half made: {what}", ("Quest.bps", bps()), extra=[(".Quest [EN].cue.making", spoiled), ("Quest [EN] 2", "folder")])


if __name__ == "__main__":
    sys.exit(damage.main(work, __doc__))
