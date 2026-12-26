#!/usr/bin/env python3
"""On the unit, shadow.sh on, then lab.sh on.   two-saves.py GAME LABEL [ROUNDS]

How long does a game stand still when a player saves, and when they save again at once? In a saved
scene of a game from pace2.py, in turn: one save, two saves 0.1 s apart, two saves 0.6 s apart.
The states go to a folder of their own ON THE CARD, because what the second save waits for is the
first one reaching it. run.so tells when each picture of the game was made; the longest time
between two of them after a press is the hold a player feels.
"""
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import threading
import time

LAB = "/run/bird-lab/"
OWN = "/storage/bird-data/bird-lab-saves"
GAPS = (None, 0.1, 0.6)


class Folder(threading.Thread):
    """When each state got its own name, and its size."""

    def __init__(self, path):
        super().__init__(daemon=True)
        self.path, self.seen, self.go = path, {}, True

    def look(self):
        for entry in os.scandir(self.path):
            if re.search(r"\.state\d*$", entry.name):
                try:
                    stat = entry.stat()
                except OSError:
                    continue
                key = entry.name, stat.st_mtime_ns, stat.st_size
                if key not in self.seen:
                    self.seen[key] = time.monotonic()

    def run(self):
        while self.go:
            self.look()
            time.sleep(0.005)


def press(send, folder, gap):
    """One round. The times of the presses, and the states that arrived."""
    folder.look()
    before = set(folder.seen)
    at = [time.monotonic()]
    send()
    if gap is not None:
        time.sleep(gap)
        at.append(time.monotonic())
        send()
    end = time.monotonic() + 8
    while len(set(folder.seen) - before) < len(at) and time.monotonic() < end:
        time.sleep(0.01)
    time.sleep(2)
    new = sorted((folder.seen[key], key[0], key[2]) for key in set(folder.seen) - before)
    return dict(gap=gap, at=at, states=new)


def hold(runs, at, until):
    """Longest time between two pictures after a press, in ms, and the usual one before it."""
    near = [t for t in runs if at - 0.05 <= t <= until]
    usual = [b - a for a, b in zip(runs, runs[1:]) if at - 2 <= a < at - 0.1]
    gaps = [b - a for a, b in zip(near, near[1:])]
    return (round(max(gaps) * 1000, 1) if gaps else None,
            round(statistics.median(usual) * 1000, 1) if usual else None)


def judge(rounds, sound):
    """Adds each press's hold and each state's arrival. sound: the text of run.so's aud.txt."""
    runs = [int(line.split()[1]) / 1e6 for line in sound.splitlines() if line[:2] == "R "]
    for one in rounds:
        ends = one["at"][1:] + [one["at"][-1] + 3]
        found = [hold(runs, at, end) for at, end in zip(one["at"], ends)]
        one["held_ms"], one["usual_ms"] = [f[0] for f in found], found[0][1]
        one["arrived_ms"] = [round((t - one["at"][0]) * 1000) for t, _, _ in one["states"]]
        one["kept"] = len(one["states"]) == len(one["at"])
        one["states"] = [(name, size) for _, name, size in one["states"]]
        del one["at"]
    return rounds


def main():
    game, label = sys.argv[1:3]
    count = int(sys.argv[3]) if len(sys.argv) > 3 else 5
    sys.argv = ["pace2.py", game, "1", "f1416"]
    sys.path.insert(0, LAB)
    import pace2 as p
    where = os.path.dirname(p.find()[0])
    places = [where, where.replace("/storage/bird-data/", "/run/bird-data/", 1)]
    if subprocess.run(["grep", "-q", "bird-shadow.* /storage/bird-data/States ", "/proc/self/mountinfo"]).returncode:
        raise SystemExit("shadow.sh first")
    if os.path.exists(OWN):
        raise SystemExit(OWN + " is left from another run: look at it first")
    shutil.copytree(where, OWN)
    laid = []
    try:
        for place in places:
            if os.path.isdir(place):
                subprocess.run(["mount", "--bind", OWN, place], check=True)
                laid.append(place)
        with open(LAB + "mode", "w") as mode:
            mode.write("run.so\n")
        open(LAB + "env", "w").close()

        def body(out):
            out["presses"] = []
            time.sleep(10)
            folder = Folder(where)
            folder.start()
            out["rounds"] = [press(lambda: p.udp(b"SAVE_STATE\n"), folder, gap)
                             for _ in range(count) for gap in GAPS]
            folder.go = False
            time.sleep(3)
            out["rounds"] = judge(out["rounds"], p.r(LAB + "aud.txt"))

        out = p.session("f1416", body)
        for one in out["rounds"]:
            print(json.dumps(dict(game=game, label=label, **one)), flush=True)
    finally:
        open(LAB + "mode", "w").close()
        for place in reversed(laid):
            subprocess.run(["umount", place], check=True)
        shutil.rmtree(OWN)


if __name__ == "__main__":
    main()
