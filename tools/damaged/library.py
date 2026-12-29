#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Runs the library index on a small card with one bad file at a time.

  library.py [COUNT] [--seed N] [--only TEXT]

A game was added since the last run. Whatever is wrong with one file, the run
has to end, the menu's list has to show the new game and every other one, and
what a person put in a list has to be there still.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import struct
import sys
import tempfile
import time
import zipfile

import damage

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("bird_library_index", ROOT/"bird-library-index.py")
INDEX = importlib.util.module_from_spec(spec)
sys.modules["bird_library_index"] = INDEX
spec.loader.exec_module(INDEX)

OLD = time.time() - 3600
BOOT = "--pause-while", "/nowhere/content-runner-*.state"     # as after a start: the list goes out last
# What a person made, or birdOS keeps so as not to do something to them twice.
LISTS = ("Bird/state/favorites.txt", "Bird/state/recent.txt", "Bird/state/collections/Cozy.txt",
         "Bird/players/2/favorites.txt", "Bird/state/folder-consoles", "Bird/state/play-choices",
         "Bird/state/folders-told")
CHOICES = "Bird/state/folder-consoles"
RECORDS = ("Bird/state/es-de-imported.json", "Bird/state/folder-systems", "Bird/library/patches.tsv",
           "Bird/library/cart-cores.json", "Bird/library/address-marks.json")
DERIVED = ("Bird/library/index-state.json", "Bird/library/inventory.tsv", "Bird/library/report.txt",
           "Bird/library/unknown-folders", "Bird/library/es-media", "Bird/state/library.catalog",
           "Bird/library/moves.tsv")
OTHERS = ("ES-DE/gamelists/snes/gamelist.xml", "ROMS/GB/Zipped.zip", "ROMS/GB/Tilt.gb",
          "ROMS/GBA/Zelda.ips", "ROMS/SNES/Mario.bps", "ROMS/PS/Disc.cue", "ROMS/NDS/a/Pair.nds")
RENAMED = "/storage/roms/GBA/Renamed.gba", "/storage/roms/GBA/Old name.gba"
GAMES = ("GBA/Zelda.gba", "GBA/New.gba", "SNES/Mario.sfc", "MD/.as/megadrive/Sonic.md", "GB/Tilt.gb", "GB/Zipped.zip",
         "PS/Disc.cue", "NDS/a/Pair.nds", "NDS/b/Pair.nds", "SNES/.as/Mine/packed.zip", "GBA/.as/seen/Two.zip")


def number(value):
    out = b""
    while True:
        low, value = value & 0x7f, value >> 7
        if not value:
            return out + bytes([low | 0x80])
        out, value = out + bytes([low]), value - 1


def bps(source, target):
    import zlib
    body = b"BPS1" + number(len(source)) + number(len(target)) + number(0)
    body += number((len(target) - 1) << 2 | 1) + target
    body += struct.pack("<II", zlib.crc32(source), zlib.crc32(target))
    return body + struct.pack("<I", zlib.crc32(body))


def card(top):
    """The card as it was after the last run."""
    def put(name, data=None):
        path = top/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(name.encode() if data is None else data)       # no two alike
    zelda, mario = b"zelda" * 100, b"mario" * 200
    put("ROMS/GBA/Zelda.gba", zelda)
    put("ROMS/GBA/Old name.gba", b"this one gets another name")
    put("ROMS/SNES/Mario.sfc", mario)
    put("ROMS/megadrive/Sonic.md", b"sonic")
    put("ROMS/Mine/packed.zip", b"PK")
    put("ROMS/Asked/packed.zip", b"PK")
    put("ROMS/seen/One.gba", b"1")
    put("ROMS/seen/Two.zip", b"2")
    put("ROMS/GB/Tilt.gb", bytes(0x147) + b"\x22" + bytes(100))
    with zipfile.ZipFile(top/"ROMS/GB/Zipped.zip", "w", zipfile.ZIP_DEFLATED) as box:
        box.writestr("Zipped.gb", bytes(0x147) + b"\x1b" + bytes(0x4000))
    put("ROMS/PS/Disc.cue", b'FILE "Disc (Track 1).bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n')
    put("ROMS/PS/Disc (Track 1).bin", b"disc" * 1000)
    put("ROMS/NDS/a/Pair.nds", b"one")
    put("ROMS/NDS/b/Pair.nds", b"another")
    put("ROMS/SCUMMVM/Monkey/monkey.000", b"x")
    put("ROMS/Ports/Port.sh", b"#!/bin/sh\n")
    put("MEDIA/LISTEN/Album/Song.mp3")
    put("MEDIA/READ/Book.epub")
    put("ES-DE/gamelists/snes/gamelist.xml", b"""<?xml version="1.0"?>
<gameList>
  <game><path>./Mario.sfc</path><name>Mario</name><favorite>true</favorite></game>
  <game><path>./None.sfc</path><favorite>true</favorite></game>
</gameList>
""")
    put("ES-DE/gamelists/gb/gamelist.xml", b"<gameList><game><path>./Tilt.gb</path><favorite>true</favorite></game></gameList>")
    put("ES-DE/downloaded_media/snes/covers/Mario.png", b"png")
    put("Bird/state/favorites.txt", b"/storage/roms/GBA/Zelda.gba\n/storage/roms/GBA/Old name.gba\n")
    put("Bird/state/recent.txt", b"/storage/roms/GBA/Old name.gba\n/storage/media/LISTEN/Album/Song.mp3\n/storage/roms/GBA/Zelda.gba\n")
    put("Bird/state/collections/Cozy.txt", b"/storage/roms/SNES/Mario.sfc\n/storage/roms/GBA/Old name.gba\n")
    put("Bird/players/2/favorites.txt", b"/storage/roms/GBA/Zelda.gba\n")
    put("Bird/state/folder-consoles", b"Mine\tSNES\n")
    put("Bird/state/folders-told", b"Another\nAsked\n")
    put("Bird/state/play-choices", b"/storage/roms/GBA/Zelda.gba\tgpsp\t-\n")
    age(top)
    assert INDEX.main([str(top)]) == 0
    # Taken off the list since: it may not come back.
    path = top/"Bird/state/favorites.txt"
    path.write_bytes(path.read_bytes().replace(b"/storage/roms/GB/Tilt.gb\n", b""))
    put("Bird/library/moves.tsv", b"utc\tfrom\tto\n2026-01-01T00:00:00Z\tROMS/a.gba\tROMS/GBA/a.gba\n")
    put("Bird/library/patches.tsv", b"ROMS/PS\tOld.ppf\trefused:3:4\t\tThis patch file is damaged.\n")
    # Since then: a new game that ES-DE has as a favorite, another name for one, and two patches.
    put("ROMS/GBA/New.gba", b"new")
    put("ES-DE/gamelists/gba/gamelist.xml", b"<game><path>./New.gba</path><favorite>true</favorite></game>")
    os.rename(top/"ROMS/GBA/Old name.gba", top/"ROMS/GBA/Renamed.gba")
    put("ROMS/GBA/Zelda.ips", b"PATCH\0\0\x05\0\x05HELLOEOF")
    put("ROMS/SNES/Mario.bps", bps(mario, b"luigi" * 200))
    for name in ("GBA", "SNES"):
        os.utime(top/"ROMS"/name, (OLD + 100, OLD + 100))


def age(top):
    for folder, _, files in os.walk(top):
        for name in files:
            os.utime(Path(folder, name), (OLD, OLD))
        os.utime(folder, (OLD, OLD))


def lines_of(data):
    return [line for line in data.replace(b"\r", b"").split(b"\n") if line]


def same_line(line, lines):
    new, old = (name.encode() for name in RENAMED)
    return line in lines or line == old and new in lines


def sound(catalog):
    """The list's name in its header is the sum of the rest of it."""
    at = INDEX.CATALOG.CATALOG_BINARY_ID_OFFSET
    return hashlib.sha256(catalog[:at] + bytes(16) + catalog[at + 16:]).digest()[:16] == catalog[at:at + 16]


def before(top):
    return {name: (top/name).read_bytes() for name in LISTS + RECORDS if (top/name).is_file()}


def check(top, was, name="", data=None, games=GAMES):
    """What is wrong on the card after a run, or None. was: every list as the run found it."""
    inventory = top/"Bird/library/inventory.tsv"
    listed = inventory.read_text(errors="replace") if inventory.is_file() else ""
    catalog = top/"Bird/state/library.catalog"
    if data != "folder" or name != "Bird/state/library.catalog":    # else no run can publish one
        if not catalog.is_file() or not INDEX.read_catalog_summary(catalog):
            return "no list for the menu"
        pool = catalog.read_bytes()
        if not sound(pool):
            return "the menu's list is damaged"
        if missing := [g for g in games if f"\0/storage/roms/{g}\0".encode() not in b"\0" + pool]:
            return f"not in the menu: {missing}"
    if data != "folder" or name not in ("Bird/library/inventory.tsv", "Bird/state/library.catalog"):
        if missing := [g for g in games if f"\tROMS/{g}\t" not in listed]:
            return f"not in the inventory: {missing}"
    for file in LISTS:
        if file == name and data == "folder":
            if not (top/file).is_dir():
                return f"{file}: written over a folder"
            continue
        if file not in was:
            continue
        now = (top/file).read_bytes() if (top/file).is_file() else b""
        if lost := [line for line in lines_of(was[file]) if not same_line(line, lines_of(now))]:
            return f"{file}: lost {lost[:3]}"
    for file in ("Bird/library/unknown-folders", "Bird/state/folder-systems") if name == CHOICES and data in ("folder", "unread") else ():
        if (top/file).read_bytes() != (top.parent/"good"/file).read_bytes():
            return f"{file}: made anew without the player's choices"
    favorites = top/"Bird/state/favorites.txt"
    if favorites.is_file() and b"/storage/roms/GB/Tilt.gb" in favorites.read_bytes() and data is not None and \
            not ("imported" in name and isinstance(data, bytes) and not broken_record(name, data)):
        return "a game taken off the list came back"
    if name in RECORDS and isinstance(data, bytes):
        now = (top/name).read_bytes() if (top/name).is_file() else b""
        kept = top/(name + ".damaged")
        if broken_record(name, data) and now != data and not (kept.is_file() and kept.read_bytes() == data):
            return f"{name}: replaced, and the damaged one is gone"
    return None


def broken_record(name, data):
    """Would a reader have to drop something of it?"""
    if name.endswith(".json"):
        try:
            value = json.loads(data)
        except (ValueError, RecursionError):
            return bool(data)
        if not isinstance(value, dict):
            return True
        if "imported" in name:
            return not (isinstance(value.get("lists"), dict) and isinstance(value.get("added"), list)
                        and all(isinstance(a, str) for a in value["added"]))
        return False
    return b"\0" in data


def work(rng, count, only="", most=None):
    with tempfile.TemporaryDirectory(prefix="bird-damaged-", dir=damage.MEMORY) as temporary:
        good, top = Path(temporary, "good"), Path(temporary, "card")
        with damage.contextlib.redirect_stdout(damage.io.StringIO()):
            card(good)

        # Where the run says that it failed, after all the rest was done.
        fatal = {("Bird/library/inventory.tsv", "folder"), ("Bird/library/index-state.json", "folder"),
                 ("Bird/state/library.catalog", "folder")}

        def tried(case, spoiled, name=None, data=None, games=GAMES, around=None):
            if only and only not in case:
                return
            shutil.copytree(good, top, copy_function=shutil.copy2)
            spoiled()
            was = before(top)
            if around and name:
                was.pop(name, None)

            def job():
                with around() if around else damage.contextlib.nullcontext():
                    try:
                        assert INDEX.main([*BOOT, str(top)]) == 0
                    except IsADirectoryError:
                        if (name, data) not in fatal:
                            raise
            wrong = damage.run(job) or check(top, was, name or "", data, games)
            if around and not wrong and name in LISTS + RECORDS and \
                    (top/name).read_bytes() != (good/name).read_bytes():
                wrong = f"{name}: could not be read, and was written over"
            shutil.rmtree(top)
            yield case, wrong
        yield from tried("nothing wrong", lambda: None)
        for name in LISTS + RECORDS + DERIVED + OTHERS:
            for what, data in damage.spoil((good/name).read_bytes(), rng, count, most):
                # What the player said of a folder is gone if its line is.
                chosen = name != CHOICES or b"Mine\tSNES" in data.split(b"\n")
                yield from tried(f"{name}: {what}", lambda: damage.place(top/name, data), name, data,
                                 [g for g in GAMES if chosen or "/Mine/" not in g]
                                 if what != "another kind" or "index-state" not in name else [])
            yield from tried(f"{name}: gone", lambda: damage.place(top/name, None), name, None,
                             [g for g in GAMES if f"ROMS/{g}" != name and (name != CHOICES or "/Mine/" not in g)])
            yield from tried(f"{name}: a folder", lambda: damage.place(top/name, "folder"), name, "folder",
                             [g for g in GAMES if f"ROMS/{g}" != name])
            yield from tried(f"{name}: can't be read", lambda: None, name, "unread",
                             around=lambda: damage.broken(top/name))
        # A list as large as a card may say it is.
        for name in LISTS:
            @damage.contextlib.contextmanager
            def large():
                size = (top/name).stat().st_size
                os.truncate(top/name, 3 << 30)
                yield
                assert (top/name).stat().st_size == 3 << 30, f"{name}: written over"
                os.truncate(top/name, size)
            yield from tried(f"{name}: 3 GB", lambda: None, around=large)
        # A file where a folder belongs, and a folder that can't be read.
        for name, lost in (("ROMS/PS", "PS/"), ("ROMS/NDS", "NDS/"), ("ROMS/megadrive", "MD/"), ("ROMS/Mine", "SNES/.as/Mine"),
                           ("MEDIA/LISTEN", None), ("MEDIA", None), ("ES-DE", None), ("ES-DE/gamelists/snes", None),
                           ("ES-DE/downloaded_media", None), ("ROMS/NDS/a", "NDS/"), ("ROMS/SCUMMVM/Monkey", None),
                           ("ROMS/SCUMMVM", None), ("Bird/players", None), ("Bird/state/collections", None),
                           ("Bird/library/same-name/NDS", None)):
            games = [g for g in GAMES if not lost or not g.startswith(lost)]
            yield from tried(f"{name}: a file", lambda: damage.place(top/name, b"x"), name, None, games)
            yield from tried(f"{name}: can't be read", lambda: None, None, None, games,
                             around=lambda: damage.broken(top/name))
        # The same on a card in the second slot. What is on the first one is always there.
        for name in ("snes", "gba", "gba/deep", "Movies", "roms"):
            other = Path(temporary, "other")
            for file in ("snes/There.sfc", "gba/deep/Far.gba", "roms/gb/Third.gb", "Movies/Film.mkv"):
                (other/file).parent.mkdir(parents=True, exist_ok=True)
                (other/file).write_bytes(file.encode())

            @damage.contextlib.contextmanager
            def attached():
                with damage.broken(other/name):
                    facts = Path(temporary, "second.json")
                    facts.write_text(json.dumps({"id": "one", "roots": [
                        [f.root, f.directory, f.label, str(f.path), f.extensions] for f in INDEX.find_libraries(other)]}))
                    INDEX.main([*BOOT, "--second", str(facts), str(top)])
                    pool = (top/"Bird/state/library.catalog").read_bytes()
                    for file in ("snes/There.sfc", "gba/deep/Far.gba", "gb/Third.gb"):
                        if name not in file and (name, file) != ("roms", "gb/Third.gb"):
                            assert f"/.sd2/{file}".encode() in pool, f"{file} is hidden too"
                yield
            yield from tried(f"second card, {name}: can't be read", lambda: None, around=attached)
        name, start, end = OTHERS[0], b"<gameList>", b"</gameList>"
        game = b"<game><path>./%s</path><favorite>true</favorite></game>"
        for what, data, added in (
                ("a million games without an end", start + b"<game>" * (1 << 20), None),
                ("a million paths without an end", start + b"<game>" + b"<path>" * (1 << 20) + b"</game>", None),
                ("favorites without an end", start + b"<game>" + b"<favorite> " * (1 << 19) + b"</game>", None),
                ("a very long name", start + game % (b"x" * 5000 + b".sfc") + game % b"Kept.sfc" + end, b"Kept.sfc"),
                ("a zero byte in a name", start + game % b"a\0b.sfc" + game % b"&#0;.sfc" + game % b"Kept.sfc" + end, b"Kept.sfc"),
                ("a name with a line end", start + game % b"a&#10;b.sfc" + game % b"Kept.sfc" + end, b"Kept.sfc"),
                ("a game without an end", start + b"<game><path>./Not.sfc</path>" + game % b"Kept.sfc" + end, b"Kept.sfc")):
            def spoiled():
                for file in (b"Kept.sfc", b"Not.sfc"):
                    (top/"ROMS/SNES"/file.decode()).write_bytes(file)
                (top/"ROMS/SNES/a\nb.sfc").write_bytes(b"odd")
                damage.place(top/name, data)

            @damage.contextlib.contextmanager
            def compared():
                yield
                lines = (top/"Bird/state/favorites.txt").read_bytes().split(b"\n")
                assert not added or b"/storage/roms/SNES/" + added in lines, "a favorite was lost"
                assert b"/storage/roms/SNES/Not.sfc" not in lines, "a favorite that is none"
                assert not set(lines) & {b"/storage/roms/SNES/a", b"b.sfc"}, "half a line"
            yield from tried(f"{name}: {what}", spoiled, None, None, around=compared)
        # Names that can't be in the menu's list.
        for what, odd in (("a control character", "Odd\x01.gba"), ("not UTF-8", os.fsdecode(b"Odd\xff.gba")),
                          ("a line end", "Odd\n.gba")):
            yield from tried(f"a game's name: {what}", lambda: (top/"ROMS/GBA"/odd).write_bytes(b"odd"))
            yield from tried(f"a folder's name: {what}", lambda: shutil.copytree(top/"ROMS/PS", top/"ROMS"/odd))
            yield from tried(f"a loose game's name: {what}", lambda: (top/"ROMS"/odd).write_bytes(b"odd"))
            yield from tried(f"a song's name: {what}", lambda: (top/"MEDIA/LISTEN"/(odd + ".mp3")).write_bytes(b"odd"))
        yield from tried("two spellings of one name", lambda: [
            (top/"ROMS/GBA"/name).write_bytes(b"odd") for name in ("Poke\u0301mon.gba", "Pok\u00e9mon.gba")])
        # A full card from one of the writes on, and the power gone at one. The next run puts it right.
        for kind in ("full", "cut"):
            for at in range(1, 40):
                case = f"{kind} at write {at}"
                if only and only not in case:
                    continue
                shutil.copytree(good, top, copy_function=shutil.copy2)
                was, reached = before(top), Path(temporary, "reached")
                reached.unlink(missing_ok=True)

                def job():
                    calls, write = [0], INDEX.CATALOG.write_atomic

                    def limited(path, *rest):
                        calls[0] += 1
                        if calls[0] >= at:
                            reached.touch()
                            if kind == "cut":
                                path.with_name(f".{path.name}.tmp").write_bytes(rest[0][:7])
                                os._exit(0)
                            raise OSError(28, "No space left on device")
                        return write(path, *rest)
                    INDEX.CATALOG.write_atomic = limited
                    try:
                        INDEX.main([*BOOT, str(top)])
                    except OSError as error:
                        if error.errno != 28:
                            raise
                wrong = damage.run(job)
                for file in LISTS:
                    lost = [line for line in lines_of(was.get(file, b"")) if not same_line(line, lines_of((top/file).read_bytes()))]
                    wrong = wrong or lost and f"{file}: lost {lost}"
                wrong = wrong or damage.run(lambda: INDEX.main([*BOOT, str(top)])) or check(top, was, "", b"")
                shutil.rmtree(top)
                yield case, wrong or None
                if not reached.exists():
                    break
        # The same for these two with nothing new on the card.
        with damage.contextlib.redirect_stdout(damage.io.StringIO()):
            for _ in range(2):
                INDEX.main([str(good)])
        for name in ("Bird/library/index-state.json", "Bird/state/library.catalog"):
            for what, data in damage.spoil((good/name).read_bytes(), rng, 2*count):
                if what == "another kind":      # nothing says that another list is not the right one
                    continue
                yield from tried(f"nothing new, {name}: {what}", lambda: damage.place(top/name, data), name, data)


if __name__ == "__main__":
    sys.exit(damage.main(work, __doc__))
