#!/usr/bin/env python3
"""Manage > Software > Emulators (tools/system/emulators.py) against a made-up
card, a screen that answers from a script and an updater that only notes what it
was asked."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[3]
SCREEN = ROOT / "tools/system/emulators.py"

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
UPDATER = """import os, pathlib, sys
here = pathlib.Path(os.environ["TEST"])
with (here / "asked").open("a") as log:
    log.write(" ".join(sys.argv[2:]) + "\\n")
data = pathlib.Path(os.environ["BIRD_DATA"])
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
    asked, shown = run(tmp, data, release, "row 0", "yes", "back")
    assert asked == [] and "DELETE GAME SAVE FILES TOO?" in shown
    assert "2 GAMES" in shown  # the first person's and player 2's

    # No, the first row: the part goes, every save stays.
    asked, _ = run(tmp, data, release, "row 0", "yes", "row 0")
    assert asked == ["delete arcade"]
    assert (data / "Saves/fbneo_p2/ARCADE/a.zip/a.srm").exists()

    # Added again, then deleted with its saves: its own folders only, of everybody.
    asked, _ = run(tmp, data, release, "row 0", "yes")
    assert asked == ["add arcade"]
    asked, _ = run(tmp, data, release, "row 0", "yes", "row 1")
    assert asked == ["delete arcade"]
    assert not list(data.glob("**/fbneo_p2*"))
    assert (data / "Saves/gambatte_p2/GB/b.gb/b.srm").exists()

    # DS keeps its saves elsewhere, so nothing is asked about them.
    asked, shown = run(tmp, data, release, "row 1", "yes")
    assert asked == ["delete ds"] and "SAVE FILES" not in shown

    # PortMaster has a row, and says what goes with it.
    asked, shown = run(tmp, data, release, "row 2", "yes")
    assert asked == ["delete portmaster-runtime"] and "32-bit ports go with it" in shown, shown

    # What comes along is said: the other part of a pair, and a part that failed.
    with (release / "update/parts.tsv").open("a") as rows:
        rows.write("compat32\t32-bit ports\nscummvm\tScummVM\nscummvm-cjk\tScummVM fonts\n")
    (data / "Bird/runtime/v1.build.json").write_text(json.dumps(
        {"packs": {"compat32": [], "scummvm": [], "scummvm-cjk": []}}))
    asked, shown = run(tmp, data, release, "row 0", "yes")
    assert asked == ["add compat32"] and "PortMaster comes with it" in shown, shown
    os.environ["FAILS"] = "scummvm-cjk"
    asked, shown = run(tmp, data, release, "row 1", "yes", "ok")
    del os.environ["FAILS"]
    assert asked == ["add scummvm", "add scummvm-cjk"] and "PART OF IT IS MISSING" in shown, shown

    # A guest changes nothing.
    (data / "Bird/state").mkdir(parents=True, exist_ok=True)
    (data / "Bird/state/player").write_text("guest\n")
    asked, shown = run(tmp, data, release, "ok")
    assert asked == [] and "NOT AS A GUEST" in shown

print("PASS the emulators screen deletes and adds the big ones, and asks about saves")
