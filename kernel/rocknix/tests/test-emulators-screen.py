#!/usr/bin/env python3
"""Settings > Applications > Emulators (tools/system/emulators.py) against a made-up
card, a screen that answers from a script and an updater that only notes what it
was asked."""
import importlib
import json
import os
import pathlib
import runpy
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[3]
SCREEN = ROOT / "tools/system/emulators.py"
sys.path.insert(0, str(ROOT / "apps/kit"))
import try_app  # noqa: E402

ASK = """#!/usr/bin/env python3
import os, pathlib, sys
here = pathlib.Path(os.environ["TEST"])
for line in sys.stdin:
    with (here / "shown").open("a") as log:
        log.write(line)
    kind = line.split("\\t")[0]
    if kind == "progress":
        continue
    answers = (here / "answers").read_text().splitlines()
    (here / "answers").write_text("\\n".join(answers[1:]))
    print(answers[0] if answers else "back", flush=True)
"""
UPDATER = """import os, pathlib, sys, time
here = pathlib.Path(os.environ["TEST"])
with (here / "asked").open("a") as log:
    log.write(" ".join(sys.argv[2:]) + "\\n")
data = pathlib.Path(os.environ["BIRD_DATA"])
time.sleep(float(os.environ.get("SLOW", 0)))
if sys.argv[3:] and sys.argv[3] == os.environ.get("FAILS"):
    sys.exit(1)
if sys.argv[2] != "forget":
    pack = data / "Bird/runtime/v1/packs" / (sys.argv[3] + ".birdpack")
    pack.unlink() if sys.argv[2] == "delete" else pack.write_text("x")
"""


def card(tmp):
    data, release = tmp / "data", tmp / "release"
    (data / "Bird/runtime/v1/packs").mkdir(parents=True)
    (data / "Bird/runtime/v1.build.json").write_text(json.dumps({"packs": {"arcade": [], "ds": [], "portmaster-runtime": []}}))
    for part in ("arcade", "ds", "portmaster-runtime"):
        (data / f"Bird/runtime/v1/packs/{part}.birdpack").write_text("x")
    (release / "update").mkdir(parents=True)
    (release / "update/parts.tsv").write_text(
        "arcade\tArcade\ncore-gambatte\tGame Boy\nds\tDS\nretroarch\tRetroArch\nportmaster-runtime\tPortMaster\n")
    (release / "update/handheld.py").write_text(UPDATER)
    for path in ("Saves/fbneo_p2/ARCADE/a.zip/a.srm", "States/fbneo_p2_s1/ARCADE/a.zip/a.state",
                 "Saves/gambatte_p2/GB/b.gb/b.srm", "Bird/players/2/Saves/fbneo_p2/ARCADE/a.zip/a.srm"):
        (data / path).parent.mkdir(parents=True, exist_ok=True)
        (data / path).write_text("save")
    (tmp / "ask").write_text(ASK)
    (tmp / "ask").chmod(0o755)
    (tmp / "cmdline").write_text("quiet bird_release=v1\n")
    return data, release


def run(tmp, data, release, *answers):
    (tmp / "answers").write_text("\n".join(answers))
    for name in ("asked", "shown"):
        (tmp / name).write_text("")
    env = dict(os.environ, TEST=str(tmp), BIRD_DATA=str(data), BIRD_REAL_DATA=str(data),
               BIRD_CMDLINE=str(tmp / "cmdline"), BIRD_ASK=str(tmp / "ask"))
    subprocess.run([sys.executable, str(SCREEN), str(release)], env=env, check=True, timeout=60,
                   stdout=subprocess.DEVNULL)
    return (tmp / "asked").read_text().split("\n")[:-1], (tmp / "shown").read_text()


with tempfile.TemporaryDirectory() as directory:
    tmp = pathlib.Path(directory)
    data, release = card(tmp)
    # Only the big ones have a row: no small emulator, no RetroArch.
    asked, shown = run(tmp, data, release)
    assert asked == [] and "RetroArch" not in shown and "Game Boy" not in shown
    assert "Arcade\tON CARD\tDS\tON CARD\tPortMaster\tON CARD" in shown, shown

    # B at the question about saves gives the whole delete up.
    asked, shown = run(tmp, data, release, "row\t0", "yes", "back")
    assert asked == [] and "DELETE GAME SAVE FILES TOO?" in shown
    assert "2 GAMES" in shown  # the first person's and player 2's

    # No, the first row: the part goes, every save stays.
    asked, _ = run(tmp, data, release, "row\t0", "yes", "row\t0")
    assert asked == ["delete arcade"]
    assert (data / "Saves/fbneo_p2/ARCADE/a.zip/a.srm").exists()

    # Added again, then deleted with its saves: its own folders only, of everybody.
    asked, shown = run(tmp, data, release, "row\t0", "x\t0", "yes")
    assert asked == ["add arcade"] and "Arcade\tNOT ADDED" in shown and "Arcade\tTO BE ADDED" in shown, shown
    asked, _ = run(tmp, data, release, "row\t0", "yes", "row\t1")
    assert asked == ["delete arcade"]
    assert not list(data.glob("**/fbneo_p2*"))
    assert (data / "Saves/gambatte_p2/GB/b.gb/b.srm").exists()

    # DS keeps its saves elsewhere, so nothing is asked about them.
    asked, shown = run(tmp, data, release, "row\t1", "yes")
    assert asked == ["delete ds"] and "SAVE FILES" not in shown

    # PortMaster has a row, and says what goes with it.
    asked, shown = run(tmp, data, release, "row\t2", "yes")
    assert asked == ["delete portmaster-runtime"] and "32-bit ports go with it" in shown, shown

    # What comes along is said: the other part of a pair, and a part that failed.
    with (release / "update/parts.tsv").open("a") as rows:
        rows.write("compat32\t32-bit ports\nscummvm\tScummVM\nscummvm-cjk\tScummVM fonts\n")
    (data / "Bird/runtime/v1.build.json").write_text(json.dumps(
        {"packs": {"compat32": [], "scummvm": [], "scummvm-cjk": []}}))
    asked, shown = run(tmp, data, release, "row\t0", "x\t0", "yes")
    assert asked == ["add compat32"] and "PortMaster comes with it" in shown, shown
    os.environ["FAILS"] = "scummvm-cjk"
    asked, shown = run(tmp, data, release, "row\t1", "x\t0", "yes", "ok")
    del os.environ["FAILS"]
    assert asked == ["add scummvm", "add scummvm-cjk"] and "PART OF IT IS MISSING" in shown, shown

    # Several at once: A marks and takes the mark off, X adds the marked ones.
    for pack in (data / "Bird/runtime/v1/packs").iterdir():
        pack.unlink()
    asked, shown = run(tmp, data, release, "row\t0", "row\t2", "row\t1", "row\t1", "x\t0", "yes")
    assert asked == ["add compat32", "add scummvm-cjk"] and "ADD 2 EMULATORS?" in shown, asked
    for pack in (data / "Bird/runtime/v1/packs").iterdir():
        pack.unlink()
    (data / "Bird/runtime/v1/packs/scummvm.birdpack").write_text("x")
    # No changes nothing; X with nothing marked does nothing.
    asked, _ = run(tmp, data, release, "x\t0", "row\t0", "x\t0", "back")
    assert asked == [], asked

    # ScummVM's data goes first, so a cut leaves a row that can still be deleted.
    (data / "Bird/runtime/v1/packs/scummvm-cjk.birdpack").write_text("x")
    asked, _ = run(tmp, data, release, "row\t1", "yes")
    assert asked == ["delete scummvm-cjk", "delete scummvm"], asked

    # A system chosen one by one is a row like the big ones, with saves of its own.
    with (release / "update/parts.tsv").open("a") as rows:
        rows.write("core-vice-xvic\tVIC-20\n")
    (data / "Bird/runtime/v1.build.json").write_text(json.dumps({"packs": {"core-vice-xvic": []}}))
    (data / "Bird/runtime/v1/packs/core-vice-xvic.birdpack").write_text("x")
    save = data / "Saves/vice_xvic_p2/VIC20/a.prg/a.srm"
    save.parent.mkdir(parents=True)
    save.write_text("save")
    asked, shown = run(tmp, data, release, "row\t0", "yes", "row\t1")
    assert asked == ["delete core-vice-xvic"] and "VIC-20\tON CARD" in shown, shown
    assert not list(data.glob("Saves/vice_xvic_p2"))
    assert (data / "Saves/gambatte_p2/GB/b.gb/b.srm").exists()

    # The list is the one the build splits out.
    sys.path.insert(0, str(ROOT / "tools/system"))
    alpha = importlib.import_module("alpha-parts")
    screen = runpy.run_path(str(SCREEN), run_name="emulators")
    assert {"core-" + c.replace("_", "-") for c in screen["CHOSEN"]} == alpha.CHOSEN

    # A guest changes nothing.
    (data / "Bird/state").mkdir(parents=True, exist_ok=True)
    (data / "Bird/state/player").write_text("guest\n")
    asked, shown = run(tmp, data, release, "ok")
    assert asked == [] and "NOT AS A GUEST" in shown

# The same screen with the real bird-ask and real button presses: the made-up
# screen above can't see a difference in what the two say to each other.
def press(app, button, wait=True):
    before = app.pixels()
    app.press(button)
    if not wait:
        return
    for _ in range(500):
        time.sleep(0.01)
        if app.pixels() != before:
            time.sleep(0.3)
            return
    raise AssertionError(f"{button} changed nothing on the screen")


def real(directory, steps, slow=0):
    """Arcade on a fresh card, taken to the question about saves. Returns what
    the updater was asked, and whether the saves are still there."""
    tmp = pathlib.Path(tempfile.mkdtemp(dir=directory))
    data, release = card(tmp)
    (tmp / "asked").write_text("")
    app = try_app.App([sys.executable, "-B", str(SCREEN), str(release)], env=dict(
        TEST=str(tmp), BIRD_DATA=str(data), BIRD_REAL_DATA=str(data), SLOW=str(slow),
        BIRD_CMDLINE=str(tmp / "cmdline"), BIRD_ASK=str(pathlib.Path(directory) / "bird-ask")))
    try:
        time.sleep(1)
        press(app, "a")     # DELETE ARCADE?
        press(app, "a")     # yes: DELETE GAME SAVE FILES TOO?
        steps(app)
        time.sleep(2)                   # back at the list
        press(app, "b", wait=False)     # out of it
        assert app.end() == 0
    finally:
        if app.process.poll() is None:
            app.process.kill()
    return (tmp / "asked").read_text(), (data / "Saves/fbneo_p2/ARCADE/a.zip/a.srm").exists()


def presses(*buttons):
    return lambda app: [press(app, b) for b in buttons]


def b_while_deleting(app):
    press(app, "down")
    press(app, "a")                     # yes, delete them
    time.sleep(0.5)
    app.press("b")                      # on the page with no button to offer
    time.sleep(2.5)
    press(app, "a")                     # SAVE FILES KEPT, and the list again


cc = shutil.which("cc")
if not cc:
    print("skip - no compiler, the real buttons were not pressed")
else:
    with tempfile.TemporaryDirectory() as directory:
        subprocess.run([cc, "-o", str(pathlib.Path(directory) / "bird-ask"), *(str(ROOT / "apps/kit" / n) for n in
                        ("bird-ask.c", "bird-kit.c", "qrcodegen.c"))], check=True)
        assert real(directory, presses("a")) == ("delete arcade\n", True)
        assert real(directory, presses("down", "a")) == ("delete arcade\n", False)
        for button in ("b", "x", "y"):
            assert real(directory, presses(button)) == ("", True), button
        assert real(directory, b_while_deleting, slow=1.5) == ("delete arcade\n", True)

print("PASS the emulators screen deletes and adds what has a row, and asks about saves")
