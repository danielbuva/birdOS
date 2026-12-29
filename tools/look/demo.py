#!/usr/bin/env python3
"""A demo card and a tour of a look, filmed with film.c. What is on the card is below.
usage: demo.py LOOK OUT [SCRIPT]   writes OUT/LOOK.mp4 and a PNG for each "p NAME" line.
SCRIPT is tools/LOOK/tour.txt if it is not named.
A line "WAIT j X,Y" holds the left stick there (-1800 to 1800; 0,0 lets go).
BIRD_LOOK_FLAGS adds compiler flags, to film a variant. Needs clang, ffmpeg."""
import importlib.util
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import library

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
# The one card every demo uses: the films, the looks that run on the release page,
# the theme maker and the page's own menu (site/publish.py). The games are the sample
# library's (library.tsv), which gives films and the page their covers and details
# (library.py); the music, books and films are names only.
GAMES = {
    "GBA": ["Advance Wars", "Metroid Fusion", "Golden Sun", "Mario Kart Super Circuit", "Pokemon Emerald Version",
            "The Legend of Zelda - The Minish Cap", "Castlevania - Aria of Sorrow", "Kirby and the Amazing Mirror"],
    "SNES": ["Super Mario World", "Chrono Trigger", "Super Metroid", "Donkey Kong Country"],
    "GB": ["Tetris", "Pokemon Red Version", "Kirby's Dream Land", "Super Mario Land 2", "The Legend of Zelda - Link's Awakening"],
    "GBC": ["Pokemon Crystal Version"],
    "FC": ["Super Mario Bros. 3", "Mega Man 2", "Metroid", "Castlevania", "The Legend of Zelda"],
    "MD": ["Sonic the Hedgehog 2", "Streets of Rage 2", "Gunstar Heroes", "Aladdin"],
    "PS": ["Castlevania - Symphony of the Night", "Crash Bandicoot", "Final Fantasy VII"],
}


def tracks(*names):
    return [f"{n:02} {name}.mp3" for n, name in enumerate(names, 1)]


MEDIA = {
    "LISTEN/Demon Days - Gorillaz": tracks(
        "Intro", "Last Living Souls", "Kids with Guns", "O Green World", "Dirty Harry", "Feel Good Inc.",
        "El Manana", "Every Planet We Reach Is Dead", "November Has Come", "All Alone", "White Light", "DARE"),
    "LISTEN/Discovery - Daft Punk": tracks(
        "One More Time", "Aerodynamic", "Digital Love", "Harder, Better, Faster, Stronger", "Crescendolls",
        "Nightvision", "Superheroes", "High Life", "Something About Us", "Voyager", "Veridis Quo", "Short Circuit"),
    "LISTEN/Quiet Piano": [
        "Beethoven - Moonlight Sonata.mp3", "Chopin - Nocturne in E-flat Major.mp3", "Debussy - Clair de Lune.mp3",
        "J. S. Bach - Prelude in C Major.mp3", "Liszt - Liebestraum No. 3.mp3", "Satie - Gymnopedie No. 1.mp3"],
    "LISTEN/Road Trip": [
        "ABBA - Dancing Queen.mp3", "a-ha - Take On Me.mp3", "Fleetwood Mac - Dreams.mp3", "Queen - Don't Stop Me Now.mp3",
        "The Beatles - Here Comes the Sun.mp3", "The Killers - Mr. Brightside.mp3", "Toto - Africa.mp3"],
    "LISTEN/Rumours - Fleetwood Mac": tracks(
        "Second Hand News", "Dreams", "Never Going Back Again", "Don't Stop", "Go Your Own Way", "Songbird",
        "The Chain", "You Make Loving Fun", "I Don't Want to Know", "Oh Daddy", "Gold Dust Woman"),
    "READ/Game guides": ["Advance Wars walkthrough.pdf", "Pokemon Red Version - all the endings.pdf",
                         "Aladdin manual.pdf"],
    "READ/Manga": ["Akira v01.pdf", "Astro Boy v01.pdf", "Yotsuba&! v01.pdf", "Yotsuba&! v02.pdf"],
    "READ/Sci-fi": ["Frankenstein.epub", "Journey to the Center of the Earth.epub", "The Time Machine.epub",
                    "The War of the Worlds.epub", "Twenty Thousand Leagues Under the Seas.epub"],
    "READ/To read": ["Alice's Adventures in Wonderland.epub", "Dracula.epub", "Pride and Prejudice.epub",
                     "The Adventures of Sherlock Holmes.epub"],
    "WATCH/Films": ["A Trip to the Moon (1902).mp4", "Metropolis (1927).mp4", "Nosferatu (1922).mp4",
                    "The General (1926).mp4"],
    "WATCH/Home videos": ["Summer at the lake.mp4"],
    "WATCH/Shorts": ["Big Buck Bunny.mp4", "Sintel.mp4", "Tears of Steel.mp4"],
}
# Oldest first, as the card keeps them.
RECENT = ["roms/MD/Aladdin.md", "roms/GB/The Legend of Zelda - Link's Awakening.gb", "media/READ/To read/Dracula.epub",
          "roms/FC/Metroid.nes", "media/LISTEN/Road Trip/Toto - Africa.mp3", "roms/GB/Super Mario Land 2.gb",
          "roms/GBA/Metroid Fusion.gba", "roms/SNES/Super Metroid.sfc", "roms/SNES/Super Mario World.sfc",
          "roms/GBA/Golden Sun.gba"]
FAVORITES = ["roms/GBA/Golden Sun.gba", "roms/GBA/Pokemon Emerald Version.gba", "roms/GB/Kirby's Dream Land.gb",
             "roms/SNES/Super Metroid.sfc", "roms/MD/Sonic the Hedgehog 2.md",
             "media/LISTEN/Discovery - Daft Punk/01 One More Time.mp3"]
COLLECTIONS = {
    "Finished": ["roms/GB/Tetris.gb", "roms/GB/Kirby's Dream Land.gb", "roms/GBA/Pokemon Emerald Version.gba"],
    "On the train": ["roms/GB/Super Mario Land 2.gb", "roms/GBA/Metroid Fusion.gba", "roms/GBA/Castlevania - Aria of Sorrow.gba"],
    "With friends": ["roms/SNES/Super Metroid.sfc", "roms/FC/The Legend of Zelda.nes"],
}


def make_card(card):
    if os.environ.get("BIRD_TEST_FIXTURES"):
        import host_fixtures
        inputs = GAMES, MEDIA, RECENT, FAVORITES, COLLECTIONS, os.environ.get("BIRD_HOME_STYLE")
        host_fixtures.copy_card(card, inputs, create_card)
    else:
        create_card(card)


def create_card(card):
    state = card / "bird-data/Bird/state"
    state.mkdir(parents=True)
    ext = {"GBA": "gba", "SNES": "sfc", "GB": "gb", "MD": "md", "PS": "chd", "FC": "nes", "GBC": "gbc"}
    for folder, names in GAMES.items():
        (card / "roms" / folder).mkdir(parents=True)
        for name in names:
            (card / "roms" / folder / f"{name}.{ext[folder]}").write_bytes(b"\0" * 512)
    for folder, names in MEDIA.items():
        (card / "media" / folder).mkdir(parents=True)
        for name in names:
            (card / "media" / folder / name).write_bytes(b"\0")
    for name, target in (("ROMS", "../roms"), ("MEDIA", "../media")):
        (card / "bird-data" / name).symlink_to(target)
    subprocess.run([sys.executable, "-B", ROOT / "bird-library-index.py", "--no-normalize", card / "bird-data"],
                   check=True, stdout=subprocess.DEVNULL)
    at = lambda paths: "".join(f"/storage/{path}\n" for path in paths)
    (state / "recent.txt").write_text(at(RECENT))
    (state / "favorites.txt").write_text(at(FAVORITES))
    if os.environ.get("BIRD_HOME_STYLE"):  # games or systems (docs/MENU.md)
        (state / "home-style").write_text(os.environ["BIRD_HOME_STYLE"] + "\n")
    (state / "collections").mkdir()
    for name, paths in COLLECTIONS.items():
        (state / "collections" / f"{name}.txt").write_text(at(paths))
    clock = card / ".config/bird-apps/clock"
    clock.mkdir(parents=True)
    (clock / "clock.tsv").write_text("bird-clock 1\nzone\tEurope/Madrid\n")


def build_film(look, tmp):
    source = HERE / "film.c"
    flags = os.environ.get("BIRD_LOOK_FLAGS", "").split()
    # A card generator can supply the matching offsets for its packed art.
    header = tmp / "look-art.h"
    if header.is_file():
        flags.extend(["-include", str(header)])
    options = ["-std=gnu11", "-O2", "-w", f'-DBIRD_LOOK="{look}/look.h"', *flags]

    def compile_to(output):
        subprocess.run(["clang", *options, "-o", output, source], check=True)

    # Tours share one source tree. Keep every set of definitions separate.
    # An extra include path or other input needs its own build.
    if os.environ.get("BIRD_TEST_FIXTURES") and all(f.startswith("-D") for f in flags):
        import host_fixtures
        return host_fixtures.once("film", [str(source), shutil.which("clang"), *options], compile_to)
    compile_to(tmp / "film")
    return tmp / "film"


def record(program, tmp, script, video):
    settings = ["-crf", os.environ.get("BIRD_FILM_CRF", "20")]
    check_frames = os.environ.get("BIRD_TEST_FIXTURES")
    if check_frames:
        # Test films are short-lived. Keep every YUV sample for the redraw
        # comparisons and spend less time trying to make a small file.
        settings = ["-preset", "ultrafast", "-threads", "1", "-crf", "0", "-xerror", "-progress", "pipe:1"]
    # Save the menu log separately so a full pipe can never block the next frame.
    with tempfile.TemporaryFile() as log:
        with subprocess.Popen([program, tmp, script], stdout=subprocess.PIPE, stderr=log) as film:
            encoder = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt",
                                      "bgr0", "-s", "720x480", "-r", "30", "-i", "-", "-pix_fmt", "yuv420p",
                                      *settings, video], stdin=film.stdout, stdout=subprocess.PIPE, text=True)
        log.seek(0)
        said = log.read().decode()
    if film.returncode:
        raise subprocess.CalledProcessError(film.returncode, film.args)
    encoder.check_returncode()
    if check_frames:
        sent = re.search(r"(?:filmed|menu left with -?\d+ after) (\d+) frames", said)
        written = re.findall(r"^frame= *(\d+)$", encoder.stdout, re.M)
        if not sent or not written or sent[1] != written[-1]:
            raise ValueError(f"{video.name}: frame count differs between the menu and the encoder")
    print(said, end="")
    return said


def pictures(video, said):
    marks = []
    for line in said.splitlines():
        words = line.split()
        if words and words[0] == "frame":
            marks.append((int(words[1]), video.parent / f"{words[2]}.png"))
    if not marks:
        return

    # Decode once. One picture can have several names, and a later mark can
    # replace an earlier one with the same name. Publish in the original order.
    numbers = sorted({number for number, _ in marks})
    select = "+".join(f"eq(n,{number})" for number in numbers)
    with tempfile.TemporaryDirectory() as tmp:
        folder = pathlib.Path(tmp)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-threads", "1", "-i", video, "-vf", f"select='{select}'",
                        "-fps_mode", "passthrough", "-frames:v", str(len(numbers)), "-threads", "1",
                        "-start_number", "0", folder / "%d.png"], check=True)
        if len(list(folder.glob("*.png"))) != len(numbers):
            raise ValueError(f"{video.name} did not contain every marked frame")
        images = {number: folder / f"{i}.png" for i, number in enumerate(numbers)}
        for number, output in marks:
            shutil.copyfile(images[number], output)


def make_handheld(root):
    """What the menu reads of a running handheld besides its card."""
    battery = root / "sys/class/power_supply/battery"
    battery.mkdir(parents=True)
    (battery / "capacity").write_text("64\n")
    (battery / "status").write_text("Discharging\n")
    (root / "run/bird").mkdir(parents=True)
    (root / "run/bird/application-contract-ready").touch()
    # Without it Charge limit and Bypass charge have no value to show.
    (root / "run/bird-powerstate").mkdir()
    (root / "run/bird-powerstate/charge-ready").touch()


def main():
    look = sys.argv[1]
    out = pathlib.Path(sys.argv[2]).resolve()
    script = pathlib.Path(sys.argv[3]).resolve() if len(sys.argv) > 3 else ROOT / "tools" / look / "tour.txt"
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        make_card(tmp / "storage")
        if os.environ.get("BIRD_THEME"):  # the theme of a layout, 0 the first
            (tmp / f"storage/bird-data/Bird/state/theme-choice-{look}").write_text(os.environ["BIRD_THEME"] + "\n")
        extra = ROOT / "tools" / look / "card.py"  # what a look wants on the card besides
        if "BIRD_CARD" in os.environ:  # a test's own, or "" for none
            extra = pathlib.Path(os.environ["BIRD_CARD"] or "/nonexistent")
        if extra.exists():
            subprocess.run([sys.executable, "-B", extra, tmp / "storage"], check=True,
                           env={**os.environ, "BIRD_LOOK_HEADER": str(tmp / "look-art.h")})
        if library.wanted() and importlib.util.find_spec("PIL"):
            library.dress(tmp / "storage")
        else:
            print("demo: the card has no covers", file=sys.stderr)
        make_handheld(tmp)
        if os.environ.get("BIRD_HOME_BUILT"):  # the word in the start archive
            (tmp / "opt/bird/theme").mkdir(parents=True, exist_ok=True)
            (tmp / "opt/bird/theme/home").write_text(os.environ["BIRD_HOME_BUILT"] + "\n")
        program = build_film(look, tmp)
        video = out / f"{look}.mp4"
        said = record(program, tmp, script, video)
    pictures(video, said)


if __name__ == "__main__":
    main()
