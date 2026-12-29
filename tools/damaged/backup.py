#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The Backup app and what every way to sync shares, with one damaged file on
birdOS's card, on the card in the second slot or among the app's own records.

  backup.py [COUNT] [--seed N] [--only TEXT]

Every other save has to be copied. No save on either card may be gone: each is
where it was, or among the older ones. A record that can't be read stays."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import zipfile

import damage

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("card_tests", ROOT/"kernel/rocknix/tests/test-sync-cards.py")
sys.path.insert(0, str(ROOT/"kernel/rocknix/tests"))
C = importlib.util.module_from_spec(spec)
spec.loader.exec_module(C)
sys.path.insert(0, str(ROOT/"apps/backup"))
import backup_app as app  # noqa: E402
import sync_people as people  # noqa: E402
import sync_screen as screen  # noqa: E402
import sync_spare as spare  # noqa: E402

C.T.ios.load_index = lambda: C.T.INDEX     # once is enough here
save, KEYS, ID = C.save, {"2": "2"*16, "guest": "9"*16}, "ab"*8
DATA, HOME, SD = "data", "data/home", "sd/0/birdOS"
GBA = DATA + "/Saves/mgba_p2/GBA/"
SAVES = {GBA + "One.gba/One.srm": SD + "/saves/GBA/One.srm", GBA + "Two.gba/Two.srm": SD + "/saves/GBA/Two.srm",
         DATA + "/Saves/gambatte_p2/GB/Drop.gb/Drop.srm": SD + "/saves/GB/Drop.srm",
         DATA + "/ROMS/NDS/Farm.dsv": SD + "/saves/NDS/Farm.dsv",
         DATA + "/Bird/players/2/Saves/mgba_p2/GBA/One.gba/One.srm": f"{SD}/players/{KEYS['2']}/saves/GBA/One.srm"}
OTHERS = [DATA + "/Saves/gambatte_p2/GB/Drop.gb/Drop.rtc", DATA + "/ROMS/PSP/PSP/SAVEDATA/ULUS10064DATA00/PARAM.SFO",
          DATA + "/ROMS/PSP/PSP/SAVEDATA/ULUS10064DATA00/DATA.BIN", DATA + "/ROMS/bios/dc/vmu_save_A1.bin",
          SD + "/saves/PSP/ULUS10064.zip", DATA + "/States/mgba_p2_s2/GBA/One.gba/One.state.auto",
          SD + "/states/mgba_p2_s2/GBA/One.gba/One.state.auto", DATA + "/Bird/library/inventory.tsv",
          f"{SD}/players/{KEYS['2']}/player.json"]
# Nothing may go over these when they can't be read. The run then ends, or goes on without them.
RECORDS = [HOME + "/sign-in.json", f"{HOME}/cards/{ID}/agreed.json", f"{HOME}/cards/{ID}/cores.json", SD + "/backup.json",
           SD + "/sums.json", DATA + "/Bird/players/names", DATA + "/Bird/players/2/key"]


def card(top):
    """Backed up once. Since then two saves were played on, a new one is there and one on the other card is newer."""
    def put(name, data, when=1.7e9):
        path = top/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        os.utime(path, (when, when))
    for folder in ("Saves", "States", "Bird/state", "run", "home", "Bird/players/guest"):
        (top/DATA/folder).mkdir(parents=True)
    (top/"sd/0").mkdir(parents=True)
    put(DATA + "/Bird/state/save-profile", b"bird-saves-v1\n")
    put(DATA + "/Bird/state/saves-p2", b"")
    for game in ("GBA/One.gba", "GBA/Two.gba", "GBA/New.gba", "GB/Drop.gb", "NDS/Farm.nds", "DREAMCAST/Sky.gdi"):
        put(f"{DATA}/ROMS/{game}", b"game")
    put(DATA + "/ROMS/PSP/Rally.iso", C.iso("ULUS-10064"))
    put(DATA + "/Bird/library/inventory.tsv", b"section\tcategory\tdisplay_name\trelative_path\tlauncher\tcore\n" + b"".join(
        b"PLAY\tX\tNAME\tROMS/%s\tRETROARCH\tx\n" % g for g in (b"GBA/One.gba", b"GBA/Two.gba", b"GBA/New.gba", b"GB/Drop.gb",
                                                               b"NDS/Farm.nds", b"PSP/Rally.iso", b"DREAMCAST/Sky.gdi")))
    put(DATA + "/Bird/players/names", b"1\tDANI\tplayer\n2\tSARA\tplayer\nguest\tGUEST\tguest\n5\tGONE\tremoved\n")
    for ident, key in KEYS.items():
        put(f"{DATA}/Bird/players/{ident}/key", key.encode() + b"\n")
    for n, name in enumerate(SAVES):
        put(name, save(n))
    put(OTHERS[0], b"clock")
    put(OTHERS[1], C.sfo(CATEGORY="MS", TITLE="Rally"))
    put(OTHERS[2], save(20, 3000))
    put(OTHERS[3], C.cards.with_save(C.cards.vmu_blank(), C.dci("SKYCITY_SYS", 3)))
    put(OTHERS[5], b"state one"), put(DATA + "/States/mgba_p2_s2/GBA/Two.gba/Two.state", b"state two")
    put(HOME + "/sign-in.json", json.dumps({"token": True, "after": True, "card": ID, "last": 1, "waiting": 0}).encode())
    put(SD + "/backup.json", json.dumps({"id": ID}).encode())
    put(f"{HOME}/cards/{ID}/cores.json", b'[["GBA","gpsp"]]')
    run(top)
    put(GBA + "One.gba/One.srm", save(30)), put(DATA + "/Bird/players/2/Saves/mgba_p2/GBA/One.gba/One.srm", save(31))
    put(GBA + "New.gba/New.srm", save(32)), put(SD + "/saves/GBA/Two.srm", save(33), 1.71e9)
    (top/DATA/"States/mgba_p2_s2/GBA/New.gba").mkdir(), put(DATA + "/States/mgba_p2_s2/GBA/New.gba/New.state", b"state new")


def run(top):
    """What the hook after a game does for all of them, without its words for an error."""
    screen.DATA, screen.RUN, screen.SHARED = top/DATA, top/DATA/"run", top/HOME/"shared"
    screen.ROUTES = (ROOT/"kernel/rocknix/stock-root/run-content.sh",)
    spare.alone, spare.partitions, spare.MOUNTS = lambda: None, lambda: ["sd"], top/"sd"
    spare.mount = spare.writable = lambda *_: True
    spare.unmount = lambda *_: True
    backup = app.Backup(None, top/HOME)
    if not backup.join():
        return None
    from sync_engine import Result
    backup.before(lambda *_: None)
    result = Result()
    for each in backup.cards():
        result.add(backup.sync_of(each).run(None))
    result.note = backup.after(lambda *_: None) or ""
    return result


def files(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file() and not p.is_symlink()}


def work(rng, count, only="", most=None):
    with tempfile.TemporaryDirectory(prefix="bird-damaged-", dir=damage.MEMORY) as temporary:
        good, top = Path(temporary, "good"), Path(temporary, "now")
        card(good)

        def tried(case, spoiled, name=None, data=None, around=None):
            if only and only not in case:
                return
            shutil.copytree(good, top, copy_function=shutil.copy2)
            spoiled()
            was, words = files(top), Path(temporary, "words")

            def job():
                with around() if around else damage.contextlib.nullcontext():
                    try:
                        result = run(top)
                        words.write_text("none" if result is None else "note" if result.note else "")
                    except OSError as error:
                        if data not in ("unread", "folder") or name not in RECORDS or not screen.explain(error).startswith("The card"):
                            raise
                        words.write_text("said")
                    except screen.Trouble as error:
                        assert data in ("unread", "folder") and "Nothing was changed" in str(error), str(error)
                        words.write_text("said")
            wrong = damage.run(job)
            now, said = files(top), not wrong and words.read_text()
            held = set(now.values())
            for file in now:
                if "/kept/" in file and file.endswith(".zip"):
                    with zipfile.ZipFile(top/file) as box:
                        held |= {box.read(part) for part in box.namelist()}
            for file, data_ in was.items():
                if any(part in file for part in ("/saves/", "Saves/", "Farm.dsv", "SAVEDATA", "vmu_save", "states/", "States/")) and \
                        "/kept/" not in file and data_ not in held and data_.strip(b"\0\xff") and not wrong and not file.endswith((
                            ".state.auto", ".state")):
                    wrong = f"{file}: what it held is nowhere"
            here = data == "folder" or data == "unread"
            if not wrong and here and name in RECORDS + list(SAVES) + OTHERS and data == "unread" and now.get(name) != was[name] and \
                    not name.endswith(("inventory.tsv", "player.json")):
                wrong = f"{name}: can't be read, and was written over"
            # The others were copied, unless this one speaks for all of them and could not be read.
            if not wrong and said not in ("said", "none"):
                known = dict(SAVES) | {GBA + "New.gba/New.srm": SD + "/saves/GBA/New.srm"}
                for mine, theirs in known.items():
                    alike = now.get(mine) == now.get(theirs)
                    asked = "Two" in mine or name in RECORDS or name in (mine, theirs) or "names" in str(name)
                    if not alike and not asked:
                        wrong = f"{mine}: not copied"
                if now.get(DATA + "/States/mgba_p2_s2/GBA/New.gba/New.state") != now.get(SD + "/states/mgba_p2_s2/GBA/New.gba/New.state"):
                    wrong = wrong or "a new save state was not copied"
            if not wrong and isinstance(data, bytes) and name in RECORDS and name.endswith((".json", "key")) and now.get(name) != data:
                try:
                    fine = isinstance(json.loads(data), (dict, list)) and name.endswith(".json")
                except (ValueError, RecursionError):
                    fine = False
                if not fine and data and now.get(name + ".damaged") != data:
                    wrong = f"{name}: replaced, and the damaged one is gone"
            shutil.rmtree(top)
            if Path(temporary, "escape").exists():
                wrong = wrong or "written outside the app's folder"
                shutil.rmtree(Path(temporary, "escape"))
            yield case, wrong
        yield from tried("nothing wrong", lambda: None)
        for name in (*SAVES, *SAVES.values(), *OTHERS, *RECORDS):
            for what, spoiled in damage.spoil((good/name).read_bytes(), rng, count, most):
                if name.endswith("inventory.tsv") and what[-1:].isdigit() and b"\0" not in spoiled and \
                        all(line.count(b"\t") == 5 for line in spoiled.split(b"\n")[:-1]) and spoiled.endswith(b"\n"):
                    continue        # a well-formed list of other games
                yield from tried(f"{name}: {what}", lambda: damage.place(top/name, spoiled), name, spoiled)
            yield from tried(f"{name}: a folder", lambda: damage.place(top/name, "folder"), name, "folder")
            yield from tried(f"{name}: can't be read", lambda: None, name, "unread", around=lambda: damage.broken(top/name))
        for ident in ("../../../../escape", str(Path(temporary, "escape")), "x"*300, "a/b", "", 7, None, ["x"], "AB"*8):
            yield from tried(f"the other card calls itself {str(ident).replace(temporary, '')[:20]!r}", lambda: damage.place(
                top/(SD + "/backup.json"), json.dumps({"id": ident}).encode()), SD + "/backup.json")


if __name__ == "__main__":
    sys.exit(damage.main(work, __doc__))
