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

from host_wait import process_read, process_wait, stop_process, wait_until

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
UPDATER = """import os, pathlib, select, sys
here = pathlib.Path(os.environ["TEST"])
with (here / "asked").open("a") as log:
    log.write(" ".join(sys.argv[2:]) + "\\n")
data = pathlib.Path(os.environ["BIRD_DATA"])
if (here / "continue").exists():
    with (here / "continue").open("r+b", buffering=0) as gate:
        assert select.select([gate], [], [], 10)[0], "no reply to the pending request"
        assert gate.read(1) == b"."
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
    assert asked == ["add arcade"] and "Arcade\tNOT INSTALLED" in shown and "Arcade\tSELECTED" in shown, shown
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

# Run the real bird-ask. Report each completed picture and flushed answer on
# stderr, leaving its conversation with the screen on stdin and stdout.
OBSERVE = r"""
#include <stdio.h>
#include "bird-kit.h"
static int sent(FILE *stream)
{
    int result = fflush(stream);
    if (stream == stdout && !result)
        fputs("answer\n", stderr);
    return result;
}
#define fflush sent
#define kit_open(flags) kit_open((flags) & ~KIT_KEYBOARD)
#define main ask_main
#include "bird-ask.c"
#undef main
static void picture(void)
{
    /* A list has moved its first label and value to the front of rows. */
    if (rows[0] && rows[1])
        fprintf(stderr, "picture\t%s\t%s\n", rows[0], rows[1]);
}
int main(int argc, char **argv)
{
    kit_on_show(picture);
    return ask_main(argc, argv);
}
"""


def expect(app, event):
    def read():
        for line in app.process.stderr:
            if line.startswith(event.encode()):
                return
            if not line.startswith((b"answer\n", b"picture\t")):
                sys.stderr.buffer.write(line)
        raise AssertionError(f"screen closed before {event}")

    process_read(app.process, read, event, seconds=5)


def press(app, button, page):
    before = app.pixels()
    app.press(button, settle=0)
    # Closing a dialog can briefly show the previous page.
    expect(app, "picture\t" + page)
    assert app.pixels() != before, f"{button} changed nothing on the screen"


def real(directory, button, *, erase=False, interrupt=False):
    """Arcade on a fresh card, taken to the question about saves. Returns what
    the updater was asked, and whether the saves are still there."""
    tmp = pathlib.Path(tempfile.mkdtemp(dir=directory))
    data, release = card(tmp)
    (tmp / "asked").write_text("")
    if interrupt:
        os.mkfifo(tmp / "continue")
    app = try_app.App([sys.executable, "-B", str(SCREEN), str(release)], env=dict(
        TEST=str(tmp), BIRD_DATA=str(data), BIRD_REAL_DATA=str(data),
        BIRD_CMDLINE=str(tmp / "cmdline"), BIRD_ASK=str(pathlib.Path(directory) / "bird-ask")),
        stderr=subprocess.PIPE)
    try:
        expect(app, "picture\tArcade\tON CARD")
        press(app, "a", "DELETE ARCADE?")
        press(app, "a", "NO, KEEP THEM")  # DELETE GAME SAVE FILES TOO?
        if erase:
            press(app, "down", "NO, KEEP THEM")
        if interrupt:
            # Keep the request open until bird-ask answers B on the working page.
            with (tmp / "continue").open("r+b", buffering=0) as gate:
                press(app, button, "Arcade\tDELETING")
                wait_until(lambda: (tmp / "asked").read_text() == "delete arcade\n", "delete request", 5)
                app.press("b", settle=0)
                expect(app, "answer")
                gate.write(b".")
                expect(app, "picture\tSAVE FILES KEPT")
        press(app, button, "Arcade\tNOT INSTALLED" if button == "a" else "Arcade\tON CARD")
        app.press("b", settle=0)
        process_wait(app.process, "B to close the emulator list", seconds=5)
    finally:
        if app.process.poll() is None:
            stop_process(app.process)
        app.process.stderr.close()
        status = app.end()
    assert status == 0, f"emulator screen exited with {status}"
    return (tmp / "asked").read_text(), (data / "Saves/fbneo_p2/ARCADE/a.zip/a.srm").exists()


cc = shutil.which("cc")
if sys.platform != "linux":
    print("skip - the real buttons need Linux input and inotify headers")
elif not cc:
    print("skip - no compiler, the real buttons were not pressed")
else:
    with tempfile.TemporaryDirectory() as directory:
        kit = ROOT / "apps/kit"
        source = pathlib.Path(directory) / "observe.c"
        source.write_text(OBSERVE)
        subprocess.run([cc, "-o", pathlib.Path(directory) / "bird-ask", "-I", kit,
                        source, kit / "bird-kit.c", kit / "qrcodegen.c"], check=True)
        assert real(directory, "a") == ("delete arcade\n", True)
        assert real(directory, "a", erase=True) == ("delete arcade\n", False)
        for button in ("b", "x", "y"):
            assert real(directory, button) == ("", True), button
        assert real(directory, "a", erase=True, interrupt=True) == ("delete arcade\n", True)

print("PASS the emulators screen deletes and adds what has a row, and asks about saves")
