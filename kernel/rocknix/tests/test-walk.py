#!/usr/bin/env python3
"""tools/walk/walk.py on a pretend handheld: it finds nothing on a good one, and each fault that is put in."""
import io
import json
from pathlib import Path
import runpy
import struct
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
w = runpy.run_path(str(ROOT/"tools/walk/walk.py"))
Machine, Walk, KEY = w["Machine"], w["Walk"], w["KEY"]
ROWS = w["tree"](ROOT)
NAMES = {v: k for k, v in KEY.items()}
ID = {r["id"]: n for n, r in ROWS.items()}
CARD, RUN = Machine.card, Machine.run
GAMES = [f"/storage/roms/{s}/{g}.x" for s, g in (("GB", "One"), ("SNES", "Two"), ("MD", "Three"))]


class Pretend:
    """Enough of the launcher, the shell and an emulator. BROKEN names what goes wrong."""
    run, card = RUN, CARD

    def __init__(self, broken=""):
        self.broken, self.clock, self.presses = broken, 0.0, 0
        self.pages = {}
        for n, r in ROWS.items():
            if n:
                self.pages.setdefault(r["parent"], []).append(n)
        empty = True    # a page for added apps, on a card that has none, isn't shown, nor a page of such pages
        while empty:
            empty = [n for n, r in ROWS.items() if n and r["kind"] == "page" and not self.pages.get(n) and n in self.pages[r["parent"]]]
            for n in empty:
                self.pages[ROWS[n]["parent"]].remove(n)
        self.view, self.page, self.row = 0, 0, self.pages[0][0]
        self.files = {CARD+"Bird/state/recent.txt": b""}
        self.kept_files, self.choice = {}, {}
        self.app = self.game = None
        self.sessions = self.leak = 0
        self.down, self.chord, self.lit, self.menu = set(), False, True, False
        self.later = []
        self.boot, self.log = "one", []
        self.draw()

    def draw(self):
        self.files[RUN+"bird-launcher-ui-resume"] = struct.pack("<4I", 0x42495247, self.view, self.page, self.row)

    def now(self):
        self.clock += .0005
        for at, do in list(self.later):
            if at <= self.clock:
                self.later.remove((at, do))
                do()
        return self.clock

    def sleep(self, seconds):
        self.clock += seconds
        self.now()

    def around(self):
        return self.pages.get(self.page, []) if self.view == 0 else [0, 1, 2]

    def event(self, device, kind, code, value):
        self.now()
        if device == "gpio-keys-lid":
            self.lit = not value or self.broken == "lid"
            if value and self.broken == "sleep ends game":
                self.game = None
            return
        key = NAMES[code]
        if not value:
            self.down.discard(key)
            return
        self.down.add(key)
        self.presses += 1
        if self.game:
            return self.in_game(key)
        if self.app:
            if key == "B" and self.broken != "stuck app":
                self.app = None
            return
        if self.broken == "lost press" and self.presses == 40:
            return
        rows = self.around()
        if key in "UD" and rows:
            self.row = rows[(rows.index(self.row)+(1 if key == "D" else -1)) % len(rows)]
        elif key == "B":
            if self.view == 3:
                self.view, self.row, self.page = 2, self.page, 0
            elif self.view:
                self.view, self.page, self.row = 0, self.back[0], self.back[1]
            elif self.page:
                self.page, self.row = ROWS[self.page]["parent"], self.page
                if self.broken == "wrong row":
                    self.row = self.pages[self.page][0]
            else:
                self.row = rows[0]
        elif key in "AL":
            self.choose(key)
        self.draw()

    def choose(self, key):
        if self.view == 3 or self.view == 9:
            if key == "A":
                self.play(GAMES[self.page if self.view == 3 else -1] if self.view == 3 else self.recent()[-1])
            return
        if self.view == 2:
            if key == "A":
                self.view, self.page, self.row = 3, self.row, 0
            return
        r = ROWS[self.row]
        if r["kind"] == "setting":
            now = self.choice.get(r["setting"], 0)+(1 if key == "A" else -1)
            if key == "A" or self.broken != "setting stays":
                self.choice[r["setting"]] = now
                path = CARD+"Bird/state/"+r["setting"]
                if now:
                    self.files[path] = f"{now}\n".encode()
                else:
                    self.files.pop(path, None)
        elif key == "A" and r["kind"] == "page" and self.pages.get(self.row):
            self.page, self.row = self.row, self.pages[self.row][0]
        elif key == "A" and r["id"] in ("play.systems", "recent") and (r["id"] != "recent" or self.recent()):
            self.back = self.page, self.row
            self.view, self.page, self.row = (2 if r["id"] == "play.systems" else 9), 0, 0
        elif key == "A" and r["kind"] == "open":
            self.app = r["id"]
            self.leak += 3
            if self.broken == "restart" and self.leak == 9:
                self.boot = "two"
            if self.broken == "kernel" and self.leak == 9:
                self.log.append("3,1,1,-;Internal error: Oops: 96000004\n")

    def recent(self):
        return self.files[CARD+"Bird/state/recent.txt"].decode().split()

    def play(self, game):
        lines = [x for x in self.recent() if x != game]+[game]
        self.files[CARD+"Bird/state/recent.txt"] = "\n".join(lines).encode()
        self.game, self.sessions, self.menu = game, self.sessions+1, False

    def save(self, kind):
        path = f"{CARD}Saves/{Path(self.game).stem}.{kind}"
        self.kept_files[path] = (0 if self.broken == "empty save" else 100, self.clock)

    def in_game(self, key):
        if {"SELECT", "START"} <= self.down:
            if self.broken == "lost save" and self.sessions % 2 == 0:
                self.kept_files.clear()
            else:
                self.save("srm")
            if self.broken == "save waits":
                self.files[RUN+"unsaved-1"] = b""
            self.game = None
        elif {"MENU", "SELECT"} <= self.down and RUN+"game-switch" in self.files:
            self.save("srm")
            if self.broken == "switch":
                self.game = None
            elif len(self.recent()) > 1:
                self.play(self.recent()[-2])
        elif {"MENU", "R1"} <= self.down:
            self.save("state")
        elif key == "MENU":
            def turn():    # a tap alone, seen when nothing came with it
                if self.game and not self.down:
                    self.menu = not self.menu
            self.later.append((self.clock+.08, turn))

    # What walk.py asks the handheld

    def text(self, path):
        if path == RUN+"content-session.pid":
            return f"invocation_id={self.sessions}\ncontrol_group=/x" if self.game else ""
        if path.endswith("boot_id"):
            return self.boot
        if "pcm0p" in path:
            return "state: RUNNING" if self.game and self.broken != "silent" else "closed"
        if "brightness" in path:
            return "90" if self.lit else "0"
        return self.raw(path).decode(errors="replace").strip()

    def raw(self, path, size=-1):
        self.now()
        if path == "/dev/fb0":
            return repr((self.view, self.page, self.row, self.app, self.game)).encode()
        return self.files.get(path, b"")

    def exists(self, path):
        return path in self.files or path == RUN+"bird-first-frame-ready" and not (self.app or self.game)

    def names(self, pattern):
        if pattern.startswith("/proc/asound") or "brightness" in pattern:
            return [pattern.replace("*", "0")]
        return sorted(x for x in self.files if "*" in pattern and x.startswith(pattern.split("*")[0]))

    def processes(self):
        found = [(1, "bird-init", "S", 900)]
        if not (self.app or self.game):
            found.append((2, "bird-launcher", "S", 4000+(self.leak*100 if self.broken == "leak" else 0)))
        if self.menu and self.game:
            found.append((3, "bird-game-menu", "S", 800))
        return found

    def alive(self, name):
        return [p for p, n, *_ in self.processes() if n == name]

    def files_open(self, pid):
        return 8

    def kernel_log(self):
        return list(self.log)

    def memory(self):
        return dict(MemTotal=2000000, MemAvailable=1500000, SUnreclaim=20000, Shmem=3000)

    def saves(self):
        return dict(self.kept_files)

    def write(self, path, body):
        self.files[path] = body.encode()

    def remove(self, path):
        self.files.pop(path, None)

    def command(self, *words, seconds=0):
        return 0


def walked(broken, parts, rounds=40, files=(), deaf=False):
    machine, out = Pretend(broken), io.StringIO()
    machine.files.update(files)
    walk = Walk(machine, ROWS, out, seed=3, deaf=deaf)
    try:
        for part in parts.split():
            walk.mix(600, rounds) if part == "mix" else getattr(walk, part)()
    except SystemExit as why:
        walk.say(stopped=str(why))
    walk.end()
    return [json.loads(x) for x in out.getvalue().splitlines()], machine


def faults(lines):
    return [f"{x['step']}: {x['fault']}" for x in lines if "fault" in x]


EVERYTHING = "menu settings tools games ingame sleep mix"
lines, machine = walked("", EVERYTHING)
assert not faults(lines), faults(lines)[:5]
passed = {x["step"] for x in lines if x.get("ok")}
for step in ("page home", "systems", "game of system 2", "menu in a game", "state in a game", "switch of games",
             "sleep at the menu", "sleep in a game", "growth"):
    assert step in passed or step == "page home", (step, [x for x in lines if x.get("step") == step])
pages = {n for n, r in ROWS.items() if r["kind"] == "page" and machine.pages.get(n)}
assert sum(s.startswith("page ") for s in passed) == len(pages | {0}), "a page was not visited"
assert not any(machine.choice.values()), "a setting was left changed"
alone = {r["setting"] for r in ROWS.values() if r["kind"] == "setting"} & w["LEAVE_ALONE"]
assert alone and not alone & set(machine.choice), "a setting that must be left alone was pressed"
assert RUN+"game-switch" not in machine.files
print("ok - a good handheld has no faults, and is left as it was")

for broken, parts, said in (
        ("wrong row", "menu", "not back to its own row"),
        ("lost press", "menu", ""),
        ("setting stays", "settings", "didn't bring the old choice back"),
        ("stuck app", "tools", "doesn't leave it"),
        ("restart", "tools", "restarted by itself"),
        ("kernel", "tools", "Oops"),
        ("leak", "mix", "only grows: bird-launcher KiB"),
        ("silent", "games", "no sound from the game"),
        ("empty save", "games", "empty files"),
        ("lost save", "games", "are gone"),
        ("save waits", "games", "still not written"),
        ("switch", "games ingame", "started no other"),
        ("lid", "sleep", "stayed lit"),
        ("sleep ends game", "games sleep", "didn't live through the sleep")):
    found = faults(walked(broken, parts)[0])
    assert any(said in x for x in found), (broken, found[:5])
print("ok - each fault that was put in is found")

battery = {"/sys/class/power_supply/battery/capacity": b"60\n", "/flash/bird/bird-network.sh": b""}
lines2, machine = walked("", "games wifi battery", files=battery)
skips = {x["step"]: x["skip"] for x in lines2 if "skip" in x}
assert "emulated" in skips["low battery at the menu"] and not faults(lines2), (skips, faults(lines2))
assert sum(x.get("step") == "join Wi-Fi" and x.get("ok", False) for x in lines2) == 3
assert not any("walk-" in x for x in machine.files), "a real battery's reading was covered"
lines2, machine = walked("", "games battery", files=battery, deaf=True)
assert not faults(lines2) and {"low battery at the menu", "low battery in a game"} <= {x["step"] for x in lines2 if x.get("ok")}
print("ok - a low battery is only ever pretended on the emulated handheld")

refuse = w["allowed"]
m = Pretend()
assert "charge limit" in refuse(m, True)
m.files[CARD+"Bird/state/battery-policy"] = b"B1\x46\0"
assert refuse(m, True) is None and "saves" in refuse(m, False)
m.files["/sys/class/power_supply/battery/capacity"] = b"19\n"
assert "battery" in refuse(m, True)
print("ok - it refuses a low battery, a charge limit over 70% and uncovered saves")

with tempfile.TemporaryDirectory() as work:
    path = Path(work, "run")
    path.write_text("".join(json.dumps(x)+"\n" for x in lines))
    saved, sys.stdout = sys.stdout, io.StringIO()
    try:
        good, path2 = w["report"](path), Path(work, "cut")
        path2.write_text(json.dumps(lines[0])+"\n")
        cut = w["report"](path2)
        text = sys.stdout.getvalue()
    finally:
        sys.stdout = saved
    assert not good and cut and "DIDN'T FINISH" in text
print("ok - the report tells a whole run from one that was cut")
