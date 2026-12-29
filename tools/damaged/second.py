#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""A card of another system in the second slot with one bad file at a time, and
birdOS's own notes about such cards.

  second.py [COUNT] [--seed N] [--only TEXT]

Every other save, favorite and collection of that card has to come over, the
card itself is never written, no save here is replaced, and what a person took
out here stays out."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import zipfile
import zlib

import damage
from library import INDEX, ROOT, sound

INDEX.OTHER_SAVES = ROOT/"kernel/rocknix/provision/other_saves.py"
sys.path.insert(0, str(INDEX.OTHER_SAVES.parent))
import import_os_saves as ios  # noqa: E402
import other_lists  # noqa: E402
import other_saves  # noqa: E402

ROUTES = ROOT/"kernel/rocknix/stock-root/run-content.sh"
KB = 1024
SAVES = {"MUOS/save/file/Gambatte/Tetris.srm": "Saves/gambatte_p2/GB/Tetris.gb/Tetris.srm",
         "MUOS/save/file/mGBA/Wars.srm": "Saves/mgba_p2/GBA/Wars.gba/Wars.srm",
         "saves/megadrive/Sonic.srm": "Saves/genesis_plus_gx_p2/MD/Sonic.zip/Sonic.srm",
         "MUOS/save/drastic/backup/Mario.dsv": "ROMS/NDS/Mario.dsv"}
GB, GBA, MD = "/storage/roms/GB/.sd2/gb/", "/storage/roms/GBA/.sd2/gba/", "/storage/roms/MD/.sd2/megadrive/"
LISTS = {"MUOS/info/collection/Best of/Tetris-1.cfg": ("Bird/state/collections/Best of.txt", GB + "Tetris.gb"),
         "MUOS/info/collection/Best of/Wars-1.cfg": ("Bird/state/collections/Best of.txt", GBA + "Wars.gba"),
         "MUOS/info/favourite/Red-1.cfg": ("Bird/state/favorites.txt", GB + "Red.gb"),
         "system/configs/emulationstation/gamelists/gba/gamelist.xml": ("Bird/state/favorites.txt", GBA + "Wars.gba"),
         "system/configs/emulationstation/collections/custom-Trip.cfg": ("Bird/state/collections/Trip.txt", MD + "Sonic.zip"),
         "Collections/Cozy.txt": ("Bird/state/collections/Cozy.txt", GB + "Red.gb")}
NOTES = ("Bird/state/other-saves.json", "Bird/state/other-lists.json", "Bird/library/other-saves.txt",
         "Bird/library/other-lists.txt", "Bird/library/card-art")
OTHERS = ("system/batocera.conf", "ROMS/megadrive/Sonic.zip", "ROMS/GB/Tetris.gb")


def full(size, text=b"progress"):
    return (text + b"\1" * size)[:size]


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def second(card):
    for name in ("GB/Tetris.gb", "GB/Red.gb", "GBA/Wars.gba", "NDS/Mario.nds"):
        put(card/"ROMS"/name, name.encode())
    with zipfile.ZipFile(card/"ROMS/GB/x.zip", "w") as _:
        pass
    (card/"ROMS/GB/x.zip").unlink()
    (card/"ROMS/megadrive").mkdir()
    with zipfile.ZipFile(card/"ROMS/megadrive/Sonic.zip", "w", zipfile.ZIP_DEFLATED) as box:
        box.writestr("Sonic.md", bytes(0x100) + b"SEGA MEGA DRIVE ".ljust(0xB0) + b"RA\xf8\x20" + bytes(80) + bytes(range(256)) * 16)
    put(card/"MUOS/save/file/Gambatte/Tetris.srm", full(8*KB))
    put(card/"MUOS/save/file/mGBA/Wars.srm", full(64*KB))
    put(card/"saves/megadrive/Sonic.srm", full(8*KB, b"rings"))
    put(card/"MUOS/save/drastic/backup/Mario.dsv", full(8*KB) + other_saves.FOOTER)
    put(card/"system/batocera.conf", b"global.x=1\ngba.core=mgba\ngb[\"Tetris.gb\"].core=gambatte\n")
    for name, path in (("collection/Best of/Tetris-1", "GB/Tetris.gb"), ("collection/Best of/Wars-1", "GBA/Wars.gba"),
                       ("favourite/Red-1", "GB/Red.gb")):
        put(card/"MUOS/info"/(name + ".cfg"), f"/mnt/mmc/ROMS/{path}\nfolder\nname\n".encode())
    put(card/"system/configs/emulationstation/gamelists/gba/gamelist.xml",
        b"<gameList><game><path>./Wars.gba</path><favorite>true</favorite></game></gameList>")
    put(card/"system/configs/emulationstation/collections/custom-Trip.cfg", b"/userdata/roms/megadrive/Sonic.zip\n")
    put(card/"Collections/Cozy.txt", b"/Roms/GB/Red.gb\n")
    put(card/"MUOS/info/catalogue/Boy/box/Tetris.png", b"png")


def attach(card, run, name="one"):
    roots = [[f.root, f.directory, f.label, str(f.path), f.extensions] for f in INDEX.find_libraries(card)]
    put(run/"second-card.json", json.dumps({"id": name, "readable": True, "tops": [str(card)], "roots": roots}).encode())


def work(rng, count, only=""):
    with tempfile.TemporaryDirectory(prefix="bird-damaged-", dir=damage.MEMORY) as temporary:
        top = Path(temporary, "now")
        run, data, card = top/"run", top/"data", top/"card"
        INDEX.DEVICE_DATA, INDEX.SECOND_CARD = data, run/"second-card.json"
        INDEX.show_as = lambda *_: None
        INDEX.tell_menu.__defaults__ = (run/"menu-notice", *INDEX.tell_menu.__defaults__[1:])
        other_saves.PULLED = other_lists.PULLED = 0
        other_saves.ROUTES = ROUTES
        other_saves.Finder.__init__.__defaults__ = (run, data/"ROMS", ROUTES, "true")

        def look():
            attach(card, run)
            assert INDEX.main([str(data)]) == 0

        def made(name):
            for folder in (run, data/"Saves", data/"States", data/"ROMS/NDS", card):
                folder.mkdir(parents=True)
            put(data/"Bird/state/save-profile", b"bird-saves-v1\n")
            put(data/"ROMS/GBA/Mine.gba", b"mine")
            put(data/"Bird/state/favorites.txt", b"/storage/roms/GBA/Mine.gba\n")
            put(data/"Saves/mgba_p2/GBA/Mine.gba/Mine.srm", full(32*KB, b"mine"))
            second(card)
            good = Path(temporary, name)
            if name == "seen":
                with damage.contextlib.redirect_stdout(damage.io.StringIO()):
                    look()
                # Taken out since, both a save and a favorite, and something new there.
                (data/SAVES["MUOS/save/file/Gambatte/Tetris.srm"]).unlink()
                (data/"Bird/state/favorites.txt").write_bytes(b"/storage/roms/GBA/Mine.gba\n" + (GB + "Red.gb\n").encode())
                put(card/"MUOS/info/favourite/Tetris-1.cfg", b"/mnt/mmc/ROMS/GB/Tetris.gb\n")
                put(card/"MUOS/save/file/Gambatte/Red.srm", full(8*KB, b"red"))
            top.rename(good)
            return good

        new, seen = made("new"), made("seen")

        def files(folder):
            return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}

        def tried(case, good, spoiled, without=(), around=None, note=None, back=False):
            if only and only not in case:
                return
            shutil.copytree(good, top, copy_function=shutil.copy2)
            spoiled()
            before, mine, note_was = files(card), files(data), note and (data/note).is_file() and (data/note).read_bytes()

            def job():
                attach(card, run)
                with around() if around else damage.contextlib.nullcontext():
                    look()
            wrong = damage.run(job)
            now = files(data)
            if not wrong and not sound(now["Bird/state/library.catalog"]):
                wrong = "no list for the menu"
            if not wrong and before != files(card):
                wrong = "the old card was written"
            for name in mine:
                if name.startswith("Saves/") and now.get(name) != mine[name]:
                    wrong = wrong or f"{name}: a save here was changed"
            if good is new:
                for there, here in SAVES.items():
                    if there not in without and here not in now:
                        wrong = wrong or f"{there} did not come over"
                for there, (here, line) in LISTS.items():
                    if there not in without and line.encode() not in now.get(here, b"").split(b"\n"):
                        wrong = wrong or f"{there}: {line} is not in {here}"
            elif not without:
                if SAVES["MUOS/save/file/Gambatte/Tetris.srm"] in now and not back:
                    wrong = wrong or "a save deleted here came back"
                if b"/Wars.gba" in now["Bird/state/favorites.txt"] and not back:
                    wrong = wrong or "a favorite taken off here came back"
                if (GB + "Tetris.gb").encode() not in now["Bird/state/favorites.txt"].split(b"\n"):
                    wrong = wrong or "a new favorite did not come over"
                if "Saves/gambatte_p2/GB/Red.gb/Red.srm" not in now:
                    wrong = wrong or "a new save did not come over"
            if b"/storage/roms/GBA/Mine.gba" not in now["Bird/state/favorites.txt"].split(b"\n"):
                wrong = wrong or "a favorite of this handheld is gone"
            if note and note_was and note.endswith(".json") and not broken_note(note, note_was) is False:
                if now.get(note) != note_was and now.get(note + ".damaged") != note_was:
                    wrong = wrong or f"{note}: replaced, and the damaged one is gone"
            shutil.rmtree(top)
            yield case, wrong
        yield from tried("nothing wrong, a new card", new, lambda: None)
        yield from tried("nothing wrong, seen before", seen, lambda: None)
        for name in (*SAVES, *LISTS, *OTHERS):
            # What its own damage may cost: itself, and with a game or the settings the save they speak for.
            cost = {name, *({"saves/megadrive/Sonic.srm", "system/configs/emulationstation/collections/custom-Trip.cfg"} if "Sonic" in name else ()),
                    *({"MUOS/save/file/Gambatte/Tetris.srm", "MUOS/info/collection/Best of/Tetris-1.cfg"} if name.endswith("Tetris.gb") else ())}
            for what, spoiled in damage.spoil((new/"card"/name).read_bytes(), rng, count):
                yield from tried(f"card 2, {name}: {what}", new, lambda: damage.place(card/name, spoiled), cost)
            yield from tried(f"card 2, {name}: a folder", new, lambda: damage.place(card/name, "folder"), cost)
            yield from tried(f"card 2, {name}: can't be read", new, lambda: None, cost, around=lambda: damage.broken(card/name))
        for name, cost in (("MUOS/save/file/mGBA", "mGBA"), ("saves/megadrive", "saves/"), ("Collections", "Collections"),
                           ("MUOS/info/collection/Best of", "Best of"), ("system/configs/emulationstation/gamelists/gba", "gamelists"),
                           ("MUOS/info/catalogue/Boy/box", "none"), ("MUOS/info/catalogue", "none"), ("MUOS/save/drastic/backup", "drastic")):
            cost = {there for there in (*SAVES, *LISTS) if cost in there}
            yield from tried(f"card 2, {name}: a folder that can't be read", new, lambda: None, cost, around=lambda: damage.broken(card/name))
            yield from tried(f"card 2, {name}: a file", new, lambda: damage.place(card/name, b"x"), cost)
        # Lists that go on for ever, and names no reader expects.
        gamelist = next(name for name in LISTS if name.endswith("gamelist.xml"))
        game = b"<game><path>./%s</path><favorite>true</favorite></game>"
        for name, what, spoiled in (
                (gamelist, "a number with 5000 digits", game % (b"&#" + b"9"*5000 + b";") + game % b"Wars.gba"),
                (gamelist, "a million games without an end", b"<game>" * (1 << 20)),
                ("Collections/Cozy.txt", "a line of a million slashes", b"/Roms/GB/Red.gb\n" + b"/" * (1 << 20)),
                ("Collections/Cozy.txt", "a line of a million letters", b"/Roms/GB/Red.gb\n" + b"x" * (1 << 20)),
                ("Collections/Cozy.txt", "half a million games that are not there", b"/Roms/GB/Red.gb\n" + b"/Roms/x.gb\n" * (1 << 19)),
                ("Collections/Cozy.txt", "one game half a million times", b"/Roms/GB/Red.gb\n" * (1 << 19)),
                ("system/configs/emulationstation/collections/custom-Trip.cfg", "a line of a million letters",
                 b"/userdata/roms/megadrive/Sonic.zip\n" + b"x" * (1 << 20))):
            yield from tried(f"card 2, {name}: {what}", new, lambda: damage.place(card/name, spoiled),
                             () if b"ed.gb" in spoiled or b"Wars" in spoiled or b"Sonic" in spoiled else {name})
        yield from tried("card 2, settings with a line of a million letters", new,
                         lambda: damage.place(card/"system/batocera.conf", b'gba.core=mgba\n' + b'gba["' + b'"].core=x ' * (1 << 17)))
        packed = (new/"card/ROMS/megadrive/Sonic.zip").read_bytes()
        yield from tried("card 2, a zipped game whose data is damaged", new, lambda: damage.place(
            card/"ROMS/megadrive/Sonic.zip", packed[:38] + b"\xff" * 30 + packed[68:]), {"saves/megadrive/Sonic.srm"})
        # What the first card has in the way of one.
        for name, cost in (("Bird/state/collections/Best of.txt", "Best of"), ("Bird/state/collections/Trip.txt", "Trip"),
                           ("Saves/mgba_p2/GBA/Wars.gba", "Wars.srm"), ("Saves/gambatte_p2", "Tetris.srm")):
            cost = {there for there in (*SAVES, *LISTS) if cost in there}
            yield from tried(f"this card, {name}: {'a folder' if name.endswith('.txt') else 'a file'}", new,
                             lambda: put(data/name/"x", b"x") if name.endswith(".txt") else put(data/name, b"x"), cost)
        # birdOS's notes about cards it has seen.
        for name in NOTES:
            for what, spoiled in damage.spoil((seen/"data"/name).read_bytes(), rng, count):
                yield from tried(f"{name}: {what}", seen, lambda: damage.place(data/name, spoiled), note=name,
                                 back=broken_note(name, spoiled) is not False or what == "another kind")
            yield from tried(f"{name}: a folder", seen, lambda: damage.place(data/name, "folder"), {name})
            yield from tried(f"{name}: can't be read", seen, lambda: None, {name}, around=lambda: damage.broken(data/name))
        # The start of the note is gone. Each row that is whole still counts.
        for name in NOTES[:2]:
            yield from tried(f"{name}: its start is gone", seen, lambda: damage.place(
                data/name, b"\0"*4 + (seen/"data"/name).read_bytes()[4:]), note=name)


def broken_note(name, data):
    """None for one that no longer reads, True for one of another kind, False for a good one."""
    try:
        value = json.loads(data)
        if name.endswith("saves.json"):
            return not (isinstance(value["cards"], dict) and all(isinstance(t, list) and len(t) == 3 for t in value["taken"].values()))
        return not (isinstance(value["cards"], dict) and all(isinstance(n, str) and isinstance(a, str) for n, a in value["added"]))
    except (ValueError, RecursionError):
        return None
    except (KeyError, TypeError, AttributeError):
        return True


if __name__ == "__main__":
    sys.exit(damage.main(work, __doc__))
