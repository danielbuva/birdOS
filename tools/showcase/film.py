#!/usr/bin/env python3
"""One film of the menu going through several themes, each chosen from the one before
as a person chooses it: Settings > Appearance > Layout, a row, and A to the question.

usage: film.py ART OUT [THEME ...]    ART is the folder art.py filled

Every theme is the real menu program with that look, run on a computer (tools/look/film.c)
against one card (card.py). walks/THEME.txt holds its presses; it ends on the Layout page,
from which the next theme's row is pressed, so the menu leaves as it does on a handheld. The question in between is drawn
by the code that draws it there (kernel/rocknix/provision/handheld.py). How long a handheld
takes around the question is not measured, so the film says nothing about it.
Writes OUT/themes.mp4 (1440x960, 60 frames a second, no sound), and OUT/marks.txt: the second
each theme and each "p NAME" line is at. Needs clang and ffmpeg."""
import importlib.util
import os
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "tools/look"), str(ROOT / "kernel/rocknix/provision")]
import card  # noqa: E402
import demo  # noqa: E402
import handheld  # noqa: E402

THEMES = ["birdcube", "wheelbird", "bladebird", "egret", "jotter", "nightjar", "pigeonholes", "pipit", "tern",
          "treecreeper", "xmbird", "bowerbird"]
FPS, FRAME = 60, 720 * 480 * 4
MENU_HELD, QUESTION_HELD = .35, 1.4  # seconds of the old menu, then of the question


def build(theme, tmp):
    program = tmp / f"film-{theme}"
    subprocess.run(["clang", "-std=gnu11", "-O2", "-w", f'-DBIRD_LOOK="{theme}/look.h"', f"-DFILM_FPS={FPS}",
                    "-o", program, ROOT / "tools/look/film.c"], check=True)
    return program


def presses(themes, n, folder):
    """This theme's walk, and after it the next theme's row on the Layout page, which opens on its first row."""
    script = folder / f"{themes[n]}.txt"
    text = (HERE / "walks" / script.name).read_text()
    if n + 1 < len(themes):
        text += "500 d\n" + "350 d\n" * n + "700 a\n"
    script.write_text(text)
    return script


def main():
    art, out = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
    themes = sys.argv[3:] or THEMES
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        card.make(tmp / "storage", art, themes)
        demo.make_handheld(tmp)
        programs = {theme: build(theme, tmp) for theme in themes}
        video = out / "themes.mp4"
        encoder = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr0", "-s", "720x480",
             "-r", str(FPS), "-i", "-", "-vf", "scale=1440:960:flags=neighbor", "-c:v", "libx264", "-preset", "slow",
             "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart", video], stdin=subprocess.PIPE)
        frames, marks, last = 0, [], b""

        def put(data):
            nonlocal frames, last
            encoder.stdin.write(data)
            frames += len(data) // FRAME
            last = data[-FRAME:]

        for n, theme in enumerate(themes):
            if n:
                put(last * round(MENU_HELD * FPS))
                question = handheld.frame((f"USE {theme.upper()}?", "", "A  USE IT", "B  CANCEL"))
                put(question * round(QUESTION_HELD * FPS))
            start = frames
            with open(tmp / "log", "w+b") as log:
                film = subprocess.Popen([programs[theme], tmp, presses(themes, n, tmp)], stdout=subprocess.PIPE,
                                        stderr=log, env={**os.environ, "FILM_SINCE_MS": str(frames * 1000 // FPS)})
                while data := film.stdout.read(FRAME * 8):
                    put(data)
                if film.wait():
                    sys.exit(f"film: {theme} stopped with {film.returncode}")
                log.seek(0)
                said = log.read().decode(errors="replace").splitlines()
            left = [line for line in said if line.startswith("menu left with")]
            if bool(left) != (n + 1 < len(themes)):  # every walk but the last ends in the next theme
                sys.exit(f"film: {theme}: {left[0] if left else 'the walk did not leave the menu'}")
            for line in said:
                words = line.split()
                if words and words[0] == "frame":
                    marks.append((start + int(words[1]), f"{theme}-{words[2]}"))
            marks.append((start, f"{theme}-0-start"))
            print(f"{theme}: {(frames - start) / FPS:.1f} s {left[0] if left else ''}", flush=True)
        encoder.stdin.close()
        if encoder.wait():
            sys.exit("film: ffmpeg failed")
    marks.sort()
    (out / "marks.txt").write_text("".join(f"{number / FPS:8.2f} {name}\n" for number, name in marks))
    print(f"{video}: {frames / FPS:.1f} s")


if __name__ == "__main__":
    main()
