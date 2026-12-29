#!/usr/bin/env python3
"""One film of the menu going through several themes, each chosen from the one before
as a person chooses it: Settings > Appearance > Layout, a row, and A to the question.

usage: film.py ART OUT [THEME ...]    ART is the folder art.py filled
       film.py ART OUT --take TAKE    TAKE is take.json from the page play.py makes: a person's presses

Every theme is the real menu program with that look, run on a computer (tools/look/film.c)
against one card (card.py). walks/THEME.txt holds its presses; it ends on the Layout page,
from which the next theme's row is pressed, so the menu leaves as it does on a handheld. The question in between is drawn
by the code that draws it there (kernel/rocknix/provision/handheld.py). How long a handheld
takes around the question is not measured, so the film says nothing about it.
Writes OUT/themes.mp4 (1440x960, 60 frames a second, no sound), and OUT/marks.txt: the second
each theme and each "p NAME" line is at. OUT/chimes.txt has what the menu asked to sound, and when: sound.py makes
the film's sound from it. Needs clang and ffmpeg."""
import json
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
    flags = []
    if theme == "pigeonholes":
        card.pigeonholes_art("--header", tmp / "art.h", "--card", tmp / "art.bird")
        flags = ["-include", tmp / "art.h"]
    subprocess.run(["clang", "-std=gnu11", "-O2", "-w", f'-DBIRD_LOOK="{theme}/look.h"', f"-DFILM_FPS={FPS}", *flags,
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


LETTER = {"up": "u", "down": "d", "left": "l", "right": "r", "a": "a", "b": "b", "x": "x", "y": "y", "menu": "m",
          "start": "s", "select": "t", "l1": "L", "r1": "R", "l2": "Z", "r2": "C"}


def scripted(themes):
    """What to film, in order: each theme's walk, and between two the row and the question."""
    for n, theme in enumerate(themes):
        asked = themes[n + 1] if n + 1 < len(themes) else None
        yield theme, lambda folder, n=n: presses(themes, n, folder).read_text(), asked, QUESTION_HELD


def played(segments):
    """The same from a person's take, with their timing."""
    for n, part in enumerate(segments):
        lines, at = [], 0
        for when, button in part["presses"]:
            lines.append(f"{max(when - at, 0)} {LETTER[button]}\n")
            at = when
        if "asked" not in part:  # nothing left the menu: the picture stays until the take or a game ends it
            lines.append(f"{max(part.get('length_ms', at) - at, 0)} p end\n")
        yield (part["theme"], lambda folder, text="".join(lines): text,
               part.get("asked"), part.get("question_ms", 0) / 1000)


def main():
    art, out = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
    take = json.loads(pathlib.Path(sys.argv[4]).read_text()) if sys.argv[3:4] == ["--take"] else None
    themes = take["themes"] if take else sys.argv[3:] or THEMES
    parts = list(played(take["segments"]) if take else scripted(themes))
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        card.make(tmp / "storage", art, themes)
        # Menu sound: Both, so the menu asks for its sounds (sound.py).
        (tmp / "storage/bird-data/Bird/state/menu-sound").write_text("both\n")
        demo.make_handheld(tmp)
        programs = {theme: build(theme, tmp) for theme in themes}
        video = out / "themes.mp4"
        encoder = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr0", "-s", "720x480",
             "-r", str(FPS), "-i", "-", "-vf", "scale=1440:960:flags=neighbor", "-c:v", "libx264", "-preset", "slow",
             "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart", video], stdin=subprocess.PIPE)
        frames, marks, chimes, last = 0, [], [], b""

        def put(data):
            nonlocal frames, last
            encoder.stdin.write(data)
            frames += len(data) // FRAME
            last = data[-FRAME:]

        asked, held = None, 0
        for n, (theme, walk, after, question_held) in enumerate(parts):
            if n:
                if asked:
                    put(last * round(MENU_HELD * FPS))
                    question = handheld.frame((f"USE {asked.upper()}?", "", "A  USE IT", "B  CANCEL"))
                    put(question * round(held * FPS))
                else:  # a game or an app, which the card does not have
                    put(last * round(.7 * FPS))
            asked, held = after, question_held
            script = tmp / "walk.txt"
            script.write_text(walk(tmp))
            start = frames
            with open(tmp / "log", "w+b") as log:
                film = subprocess.Popen([programs[theme], tmp, script], stdout=subprocess.PIPE,
                                        stderr=log, env={**os.environ, "FILM_SINCE_MS": str(frames * 1000 // FPS)})
                while data := film.stdout.read(FRAME * 8):
                    put(data)
                if film.wait():
                    sys.exit(f"film: {theme} stopped with {film.returncode}")
                log.seek(0)
                said = log.read().decode(errors="replace").splitlines()
            left = [line for line in said if line.startswith("menu left with")]
            if not take and bool(left) != bool(after):  # every walk but the last ends in the next theme
                sys.exit(f"film: {theme}: {left[0] if left else 'the walk did not leave the menu'}")
            for line in said:
                words = line.split()
                if words and words[0] == "frame":
                    marks.append((start + int(words[1]), f"{theme}-{words[2]}"))
                elif words and words[0] == "chime":
                    chimes.append(((start + int(words[1])) / FPS, theme, words[2]))
            marks.append((start, f"{theme}-0-start"))
            chimes.append((frames / FPS, theme, "g"))  # whatever follows is not this menu
            print(f"{theme}: {(frames - start) / FPS:.1f} s {left[0] if left else ''}", flush=True)
        encoder.stdin.close()
        if encoder.wait():
            sys.exit("film: ffmpeg failed")
    marks.sort()
    (out / "marks.txt").write_text("".join(f"{number / FPS:8.2f} {name}\n" for number, name in marks))
    (out / "chimes.txt").write_text("".join(f"{second:.3f} {theme} {what}\n" for second, theme, what in chimes))
    print(f"{video}: {frames / FPS:.1f} s")


if __name__ == "__main__":
    main()
