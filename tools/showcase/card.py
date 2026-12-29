#!/usr/bin/env python3
"""The card of the themes video: a library of real games (games.tsv, the files are
empty), public domain books, music and films, a life of play, and the themes added.

usage: card.py STORAGE ART [THEME ...]     ART is the folder art.py filled"""
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXT = {"GB": "gb", "GBC": "gbc", "GBA": "gba", "FC": "nes", "SNES": "sfc", "N64": "z64", "NDS": "nds", "MD": "md",
       "GG": "gg", "PS": "chd", "PSP": "cso", "DREAMCAST": "chd", "FBNEO": "zip"}


def tracks(*names):
    return [f"{n:02} {name}.mp3" for n, name in enumerate(names, 1)]


# Names only. Every work named here is in the public domain or freely licensed.
MEDIA = {
    "LISTEN/The Four Seasons - Vivaldi": tracks(
        "Spring, Allegro", "Spring, Largo", "Spring, Danza pastorale", "Summer, Presto", "Autumn, Allegro",
        "Winter, Allegro non molto", "Winter, Largo"),
    "LISTEN/Nocturnes - Chopin": tracks(
        "Nocturne in B-flat Minor", "Nocturne in E-flat Major", "Nocturne in F-sharp Major", "Nocturne in D-flat Major",
        "Nocturne in E Minor"),
    "LISTEN/The Planets - Holst": tracks("Mars", "Venus", "Mercury", "Jupiter", "Saturn", "Uranus", "Neptune"),
    "LISTEN/Quiet Piano": [
        "Beethoven - Moonlight Sonata.mp3", "Debussy - Clair de Lune.mp3", "J. S. Bach - Prelude in C Major.mp3",
        "Liszt - Liebestraum No. 3.mp3", "Satie - Gymnopedie No. 1.mp3"],
    "READ/Sci-fi": ["Frankenstein.epub", "Journey to the Center of the Earth.epub", "The Time Machine.epub",
                    "The War of the Worlds.epub", "Twenty Thousand Leagues Under the Seas.epub"],
    "READ/To read": ["Alice's Adventures in Wonderland.epub", "Dracula.epub", "Pride and Prejudice.epub",
                     "The Adventures of Sherlock Holmes.epub"],
    "READ/Comics": ["Little Nemo in Slumberland.cbz", "Krazy Kat.cbz", "Pepper and Carrot.cbz"],
    "WATCH/Films": ["A Trip to the Moon (1902).mp4", "Metropolis (1927).mp4", "Nosferatu (1922).mp4",
                    "The General (1926).mp4"],
    "WATCH/Shorts": ["Big Buck Bunny.mp4", "Sintel.mp4", "Tears of Steel.mp4"],
}


def rom(folder, name):
    return f"roms/{folder}/{name}.{EXT[folder]}"


# Oldest first, as the card keeps them.
RECENT = [rom("MD", "Comix Zone"), rom("GB", "The Legend of Zelda - Link's Awakening"), "media/READ/To read/Dracula.epub",
          rom("PS", "Castlevania - Symphony of the Night"), "media/LISTEN/The Planets - Holst/04 Jupiter.mp3",
          rom("N64", "The Legend of Zelda - Ocarina of Time"), rom("GBA", "Metroid Fusion"), rom("SNES", "Chrono Trigger"),
          rom("SNES", "Super Mario World"), rom("GBA", "Golden Sun")]
FAVORITES = [rom("GBA", "Golden Sun"), rom("SNES", "Super Metroid"), rom("PS", "Final Fantasy VII"),
             rom("N64", "Super Mario 64"), rom("MD", "Sonic the Hedgehog 2"), rom("GB", "Kirby's Dream Land"),
             "media/LISTEN/Quiet Piano/Debussy - Clair de Lune.mp3"]
COLLECTIONS = {
    "Finished": [rom("GB", "Tetris"), rom("GB", "Kirby's Dream Land"), rom("SNES", "Super Metroid")],
    "On the train": [rom("GB", "Super Mario Land 2 - 6 Golden Coins"), rom("GBA", "Advance Wars"), rom("PSP", "LocoRoco")],
    "With friends": [rom("N64", "Mario Kart 64"), rom("SNES", "Super Mario Kart"), rom("FBNEO", "Puzzle Bobble")],
}


def games():
    rows = [line.split("\t") for line in (HERE / "games.tsv").read_text().splitlines()
            if line and not line.startswith("#")]
    return {row[0]: row[1:] for row in rows}


def games_and_media(card):
    state = card / "bird-data/Bird/state"
    state.mkdir(parents=True)
    for folder, names in games().items():
        (card / "roms" / folder).mkdir(parents=True)
        for name in names:
            (card / rom(folder, name)).write_bytes(b"\0" * 512)
    for folder, names in MEDIA.items():
        (card / "media" / folder).mkdir(parents=True)
        for name in names:
            (card / "media" / folder / name).write_bytes(b"\0")
    for name, target in (("ROMS", "../roms"), ("MEDIA", "../media")):
        (card / "bird-data" / name).symlink_to(target)
    subprocess.run([sys.executable, "-B", ROOT / "bird-library-index.py", "--no-normalize", card / "bird-data"],
                   check=True, stdout=subprocess.DEVNULL)
    for path in RECENT + FAVORITES + [p for c in COLLECTIONS.values() for p in c]:
        assert (card / path).exists(), path


def pigeonholes_art(*args):
    """The look's generator. The card's art file and the programs' header have to come from the same code."""
    subprocess.run([sys.executable, "-B", ROOT / "tools/pigeonholes/generate-assets.py", *args], check=True,
                   stdout=subprocess.DEVNULL)


def theme_rows(themes):
    """Bird/apps/installed.tsv, as the store writes it (bird-store.h): the scraper and the themes."""
    lines = ["bird-apps 1", "app\tscraper\t1\t1.0\t1\tSCRAPER", "row\tscraper\ttools\tSCRAPER"]
    for theme in themes:
        lines += [f"app\t{theme}\t1\t0.1\t1\t{theme.upper()}", f"row\t{theme}\tmanage.appearance.themes\t{theme.upper()}"]
    return "\n".join([*lines, f"end\t{len(lines) - 1}"]) + "\n"


def make(card, art, themes):
    games_and_media(card)
    state = card / "bird-data/Bird/state"
    at = lambda paths: "".join(f"/storage/{path}\n" for path in paths)
    (state / "recent.txt").write_text(at(RECENT))
    (state / "favorites.txt").write_text(at(FAVORITES))
    (state / "collections").mkdir()
    for name, paths in COLLECTIONS.items():
        (state / "collections" / f"{name}.txt").write_text(at(paths))
    play = card / ".config/bird-apps/playtime"
    play.mkdir(parents=True)
    played = [p for p in RECENT + FAVORITES if p.startswith("roms/")]
    played = list(dict.fromkeys(played))
    (play / "playtime-totals").write_text("\n".join(
        ["bird-playtime 1"] + [f"t {90000 - 6000 * n} {24 - n} {1798000000 - 40000 * n} /storage/{p}"
                               for n, p in enumerate(played)]) + "\n")
    (card / "bird-data/Bird/apps").mkdir(parents=True)
    (card / "bird-data/Bird/apps/installed.tsv").write_text(theme_rows(themes))
    shutil.copytree(art, card / "bird-data/Bird/app-files/scraper")
    if "nightjar" in themes:
        subprocess.run([sys.executable, "-B", ROOT / "tools/nightjar/card.py", card], check=True)
    if "pigeonholes" in themes:  # its art file alone: a handheld's Scraper fetches box art and no logos
        pigeonholes_art("--card", card / "bird-data/Bird/app-files/pigeonholes/art.bird")


if __name__ == "__main__":
    make(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), sys.argv[3:])
