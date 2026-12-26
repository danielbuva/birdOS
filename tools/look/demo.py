#!/usr/bin/env python3
"""A demo card and a tour of a look, filmed with film.c. What is on the card is below.
usage: demo.py LOOK OUT [SCRIPT]   writes OUT/LOOK.mp4 and a PNG for each "p NAME" line.
SCRIPT is tools/LOOK/tour.txt if it is not named.
A line "WAIT j X,Y" holds the left stick there (-1800 to 1800; 0,0 lets go).
BIRD_LOOK_FLAGS adds compiler flags, to film a variant. Needs clang, ffmpeg."""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
# The one card every demo uses: the films, the looks that run on the release page,
# the theme maker and the page's own menu (site/publish.py). The names are real and
# are text only: free and homebrew games, and well-known music, books and films.
GAMES = {
    "GBA": ["Anguna - Warriors of Virtue", "Apotris", "Blind Jump", "Butano Fighter", "Celeste Classic",
            "Goodboy Galaxy", "Skyland", "United States Asteroid Mining Company Compliance Officer Simulator"],
    "SNES": ["N-Warp Daisakusen", "Skipp and Friends", "Super Boss Gaiden", "Sydney Hunter and the Caverns of Death"],
    "GB": ["Adjustris", "Deadeus", "Libbet and the Magic Floor", "Tobu Tobu Girl", "uCity"],
    "GBC": ["Tobu Tobu Girl Deluxe"],
    "FC": ["Alter Ego", "Lizard", "Micro Mages", "Nova the Squirrel", "Thwaite"],
    "MD": ["Cave Story MD", "Miniplanets", "Old Towers", "Tanglewood"],
    "PSX": ["Magic Castle"],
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
    "READ/Game guides": ["Anguna - Warriors of Virtue walkthrough.pdf", "Deadeus - all the endings.pdf",
                         "Tanglewood manual.pdf"],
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
RECENT = ["roms/MD/Tanglewood.md", "roms/GB/uCity.gb", "media/READ/To read/Dracula.epub",
          "roms/FC/Micro Mages.nes", "media/LISTEN/Road Trip/Toto - Africa.mp3", "roms/GB/Tobu Tobu Girl.gb",
          "roms/GBA/Apotris.gba", "roms/SNES/Super Boss Gaiden.sfc", "roms/SNES/N-Warp Daisakusen.sfc",
          "roms/GBA/Blind Jump.gba"]
FAVORITES = ["roms/GBA/Blind Jump.gba", "roms/GBA/Celeste Classic.gba", "roms/GB/Libbet and the Magic Floor.gb",
             "roms/SNES/Super Boss Gaiden.sfc", "roms/MD/Cave Story MD.md",
             "media/LISTEN/Discovery - Daft Punk/01 One More Time.mp3"]
COLLECTIONS = {
    "Finished": ["roms/GB/Adjustris.gb", "roms/GB/Libbet and the Magic Floor.gb", "roms/GBA/Celeste Classic.gba"],
    "On the train": ["roms/GB/Tobu Tobu Girl.gb", "roms/GBA/Apotris.gba", "roms/GBA/Skyland.gba"],
    "With friends": ["roms/SNES/Super Boss Gaiden.sfc", "roms/FC/Thwaite.nes"],
}


def make_card(card):
    state = card / "bird-data/Bird/state"
    state.mkdir(parents=True)
    ext = {"GBA": "gba", "SNES": "sfc", "GB": "gb", "MD": "md", "PSX": "chd", "FC": "nes", "GBC": "gbc"}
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


def main():
    look = sys.argv[1]
    out = pathlib.Path(sys.argv[2]).resolve()
    script = pathlib.Path(sys.argv[3]).resolve() if len(sys.argv) > 3 else ROOT / "tools" / look / "tour.txt"
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        make_card(tmp / "storage")
        extra = ROOT / "tools" / look / "card.py"  # what a look wants on the card besides
        if "BIRD_CARD" in os.environ:  # a test's own, or "" for none
            extra = pathlib.Path(os.environ["BIRD_CARD"] or "/nonexistent")
        if extra.exists():
            subprocess.run([sys.executable, "-B", extra, tmp / "storage"], check=True)
        battery = tmp / "sys/class/power_supply/battery"
        battery.mkdir(parents=True)
        (battery / "capacity").write_text("64\n")
        (battery / "status").write_text("Discharging\n")
        (tmp / "run/bird").mkdir(parents=True)
        (tmp / "run/bird/application-contract-ready").touch()
        if os.environ.get("BIRD_HOME_BUILT"):  # the word in the start archive
            (tmp / "opt/bird/theme").mkdir(parents=True, exist_ok=True)
            (tmp / "opt/bird/theme/home").write_text(os.environ["BIRD_HOME_BUILT"] + "\n")
        subprocess.run(["clang", "-std=gnu11", "-O2", "-w", f'-DBIRD_LOOK="{look}/look.h"',
                        *os.environ.get("BIRD_LOOK_FLAGS", "").split(), "-o", tmp / "film", HERE / "film.c"], check=True)
        film = subprocess.Popen([tmp / "film", tmp, script], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        video = out / f"{look}.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr0", "-s",
                        "720x480", "-r", "30", "-i", "-", "-pix_fmt", "yuv420p", "-crf", os.environ.get("BIRD_FILM_CRF", "20"), video],
                       stdin=film.stdout, check=True)
        said = film.stderr.read().decode()
        film.wait()
        print(said, end="")
    for line in said.splitlines():
        words = line.split()
        if words[0] == "frame":
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(int(words[1]) / 30), "-i", video,
                            "-frames:v", "1", out / f"{words[2]}.png"], check=True)


if __name__ == "__main__":
    main()
