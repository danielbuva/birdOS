"""External current-program adapters for library state and playtime."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import json


def run_playtime(root, work, fixture, clock, expected_by_player):
    """Build the complete native CLI; run with only a disposable home/card."""
    program = work / "bird-playtime"
    subprocess.run(
        [os.environ.get("CC", "cc"), "-std=c11", "-O1", "-o", str(program),
         str(root / "apps/playtime/playtime.c")],
        check=True, timeout=60,
    )
    state, home = work / "state", work / "home"
    state.mkdir()
    home.mkdir()
    for source in fixture.iterdir():
        if source.name in ("play-log", "playtime-totals"):
            shutil.copyfile(source, (state if source.name == "play-log" else home) / source.name)
    env = dict(os.environ, LC_ALL="C.UTF-8", TZ=clock["timezone"],
               BIRD_HOME=str(home), BIRD_PLAYTIME_STATE=str(state),
               BIRD_PLAYTIME_BOOT=clock["boot"],
               BIRD_PLAYTIME_UPTIME=str(clock["uptime"]),
               BIRD_PLAYTIME_EPOCH=str(clock["epoch"]))
    reports = {}
    for player in expected_by_player:
        # First-player absence is the normal default; the non-first selection
        # is an explicit fixture input. No live profile program is called.
        if player != "1":
            (state / "player").write_text(player + "\n", encoding="ascii")
        result = subprocess.run([str(program), "report"], env=env, capture_output=True,
                                check=True, encoding="utf-8", timeout=30)
        report = {"days": {}, "games": {}}
        for line in result.stdout.splitlines():
            parts = line.split("\t")
            if parts[0] == "day" and len(parts) == 4:
                report["days"][parts[1]] = [int(parts[2]), int(parts[3])]
            elif parts[0] == "game" and len(parts) == 8:
                report["games"][parts[7]] = [*map(int, parts[1:6]), parts[6]]
            else:
                raise AssertionError(f"Unexpected report record: {line!r}")
        reports[player] = report
    return reports


def run_library_index(root, work, fixture, meaning):
    """Index ordinary fictional references and return visible persisted marks."""
    card = work / "card"
    shutil.copytree(fixture, card)
    folder = card / "ROMS" / "SNES"
    folder.mkdir(parents=True)
    names = meaning["fictional_files"] + [
        f"Example {i:04}.sfc" for i in range(meaning["numbered_files"])
    ]
    expected_marks = {}
    for name in names:
        # Only address placeholders; not runnable game programs.
        payload = f"Original address-only fixture: {name}\n".encode("utf-8")
        path = folder / name
        path.write_bytes(payload)
        expected_marks["/storage/roms/SNES/" + name] = [
            len(payload), path.stat().st_mtime_ns, hashlib.sha256(payload).hexdigest()
        ]
    stored = {p.relative_to(card): p.read_bytes()
              for p in (card / "Bird").rglob("*") if p.is_file()}
    subprocess.run(
        [sys.executable, "-B", str(root / "bird-library-index.py"),
         "--no-normalize", "--no-patches", str(card)],
        check=True, capture_output=True, encoding="utf-8", timeout=60,
    )
    marks = json.loads((card / "Bird/library/address-marks.json").read_text(encoding="utf-8"))
    return marks, expected_marks, stored, {
        p: (card / p).read_bytes() for p in stored
    }
