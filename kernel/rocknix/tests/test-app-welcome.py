#!/usr/bin/env python3
"""The welcome: the talk and its replies, skipping, the language it hands back, and the lists read again."""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[3]
CC = shutil.which(os.environ.get("CC", "clang"))
if not sys.platform.startswith("linux") or not CC:
    print("SKIP: the welcome needs Linux and a compiler")
    sys.exit(77)
sys.path.insert(0, str(ROOT / "apps/kit"))
import try_app

# A place the quail names reads as the menu does, in every language the welcome has.
sys.path.insert(0, str(ROOT / "apps/welcome"))
import cards

names = cards.labels()
for code in ("es", "pt"):
    menu = dict(l.split("\t") for l in (ROOT / f"launcher/menu-text/{code}.tsv").read_text().splitlines()
                if "\t" in l and not l.startswith("#"))
    said = dict(l.split("\t") for l in (ROOT / f"launcher/screen-text/{code}.tsv").read_text().splitlines()
                if "\t" in l and not l.startswith("#"))
    for identity in cards.TRAILS.values():
        english = cards.trail(identity, names)
        theirs = [menu.get(f"{identity}:{word}", menu.get(word)) for word in english.split(" > ")]
        # A row not built yet has no translation in the menu to agree with.
        for ours, row in zip(said[english].split(" > "), theirs, strict=True):
            assert row is None or ours == row, (code, english, said[english], theirs)

# What it admits to is only what docs/ALPHA.md still says, in the talk and in the lists.
subprocess.run([sys.executable, "-I", ROOT / "apps/welcome/cards.py", "--check"], check=True)
alpha = " ".join((ROOT / "docs/ALPHA.md").read_text().split())
claims = ["may restart by itself", "Joining Wi-Fi is barely tested", "Resume points can fail"]
claims += [row.split("\t")[3] for row in (ROOT / "apps/welcome/cards.tsv").read_text().splitlines()
           if row.startswith(("new\t", "foot\t"))]
for claim in claims:
    assert claim in alpha, f"docs/ALPHA.md no longer says this, so take it out of the welcome: {claim}"

with tempfile.TemporaryDirectory() as folder:
    folder = pathlib.Path(folder)
    binary = folder / "welcome"
    subprocess.run([CC, "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-I", ROOT / "apps/kit", "-o", binary,
                    ROOT / "apps/welcome/welcome.c", ROOT / "apps/welcome/voice.c", ROOT / "apps/kit/bird-kit.c",
                    ROOT / "apps/kit/qrcodegen.c", "-lm", "-ldl", "-lpthread"], check=True)
    words = folder / "words"
    subprocess.run([sys.executable, ROOT / "generate-launcher-menu.py", "--languages", words], check=True)
    env = {"KIT_WORDS": str(words), "KIT_LANGUAGE": "", "KIT_LOOK": str(folder / "no-look"),
           "WELCOME_STILL": "1", "WELCOME_SOUND_FILE": str(folder / "sound")}

    def run(flags, presses):
        """The exit status (None: still up), what it printed and each screen."""
        app = try_app.App([str(binary), *flags], env=env, stdout=subprocess.PIPE, text=True)
        time.sleep(0.3)
        screens = [app.pixels()]
        for button in presses:
            if button == "skip":            # SELECT held, START pressed
                app.send(1, try_app.KEYS["select"], 1)
                app.press("start", settle=0.15)
                app.send(1, try_app.KEYS["select"], 0)
            else:
                app.press(button, settle=0.15)
            screens.append(app.pixels())
        running = app.process.poll() is None
        status = app.end()
        return None if running else status, app.process.stdout.read(), screens

    # Hi, MENU tried, then the rest to Bye: ten lines on a bare card.
    path = ["a", "menu"] + ["a"] * 8
    status, said, screens = run([], path)
    assert status == 0 and said == "" and len(set(screens[:-1])) == len(path), status
    assert run([], path[:-1])[0] is None
    # MENU left for later is as long, and says something else.
    later = run([], ["a", "a", "a"])[2]
    assert later[2] != screens[2] and later[3] == screens[3]
    # B goes back one line.
    back = run([], ["a", "menu", "b"])[2]
    assert back[3] == screens[1]
    to_save = path[:-2]
    # With Wi-Fi and its screen the quail asks. Yes runs the screen and hears how it went, No does not run it.
    ran = folder / "ran"
    wifi = ["--has", "wifi", "--wifi-screen"]
    to_wifi = ["a", "menu", "a", "a", "a"]
    yes = run([*wifi, f"touch {ran}"], to_wifi + ["a", "a"])[2]
    assert ran.exists()
    ran.unlink()
    failed = run([*wifi, f"touch {ran}; exit 1"], to_wifi + ["a", "a"])[2]
    ran.unlink()
    no = run([*wifi, f"touch {ran}"], to_wifi + ["a", "right", "a"])[2]
    assert not ran.exists()
    assert len({yes[7], failed[7], no[8]}) == 3 and yes[6] == failed[6], "the question, then three answers"
    assert run([*wifi, "true"], ["a", "menu"] + ["a"] * 10)[0] == 0
    assert run([*wifi, f"touch {ran}"], to_wifi + ["a", "skip"])[0] == 0 and not ran.exists()
    # No games: it offers to show how to add them, and takes no for an answer.
    status = run(["--games"], to_save + ["a", "a", "a", "a", "a", "a"])[0]
    assert status == 0, status
    assert run(["--games"], to_save + ["a", "right", "a", "a", "a"])[0] == 0
    # The language on the first line: printed with the reply.
    assert run(["--language"], ["right", "a"])[1] == "language es\n"
    assert run(["--language"], ["a"])[1] == "language \n"
    # Skip is SELECT + START, neither one alone.
    assert run(["--games"], ["skip"])[:2] == (0, "")
    assert run(["--games"], ["start", "select"])[0] is None
    # A part the card lacks is never mentioned.
    full = run(["--has", "wifi,books"], path)[2]
    assert [a != b for a, b in zip(full[:-1], screens[:-1])].count(True) == 2
    # Read again: the two full lists, B on the first one leaves.
    status, said, again = run(["--again", "--language", "--games"], ["a"])
    assert status is None and said == "" and again[0] != again[1]
    assert run(["--again"], ["a", "a"])[:2] == (0, "") and run(["--again"], ["b"])[:2] == (0, "")
    assert run(["--again", "--has", "wifi,bluetooth,books,wifi-update"], [])[2][0] != again[0]
    # Asked to leave before the person was through: show it again another time.
    app = try_app.App([str(binary)], env=env)
    time.sleep(0.3)
    assert app.end(timeout=0.5) == 124 and app.process.returncode == 1
    # The words type in: a press shows them all and goes nowhere. The voice was worked out, at the
    # menu's loudness. The 3D quail moves by itself, also when pressed in the middle of a hop.
    del env["WELCOME_STILL"]
    sound = folder / "sound"
    sound.unlink()
    status, said, screens = run([], ["a", "a"])
    assert screens[1] != screens[0] and screens[2] != screens[1] and status is None
    samples = memoryview(sound.read_bytes()).cast("h")
    assert 0 < max(samples) <= 7000 and min(samples) >= -7000, (max(samples), min(samples))
    assert run([], ["a", "a", "a", "menu", "a", "a", "a", "b", "a", "a"])[0] is None
    assert run(["--games"], ["skip"])[0] == 0
    env["WELCOME_STILL"] = "1"
    # A card without a language file has nothing to ask.
    for file in words.iterdir():
        file.unlink()
    assert run(["--language"], ["a"])[1] == ""
print("ok - the welcome's talk, skip and language")
