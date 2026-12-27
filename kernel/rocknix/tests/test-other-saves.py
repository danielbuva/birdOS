#!/usr/bin/env python3
"""Saves another system left on a second card (docs/SECOND_CARD.md): which game gets which, with
the real bird-scope and library index, and what a cut, a full card or a second look does."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile
sys.path.insert(0, str(Path(__file__).resolve().parent))
from systemd_fixture import systemd_flags

ROOT = Path(__file__).resolve().parents[3]
CC, CFLAGS, LIBS = systemd_flags()
FOOTER = b"|-DESMUME SAVE-|"
KB = 1024


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    sys.modules[name] = made = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(made)
    return made


def full(size, text=b"progress"):
    return (text + b"\x01" * size)[:size]


def put(path, data=b"a game"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def mega_drive(memory=b"RA\xf8\x20"):
    return b"\0" * 0x100 + b"SEGA MEGA DRIVE ".ljust(0xB0) + memory + b"\0" * 80


INDEX = module("bird_library_index", ROOT/"bird-library-index.py")
INDEX.OTHER_SAVES = ROOT/"kernel/rocknix/provision/other_saves.py"
sys.path.insert(0, str(INDEX.OTHER_SAVES.parent))
import other_saves

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp).resolve()
    run, data, card = tmp/"run", tmp/"data", tmp/"card"
    roms, client = data/"ROMS", tmp/"bird-scope"
    script = ROOT/"tools/system/content-tuples.sh", ROOT/"kernel/rocknix/stock-root/run-content.sh"
    for name, more in (("content-tuples.h", ()), ("content-others.h", ("others",))):
        (tmp/name).write_text(subprocess.run(["bash", *script, *more], check=True, capture_output=True, text=True).stdout)
    subprocess.run([CC, *CFLAGS, "-O1", "-g", "-Wall", "-Wextra", "-Werror", "-Wno-format-truncation",
                    "-fsanitize=address,undefined", "-fno-sanitize-recover=all", f'-DBIRD_RUN="{run}"', f'-DDATA="{data}"',
                    f'-DROMS="{roms}/"', '-DPART_SCREEN="/bin/false"', '-DASK="/bin/false"', f"-I{tmp}", "-o", client,
                    f'-DDS_PROFILE="{tmp}/drastic"', f'-DDS_PLAYERS="{tmp}/players/"', ROOT/"tools/system/bird-scope.c", *LIBS],
                   check=True)
    other_saves.PULLED = 0
    other_saves.ROUTES = script[1]
    make = other_saves.Finder.__init__
    make.__defaults__ = (run, roms, script[1], client)
    INDEX.DEVICE_DATA, INDEX.SECOND_CARD = data, run/"second-card.json"
    INDEX.tell_menu.__defaults__ = (run/"menu-notice", *INDEX.tell_menu.__defaults__[1:])
    INDEX.DEVICE_ROMS = roms
    INDEX.show_as = lambda *_: None

    def fresh():
        for path in (run, data, card, tmp/"drastic"):
            shutil.rmtree(path, ignore_errors=True)
        put(data/"Bird/state/save-profile", b"bird-saves-v1\n")
        put(data/"Bird/library/keep-patches", b"")
        for path in (run, data/"Saves", data/"States", roms/"NDS", card):
            path.mkdir(parents=True, exist_ok=True)

    def attach():
        """What bird-second-card.py does, with links for its views."""
        roots = []
        for top in roms.glob("*/.sd2"):
            shutil.rmtree(top)
        for f in INDEX.find_libraries(card):
            if f.root == "ROMS":
                view = roms/f.directory/".sd2"/f.label
                view.parent.mkdir(parents=True, exist_ok=True)
                view.symlink_to(f.path)
            roots.append([f.root, f.directory, f.label, str(f.path), f.extensions])
        (run/"second-card.json").write_text(json.dumps({"id": "one", "readable": True, "tops": [str(card)], "roots": roots}))

    def look(quiet=False):
        attach()
        before = {p: p.read_bytes() for p in card.rglob("*") if p.is_file()}
        (run/"menu-notice").unlink(missing_ok=True)
        assert INDEX.main([str(data)]) == 0
        assert before == {p: p.read_bytes() for p in card.rglob("*") if p.is_file()}, "the old card was written"
        notice = run/"menu-notice"
        text = notice.read_text() if notice.exists() else ""
        assert not quiet or not text, text
        return text

    def saves():
        return {p.relative_to(data).as_posix(): p.read_bytes() for top in ("Saves", "ROMS/NDS")
                for p in (data/top).rglob("*") if p.is_file() and "/." not in "/" + p.relative_to(data).as_posix()}

    def said():
        return (data/"Bird/library/other-saves.txt").read_text()

    # ---- each system, as it leaves its card ----
    fresh()             # muOS: by emulator
    for rom in ("ROMS/GB/Tetris.gb", "ROMS/GBC/Crystal.gbc", "ROMS/GBA/RPG/Golden Sun.gba", "ROMS/GBA/Wars.gba", "ROMS/NDS/Mario.nds",
                "ROMS/GB/Same.gb", "ROMS/GBC/Same.gbc", "ROMS/PS/Disc.cue", "ROMS/MS/Sonic.sms"):
        put(card/rom, rom.encode())
    store = card/"MUOS/save/file"
    put(store/"Gambatte/Tetris.srm", full(8*KB))
    put(store/"Gambatte/Crystal.srm", full(32*KB)), put(store/"Gambatte/Crystal.rtc", b"clock")
    put(store/"Gambatte/Same.srm", full(8*KB))                          # which of the two?
    put(store/"mGBA/Golden Sun.srm", full(64*KB))
    put(store/"gpSP/Wars.srm", full(128*KB))                            # another emulator, the same memory
    put(card/"ROMS/GBA/Two.gba")
    put(store/"gpSP/Two.srm", full(128*KB)), put(store/"mGBA/Two.srm", full(128*KB, b"ours"))
    put(store/"PCSX-ReARMed/Disc.srm", b"MC" + full(128*KB - 2))
    put(store/"Genesis Plus GX/Sonic.srm", full(700))                   # cut off at its end: not ours
    put(store/"mGBA/Nothing.srm", full(32*KB))
    put(card/"MUOS/save/drastic-legacy/backup/Mario.dsv", full(9*KB) + FOOTER)
    notice = look()
    assert notice == "notice 6000 saves-copied MUOS\n", notice
    assert set(saves()) == {
        "Saves/gambatte_p2/GB/Tetris.gb/Tetris.srm", "Saves/gambatte_p2/GBC/Crystal.gbc/Crystal.srm",
        "Saves/gambatte_p2/GBC/Crystal.gbc/Crystal.rtc", "Saves/mgba_p2/GBA/RPG/Golden Sun.gba/Golden Sun.srm",
        "Saves/mgba_p2/GBA/Wars.gba/Wars.srm", "Saves/mgba_p2/GBA/Two.gba/Two.srm", "Saves/pcsx_rearmed_p2/PS/Disc.cue/Disc.srm", "ROMS/NDS/Mario.dsv"}, saves().keys()
    assert saves()["Saves/mgba_p2/GBA/Two.gba/Two.srm"].startswith(b"ours") and "gpSP/Two.srm  (two different" in said()
    assert "Same.srm  (more than one game has this name)" in said() and "Sonic.srm  (written by genesisplusgx" in said()
    assert "Nothing.srm  (no game" in said() and "copied    MUOS/save/file/Gambatte/Tetris.srm -> " in said()
    # The game starts under its own name, with no copy for anybody else.
    title = subprocess.run([client, "owner", roms/"GB/.sd2/gb/Tetris.gb"], capture_output=True, text=True, check=True).stdout
    assert title.split("\n")[0] == "GB/Tetris.gb" and not list(data.rglob("*@*"))
    # Nothing on the card is new: nothing is done and nothing said, also after a save was deleted here.
    (data/"Saves/gambatte_p2/GB/Tetris.gb/Tetris.srm").unlink()
    before = saves()
    real, other_saves.Finder.plan = other_saves.Finder.plan, lambda *_: 1/0
    look(quiet=True)
    other_saves.Finder.plan = real
    # The old system was played on. No save here is replaced, and the deleted one stays deleted.
    put(store/"Gambatte/Crystal.srm", full(32*KB, b"further")), put(store/"Gambatte/Tetris.srm", full(8*KB, b"further"))
    look(quiet=True)
    assert saves() == before and "deleted here since" in said()

    fresh()             # Knulli: by console, with its settings or without them
    for rom in ("roms/snes/Zelda.sfc", "roms/snes/Hacks/Zelda.sfc", "roms/nes/Mario.nes", "roms/n64/Kart.z64", "roms/mastersystem/Alex.sms",
                "roms/pcengine/Rondo.pce", "roms/lynx/Chips.lnx"):
        put(card/rom, rom.encode())
    put(card/"roms/megadrive/Sonic.md", mega_drive()), put(card/"roms/megadrive/Chip.md", mega_drive(b"RA\xe8\x40"))
    with zipfile.ZipFile(card/"roms/megadrive/Phantasy.zip", "w") as archive:
        archive.writestr("Phantasy.md", mega_drive())
    put(card/"saves/snes/Hacks/Zelda.srm", full(8*KB))                  # in the folder of the second one
    put(card/"saves/nes/Mario.srm", full(8*KB)), put(card/"saves/n64/Kart.srm", full(290*KB))
    put(card/"saves/mastersystem/Alex.srm", full(8*KB)), put(card/"saves/pcengine/Rondo.srm", b"HUBM" + full(2*KB - 4))
    put(card/"saves/megadrive/Sonic.srm", full(511)), put(card/"saves/megadrive/Chip.srm", full(512))
    put(card/"saves/megadrive/Phantasy.srm", full(8*KB))
    put(card/"saves/lynx/Chips.srm", full(100))
    put(card/"system/batocera.conf", b"lynx.core=handy\n")
    assert look() == "notice 6000 saves-copied KNULLI\n"
    assert {k.split("/", 2)[2] for k in saves()} == {
        "SNES/Hacks/Zelda.sfc/Zelda.srm", "FC/Mario.nes/Mario.srm", "N64/Kart.z64/Kart.srm", "MS/Alex.sms/Alex.srm",
        "PCE/Rondo.pce/Rondo.srm", "MD/Sonic.md/Sonic.srm", "MD/Phantasy.zip/Phantasy.srm", "LYNX/Chips.lnx/Chips.srm"}, saves().keys()
    assert "Chip.srm  (not sure which emulator wrote it)" in said()

    # Its settings call a console as its folder is called there, and a game's own setting goes first.
    for beside in (False, True):
        fresh()
        chip = mega_drive(b"RA\xe8\x40")
        for folder in ("megadrive", "genesis"):
            for name in ("Chip", "Other"):
                put(card/f"roms/{folder}/{folder} {name}.md", chip)
                put(card/(f"roms/{folder}" if beside else f"saves/{folder}")/f"{folder} {name}.srm", full(512))
        put(card/"system/batocera.conf", b'megadrive.core=genesisplusgx\nmegadrive["megadrive Chip.md"].core=picodrive\n')
        look()
        assert {k.split("/", 2)[2] for k in saves()} == {"MD/megadrive Other.md/megadrive Other.srm"}, (beside, saves().keys(), said())
        assert "megadrive Chip.srm  (written by picodrive" in said() and "genesis Other.srm  (not sure" in said()

    fresh()             # ROCKNIX and ArkOS: beside the game
    put(card/"gba/Metroid.gba"), put(card/"gba/Metroid.srm", full(32*KB))
    put(card/"psx/Final.cue"), put(card/"psx/Final.chd"), put(card/"psx/Final.srm", b"MC" + full(128*KB - 2))
    put(card/"nds/Pair.nds"), put(card/"nds/backup/Pair.dsv", full(9*KB) + FOOTER)
    put(card/"nds/Raw.nds"), put(card/"nds/Raw.dsv", full(9*KB))
    put(card/"gb/Blank.gb"), put(card/"gb/Blank.srm", b"\xff" * 8*KB)
    put(card/"gb/Clock.gb"), put(card/"gb/Clock.srm", full(32*KB + 48))
    assert look() == "notice 6000 saves-copied CARD 2\n"
    assert set(saves()) == {
        "Saves/mgba_p2/GBA/Metroid.gba/Metroid.srm", "ROMS/NDS/Pair.dsv",
        "Saves/pcsx_rearmed_p2/PS/Final.cue/Final.srm", "Saves/pcsx_rearmed_p2/PS/Final.chd/Final.srm"}, saves().keys()

    fresh()             # MinUI: the game's whole name
    put(card/"Roms/Game Boy Advance (GBA)/Fusion.gba"), put(card/"Saves/GBA/Fusion.gba.sav", full(128*KB))
    (card/".system").mkdir()
    assert look() == "notice 6000 saves-copied MINUI\n"
    assert set(saves()) == {"Saves/mgba_p2/GBA/Fusion.gba/Fusion.srm"}, saves().keys()

    # ---- whose name is it, and is there anything here already? ----
    fresh()
    put(roms/"SNES/Zelda.sfc", b"another game"), put(roms/"SNES/Both.sfc", b"one game"), put(roms/"NDS/Pair.nds", b"another")
    for name, text in (("Zelda", b"a game"), ("Both", b"one game"), ("Saved", b"a"), ("State", b"b"), ("Other", b"c"),
                       ("Old", b"d"), ("Blank", b"e"), ("Two", b"f")):
        put(card/f"snes/{name}.sfc", text), put(card/f"snes/{name}.srm", full(8*KB))
    put(card/"nds/Pair.nds", b"a game"), put(card/"nds/Pair.dsv", full(9*KB) + FOOTER)
    put(card/"nds/Slot.nds", b"a game"), put(card/"nds/Slot.dsv", full(9*KB) + FOOTER)
    put(roms/"savestates/nds/Slot_3.dss", b"slot")
    put(card/"saves/snes/Two.srm", full(8*KB, b"different"))
    put(data/"Saves/snes9x_p2/SNES/Saved.sfc/Saved.srm", b"mine")
    put(data/"States/snes9x_p2_s1/SNES/State.sfc/State.state.auto", b"mine")
    put(data/"Saves/snes9x2010_p2/SNES/Other.sfc/Other.srm", b"mine")
    put(data/"Saves/SNES/Old.sfc/Old.srm", b"mine")
    # Opened before without saving: the name is the game's by then.
    attach()
    subprocess.run([client, "owner", roms/"SNES/.sd2/snes/Blank.sfc"], check=True, capture_output=True)
    put(data/"Saves/snes9x_p2/SNES/Blank.sfc/Blank.srm", b"\0" * 8*KB)
    before = saves()
    look()
    now = saves()
    assert {k for k in now if now[k] != before.get(k)} == {
        "Saves/snes9x_p2/SNES/Both.sfc/Both.srm", "Saves/snes9x_p2/SNES/Blank.sfc/Blank.srm"}, (now.keys(), said())
    assert before.keys() <= now.keys()
    assert not (data/"Saves/.games/SNES/Both.sfc").exists()             # the first card's game pays nothing for it
    assert "Zelda.srm  (no game on the card that it surely" in said() and "two different saves of one game" in said()

    # The last game's state reaches the card while a copy waits for it.
    fresh()
    put(card/"gba/Metroid.gba"), put(card/"gba/Metroid.srm", full(32*KB))
    put(card/"nds/Pair.nds"), put(card/"nds/Pair.dsv", full(9*KB) + FOOTER)
    still = other_saves.ios.saves_still
    def late(run):
        put(data/"States/mgba_p2_s1/GBA/Metroid.gba/Metroid.state.auto", b"mine")
        put(roms/"savestates/nds/Pair_1.dss", b"mine")
        return still(run)
    other_saves.ios.saves_still = late
    look(quiet=True)
    other_saves.ios.saves_still = still
    assert not saves(), saves().keys()

    # One that can't be read stays there, and the others go on. This card is done with, too.
    class Bad(type(Path())):
        """Fails from the n-th time on that it is opened."""
        def open(self, *args, **more):
            if self.name in bad and str(self).startswith(str(card)):
                bad[self.name] -= 1
                if bad[self.name] < 0:
                    raise OSError(5, "Input/output error", str(self))
            return super().open(*args, **more)
    for fail in range(8):
        fresh()
        put(card/"system/batocera.conf", b"x.core=y\n")
        for name in "ABC":
            put(card/f"roms/gba/{name}.gba"), put(card/f"saves/gba/{name}.srm", full(32*KB))
            put(card/f"roms/nds/{name}.nds"), put(card/f"saves/nds/{name}.dsv", full(9*KB) + FOOTER)
        bad = {"B.srm": fail, "B.dsv": fail}
        real, other_saves.Path, other_saves.ios.Path = other_saves.Path, Bad, Bad
        look()
        other_saves.Path = other_saves.ios.Path = real
        want = {f"Saves/mgba_p2/GBA/{n}.gba/{n}.srm" for n in "AC"} | {f"ROMS/NDS/{n}.dsv" for n in "AC"}
        got = set(saves())
        assert want <= got and len(json.loads((data/"Bird/state/other-saves.json").read_text())["cards"]) == 1, (fail, got, said())
        assert bad["B.srm"] >= 0 or "B.srm  (can't be read)" in said(), (fail, said())
        assert bad["B.dsv"] >= 0 or "B.dsv  (can't be read)" in said(), (fail, said())
    assert bad["B.srm"] >= 0 and len(got) == 6, (bad, got)

    # ---- somebody else plays, a game runs, the card is full or strange ----
    fresh()
    put(card/"gba/Metroid.gba"), put(card/"gba/Metroid.srm", full(32*KB))
    exists = INDEX.os.path.lexists
    INDEX.os.path.lexists = lambda path: str(path) == "/run/bird/player" or exists(path)
    look(quiet=True)
    assert not saves() and not (data/"Bird/state/other-saves.json").exists()
    INDEX.os.path.lexists = exists
    usage = other_saves.shutil.disk_usage
    other_saves.shutil.disk_usage = lambda path: usage(path)._replace(free=1000)
    look(quiet=True)
    assert not saves() and INDEX.read_catalog_summary(data/"Bird/state/library.catalog")[2] == 1
    other_saves.shutil.disk_usage = usage
    walk, other_saves.ios.walk = other_saves.ios.walk, lambda top: 1/0
    look(quiet=True)
    assert not saves()
    other_saves.ios.walk = walk
    look()                                                              # each time it was tried again
    assert len(saves()) == 1

    # Cut at any write of it, then started again.
    for cut in range(1, 60):
        fresh()
        put(card/"gba/Metroid.gba"), put(card/"gba/Metroid.srm", full(32*KB))
        put(card/"gb/Tetris.gb"), put(card/"gb/Tetris.srm", full(8*KB)), put(card/"gb/Tetris.rtc", b"clock")
        put(card/"system/batocera.conf", b"gb.core=gambatte\n")
        attach()
        if not (child := os.fork()):
            left = [cut]
            def stop(event, args):
                writes = event in ("os.rename", "os.mkdir", "subprocess.Popen") or (event == "open" and isinstance(args[1], str)
                                                                                    and set(args[1]) & set("wax+"))
                if writes:
                    left[0] -= 1
                    if not left[0]:
                        os._exit(99)
            sys.stdout = open(os.devnull, "w")
            sys.addaudithook(stop)
            INDEX.main([str(data)])
            os._exit(0)
        code = os.waitstatus_to_exitcode(os.waitpid(child, 0)[1])
        for name, value in saves().items():
            assert value in (full(32*KB), full(8*KB), b"clock"), (cut, name)
        look()
        assert set(saves()) == {"Saves/mgba_p2/GBA/Metroid.gba/Metroid.srm", "Saves/gambatte_p2/GB/Tetris.gb/Tetris.srm",
                                "Saves/gambatte_p2/GB/Tetris.gb/Tetris.rtc"}, (cut, saves().keys(), said())
        assert len(json.loads((data/"Bird/state/other-saves.json").read_text())["taken"]) == 3, cut
        if not code:
            break
    assert cut > 15 and not code, (cut, code)

    # Pulled out partway, at once or while the last ones are looked at: back in, the rest arrives.
    one = other_saves.ios.apply_one
    for how in ("folder", "facts", "another"):
        for kind in ("gba", "megadrive"):
            fresh()
            for n in range(3):
                put(card/f"{kind}/Game {n}.{'gba' if kind == 'gba' else 'md'}", mega_drive())
                put(card/f"{kind}/Game {n}.srm", full(32*KB))
            def pulled(*args):
                done = one(*args)
                facts = json.loads((run/"second-card.json").read_text())
                if how == "facts":
                    (run/"second-card.json").unlink()
                elif how == "another":
                    (run/"second-card.json").write_text(json.dumps({**facts, "id": "two"}))
                card.rename(tmp/"pulled")
                return done
            other_saves.ios.apply_one = pulled
            attach()
            assert INDEX.main([str(data)]) == 0
            other_saves.ios.apply_one = one
            assert len(saves()) == 1 and not json.loads((data/"Bird/state/other-saves.json").read_text())["cards"], (how, said())
            (tmp/"pulled").rename(card)
            look()
            assert len(saves()) == 3, (how, kind, saves().keys(), said())

    # The same when a game on both cards can't be read while they are compared: the kernel says it a moment later.
    whole, clock = INDEX.fingerprint, other_saves.time
    def broken(path, *_, **__):
        raise OSError(5, "Input/output error")
    for out in (False, True):
        fresh()
        put(roms/"GBA/A.gba"), put(card/"gba/A.gba"), put(card/"gba/A.srm", full(32*KB))
        waited = []
        def wait(seconds):
            waited.append(seconds)
            assert (data/"Bird/state/library.catalog").is_file(), "the list waited"
            if out:
                card.rename(tmp/"pulled")
        other_saves.time = type("Time", (), {"sleep": staticmethod(wait), "monotonic": staticmethod(clock.monotonic)})
        INDEX.fingerprint = broken
        attach()
        assert INDEX.main([str(data)]) == 0
        cards = json.loads((data/"Bird/state/other-saves.json").read_text())["cards"]
        assert len(waited) == 1 and not saves() and bool(cards) is not out, (out, said())
        if out:
            (tmp/"pulled").rename(card)
            INDEX.fingerprint = whole
        look()                                  # still in and still broken: not looked through again
        assert len(waited) == 1 and len(saves()) == out, (out, said())
        INDEX.fingerprint = whole
    other_saves.time = clock

    # What the kernel says of a card that was pulled: its folders are still there.
    blocks, seq = tmp/"blocks", tmp/"blocks/mmcblk1/diskseq"
    number = os.stat(card).st_dev
    put(blocks/"mmcblk1/mmcblk1p1/partition", b"1"), put(seq, b"7\n")
    (blocks/f"{os.major(number)}:{os.minor(number)}").symlink_to("mmcblk1/mmcblk1p1")
    INDEX.BLOCKS, facts = blocks, {"id": "one", "seq": "7", "tops": [str(card)]}
    (run/"second-card.json").write_text(json.dumps(facts))
    assert INDEX.card_there(facts) and not INDEX.card_there({**facts, "seq": "6"})
    seq.write_text("8\n")
    assert not INDEX.card_there(facts)          # another one in the same slot
    shutil.rmtree(blocks/"mmcblk1")
    assert not INDEX.card_there(facts)

    # The clock follows also when the list's two seconds end between the two, but not once the game went on here.
    for change in (None, "save", "state"):
        fresh()
        put(card/"gb/Tetris.gb"), put(card/"gb/Tetris.srm", full(8*KB)), put(card/"gb/Tetris.rtc", b"clock")
        put(card/"system/batocera.conf", b"gb.core=gambatte\n")
        attach()
        finder = other_saves.Finder(INDEX, data, json.loads((run/"second-card.json").read_text()))
        finder.look({})
        finder.plan([("GB", ".sd2/gb/Tetris.gb", card/"gb/Tetris.gb", "Tetris.gb")])
        now = other_saves.time.monotonic
        other_saves.time.monotonic = lambda: 9 if saves() else 0
        assert not finder.copy(lambda: None, 5) and len(saves()) == 1
        other_saves.time.monotonic = now
        if change == "save":
            put(data/"Saves/gambatte_p2/GB/Tetris.gb/Tetris.srm", full(8*KB, b"played"))
        elif change:
            put(data/"States/gambatte_p2_s1/GB/Tetris.gb/Tetris.state.auto", b"played")
        assert finder.copy(lambda: None) and finder.copied == 1
        assert ("Saves/gambatte_p2/GB/Tetris.gb/Tetris.rtc" in saves()) == (change is None), change

    # Many saves don't hold up the menu's list: what is left follows it.
    fresh()
    for n in range(5):
        put(card/f"gba/Game {n}.gba", b"%d" % n), put(card/f"gba/Game {n}.srm", full(32*KB))
    clock, copies, seen = other_saves.time.monotonic, [], []
    one = other_saves.ios.apply_one
    def slow(*args):
        seen.append((data/"Bird/state/library.catalog").exists())
        copies.append(1)
        return one(*args)
    other_saves.ios.apply_one = slow
    take = INDEX.take_saves
    INDEX.take_saves = lambda finder, second, gate, until=None: take(finder, second, gate, until and until - 2)
    look()
    assert len(saves()) == 5 and seen == [True] * 5, (seen, said())
    INDEX.take_saves, other_saves.ios.apply_one = take, one
    # And none of them is opened before that.
    fresh()
    for n in range(5):
        put(card/f"roms/gba/Game {n}.gba"), put(card/f"saves/gba/Game {n}.srm", full(32*KB))
        put(card/f"roms/nds/Game {n}.nds"), put(card/f"saves/nds/Game {n}.dsv", full(9*KB) + FOOTER)
    attach()
    bad = {f"Game {n}.{end}": 99 for n in range(5) for end in ("srm", "dsv")}
    real, other_saves.Path, other_saves.ios.Path = other_saves.Path, Bad, Bad
    facts = json.loads((run/"second-card.json").read_text())
    finder = other_saves.Finder(INDEX, data, facts)
    finder.look({})
    finder.plan([(d, f".sd2/{d.lower()}/Game {n}.{e}", card/f"roms/{d.lower()}/Game {n}.{e}", f"Game {n}.{e}")
                 for d, e in (("GBA", "gba"), ("NDS", "nds")) for n in range(5)])
    assert len(finder.todo) == 10 and not finder.copy(lambda: None, clock()) and set(bad.values()) == {99}, bad
    assert finder.copy(lambda: None) and finder.copied == 10 and max(bad.values()) < 99
    other_saves.Path = other_saves.ios.Path = real
print("ok")
