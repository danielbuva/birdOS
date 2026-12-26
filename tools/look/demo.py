#!/usr/bin/env python3
"""A made-up card and a tour of a look, filmed with film.c. Every title is invented.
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
GAMES = {
    "GBA": ["Anchor Bay", "Brass Meridian", "Copper Comet", "Drift Garden", "Ember Trail"],
    "SNES": ["Lantern Keep", "Mosslight", "Night Ferry", "Orbit Parade"],
    "GB": ["Pebble Quest", "Quiet Harbour", "Reed Runner"],
    "MD": ["Signal Peak", "Tin Falcon"],
    "PSX": ["The Very Long Voyage of the Paper Lighthouse and Its Keeper (Disc 1)"],
}
MEDIA = {"LISTEN/Evening Tapes": ["Low Tide.mp3", "Porch Light.mp3"], "READ/Field Guides": ["Birds.pdf"],
         "WATCH/Home Films": ["Summer.mp4"]}


def make_card(card):
    state = card / "bird-data/Bird/state"
    state.mkdir(parents=True)
    ext = {"GBA": "gba", "SNES": "sfc", "GB": "gb", "MD": "md", "PSX": "chd"}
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
    (state / "recent.txt").write_text("/storage/roms/GBA/Copper Comet.gba\n/storage/roms/SNES/Mosslight.sfc\n")
    (state / "favorites.txt").write_text("")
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
        if extra.exists():
            subprocess.run([sys.executable, "-B", extra, tmp / "storage"], check=True)
        battery = tmp / "sys/class/power_supply/battery"
        battery.mkdir(parents=True)
        (battery / "capacity").write_text("64\n")
        (battery / "status").write_text("Discharging\n")
        (tmp / "run/bird").mkdir(parents=True)
        (tmp / "run/bird/application-contract-ready").touch()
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
