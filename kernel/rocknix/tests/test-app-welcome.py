#!/usr/bin/env python3
"""The welcome: which cards it shows, skipping, and the language it hands back."""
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

subprocess.run([sys.executable, "-I", ROOT / "apps/welcome/cards.py", "--check"], check=True)
alpha = " ".join((ROOT / "docs/ALPHA.md").read_text().split())
for row in (ROOT / "apps/welcome/cards.tsv").read_text().splitlines():
    if row.startswith(("new\t", "foot\t")):
        assert row.split("\t")[4] in alpha, f"docs/ALPHA.md no longer says this, so take it off the card: {row}"

with tempfile.TemporaryDirectory() as folder:
    folder = pathlib.Path(folder)
    binary = folder / "welcome"
    subprocess.run([CC, "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-I", ROOT / "apps/kit", "-o", binary,
                    ROOT / "apps/welcome/welcome.c", ROOT / "apps/welcome/voice.c", ROOT / "apps/kit/bird-kit.c",
                    ROOT / "apps/kit/qrcodegen.c", "-lm", "-ldl", "-lpthread"],
                   check=True)
    words = folder / "words"
    subprocess.run([sys.executable, ROOT / "generate-launcher-menu.py", "--languages", words], check=True)
    env = {"KIT_WORDS": str(words), "KIT_LANGUAGE": "", "KIT_LOOK": str(folder / "no-look"),
           "WELCOME_STILL": "1", "WELCOME_SOUND_FILE": str(folder / "sound")}

    def run(flags, presses, end=True):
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

    # Hello, Menu to try (A goes on without it), what it can do, what is being tested, games.
    status, said, screens = run(["--language", "--games"], ["right", "a", "menu", "a", "a", "a", "b", "a", "a"])
    assert status == 0 and said == "language es\n", (status, said)
    assert len({screens[i] for i in (3, 4, 5, 6)}) == 4 and screens[7] == screens[5] and screens[8] == screens[6]
    assert run([], ["a", "a", "a", "a"])[:2] == (0, "")
    assert run(["--games"], ["skip"])[:2] == (0, "")
    assert run(["--games"], ["start", "select"])[0] is None, "one of the two alone does nothing"
    # A part the card lacks is never mentioned: each one changes the card that names it.
    bare = run([], ["a", "a", "a"])[2]
    full = run(["--has", "wifi,bluetooth,books,wifi-update"], ["a", "a", "a"])[2]
    assert full[2] != bare[2] and full[3] != bare[3]
    assert run(["--has", "wifi-update"], ["a", "a", "a"])[2][3] == bare[3], "wifi-update is not wifi"
    # Read again: those two cards only, B on the first one leaves, START does nothing.
    status, said, screens = run(["--again", "--language", "--games"], ["skip", "a"])
    assert status is None and said == "" and screens[0] == screens[1] and screens[2] != screens[1]
    assert run(["--again"], ["a", "a"])[:2] == (0, "") and run(["--again"], ["b"])[:2] == (0, "")
    # Asked to leave before the person was through: show it again another time.
    app = try_app.App([str(binary)], env=env)
    time.sleep(0.3)
    assert app.end(timeout=0.5) == 124 and app.process.returncode == 1
    # The words type in: a press shows them all and goes nowhere, the next one goes on. The voice
    # was worked out, at the menu's loudness, and not for a card gone back to.
    del env["WELCOME_STILL"]
    sound = folder / "sound"
    sound.unlink()
    status, said, screens = run([], ["a", "a"])
    assert screens[1] != screens[0] and screens[2] != screens[1] and status is None
    samples = memoryview(sound.read_bytes()).cast("h")
    assert 0 < max(samples) <= 7000 and min(samples) >= -7000, (max(samples), min(samples))
    before = len(samples)
    sound.unlink()
    run([], ["a", "a", "b"])
    assert len(sound.read_bytes()) == 2 * before
    env["WELCOME_STILL"] = "1"
    # A card without a language file has nothing to ask.
    for file in words.iterdir():
        file.unlink()
    assert run(["--language"], ["a"] * 4)[:2] == (0, "")
print("ok - the welcome's cards, skip and language")
