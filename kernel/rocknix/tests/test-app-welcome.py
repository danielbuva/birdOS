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

with tempfile.TemporaryDirectory() as folder:
    folder = pathlib.Path(folder)
    binary = folder / "welcome"
    subprocess.run([CC, "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-I", ROOT / "apps/kit", "-o", binary,
                    ROOT / "apps/welcome/welcome.c", ROOT / "apps/kit/bird-kit.c", ROOT / "apps/kit/qrcodegen.c"],
                   check=True)
    words = folder / "words"
    subprocess.run([sys.executable, ROOT / "generate-launcher-menu.py", "--languages", words], check=True)
    env = {"KIT_WORDS": str(words), "KIT_LANGUAGE": "", "KIT_LOOK": str(folder / "no-look")}

    def run(flags, presses, end=True):
        """The exit status (None: still up), what it printed and each screen."""
        app = try_app.App([str(binary), *flags], env=env, stdout=subprocess.PIPE, text=True)
        time.sleep(0.3)
        screens = [app.pixels()]
        for button in presses:
            app.press(button, settle=0.15)
            screens.append(app.pixels())
        running = app.process.poll() is None
        status = app.end()
        return None if running else status, app.process.stdout.read(), screens

    # The buttons alone: A closes it, and nothing is printed.
    assert run([], ["a"])[:2] == (0, "")
    # START skips from the first of three cards.
    assert run(["--language", "--games"], ["start"])[:2] == (0, "")
    # Three cards: the choice is printed, B goes back, the last A closes.
    status, said, screens = run(["--language", "--games"], ["down", "a", "a", "b", "a"])
    assert status is None and said == "language es\n", (status, said)
    assert screens[3] != screens[2] and screens[4] == screens[2] and screens[5] == screens[3]
    assert run(["--language", "--games"], ["a", "a", "a"])[:2] == (0, "language \n")
    # Asked to leave before the person was through: show it again another time.
    app = try_app.App([str(binary)], env=env)
    time.sleep(0.3)
    assert app.end(timeout=0.5) == 124 and app.process.returncode == 1
    # The warm draft: the language on the hello card, Menu to try (A goes on without it), START skips.
    status, said, screens = run(["--warm", "--language", "--games"], ["right", "a", "menu", "a", "a"])
    assert status == 0 and said == "language es\n" and screens[3] != screens[2], (status, said)
    assert run(["--warm"], ["a", "a"])[:2] == (0, "")
    assert run(["--warm", "--games"], ["start"])[:2] == (0, "")
    # A card without a language file has nothing to ask.
    for file in words.iterdir():
        file.unlink()
    assert run(["--language"], ["a"])[:2] == (0, "")
print("ok - the welcome's cards, skip and language")
