#!/usr/bin/env python3
"""Random journals through the real reader (apps/playtime/playtime.c) and through `read` in model.blood.

usage: replay.py [--runs N] [--seed N]    needs Blood and a C compiler; seconds"""
# SPDX-License-Identifier: GPL-2.0-or-later
import argparse
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DAY = 1797897600        # 2026-12-22 00:00 UTC
ADDRESS = {"Game(1)": "/storage/roms/gba/One.gba", "Game(2)": "/storage/roms/gba/Two.gba", "Port(1)": "/storage/roms/ports/Three.sh",
           "Media": "/storage/bird-data/MEDIA/film.mkv", "PortMaster": "app:portmaster"}


def journal(chance):
    """(lines, is it the running boot, its uptime now, its clock now): mostly in the order a handheld writes them."""
    up, lines, clock = 0, [], chance.choice([DAY - 3000, DAY + 40000, DAY + 85000, 1000])
    for _ in range(chance.randint(1, 14)):
        up += chance.choice([0, 1, 30, 600, 3000])
        if chance.random() < .1:
            clock = DAY + 50000 - up        # set over Wi-Fi
        kind = chance.choice("uggeeswaq")
        rest = chance.choice(["2", "3"]) if kind == "u" else chance.choice(list(ADDRESS)) if kind == "g" else ""
        lines.append((kind, rest, up, clock + up))
    live = chance.random() < .6
    return lines, live, up + chance.choice([0, 5, 4000]), clock + up


def real(program, folder, run, person):
    lines, live, now, epoch = run
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir()
    (folder/"play-log").write_text("".join(
        f"\n{kind} 00000001 {up} {at}{' ' + ADDRESS.get(rest, rest) if rest else ''}\n" for kind, rest, up, at in lines))
    (folder/"player").write_text(f"{person}\n")
    env = dict(os.environ, TZ="UTC", BIRD_PLAYTIME_STATE=str(folder), BIRD_HOME=str(folder),
               BIRD_PLAYTIME_BOOT="00000001" if live else "00000002", BIRD_PLAYTIME_UPTIME=str(now if live else 0),
               BIRD_PLAYTIME_EPOCH=str(epoch if live else DAY + 43200))
    said = subprocess.run([program, "report"], env=env, text=True, capture_output=True, check=True).stdout
    return said


def main():
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--runs", type=int, default=300)
    ask.add_argument("--seed", type=int, default=1)
    args = ask.parse_args()
    chance = random.Random(args.seed)
    with tempfile.TemporaryDirectory() as folder:
        top = Path(folder)
        subprocess.run(["cc", "-std=c11", "-O1", "-w", "-o", top/"playtime", ROOT/"apps/playtime/playtime.c"], check=True)
        model = top/"model"
        shutil.copytree(HERE, model, ignore=shutil.ignore_patterns(".blood", "*_tests.blood"))
        tests = ["namespace playtime\n"]
        for n in range(args.runs):
            run, person = journal(chance), chance.choice([1, 1, 2])
            lines, live, now, epoch = run
            said = [row.split("\t") for row in real(top/"playtime", top/"state", run, person).splitlines()]
            game = next((r for r in said if r[0] == "game" and r[7] == ADDRESS["Game(1)"]), None)
            total, starts, last = (int(game[1]), int(game[4]), int(game[5])) if game else (0, 0, 0)
            day = next((r for r in said if r[0] == "day" and r[1] == "20261222"), None)
            screen, play = (int(day[2]), int(day[3])) if day else (0, 0)
            text = ", ".join("Line { mark: %s, up: %d, epoch: %d }" % (
                ".U(%s)" % rest if kind == "u" else ".G(.%s)" % rest if kind == "g" else "." + kind.upper(), up, at)
                for kind, rest, up, at in lines)
            tests.append(f'''test "run {n}" {{
    let s = read([{text}], .{{ now: {f".Some({now})" if live else ".None"}, epoch: {epoch}, person: {person},
        midnight: {DAY}, tomorrow: {DAY + 86400} }})
    assert s.seconds == {total}
    assert s.starts == {starts}
    let last: u64 = if s.last is .Some(at) {{ at }} else {{ 0 }}
    assert last == {last}
    assert s.day_screen == {screen}
    assert s.day_play == {play}
}}
''')
        (model/"replay_tests.blood").write_text("\n".join(tests))
        done = subprocess.run(["blood", "test", "--show-output", "--timeout=580"], cwd=model, text=True, capture_output=True)
        said = done.stdout + done.stderr
        end = [line for line in said.splitlines() if "executed=" in line][-1:] or [said[-3000:]]
        print("\n".join([line for line in said.splitlines() if "assert failed" in line][:8] + end))
        if done.returncode and os.environ.get("KEEP"):
            shutil.copy(model/"replay_tests.blood", os.environ["KEEP"])
    return done.returncode


if __name__ == "__main__":
    sys.exit(main())
