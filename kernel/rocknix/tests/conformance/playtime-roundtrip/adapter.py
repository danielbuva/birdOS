"""External complete-program adapters for ordinary cross-version playtime."""
import os
from pathlib import Path
import subprocess


def build(root, work, revision=None):
    """Build the whole stand-alone CLI, optionally from a pinned earlier tree."""
    tree = root
    if revision is not None:
        # Ask Git for only the earlier application's source directory. Paths
        # are trusted checkout paths, not user-controlled archive inputs.
        tree = work / "historical"
        tree.mkdir()
        archive = subprocess.check_output(
            ["git", "archive", revision, "apps/playtime"], cwd=root, timeout=30,
        )
        subprocess.run(["tar", "-x", "-C", str(tree)], input=archive,
                       check=True, timeout=30)
    program = work / ("old-playtime" if revision else "current-playtime")
    subprocess.run([os.environ.get("CC", "cc"), "-std=c11", "-O1", "-o",
                    str(program), str(tree / "apps/playtime/playtime.c")],
                   check=True, timeout=60)
    return program


def report(program, state, home, player, clock):
    """Read via actual report command, on a clearly selected fictional profile."""
    choice = state / "player"
    choice.write_text(player + "\n", encoding="ascii")
    env = dict(os.environ, LC_ALL="C.UTF-8", TZ=clock["timezone"],
               BIRD_PLAYTIME_STATE=str(state), BIRD_HOME=str(home),
               BIRD_PLAYTIME_BOOT=clock["boot"],
               BIRD_PLAYTIME_UPTIME=str(clock["uptime"]),
               BIRD_PLAYTIME_EPOCH=str(clock["epoch"]))
    run = subprocess.run([str(program), "report"], env=env, check=True,
                         capture_output=True, encoding="utf-8", timeout=30)
    result = {"days": {}, "games": {}}
    for line in run.stdout.splitlines():
        fields = line.split("\t")
        if fields[0] == "day" and len(fields) == 4:
            result["days"][fields[1]] = list(map(int, fields[2:]))
        elif fields[0] == "game" and len(fields) == 8:
            result["games"][fields[7]] = [*map(int, fields[1:6]), fields[6]]
        else:
            raise AssertionError(f"Unexpected report record: {line!r}")
    return result
