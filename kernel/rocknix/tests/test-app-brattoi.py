#!/usr/bin/env python3
"""apps/brattoi: the recipe, its patches on the pinned Brattoi, the birdOS help
answers and the screens with a stand-in for llama.cpp.

Fetches Brattoi at its pin (small). The screen part needs SDL2 and SDL2_ttf."""
import ctypes
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RECIPE = ROOT/"apps/brattoi"
sys.path.insert(0, str(ROOT/"tools/apps"))
sys.dont_write_bytecode = True
import app as apps  # noqa: E402


def loads(name):
    try:
        ctypes.CDLL(name)
        return True
    except OSError:
        return False


def check(ok, what):
    if not ok:
        raise SystemExit(f"FAIL: {what}")


meta = apps.parse((RECIPE/"app.tsv").read_text())
check(meta["id"] == "brattoi" and meta["start"] == ["window", "birdos.py"], "app.tsv")
sources = apps.upstream("brattoi")
brattoi = next(s for s in sources if s["name"] == "brattoi")

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    tree, files, home = tmp/"brattoi", tmp/"files", tmp/"home"
    try:
        apps.fetch(brattoi, tree)
    except (subprocess.CalledProcessError, OSError):
        print("SKIP: can't fetch Brattoi")
        sys.exit(77)
    check(not apps.apply("brattoi", brattoi, tree), "a patch does not fit the pinned Brattoi")
    check('"-c", "2048"' in (tree/"ask.py").read_text(), "help answers have no context size")
    files.mkdir()
    home.mkdir()
    for name in ("birdos.py", "help.jsonl"):
        (tree/name).write_bytes((RECIPE/name).read_bytes())
    os.environ.update(BIRD_APP=str(tree), BIRD_HOME=str(home), BIRD_FILES=str(files))
    sys.path.insert(0, str(tree))

    font = next(iter(sorted(Path("/usr/share/fonts").rglob("DejaVuSans.ttf"))), None)
    if not (font and loads("libSDL2-2.0.so.0") and loads("libSDL2_ttf-2.0.so.0")):
        print("skip - screens: no SDL2, SDL2_ttf or DejaVu Sans")
        sys.exit(0)
    os.environ.update(BRATTOI_FONT=str(font), SDL_VIDEODRIVER="dummy")
    import birdos
    gui = birdos.setup()
    ask, chat = gui.ask, gui.chat

    # Every ready-made question finds its own note first.
    docs = ask.load()
    titles = [ask.search(docs, q)[0][1]["title"] for q in birdos.QUESTIONS]
    check(titles == birdos.QUESTIONS, f"help lookup: {titles}")
    check(all(ask.search(docs, q) == [] for q in ("Write a poem about trains",)), "off-topic found a note")

    fake = tree/"tests/fake_llama.py"
    fake.chmod(0o755)
    ask.LLAMA = str(fake)
    surface = gui.sdl.set_mode((720, 480))
    app = gui.App(surface)
    check(type(app.screen).__name__ == "ControlsScreen", "first start shows the controls")
    app.pop()
    check(type(app.screen).__name__ == "Menu" and app.screen.title == "Brattoi needs a brain", "no model yet")
    app.pop()
    check(app.home_items()[0] == "Ask the handheld", "menu name")

    for name in chat.AUTO_FILES.values():
        (files/name).write_bytes(b"")
    chat.use_saved_model()
    check(chat.AUTO and (home/"model.txt").read_text() == "auto", "both models: Auto")
    app.push(gui.ModelsScreen(app))
    check([r[0] for r in app.screen.rows()] == ["Auto", "Granite 4.0 350M", "Qwen2.5 0.5B"], "only models on the card")
    app.pop()

    app.home_pick(0)
    app.screen.handle("ok")
    check("BIRD-DATA" in app.screen.entries[1][1], "the note is not on screen at once")
    end = time.monotonic() + 10
    while time.monotonic() < end and app.screen.waiting:
        app.screen.tick()
        time.sleep(0.01)
    app.draw()
    gui.sdl.flip()
    said = "\n".join(text for _, text in app.screen.entries)
    check("the handheld docs as of" in said and "muOS" not in said and "Source: How do I add games?" in said, f"answer: {said!r}")
    app.close()
    gui.sdl.quit()
print("ok - Brattoi on birdOS")
