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

    def run(flags, presses, listen=False):
        """The exit status (None: still up), what it printed and each screen."""
        app = try_app.App([str(binary), *flags], env=env, stdout=subprocess.PIPE, text=True)
        app.settle(0.3)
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
        if running and not listen:  # nothing more is asked of it, and a bird that moves never rests
            app.process.terminate()
        status = app.end()
        return None if running else status, app.process.stdout.read(), screens

    # MENU tried and its box closed, then on with A: nine lines on a bare card with no list of
    # games yet.
    path = ["a", "menu", "b"] + ["a"] * 7
    status, said, screens = run([], path)
    assert status == 0 and said == "" and len(set(screens[:-1])) == len(path), status
    assert run([], path[:-1])[0] is None
    # MENU left alone is one line shorter.
    later = run([], ["a", "a"])[2]
    assert later[2] == screens[4] and later[2] != screens[3]
    # B goes back one line.
    back = run([], ["a", "a", "b"])[2]
    assert back[3] == screens[1]
    # MENU never counts as next: its box opens, A does nothing there, and MENU or B closes it.
    box = run([], ["a", "menu", "a", "down", "menu"])[2]
    assert box[2] == screens[2] == box[3] != box[4] and box[5] == screens[3]
    # On any other line it comes back to that line.
    again_here = run([], ["menu", "b"])[2]
    assert again_here[1] != again_here[0] == again_here[2]
    assert run([], ["menu", "skip"])[:2] == (0, "")
    to_save = path[:-2]
    # With Wi-Fi and its screen the quail asks, its one question. Yes runs the screen and hears how
    # it went, No does not run it.
    ran = folder / "ran"
    wifi = ["--has", "wifi", "--wifi-screen"]
    to_wifi = ["a", "menu", "b", "a", "a", "a", "a"]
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
        # On the card at once, while the talk goes on: the scraper's own word.
        auto = folder / "auto"
        status, _, _ = run([*scraper, "--pictures-file", str(auto)], to_wifi + ["right", "a", "a"] + presses)
        assert status is None and auto.read_text() == wanted.split()[1] + "\n" and not list(folder.glob("*.new"))
    assert "pictures" not in run(["--has", "scraper"], path + ["a"])[1]
    assert run([*wifi, f"touch {ran}"], to_wifi + ["skip"])[0] == 0 and not ran.exists()
    # Without Wi-Fi chosen for the card there is nothing about it, also when the caller has its screen.
    assert run(["--wifi-screen", "true"], path)[2] == screens
    # The store only on a card that has it: one more line, worded by whether there is Wi-Fi.
    assert run(["--has", "store"], path)[0] is None
    stored = run(["--has", "store"], path + ["a"])
    assert stored[0] == 0
    with_wifi = run(["--has", "store,wifi"], path[:7])[2]
    assert stored[2][7] != screens[7] and stored[2][7] != with_wifi[7]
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
    chosen = folder / "language"
    status, _, _ = run(["--language", "--language-file", str(chosen)], ["down", "a"])
    assert status is None and chosen.read_text() == "es" and not list(folder.glob("*.new"))
    # A screen that won't open is not "taken away": the caller doesn't ask for it again.
    assert subprocess.run([str(binary)], env={**os.environ, "KIT_FB": str(folder / "none")}).returncode == 3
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
    # Here: the media line, and the box's Wi-Fi row.
    assert [a != b for a, b in zip(full[:-1], screens[:-1])].count(True) == 2
    # Read again: the two full lists, B on the first one leaves.
    status, said, again = run(["--again", "--language"], ["a"])
    assert status is None and said == "" and again[0] != again[1]
    assert run(["--again"], ["a", "a"])[:2] == (0, "") and run(["--again"], ["b"])[:2] == (0, "")
    assert run(["--again", "--has", "wifi,bluetooth,books,wifi-update"], [])[2][0] != again[0]
    # Asked to leave before the person was through: show it again another time.
    app = try_app.App([str(binary)], env=env)
    app.settle(0.3)
    assert app.end(timeout=0.5) == 124 and app.process.returncode == 1
    # The words type in: a press shows them all and goes nowhere. The voice was worked out, at the
    # menu's loudness. The 3D quail moves by itself, also when pressed in the middle of a hop.
    del env["WELCOME_STILL"]
    sound = folder / "sound"
    sound.unlink()
    status, said, screens = run([], ["a", "a"], listen=True)
    assert screens[1] != screens[0] and screens[2] != screens[1] and status is None
    samples = memoryview(sound.read_bytes()).cast("h")
    assert 0 < max(samples) <= 7000 and min(samples) >= -7000, (max(samples), min(samples))
    assert run([], ["a", "menu", "b", "a", "b", "a"])[0] is None
    assert run([], ["skip"])[0] == 0
    # A while it flies in: it is there, and the whole first line with it (the rows under its perch).
    at_once = run([], ["a"])[2][1]
    env["WELCOME_STILL"] = "1"
    still = run([], [])[2][0]
    rows = slice(265 * 720 * 4, 400 * 720 * 4)
    assert bytes(at_once)[rows] == bytes(still)[rows]
    # A card without a language file has nothing to ask.
    for file in words.iterdir():
        file.unlink()
    assert run(["--language"], ["a"])[1] == ""
print("ok - the welcome's talk, skip and language")

# The supervisor opens it for the menu. It writes its own answers as they are given.
supervisor = (ROOT / "kernel/rocknix/stock-root/supervisor.sh").read_text()
function = supervisor[supervisor.index("\nrun_welcome() {") + 1:]
function = function[:function.index("\n}\n") + 3]
for name in ("radio_free", "wifi_page_stop"):
    at = supervisor.index(f"\n{name}() {{") + 1
    function = supervisor[at:supervisor.index("\n}\n", at) + 3] + function
with tempfile.TemporaryDirectory() as folder:
    folder = pathlib.Path(folder)
    welcome, state, asked, stops = folder / "welcome", folder / "state", folder / "asked", folder / "stops"
    state.mkdir()
    welcome.write_text('#!/bin/sh\nprintf "%s\\n" "$@" >"$ASKED"\n[ -z "$WIFI" ] || : >"$WELCOME_WIFI"\nexit "$EXIT"\n')
    network = folder / "network"
    network.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >>"$STOPS"\n')
    for file in (welcome, network):
        file.chmod(0o755)
    (folder / "apps").write_text("row\tscraper\tSCRAPER\n")
    function = function.replace("/usr/sbin/NetworkManager", str(welcome)).replace("/flash/bird/bird-network.sh", str(network))

    def opened(exit=0, address="welcome", wifi=""):
        stops.unlink(missing_ok=True)
        script = f"jobs_stop() {{ :; }}; uptime_now() {{ :; }}; {function}run_welcome {address}; wait"
        subprocess.run(["bash", "-euc", script], check=True, stdout=subprocess.DEVNULL, env={
            "PATH": os.environ["PATH"], "WELCOME": str(welcome), "WELCOME_STATE": str(state),
            "WELCOME_WIFI": str(folder / "wifi"), "WELCOME_LANDED": str(folder / "landed"), "AFTER_HOMES": str(folder / "homes"), "INPUT_TESTER": "tester",
            "BLUETOOTH": str(folder / "none"), "APPS_LIST": str(folder / "apps"), "ASKED": str(asked),
            "PAGE_RADIO": str(folder / "page-radio"), "STOPS": str(stops), "EXIT": str(exit), "WIFI": wifi})
        return (asked.read_text().split("\n"), (state / "welcome").exists(),
                stops.read_text() if stops.exists() else "")

    flags, mark, stopped = opened()
    assert str(state / "language") in flags and str(folder / "homes/scraper/auto") in flags, flags
    assert not mark and not stopped, (mark, stopped)      # no Wi-Fi screen, nothing to stop
    assert opened(wifi="1")[2] == "stop page\n" and not (folder / "wifi").exists()
    assert opened(3)[1] is False                          # it can't open: not at every start
    assert opened(1)[1]                                   # taken away: it comes again
    (state / "welcome").unlink()
    flags, mark, _ = opened(1, "welcome-again")           # from Settings: no list, no mark
    assert "--language" not in flags and not mark, flags
    (state / "language").write_text("fr")
    assert "--language" not in opened()[0]
print("ok - the supervisor opens the welcome, keeps the mark right and stops only the Wi-Fi it opened")
