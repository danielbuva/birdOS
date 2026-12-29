#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Files' "put it where it belongs" (apps/files/place.py) with damaged downloads.

  files.py [COUNT] [--seed N] [--only TEXT]

It has to end with a sentence, in little time, and never name a place outside
the folders of the card."""
import importlib.util
import io
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import zipfile

import damage

ROOT = Path(__file__).resolve().parents[2]
SINK = """#!/usr/bin/env python3
import os, sys
data, bad = sys.stdin.buffer, []
def safe(path):
    parts = path.split(b"/")
    return parts[0] in (b"ROMS", b"MEDIA", b"Saves", b"Downloads") and not {b"", b".", b".."} & set(parts) and not any(
        c < 32 for c in path) and all(len(p) <= 255 for p in parts)
while line := data.readline():
    kind, *rest = line.rstrip(b"\\n").split(b"\\t")
    if kind == b"f":
        size = int(rest[1])
        if len(data.read(size)) != size: break
    if kind in (b"f", b"d", b"e") and not safe(rest[0]) or kind == b"m" and not (safe(rest[0]) and safe(rest[1])):
        bad.append(line)
open(sys.argv[0] + ".said", "wb").write(b"".join(bad))
"""


def packed(files, method=zipfile.ZIP_DEFLATED):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", method) as box:
        for name, data in files:
            box.writestr(name, data)
    return out.getvalue()


CUE = b'FILE "Disc (Track 1).bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\nFILE "Disc (Track 2).bin" BINARY\n'
GDI = b'2\n1 0 4 2352 track01.bin 0\n2 600 0 2352 "track 02.raw" 0\n'
DISC = b"\0" + b"\xff"*10 + b"\0" + bytes(4) + bytes(16*2352 + 1) + b"CD001" + bytes(2) + b"PLAYSTATION ".ljust(32) + bytes(3000)
PBP = b"\0PBP" + bytes(32) + (400).to_bytes(4, "little") + bytes(360) + b"PSISOIMG0000"
LOTS = {
    "game.zip": packed([("Zelda (USA).sfc", b"zelda"*500), ("readme.txt", b"hi")]),
    "save.zip": packed([("saves/Zelda.srm", bytes(range(256))*32), ("Mine.gba", b"mine"), ("Mine.sav", bytes(range(256))*32)]),
    "port.zip": packed([("Port.sh", b"#!/bin/bash\ncd /roms/ports/portdata\n./run\n"), ("portdata/run", b"x"*900), ("portdata/conf/a.cfg", b"1")]),
    "disc.zip": packed([("Disc.cue", CUE), ("Disc (Track 1).bin", DISC), ("Disc (Track 2).bin", b"music"*99)]),
    "Disc.cue": CUE, "Disc.gdi": GDI, "Set.m3u": b"#EXTM3U\nDisc.cue\nDisc.gdi\n", "Eboot.pbp": PBP, "Disc.chd": b"MComprHD" + bytes(3000) + b"CHGD",
    "Plain.gba": b"plain", "Song.mp3": b"song", "New.sh": b"#!/bin/sh\nexec ports/newdata/run\n",
}
BESIDE = {"Disc (Track 1).bin": DISC, "Disc (Track 2).bin": b"music", "track01.bin": b"1", "track 02.raw": b"2", "newdata/run": b"run"}


def work(rng, count, only="", most=None):
    with tempfile.TemporaryDirectory(prefix="bird-damaged-", dir=damage.MEMORY) as temporary:
        app, card = Path(temporary, "app"), Path(temporary, "card")
        app.mkdir()
        subprocess.run([sys.executable, "-B", ROOT/"apps/file-transfer/make-page.py", "--tables", app/"tables.json"], check=True)
        (app/"place.py").write_bytes((ROOT/"apps/files/place.py").read_bytes())
        spec = importlib.util.spec_from_file_location("bird_place", app/"place.py")
        place = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(place)
        sink, said, words = app/"files", app/"files.said", app/"words"
        sink.write_text(SINK)
        sink.chmod(sink.stat().st_mode | stat.S_IXUSR)
        launcher = ROOT/"kernel/rocknix/stock-root/run-content.sh"

        def tried(case, files, chosen=("Downloads",), around=None):
            if only and only not in case:
                return
            damage.place(card, "folder")
            for name, data in {"Bird/state/save-profile": b"bird-saves-v1\n", "ROMS/SNES/Zelda.sfc": b"zelda",
                               "ROMS/SNES/Zelda (USA).sfc": b"old", **{f"Downloads/{n}": d for n, d in files.items()}}.items():
                (card/name).parent.mkdir(parents=True, exist_ok=True)
                damage.place(card/name, data)
            before = {p: p.read_bytes() for p in (card/"ROMS").rglob("*") if p.is_file()}
            for file in (said, words):
                file.unlink(missing_ok=True)

            def job():
                sys.argv = ["place.py", str(card), str(sink), *chosen]
                os.environ["BIRD_CORES"] = str(launcher)
                last = [""]

                def say(*parts):
                    last[0] = parts[0]
                    with open(words, "a", errors="replace") as out:
                        print(*parts, file=out)
                place.say = say
                # The first answer that isn't "leave it".
                place.ask = lambda title, options: next((k for k, _ in options if k != "no"), options[0][0])
                with around() if around else damage.contextlib.nullcontext():
                    try:
                        place.main()
                    except SystemExit:
                        pass
                assert last[0] == "end", "it ended without a word"
            wrong = damage.run(job)
            if not wrong and said.exists() and said.read_bytes():
                wrong = f"a place it may not name: {said.read_bytes()[:200]}"
            if not wrong and before != {p: p.read_bytes() for p in (card/"ROMS").rglob("*") if p.is_file()}:
                wrong = "it changed the card itself"
            yield case, wrong
        yield from tried("everything: whole", LOTS | BESIDE)
        for name, data in LOTS.items():
            for what, spoiled in damage.spoil(data, rng, count, most):
                yield from tried(f"{name}: {what}", BESIDE | {name: spoiled})
            yield from tried(f"{name}: a folder", BESIDE | {name: "folder"})
            yield from tried(f"{name}: can't be read", BESIDE | {name: data, "Plain.gba": b"plain"},
                             around=lambda: damage.broken(card/"Downloads"/name))
        for what, name, data in (
                ("a cue of a million empty lines", "Disc.cue", b"\n" * (1 << 20)),
                ("a cue of spaces", "Disc.cue", b"FILE" + b" " * (1 << 20)),
                ("a gdi of a million empty lines", "Disc.gdi", b"\n" * (1 << 20)),
                ("a cue of one long line", "Disc.cue", b"FILE " + b"x " * (1 << 19)),
                ("a cue that names itself", "Disc.cue", b'FILE "Disc.cue" BINARY\n'),
                ("a gdi of one long line", "Disc.gdi", b"1 " * (1 << 19)),
                ("a gdi of digits", "Disc.gdi", b"1" * (1 << 20)),
                ("a list of ten thousand lists", "Set.m3u", b"Set.m3u\nDisc.cue\n" * 5000),
                ("a script of a million letters", "New.sh", b"a" * (1 << 20)),
                ("a pbp whose disc is far away", "Eboot.pbp", PBP[:36] + b"\xff\xff\xff\x7f" + PBP[40:]),
                ("strange names", "game.zip", packed([(n, b"x") for n in ("../../up.gba", "/top.gba", "a/../b.gba", "c\x01\n\t.gba", "d\\e.gba",
                                                                          "f" * 400 + ".gba", "\u00e9" * 200 + ".gba", " .gba", "...gba", "con.gba")])),
                ("strange folders", "port.zip", packed([("Run.sh", b"(((*[ x"), ("(((*[/x", b"1"), ("../x/y", b"2"), ("a" * 300 + "/b", b"3")])),
                ("an entry with a password", "game.zip", LOTS["game.zip"].replace(b"PK\3\4\x14\0\0", b"PK\3\4\x14\0\1").replace(
                    b"PK\1\2\x14\3\x14\0\0", b"PK\1\2\x14\3\x14\0\1")),
                ("packed in an unknown way", "game.zip", packed([("Zelda.sfc", b"x" * 99)], zipfile.ZIP_LZMA)),
                ("forty thousand entries", "game.zip", packed([(f"{n}.gba", b"") for n in range(40000)]))):
            yield from tried(what, BESIDE | {name: data})


if __name__ == "__main__":
    sys.exit(damage.main(work, __doc__))
