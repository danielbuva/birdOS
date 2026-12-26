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
           "WELCOME_STILL": "1", "WELCOME_CATALOG": str(folder / "no-list"), "WELCOME_SOUND_FILE": str(folder / "sound")}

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

    # MENU tried, then on with A: nine lines on a bare card with no list of games yet.
    path = ["a", "menu"] + ["a"] * 7
    status, said, screens = run([], path)
    assert status == 0 and said == "" and len(set(screens[:-1])) == len(path), status
    assert run([], path[:-1])[0] is None
    # MENU left alone is one line shorter.
    later = run([], ["a", "a"])[2]
    assert later[2] == screens[3] and later[2] != screens[2]
    # B goes back one line.
    back = run([], ["a", "menu", "b"])[2]
    assert back[3] == screens[1]
    to_save = path[:-2]
    # With Wi-Fi and its screen the quail asks, its one question. Yes runs the screen and hears how
    # it went, No does not run it.
    ran = folder / "ran"
    wifi = ["--has", "wifi", "--wifi-screen"]
    to_wifi = ["a", "menu", "a", "a", "a", "a"]
    yes = run([*wifi, f"touch {ran}"], to_wifi + ["a"])[2]
    assert ran.exists()
    ran.unlink()
    failed = run([*wifi, f"touch {ran}; exit 1"], to_wifi + ["a"])[2]
    ran.unlink()
    no = run([*wifi, f"touch {ran}"], to_wifi + ["right", "a"])[2]
    assert not ran.exists()
    assert len({yes[-1], failed[-1], no[-1]}) == 3 and yes[-2] == failed[-2], "the question, then three answers"
    assert run([*wifi, "true"], path + ["a", "a"])[0] == 0
    # With the Scraper app and Wi-Fi it asks once about pictures, Yes chosen, and hands the answer back.
    scraper = ["--has", "wifi,scraper", "--wifi-screen", "true"]
    for presses, wanted in ((["a"], "pictures on\n"), (["right", "a"], "pictures off\n")):
        assert run(scraper, to_wifi + ["right", "a", "a"] + presses)[1] == wanted
    assert "pictures" not in run(["--has", "scraper"], path + ["a"])[1]
    assert run([*wifi, f"touch {ran}"], to_wifi + ["skip"])[0] == 0 and not ran.exists()
    # Without Wi-Fi chosen for the card there is nothing about it, also when the caller has its screen.
    assert run(["--wifi-screen", "true"], path)[2] == screens
    # The store only on a card that has it: one more line, worded by whether there is Wi-Fi.
    assert run(["--has", "store"], path)[0] is None
    stored = run(["--has", "store"], path + ["a"])
    assert stored[0] == 0
    with_wifi = run(["--has", "store,wifi"], path[:6])[2]
    assert stored[2][6] != screens[6] and stored[2][6] != with_wifi[6]
    # The games: the quail looks in the menu's own list of them. No list yet: not a word (above).
    # Empty: the steps, all on one screen, with File sharing's way only on a card that has it
    # and Wi-Fi. Games there: one line.
    catalog = folder / "catalog"

    def listed(games, flags=()):
        catalog.write_bytes(b"BIRDCAT\0" + bytes(16) + games.to_bytes(4, "little") + bytes(100))
        status, _, screens = run(list(flags), path + ["a"])
        assert status == 0, status
        return screens[-3]          # the line before Bye

    env["WELCOME_CATALOG"] = str(catalog)
    steps, some = listed(0), listed(7)
    assert len({steps, some, screens[-2]}) == 3
    assert listed(0, ["--has", "sharing"]) == steps
    catalog.write_bytes(b"not a list")
    assert run([], path)[0] == 0
    env["WELCOME_CATALOG"] = str(folder / "no-list")
    # Nobody asked for a language yet: a list before the quail comes. A takes the marked one,
    # English at first, B takes English, and the talk begins.
    for presses, code in ((["a"], ""), (["down", "a"], "es"), (["down", "b"], ""), (["up", "a"], "ko")):
        status, said, shots = run(["--language"], presses)
        assert said == f"language {code}\n" and status is None and shots[-1] != shots[0], (presses, said)
    assert run(["--language"], ["skip"])[:2] == (0, "")
    # Where Tangi's lines are filed he talks; where only a welcome is, one word of it and no English.
    english = run([], [])[2][0]
    for code in ("es", "pt", "fr", "de", "it", "ru", "zh", "ja", "ko"):
        env["KIT_LANGUAGE"] = code
        status, _, shots = run(["--has", "wifi", "--wifi-screen", "true"], ["a"])
        assert shots[0] != english, code
        assert (status is None) == (code in ("es", "pt")) and status in (None, 0), (code, status)
    env["KIT_LANGUAGE"] = ""
    # Skip is SELECT + START, neither one alone.
    assert run([], ["skip"])[:2] == (0, "")
    assert run([], ["start", "select"])[0] is None
    # A part the card lacks is never mentioned.
    full = run(["--has", "wifi,books"], path)[2]
    assert [a != b for a, b in zip(full[:-1], screens[:-1])].count(True) == 1
    # Read again: the two full lists, B on the first one leaves.
    status, said, again = run(["--again", "--language"], ["a"])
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
    assert run([], ["a", "menu", "a", "b", "a"])[0] is None
    assert run([], ["skip"])[0] == 0
    env["WELCOME_STILL"] = "1"
    # A card without a language file has nothing to ask.
    for file in words.iterdir():
        file.unlink()
    assert run(["--language"], ["a"])[1] == ""
print("ok - the welcome's talk, skip and language")

# The supervisor opens it for the menu and writes down what was answered.
supervisor = (ROOT / "kernel/rocknix/stock-root/supervisor.sh").read_text()
function = supervisor[supervisor.index("\nrun_welcome() {") + 1:]
function = function[:function.index("\n}\n") + 3]
with tempfile.TemporaryDirectory() as folder:
    folder = pathlib.Path(folder)
    welcome, state, asked = folder / "welcome", folder / "state", folder / "asked"
    state.mkdir()
    welcome.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >"$ASKED"\nprintf "$SAYS"\nexit "$EXIT"\n')
    welcome.chmod(0o755)

    def opened(says, exit=0, address="welcome"):
        subprocess.run(["bash", "-euc", function + f"uptime_now() {{ :; }}; run_welcome {address}"], check=True,
                       stdout=subprocess.DEVNULL, env={
            "PATH": os.environ["PATH"], "WELCOME": str(welcome), "WELCOME_STATE": str(state),
            "WELCOME_ANSWERS": str(folder / "answers"), "INPUT_TESTER": "tester", "BLUETOOTH": str(folder / "none"),
            "APPS_LIST": str(folder / "none"), "ASKED": str(asked), "SAYS": says, "EXIT": str(exit)})
        return asked.read_text(), {f.name: f.read_text() for f in state.iterdir()}

    flags, files = opened("language fr\\npictures off\\n")
    assert "--language" in flags and files == {"language": "fr", "pictures": "off"}, (flags, files)
    flags, files = opened("language ../x\\npictures on\\n")
    assert "--language" not in flags and files["language"] == "fr", (flags, files)
    assert opened("", 1)[1]["welcome"] == "1\n"      # taken away: it comes again
    (state / "welcome").unlink()
    (state / "language").unlink()
    flags, files = opened("", 1, "welcome-again")       # from Manage: no list, no mark
    assert "--language" not in flags and "welcome" not in files, (flags, files)
print("ok - the supervisor opens the welcome and keeps its answers")
