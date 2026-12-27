#!/usr/bin/env python3
"""Favorites, collections and box art of the system that used a second card before
(docs/SECOND_CARD.md), with the real library index."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    sys.modules[name] = made = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(made)
    return made


def put(path, data="a game"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data.encode())


INDEX = module("bird_library_index", ROOT/"bird-library-index.py")
INDEX.OTHER_SAVES = ROOT/"kernel/rocknix/provision/other_saves.py"
sys.path.insert(0, str(INDEX.OTHER_SAVES.parent))
import other_lists

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp).resolve()
    run, data, card = tmp/"run", tmp/"data", tmp/"card"
    INDEX.DEVICE_DATA, INDEX.SECOND_CARD = data, run/"second-card.json"
    INDEX.show_as = lambda *_: None
    INDEX.other_saves = lambda *_: None         # test-other-saves.py
    STATE, SNES = data/"Bird/state", "/storage/roms/SNES/.sd2/"

    def fresh():
        for path in (run, data, card):
            shutil.rmtree(path, ignore_errors=True)
            path.mkdir()
        (data/"ROMS").mkdir()
        put(data/"Bird/library/keep-patches", "")

    def facts_of(card, name="one"):
        roots = [[f.root, f.directory, f.label, str(f.path), f.extensions] for f in INDEX.find_libraries(card)]
        (run/"second-card.json").write_text(json.dumps({"id": name, "readable": True, "tops": [str(card)], "roots": roots}))
        return True

    def look(name="one"):
        facts_of(card, name)
        before = {p: p.read_bytes() for p in card.rglob("*") if p.is_file()}
        assert INDEX.main([str(data)]) == 0
        assert before == {p: p.read_bytes() for p in card.rglob("*") if p.is_file()}, "the old card was written"

    def favorites():
        path = STATE/"favorites.txt"
        return path.read_text().splitlines() if path.exists() else []

    def collections():
        return {p.stem: p.read_text().splitlines() for p in (STATE/"collections").glob("*.txt")}

    def said():
        return (data/"Bird/library/other-lists.txt").read_text()

    # ---- muOS ----
    fresh()
    put(data/"ROMS/GB/Tetris.gb", "the same"), put(data/"ROMS/megadrive/Sonic.md", "the same")
    put(data/"ROMS/SNES/Zelda.sfc", "another")
    for name in ("Nintendo Game Boy/Red.gb", "SFC/Shelf/Mario é.sfc", "SFC/Zelda.sfc"):
        put(card/"ROMS"/name)
    put(card/"ROMS/GB/Tetris.gb", "the same"), put(card/"ROMS/MD/Sonic.md", "the same")
    def one(where, path):
        put(card/"MUOS/info"/where, f"{path}\nfolder\nname\n")
    one("collection/Best of/Mario-1.cfg", "/mnt/sdcard/ROMS/sfc/Shelf/Mario é.sfc")
    one("collection/Best of/Tetris-1.cfg", "/mnt/union/ROMS/GB/Tetris.gb")
    one("collection/Best of/Sonic-1.cfg", "/mnt/union/ROMS/MD/Sonic.md")
    one("collection/Deep/Er: 1/Red-1.cfg", "/mnt/mmc/ROMS/Nintendo Game Boy/Red.gb")
    one("collection/Zelda-1.cfg", "/mnt/mmc/ROMS/SFC/Zelda.sfc")
    one("favourite/Red-1.cfg", "/mnt/mmc/ROMS/Nintendo Game Boy/Red.gb")
    one("collection/Best of/Gone-1.cfg", "/mnt/mmc/ROMS/SFC/Gone.sfc")
    put(card/"MUOS/info/collection/Best of/Broken.cfg", "nothing here")
    put(card/"MUOS/info/history/Gone.cfg", "/mnt/mmc/ROMS/SFC/Zelda.sfc")
    put(STATE/"favorites.txt", "/storage/roms/GBA/Mine.gba")
    boxes = card/"MUOS/info/catalogue"
    put(boxes/"Nintendo SNES-SFC/box/Mario é.png"), put(boxes/"Nintendo SNES-SFC/box/Zelda.png")
    put(boxes/"Nintendo SNES-SFC/box/Tetris.png")       # more of SNES than of Game Boy
    put(boxes/"Even/box/Red.png"), put(boxes/"Even/box/Zelda.png"), put(boxes/"Root/box/sd1.png")
    look()
    red, mario, zelda = "/storage/roms/GB/.sd2/nintendo game boy/Red.gb", SNES + "sfc/Shelf/Mario é.sfc", SNES + "sfc/Zelda.sfc"
    assert sorted(favorites()) == sorted(["/storage/roms/GBA/Mine.gba", red, zelda]), favorites()
    # A game on both cards is the first card's, under the address the menu has for it.
    assert collections() == {"Best of": [mario, "/storage/roms/MD/.as/megadrive/Sonic.md", "/storage/roms/GB/Tetris.gb"],
                             "Deep - Er_ 1": [red]}, collections()
    listed = (data/"Bird/library/inventory.tsv").read_text()
    for address in {*favorites()[1:], *sum(collections().values(), [])}:
        assert address.removeprefix("/storage/roms/") in listed, address
    assert "Gone.sfc  (no such game in the list)" in said() and "history" not in said()
    assert (data/"Bird/library/card-art").read_text() == f"SNES\t{boxes}/Nintendo SNES-SFC/box\n"

    # What a person takes out stays out, also when the card's lists change; a new row comes in.
    put(STATE/"favorites.txt", red + "\n")
    put(STATE/"collections/Best of.txt", mario + "\n"), (STATE/"collections/Deep - Er_ 1.txt").unlink()
    add, INDEX.add_lines = INDEX.add_lines, lambda *_: 1/0
    look()                                              # the same card: nothing is even tried
    INDEX.add_lines = add
    one("collection/Best of/Zelda-1.cfg", "/mnt/mmc/ROMS/SFC/Zelda.sfc")
    look()
    assert favorites() == [red] and collections() == {"Best of": [mario, zelda]}, (favorites(), collections())
    # Another card's pictures in between: the first one's are found again.
    put(data/"Bird/library/card-art", "other"), look("two"), put(data/"Bird/library/card-art", "other"), look("one")
    assert (data/"Bird/library/card-art").read_text().startswith("SNES")

    # ---- Knulli and Batocera, ROCKNIX, ArkOS: EmulationStation's lists ----
    ES = "<?xml version='1.0'?><gameList>%s</gameList>"
    def game(path, favorite="true"):
        return f"<game id='1'><path>{path}</path><name>x</name><favorite>{favorite}</favorite></game>"
    for base, lists, top in (("system/configs/emulationstation", "/userdata/roms", "roms/"),
                             (".config/emulationstation", "/storage/roms", "roms/"), ("nowhere", "/roms2", "")):
        fresh()
        put(card/top/"snes/Tom &amp Co.sfc"), put(card/top/"snes/Deep/Two.sfc"), put(card/top/"gba/Three.gba")
        put(card/top/"snes/Tom & Co.sfc")
        put(card/top/"snes/gamelist.xml", ES % (game("./Tom &amp; Co.sfc") + game("./Deep/Two.sfc", "false") + game("../gba/Three.gba")))
        put(card/base/"gamelists/gba/gamelist.xml", ES % game(f"{lists}/gba/Three.gba"))
        put(card/base/"collections/custom-Road trip.cfg", f"\ufeff{lists}/gba/Three.gba\r\n{lists}/snes/Deep/Two.sfc\r\n./no.gba\r\n")
        put(card/base/"collections/other.cfg", f"{lists}/gba/Three.gba\n")
        look()
        three = "/storage/roms/GBA/.sd2/gba/Three.gba"
        assert favorites() == ([three, SNES + "snes/Tom & Co.sfc"] if top else [SNES + "snes/Tom & Co.sfc"]), favorites()
        assert collections() == ({"Road trip": [three, SNES + "snes/Deep/Two.sfc"]} if top else {}), collections()

    # ---- MinUI ----
    fresh()
    put(card/"Roms/Game Boy (GB)/Red.gb"), put(card/"Collections/Two.txt", "/Roms/Game Boy (GB)/Red.gb\n")
    put(STATE/"collections/TWO.txt", "/storage/roms/GBA/Mine.gba")      # one name to the menu
    look()
    assert collections() == {"TWO": ["/storage/roms/GBA/Mine.gba", "/storage/roms/GB/.sd2/game boy (gb)/Red.gb"]}, collections()

    # ---- somebody else plays, damaged lists, names, too many ----
    fresh()
    put(card/"snes/A.sfc")
    put(card/"snes/gamelist.xml", ES % game("./A.sfc"))
    for n in range(40):
        put(card/f"Collections/List {n:02}.txt", "/Roms/snes/A.sfc\n")
    put(card/("Collections/" + "é" * 60 + ".txt"), "/Roms/snes/A.sfc")
    exists = INDEX.os.path.lexists
    INDEX.os.path.lexists = lambda path: str(path) == "/run/bird/player" or exists(path)
    look()
    assert not favorites() and not collections()
    INDEX.os.path.lexists = exists
    INDEX.add_lines = lambda path, new: None if "09" in path.name else add(path, new)
    look()                                              # the menu wrote the same list each time
    INDEX.add_lines = add
    assert favorites() == [SNES + "snes/A.sfc"] and len(collections()) == 31 and "being changed" in said()
    (STATE/"favorites.txt").unlink()
    look()
    assert not favorites() and len(collections()) == 32 and "there are 32 collections already" in said()
    assert other_lists.collection_name("é" * 60) == "é" * 31 and other_lists.collection_name("..a/b. ") == "a_b"
    fresh()
    put(card/"snes/A.sfc"), (card/"snes/gamelist.xml").write_bytes(os.urandom(5000))
    put(STATE/"other-lists.json", '{"cards": 3}')
    look()
    assert not favorites() and INDEX.read_catalog_summary(STATE/"library.catalog")[2] == 1

    # A list that can't be read is left. With the card out nothing counts as seen, and the rest comes when it is back.
    # Whether the card is out can take the kernel a moment to say. The menu's list doesn't wait for that.
    waited = []
    def wait(seconds):
        waited.append(seconds)
        assert (STATE/"library.catalog").is_file(), "the list waited"
        assert not json.loads((STATE/"other-lists.json").read_text())["cards"], "noted before it was sure"
        if out == "late":
            card.rename(tmp/"pulled")
    other_lists.time = type("Time", (), {"sleep": staticmethod(wait)})
    for out in (False, True, "late"):
        waited.clear()
        fresh()
        put(card/"snes/A.sfc"), put(card/"snes/gamelist.xml", ES % game("./A.sfc"))
        for name in ("One", "Two"):
            put(card/f"Collections/{name}.txt", "/Roms/snes/A.sfc\n")
        read, count = other_lists.Path.read_text, []
        def bad(path, *args, **more):
            if path.name == "Two.txt" or (count and out is True and str(path).startswith(str(card))):
                count.append(1)
                if out is True and card.exists():
                    card.rename(tmp/"pulled")
                raise OSError(5, "Input/output error")
            return read(path, *args, **more)
        type(card).read_text = bad
        try:
            assert INDEX.main([str(data)] if facts_of(card) else []) == 0
        finally:
            type(card).read_text = read
        cards = json.loads((STATE/"other-lists.json").read_text())["cards"]
        assert waited == ([] if out is True else [other_lists.PULLED])
        if not out:
            assert set(collections()) == {"One"} and len(favorites()) == 1 and cards, said()
            continue
        assert not cards, said()
        (tmp/"pulled").rename(card)
        look()
        assert set(collections()) == {"One", "Two"} and len(favorites()) == 1, said()

    # The same when it is the game that can't be read, as one on both cards is while they are compared.
    whole = INDEX.fingerprint
    def broken(path, *_, **__):
        raise OSError(5, "Input/output error")
    for out in (False, "late"):
        waited.clear()
        fresh()
        put(data/"ROMS/SNES/A.sfc", "the same"), put(card/"snes/A.sfc", "the same")
        put(card/"snes/gamelist.xml", ES % game("./A.sfc"))
        INDEX.fingerprint = broken
        facts_of(card)
        assert INDEX.main([str(data)]) == 0
        cards = json.loads((STATE/"other-lists.json").read_text())["cards"]
        assert waited == [other_lists.PULLED] and not favorites() and bool(cards) is not bool(out), (out, said())
        if out:
            (tmp/"pulled").rename(card)
            INDEX.fingerprint = whole
        look()                                  # still in and still broken: not looked through again
        assert len(waited) == 1 and favorites() == (["/storage/roms/SNES/A.sfc"] if out else []), (out, said())
        INDEX.fingerprint = whole

    # Stopped at any write: the next look finishes, and nothing is there twice.
    for cut in range(1, 60):
        fresh()
        put(card/"snes/A.sfc"), put(card/"snes/B.sfc")
        put(card/"snes/gamelist.xml", ES % (game("./A.sfc") + game("./B.sfc")))
        put(card/"Collections/One.txt", "/Roms/snes/B.sfc\n")
        put(STATE/"favorites.txt", "mine\n")
        if not (child := os.fork()):
            left = [cut]
            def stop(event, args):
                if event in ("os.rename", "os.mkdir") or (event == "open" and isinstance(args[1], str) and set(args[1]) & set("wax+")
                                                          and "second-card" not in str(args[0])):
                    left[0] -= 1
                    if not left[0]:
                        os._exit(99)
            sys.stdout = open(os.devnull, "w")
            sys.addaudithook(stop)
            look()
            os._exit(0)
        code = os.waitstatus_to_exitcode(os.waitpid(child, 0)[1])
        assert favorites()[:1] == ["mine"], cut
        look()
        assert favorites() == ["mine", SNES + "snes/A.sfc", SNES + "snes/B.sfc"] and \
            collections() == {"One": [SNES + "snes/B.sfc"]}, (cut, favorites(), collections())
        if not code:
            break
    assert cut > 8 and not code, (cut, code)
print("ok")
