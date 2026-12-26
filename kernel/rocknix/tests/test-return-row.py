#!/usr/bin/env python3
"""The card's list changes while a game is open (launcher/bird-return-row.h): the real menu on a
computer, left with a game and started again. It comes back on that game, found by its file. A game
that is gone leaves the row where it was, in the same list. Pressing A then opens what a person
who went to that row by hand would open."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import runpy
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
if not shutil.which("clang") or sys.platform != "linux":
    print("SKIP: the film runner needs clang and Linux")
    sys.exit(77)
make_card = runpy.run_path(str(ROOT/"tools/look/demo.py"))["make_card"]
HOME, SEARCH, SYSTEMS, GAMES, FAVORITES, MEDIA, RECENT, COLLECTIONS, COLLECTION = 0, 1, 2, 3, 4, 6, 9, 10, 11
ROMS, SONGS = "storage/roms", "storage/media/LISTEN"
# From Home to a row, without the press that opens it.
WAYS = {
    "games": (GAMES, "900 a\n900 a\n400 d\n700 a\n400 d\n400 d\n"),
    "favorites": (FAVORITES, "900 a\n400 d\n400 d\n400 d\n600 a\n400 d\n400 d\n"),
    "collection": (COLLECTION, "900 a\n400 d\n400 d\n400 d\n400 d\n600 a\n400 a\n400 d\n"),
    "recent": (RECENT, "400 r\n400 r\n400 r\n400 r\n600 a\n400 d\n400 d\n"),
    "songs": (MEDIA, "400 r\n600 a\n400 a\n400 d\n400 d\n"),
    "search": (SEARCH, "600 m\n600 a\n600 a\n600 d\n600 d\n600 d\n600 d\n600 d\n"),
}


def menu(film, card, presses="", opens=True):
    """The view the menu came back to, and the file it asked for with the last press."""
    request = card/"run/bird/bird-launch-request"
    request.unlink(missing_ok=True)
    (card/"script").write_text("600 .\n" + presses + ("600 a\n" if opens else "") + "900 .\n")
    said = subprocess.run([film, card, card/"script"], check=True, timeout=60, stdout=subprocess.DEVNULL,
                          stderr=subprocess.PIPE).stderr.decode(errors="replace")
    back = re.search(r"^ui_resume_load .* view=(\d+) ", said, re.M)
    return int(back[1]) if back else HOME, request.read_text().split("\n")[3] if request.exists() else ""


def index(card):
    subprocess.run([sys.executable, "-B", ROOT/"bird-library-index.py", "--no-normalize", card/"storage/bird-data"],
                   check=True, stdout=subprocess.DEVNULL)


def left(tmp, film, name, way):
    """A card whose menu was left with the game at the end of the way."""
    card = tmp/name
    make_card(card/"storage")
    (card/"run/bird").mkdir(parents=True)
    (card/"run/bird/application-contract-ready").touch()
    game = menu(film, card, WAYS[way][1])[1]
    record = (card/"run/bird/bird-launcher-ui-resume").read_bytes()
    assert game and struct.unpack("<I", record[4:8])[0] == WAYS[way][0], (name, game, record[:16])
    return card, game


def more(card):
    """Files before all others, in every list, and a console before all others."""
    for folder, end in (("FC", "nes"), ("GB", "gb"), ("GBA", "gba"), ("MD", "md"), ("SNES", "sfc")):
        for number in range(3):
            (card/ROMS/folder/f"00 Aa {number}.{end}").write_bytes(b"\0" * 512)
    for folder in ("ATARI2600", "A5200", "3DO"):
        (card/ROMS/folder).mkdir(exist_ok=True)
        (card/ROMS/folder/"Aa.bin").write_bytes(b"\0" * 512)
    album = card/SONGS/"0 First"
    album.mkdir()
    (album/"0.mp3").write_bytes(b"\0" * 512)
    for folder in list((card/SONGS).iterdir()):
        if folder.is_dir():
            (folder/"00 First.mp3").write_bytes(b"\0" * 512)


def by_hand(film, card, presses):
    """The same row reached in a menu that remembers nothing."""
    other = card.with_name(card.name + "-by-hand")
    shutil.copytree(card, other, symlinks=True)
    for file in (other/"run/bird").glob("bird-launcher-*"):
        file.unlink()
    return menu(film, other, presses)[1]


def stays(tmp, film, way):
    """The list grew before every row."""
    card, game = left(tmp, film, f"more-{way}", way)
    more(card)
    index(card)
    assert way not in ("games", "songs") or by_hand(film, card, WAYS[way][1]) != game, "the rows didn't move"
    for _ in range(2): # the second time after a menu that was closed without a press
        back = menu(film, card, opens=False)
        assert back == (WAYS[way][0], ""), (way, back)
    back = menu(film, card)
    assert back == (WAYS[way][0], game), (way, game, back)


def goes(tmp, film, way, how):
    """The game itself is gone, has another name or lies in another folder."""
    card, game = left(tmp, film, f"{how}-{way}", way)
    file = card/game[1:]
    if how == "removed":
        file.unlink()
    elif how == "renamed":
        file.rename(file.with_name("Zz" + file.name))
    else:
        (file.parent/"Sub").mkdir()
        file.rename(file.parent/"Sub"/file.name)
    index(card)
    # The game heads Recent as soon as it is opened.
    presses = WAYS[way][1] if way != "recent" else WAYS[way][1][:-len("400 d\n400 d\n")]
    wanted = by_hand(film, card, presses)
    back = menu(film, card)
    assert wanted and back == (WAYS[way][0], wanted), (way, how, game, wanted, back)


def favorites_shift(tmp, film):
    """Favorites above it are gone: the row moves up with the game."""
    card, game = left(tmp, film, "shift", "favorites")
    favorites = (card/"storage/bird-data/Bird/state/favorites.txt").read_text().splitlines()
    for file in [line for line in favorites if line.startswith("/storage/roms/") and line != game][:-1]:
        (card/file[1:]).unlink()
    index(card)
    assert by_hand(film, card, WAYS["favorites"][1]) != game, "the row didn't move"
    back = menu(film, card)
    assert back == (FAVORITES, game), (game, back)


def list_gone(tmp, film):
    """Nothing is left of the console, or of the collection: the list above it."""
    card, game = left(tmp, film, "console", "games")
    for file in (card/game[1:]).parent.iterdir():
        file.unlink()
    index(card)
    back = menu(film, card, opens=False)
    assert back == (SYSTEMS, ""), back
    card, game = left(tmp, film, "one-game", "collection")
    for line in (card/"storage/bird-data/Bird/state/collections/Finished.txt").read_text().splitlines():
        (card/line[1:]).unlink(missing_ok=True)
    index(card)
    back = menu(film, card, opens=False)
    assert back == (COLLECTIONS, ""), back
    # An album's folder is gone. Its section is still there, but not which one: Home.
    card, song = left(tmp, film, "album", "songs")
    shutil.rmtree(card/song[1:].rsplit("/", 1)[0])
    index(card)
    back = menu(film, card, opens=False)
    assert back == (HOME, ""), back


def damaged(tmp, film):
    """A record without a line, with a cut one or with a senseless length leads Home, as always."""
    card, game = left(tmp, film, "damaged", "games")
    more(card)
    index(card)
    record = card/"run/bird/bird-launcher-ui-resume"
    whole = record.read_bytes()
    size = len(whole) - len(game)
    assert whole[size:].decode() == game and struct.unpack("<I", whole[size - 4:size])[0] == len(game)
    for broken in (whole[:size], whole[:-1], whole[:size - 4] + bytes(4) + whole[size:],
                   whole[:size - 4] + b"\xff\xff\0\0" + whole[size:]):
        record.write_bytes(broken)
        back = menu(film, card, opens=False)
        assert back == (HOME, ""), back
    record.write_bytes(whole)
    assert menu(film, card) == (GAMES, game)
    # The same list: nothing of this is looked at, and a menu that is left without a row writes no line.
    record.write_bytes(whole)
    menu(film, card, "300 b\n300 b\n300 b\n", False)
    assert record.read_bytes()[size - 4:size] == bytes(4)


def looks(tmp, films, look):
    """Another look's menu reads the same record."""
    card, game = left(tmp, films["plain"], f"look-{look}", "games")
    more(card)
    index(card)
    back = menu(films[look], card, "1500 .\n")
    assert back == (GAMES, game), (look, game, back)


LOOKS = sys.argv[1:] or ["waxbill", "xmbird", "magpie", "pipit"]


def build(tmp, look):
    film = tmp/f"film-{look}"
    subprocess.run(["clang", "-std=gnu11", "-O1", "-w", "-DFILM_PLAIN" if look == "plain" else f'-DBIRD_LOOK="{look}/look.h"',
                    "-o", film, ROOT/"tools/look/film.c"], check=True)
    return film


with tempfile.TemporaryDirectory() as name, ThreadPoolExecutor(4) as pool:
    tmp = Path(name)
    films = dict(zip(["plain", *LOOKS], pool.map(lambda look: build(tmp, look), ["plain", *LOOKS])))
    plain = films["plain"]
    runs = [pool.submit(stays, tmp, plain, way) for way in WAYS]
    runs += [pool.submit(goes, tmp, plain, way, "removed") for way in ("games", "favorites", "collection", "recent", "songs")]
    runs += [pool.submit(goes, tmp, plain, "games", how) for how in ("renamed", "moved")]
    runs += [pool.submit(job, tmp, plain) for job in (favorites_shift, list_gone, damaged)]
    runs += [pool.submit(looks, tmp, films, look) for look in LOOKS]
    failed = [error for run in runs if (error := run.exception())]
    for error in failed:
        print(f"FAILED: {error!r}")
    if failed:
        raise failed[0]
print(f"back on the same row after the list changed: PASS ({len(runs)} cases)")
