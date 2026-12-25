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
if sys.argv[2] != "forget":
    pack = data / "Bird/runtime/v1/packs" / (sys.argv[3] + ".birdpack")
    pack.unlink() if sys.argv[2] == "delete" else pack.write_text("x")
"""


def card(tmp):
    data, release, system = tmp / "data", tmp / "release", tmp / "system"
    (data / "Bird/runtime/v1/packs").mkdir(parents=True)
    (data / "Bird/runtime/v1.build.json").write_text(json.dumps({"packs": {"core-mgba": [], "ds": []}}))
    for part in ("core-mgba", "ds"):
        (data / f"Bird/runtime/v1/packs/{part}.birdpack").write_text("x")
    (release / "update").mkdir(parents=True)
    (release / "update/parts.tsv").write_text(
        "core-mgba\tGame Boy Advance\ncore-gambatte\tGame Boy\nds\tDS\nretroarch\tRetroArch\n")
    (release / "update/handheld.py").write_text(UPDATER)
    (system / "usr/lib/libretro").mkdir(parents=True)
    (system / "usr/lib/libretro/gambatte_libretro.so").write_text("x")
    (data / "Bird/choices.txt").write_bytes(b"bird-choices 1\ncore-mgba\n".ljust(100, b" "))
    for path in ("Saves/mgba_p2/GBA/a.gba/a.srm", "States/mgba_p2_s1/GBA/a.gba/a.state",
                 "Saves/gambatte_p2/GB/b.gb/b.srm", "Bird/players/2/Saves/mgba_p2/GBA/a.gba/a.srm"):
        (data / path).parent.mkdir(parents=True, exist_ok=True)
        (data / path).write_text("save")
    (tmp / "ask").write_text(ASK)
    (tmp / "ask").chmod(0o755)
    (tmp / "cmdline").write_text("quiet bird_release=v1\n")
    return data, release, system


def run(tmp, data, release, system, *answers):
    (tmp / "answers").write_text("\n".join(answers))
    for name in ("asked", "shown"):
        (tmp / name).write_text("")
    env = dict(os.environ, TEST=str(tmp), BIRD_DATA=str(data), BIRD_REAL_DATA=str(data),
               BIRD_SYSTEM=str(system), BIRD_CMDLINE=str(tmp / "cmdline"), BIRD_ASK=str(tmp / "ask"))
    subprocess.run([sys.executable, str(SCREEN), str(release)], env=env, check=True, timeout=60,
                   stdout=subprocess.DEVNULL)
    return (tmp / "asked").read_text().split("\n")[:-1], (tmp / "shown").read_text()


with tempfile.TemporaryDirectory() as directory:
    tmp = pathlib.Path(directory)
    data, release, system = card(tmp)
    choices = data / "Bird/choices.txt"

    # Sorted by name: DS, Game Boy, Game Boy Advance. RetroArch has no row.
    asked, shown = run(tmp, data, release, system)
    assert asked == [] and "RetroArch" not in shown
    assert "DS\tON CARD\tGame Boy\tON\tGame Boy Advance\tON CARD" in shown, shown

    # One in SYSTEM is switched off and on, and the file keeps its size.
    run(tmp, data, release, system, "row 1")
    assert b"\n-core-gambatte\n" in choices.read_bytes() and choices.stat().st_size == 100
    asked, shown = run(tmp, data, release, system, "row 1")
    assert b"gambatte" not in choices.read_bytes() and choices.stat().st_size == 100 and asked == []

    # B at the question about saves gives the whole delete up.
    asked, shown = run(tmp, data, release, system, "row 2", "yes", "back")
    assert asked == [] and "DELETE GAME SAVE FILES TOO?" in shown
    assert "2 GAMES" in shown  # the first person's and player 2's

    # No, the first row: the part goes, every save stays.
    asked, _ = run(tmp, data, release, system, "row 2", "yes", "row 0")
    assert asked == ["delete core-mgba"]
    assert (data / "Saves/mgba_p2/GBA/a.gba/a.srm").exists()

    # Added again, then deleted with its saves: its own folders only, of everybody.
    asked, _ = run(tmp, data, release, system, "row 2", "yes")
    assert asked == ["add core-mgba"]
    asked, _ = run(tmp, data, release, system, "row 2", "yes", "row 1")
    assert asked == ["delete core-mgba"]
    assert not list(data.glob("**/mgba_p2*"))
    assert (data / "Saves/gambatte_p2/GB/b.gb/b.srm").exists()

    # DS keeps its saves elsewhere, so nothing is asked about them.
    asked, shown = run(tmp, data, release, system, "row 0", "yes")
    assert asked == ["delete ds"] and "SAVE FILES" not in shown

    # A guest changes nothing.
    (data / "Bird/state").mkdir(parents=True, exist_ok=True)
    (data / "Bird/state/player").write_text("guest\n")
    asked, shown = run(tmp, data, release, system, "ok")
    assert asked == [] and "NOT AS A GUEST" in shown

print("PASS the emulators screen deletes, adds and switches, and asks about saves")
