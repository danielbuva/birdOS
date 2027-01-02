#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Uses a handheld the way a person does, with its buttons, and writes down what went wrong.

On the computer, from the source of the build that runs there:
  walk.py tree OUT.json [COMMIT]            the menu's pages and rows, for the handheld
  walk.py report RUN.jsonl [EARLIER.jsonl]  faults, slow steps and growth, against an earlier run

On the handheld (real or emulated), at the menu, with OUT.json beside this file as tree.json:
  walk.py run OUT.jsonl [--seed N] [--minutes N] [--rounds N] [--shots DIR] [--real] PART...

PART: menu      every page and row of the menu, and back
      settings  every setting changed with A and put back with Left, and the card has it both times
      tools     every row that opens a program: it takes the screen, B gives the menu back on the same row
      games     one game of every system that has one: opens, plays, is left, and goes on where it was
      ingame    in the game played last: the Menu button's menu, a state saved and loaded, and from there to the
                game before it and back without the menu
      sleep     lid shut and opened again, at the menu and in a game
      wifi      joins a network this card already knows, and lets go of it. Without the Wi-Fi page
      battery   a battery that says 12%, at the menu and in a game. Emulated handheld only: on a real one
                the same number steers the charger
      mix       all of it by chance for --minutes, the same way again with the same --seed

Every line of OUT is one step: what, how long, and for a fault the last presses before it.
Between steps it looks for restarts, crash records, errors of the kernel, services that stopped,
saves that were not written, and memory, files and processes that only grow.

It refuses under 20% battery, over 80 C, with a charge limit over 70%, and while nothing covers the
card's saves (tools/a53/gaming-trial/shadow.sh). --real is for a card whose saves are test data.
Presses go into the button device itself. They don't test the switches, the panel or the speaker.
"""
import argparse
import collections
import glob
import gzip
import hashlib
import json
import os
from pathlib import Path
import random
import re
import struct
import subprocess
import sys
import time

KEY = dict(U=544, D=545, L=546, R=547, A=305, B=304, X=307, Y=308, L1=310, R1=311, L2=312, R2=313,
           SELECT=314, START=315, MENU=316)
MENU_VIEW, SYSTEMS, GAMES = 0, 2, 3
RECORD = struct.Struct("<4I")
MAGIC = 0x42495247
# Settings that reach further than the menu: the charger, the start files on BIRD, or a code nobody would know.
LEAVE_ALONE = {"charge-limit", "passthrough", "plug-in", "lock-mode", "lock-code", "home-style", "look-theme", "language"}
# Rows that don't end with B, ask a server, or change what the next start does.
NOT_OPENED = {"manage.appearance.tiles", "manage.appearance.reset", "manage.system.welcome", "play.ports.portmaster",
              "manage.screen.brightness", "manage.screen.volume", "quit.sleep", "quit.restart", "quit.shutdown"}
BAD = re.compile(r"Oops|BUG:|WARNING: |Call trace|Kernel panic|Out of memory|oom-kill|blocked for more than|soft lockup|"
                 r"exFAT-fs .*(error|corrupt)|EXT4-fs error|I/O error|mmc\d.*(error|timeout|timed out)|"
                 r"gpu sched timeout|panfrost.*(fault|timeout)|segfault|unhandled .*fault", re.I)
RESIDENT = ("bird-init", "bird-dev", "bird-launcher", "bird-fixed-cont", "bird-powerstate", "pipewire", "bash", "seatd")


class Fault(Exception):
    """Something a person would notice."""


class Skip(Exception):
    """This card or build doesn't have it."""


def tree(repo, commit=None):
    """Rows by number, from the header the menu is compiled with, and the page of each."""
    def source(name):
        return subprocess.run(["git", "-C", repo, "show", f"{commit}:{name}"], check=True, capture_output=True, text=True).stdout \
            if commit else (repo/name).read_text()
    text, table = source("launcher/menu.generated.h"), source("launcher/menu.tsv")
    number = {name: int(n) for name, n in re.findall(r"#define MENU_NODE_(\w+) (\d+)U", text)}
    kinds = ["page", "list", "open", "setting", "info", "power", "served"]
    ids, rows, first = {}, {}, {}
    above, below = table.split("# setting\t", 1)
    for field in (x.split("\t") for x in above.splitlines() if x and x[0] != "#"):
        if len(field) >= 3:
            ids[field[0].upper().replace(".", "_")] = field[0]
    for field in (x.split("\t") for x in below.splitlines() if x and x[0] != "#"):
        if len(field) >= 4:
            first.setdefault(field[0], field[3])
    line = re.compile(r'\[MENU_NODE_(\w+)\] = \{"([^"]*)", (?:0|"[^"]*"), (?:0|"[^"]*"), (?:0|"[^"]*"), MENU_KIND_(\w+), (\w+), (\d+),')
    for name, label, kind, target, parent in line.findall(text):
        row = dict(id=ids.get(name, name.lower()), label=label, kind=kind.lower(), parent=int(parent))
        if row["kind"] not in kinds:
            raise SystemExit(f"a kind of row this doesn't know: {kind}")
        if kind == "SETTING":
            row["setting"] = target.removeprefix("SETTING_").lower().replace("_", "-")
            row["first"] = first.get(row["setting"], "")
        rows[number[name]] = row
    if len(rows) != number["COUNT"]:
        raise SystemExit(f"{len(rows)} rows read of {number['COUNT']}: menu.generated.h has changed")
    return rows


class Machine:
    """The handheld: its files, its buttons and its clock."""
    run, card = "/run/bird/", "/storage/bird-data/"

    def __init__(self):
        self.pads = {}
        for event in glob.glob("/sys/class/input/event*"):
            self.pads[self.text(event+"/device/name")] = "/dev/input/"+os.path.basename(event)
        self.open = {}

    now = staticmethod(time.monotonic)
    sleep = staticmethod(time.sleep)

    @staticmethod
    def text(path):
        try:
            with open(path, "rb") as f:
                return f.read().decode(errors="replace").strip("\0\n ")
        except OSError:
            return ""

    @staticmethod
    def raw(path, size=-1):
        try:
            with open(path, "rb") as f:
                return f.read(size)
        except OSError:
            return b""

    exists = staticmethod(os.path.exists)
    names = staticmethod(lambda pattern: sorted(glob.glob(pattern)))

    @staticmethod
    def write(path, body):
        Path(path).write_text(body)

    remove = staticmethod(lambda path: Path(path).unlink(missing_ok=True))

    @staticmethod
    def command(*words, seconds=120):
        try:
            return subprocess.run(words, capture_output=True, text=True, timeout=seconds).returncode
        except (OSError, subprocess.TimeoutExpired):
            return -1

    def event(self, device, kind, code, value):
        if device not in self.pads:
            raise Skip(f"no {device} here")
        if device not in self.open:
            self.open[device] = os.open(self.pads[device], os.O_WRONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        os.write(self.open[device], struct.pack("<qqHHi", 0, 0, kind, code, value)+bytes(24))

    def processes(self):
        """(number, name, state, KiB) of every program, without the kernel's threads."""
        found = []
        for path in glob.glob("/proc/[0-9]*"):
            stat = self.text(path+"/stat")
            if not stat or " " not in stat:
                continue
            rest = stat[stat.rindex(")")+2:].split()
            if rest[1] != "2" and path != "/proc/2":
                found.append((int(path[6:]), stat[stat.index("(")+1:stat.rindex(")")], rest[0], int(rest[21])*4))
        return found

    def alive(self, name):
        return [p for p, n, state, _ in self.processes() if n == name and state not in "ZX"]

    def files_open(self, pid):
        try:
            return len(os.listdir(f"/proc/{pid}/fd"))
        except OSError:
            return 0

    def kernel_log(self):
        """The ring since the start, without waiting for more."""
        fd, lines = os.open("/dev/kmsg", os.O_RDONLY | os.O_NONBLOCK), []
        try:
            while True:
                try:
                    lines.append(os.read(fd, 8192).decode(errors="replace"))
                except BlockingIOError:
                    return lines
                except BrokenPipeError:    # overwritten while we read: go on with the next
                    continue
        finally:
            os.close(fd)

    def saves(self):
        found = {}
        for top in ("Saves", "States"):
            for folder, _, files in os.walk(self.card+top):
                for file in files:
                    try:
                        s = os.stat(f"{folder}/{file}")
                        found[f"{folder}/{file}"] = s.st_size, s.st_mtime_ns
                    except OSError:
                        pass
        return found

    def memory(self):
        return {k: int(v) for k, v in re.findall(r"^(\w+): +(\d+) kB", self.text("/proc/meminfo"), re.M)}


class Walk:
    def __init__(self, machine, rows, out, seed=0, shots=None, deaf=False):
        self.m, self.rows, self.out, self.shots, self.deaf = machine, rows, out, shots, deaf
        self.chance, self.pressed = random.Random(seed), collections.deque(maxlen=60)
        self.faults, self.samples, self.answers = 0, [], []
        self.page_of = {}
        self.begin = self.health()

    # What is going on

    def say(self, **line):
        self.out.write(json.dumps(dict(t=round(self.m.now(), 3), **line))+"\n")
        self.out.flush()

    def place(self):
        """(view, page or system, row). The menu writes it after every move a person can see."""
        raw = self.m.raw(self.m.run+"bird-launcher-ui-resume", RECORD.size)
        if len(raw) < RECORD.size:
            return None
        magic, *where = RECORD.unpack(raw)
        return tuple(where) if magic == MAGIC else None

    def menu_up(self):
        return self.m.exists(self.m.run+"bird-first-frame-ready") and bool(self.m.alive("bird-launcher"))

    def wait(self, true, seconds, fault, step=.01):
        start = self.m.now()
        while not true():
            if self.m.now()-start > seconds:
                raise Fault(f"{fault} within {seconds:g} s")
            self.m.sleep(step)
        return round((self.m.now()-start)*1000)

    # What a person does

    def keys(self, names, hold=.05, rest=.05):
        """Buttons pressed together, in this order, and let go in the other."""
        self.pressed.append("+".join(names))
        for name in names:
            self.m.event("H700 Gamepad", 1, KEY[name], 1)
            if len(names) > 1:
                self.m.sleep(.04)
        self.m.sleep(hold)
        for name in reversed(names):
            self.m.event("H700 Gamepad", 1, KEY[name], 0)
        self.m.sleep(rest)

    def move(self, name, seconds=1.0):
        """One press in the menu, and where it is afterward. A row that stays is one that had nowhere to go."""
        before, start = self.place(), self.m.now()
        self.keys([name], rest=0)
        while self.place() == before and self.m.now()-start < seconds:
            self.m.sleep(.002)
        after = self.place()
        if after != before:
            self.answers.append(round((self.m.now()-start)*1000))
        self.m.sleep(.02)
        return after

    def home(self):
        for _ in range(12):
            at = self.place()
            if at and at[0] == MENU_VIEW and at[1] == 0:
                return at
            self.move("B")
        raise Fault("B, pressed 12 times, doesn't lead to Home")

    def to(self, node):
        """Down until this row is chosen. Skip: the page doesn't have it."""
        first = at = self.place()
        for _ in range(140):
            if at[2] == node:
                return at
            at = self.move("D")
            if at == first:
                raise Skip("not on this card")
        raise Fault(f"Down never comes back to the row it started from, at {at}")

    def trail(self, node):
        """Home, then every page above the row, then the row."""
        above = []
        up = self.page_of.get(node, self.rows[node]["parent"] if node in self.rows else 0)
        while up:
            above.insert(0, up)
            up = self.page_of.get(up, self.rows[up]["parent"])
        self.home()
        for page in above:
            self.to(page)
            at = self.move("A")
            if at[:2] != (MENU_VIEW, page):
                raise Fault(f"A on {self.name(page)} opened {at}")
        return self.to(node)

    def name(self, node):
        return self.rows[node]["id"] if node in self.rows else f"row {node}"

    def screen(self):
        return hashlib.sha1(self.m.raw("/dev/fb0", 720*480*4)).hexdigest()

    def shot(self, name):
        if self.shots:
            Path(self.shots, re.sub(r"[^\w.-]", "_", name)+".xrgb.gz").write_bytes(
                gzip.compress(self.m.raw("/dev/fb0", 720*480*4), 1))

    # Is everything still well

    def health(self):
        m = self.m
        who = collections.defaultdict(int)
        for pid, name, state, size in m.processes():
            if state in "ZX":
                who["dead"] += 1
            elif name in RESIDENT:
                who[name+" KiB"] += size
                who[name+" files"] += m.files_open(pid)
            who["programs"] += 1
        memory = m.memory()
        return dict(boot=m.text("/proc/sys/kernel/random/boot_id"),
                    crashes=[os.path.basename(x) for x in m.names(m.card+"Bird/log/crash/*")],
                    kernel=[x for x in m.kernel_log() if BAD.search(x)],
                    grows=dict(who, used=memory.get("MemTotal", 0)-memory.get("MemAvailable", 0), slab=memory.get("SUnreclaim", 0),
                               shmem=memory.get("Shmem", 0), mounts=m.text("/proc/self/mountinfo").count("\n")),
                    heat=max([int(m.text(x) or 0) for x in m.names("/sys/class/thermal/thermal_zone*/temp")] or [0])//1000,
                    battery=int(m.text("/sys/class/power_supply/battery/capacity") or -1))

    def well(self):
        """Compared with the last look. Called at the menu, when nothing is open."""
        now, was = self.health(), self.begin
        self.begin = now
        if now["boot"] != was["boot"]:
            raise Fault("the handheld restarted by itself")
        new = [x for x in now["crashes"] if x not in was["crashes"]]
        if new:
            raise Fault(f"a new crash record: {new}")
        new = [x for x in now["kernel"] if x not in was["kernel"]]
        if new:
            raise Fault("the kernel says: "+" / ".join(x.split(";", 1)[-1].strip()[:200] for x in new[:4]))
        self.samples.append(now["grows"])
        self.say(well=now["grows"], heat=now["heat"], battery=now["battery"])
        if now["heat"] > 80 or 0 <= now["battery"] < 20:
            raise SystemExit(f"stopped for the handheld's sake: {now['heat']} C, battery {now['battery']}%")

    def step(self, what, do):
        """One step. A fault is written down with the way there, and the walk goes on from the menu."""
        start = self.m.now()
        try:
            said = do()
            self.say(step=what, ok=True, ms=round((self.m.now()-start)*1000), **(said or {}))
            return True
        except Skip as why:
            self.say(step=what, skip=str(why))
        except Fault as why:
            self.faults += 1
            self.say(step=what, ok=False, fault=str(why), place=self.place(), presses=" ".join(self.pressed))
            self.shot(f"fault-{self.faults}-{what}")
            self.back()
        return False

    def back(self):
        """After a fault: out of whatever is open, like a person who gives up on it."""
        for _ in range(3):
            if self.menu_up():
                break
            self.keys(["SELECT", "START"])
            self.m.sleep(3)
            if not self.menu_up():
                self.keys(["B"])
                self.m.sleep(1)
        else:
            if not self.menu_up():
                self.say(step="give up", ok=False, fault="no button brings the menu back")
                raise SystemExit("no button brings the menu back")

    # The parts

    def rows_here(self):
        """Every row of the page on the screen, from where it stands and around."""
        first = at = self.place()
        seen = [at[2]]
        for _ in range(140):
            at = self.move("D")
            if at == first or at[:2] != first[:2]:
                break
            if at[2] in seen:
                raise Fault(f"Down goes to {self.name(at[2])} twice before it is back at {self.name(first[2])}")
            seen.append(at[2])
        if at != first:
            raise Fault(f"Down left the page: {first} to {at}")
        if len(seen) > 1:
            last = self.move("U")
            if last != (*first[:2], seen[-1]):
                raise Fault(f"Up from the first row goes to {last}, not to the last, {self.name(seen[-1])}")
            if self.move("D") != first:
                raise Fault("Down from the last row doesn't go to the first")
        return seen

    def explore(self, page):
        if page:
            self.trail(page)
            at = self.move("A")
            if at[:2] != (MENU_VIEW, page):
                raise Fault(f"A opened {at}")
        else:
            self.home()
        found = self.rows_here()
        for node in found:
            self.page_of[node] = page
        self.shot("page-"+self.name(page))
        if page:
            at = self.move("B")
            if at[2] != page:
                raise Fault(f"B from the page goes to {self.name(at[2])}, not back to its own row")
        return dict(rows=[self.name(x) for x in found])

    def menu(self):
        todo = [0]
        while todo:
            page = todo.pop(0)
            if self.step("page "+self.name(page), lambda: self.explore(page)):
                todo += [n for n, p in self.page_of.items() if p == page and n in self.rows and self.rows[n]["kind"] == "page"]
        self.step("well", self.well)

    def known(self):
        """The rows this card has. Looks itself when the part `menu` didn't run."""
        if not self.page_of:
            self.menu()
        return sorted(self.page_of)

    def state(self):
        return {x: self.m.raw(x) for x in self.m.names(self.m.card+"Bird/state/*") if not x.endswith((".tmp", ".catalog"))}

    def setting(self, node):
        self.trail(node)
        was, place = self.state(), self.place()

        def other():
            now = self.state()
            return [k for k in {*now, *was} if now.get(k) != was.get(k)]
        self.keys(["A"])
        try:
            took = self.wait(other, 3, "x")
        except Fault:
            raise Skip("A changed nothing on the card: one choice, or not here") from None
        self.m.sleep(.1)
        files = other()
        if self.place() != place:
            raise Fault(f"A moved the row to {self.place()}")
        self.keys(["L"])

        def put_back():    # no file means the first choice, which Left may write out
            now = self.state()
            return all(now.get(k) == was.get(k) or
                       (now.get(k) or b"").strip() in (b"", self.rows[node]["first"].encode()) and not (was.get(k) or b"").strip()
                       for k in files)
        self.wait(put_back, 3, f"Left didn't bring the old choice back in {[os.path.basename(x) for x in files]}")
        return dict(written=took, files=[os.path.basename(x) for x in files])

    def settings(self):
        for node in self.known():
            row = self.rows.get(node)
            if row and row["kind"] == "setting" and row["setting"] not in LEAVE_ALONE:
                self.step("setting "+row["id"], lambda: self.setting(node))
        self.step("well", self.well)

    def program(self, node):
        """Open, look, and B until the menu is back on the row."""
        place = self.trail(node)
        menu = self.screen()
        self.keys(["A"])
        gone = self.wait(lambda: not self.menu_up(), 8, "the menu stayed")
        try:
            drawn = self.wait(lambda: self.screen() != menu or self.menu_up(), 15, "x", .05)
        except Fault:
            drawn = None    # it may draw on the graphics chip's own screen
        if self.menu_up() and drawn is not None:
            return dict(closed_by_itself=True, gone=gone)
        self.m.sleep(1.5)
        self.shot("open-"+self.name(node))
        for presses in range(1, 9):
            self.keys(["B"])
            try:
                back = self.wait(self.menu_up, 2.5, "x")
                break
            except Fault:
                continue
        else:
            raise Fault("B, pressed 8 times, doesn't leave it")
        self.same(place)
        return dict(gone=gone, drawn=drawn, left_with=presses, back=back)

    def same(self, place):
        try:
            self.wait(lambda: self.place() == place, 3, "x")
        except Fault:
            raise Fault(f"the menu came back at {self.place()}, not at {place}") from None
        now = self.move("D")
        self.move("U")
        if now == place and len([n for n, p in self.page_of.items() if p == place[1]]) > 1:
            raise Fault("the menu is there but doesn't answer")

    def tools(self):
        for node in self.known():
            row = self.rows.get(node)
            if row is None or row["kind"] == "open" and row["id"] not in NOT_OPENED:    # a number past the tree is an added app
                if row is None and not self.page_of[node]:
                    continue    # a tile of Home stands for something that has its own place
                self.step("open "+self.name(node), lambda: self.program(node))
                self.step("well", self.well)

    # Games

    def session(self):
        record = self.m.text(self.m.run+"content-session.pid")
        found = re.search(r"^invocation_id=(\S+)", record, re.M)
        return found[1] if found and re.search(r"^control_group=/", record, re.M) else None

    def sound(self):
        return self.deaf or any("RUNNING" in self.m.text(x) for x in self.m.names("/proc/asound/card*/pcm0p/sub0/status"))

    def waiting(self):
        return self.m.names(self.m.run+"unsaved-*")+self.m.names(self.m.run+"saving-*")

    def last_played(self):
        lines = [x for x in self.m.text(self.m.card+"Bird/state/recent.txt").splitlines() if x]
        return lines[-1] if lines else None

    def kept(self, game):
        """Time and size of everything the card keeps for this game."""
        name = os.path.splitext(os.path.basename(game))[0]
        return {x: s for x, s in self.m.saves().items() if name in x}

    def play(self, seconds, presses=True):
        """In a game: it stays, and it keeps making sound."""
        end, quiet = self.m.now()+seconds, 0
        while self.m.now() < end:
            if not self.session():
                raise Fault("the game ended by itself")
            quiet = 0 if self.sound() else quiet+1
            if quiet > 12:
                raise Fault("the game went silent")
            if presses:
                self.keys([self.chance.choice(("A", "A", "B", "U", "D", "L", "R", "R", "START"))], hold=.1, rest=.15)
            else:
                self.m.sleep(.25)

    def start_game(self):
        """A on a game in the menu, until it is heard."""
        self.keys(["A"])
        session = self.wait(self.session, 15, "no game started")
        heard = self.wait(lambda: self.sound() or not self.session(), 45, "no sound from the game")
        if not self.session():
            raise Fault("the game ended before it was heard")
        return dict(session=session, heard=session+heard)

    def leave_game(self):
        self.keys(["SELECT", "START"])
        over = self.wait(lambda: not self.session(), 30, "Select and Start didn't end the game")
        menu = over+self.wait(self.menu_up, 30, "no menu after the game")
        saved = menu+self.wait(lambda: not self.waiting(), 60, "the save is still not written")
        return dict(over=over, menu=menu, saved=saved)

    def game(self, seconds=8):
        """The game on the row, twice: the second time it has to have something to go on from."""
        place = self.place()
        said = {"first": self.start_game()}
        name = self.last_played()
        said["game"] = os.path.basename(os.path.dirname(name or ""))    # the system: names of a person's games stay on the card
        self.play(seconds)
        said["leave"] = self.leave_game()
        self.same(place)
        kept = self.kept(name) if name else {}
        said["files"] = len(kept)
        empty = [x for x, s in kept.items() if s and not s[0]]
        if empty:
            raise Fault(f"{len(empty)} of its saves are empty files")
        said["again"] = self.start_game()
        said["resumed"] = "Resume applied" in self.m.text("/var/log/exec.log")
        self.play(3, False)
        said["leave again"] = self.leave_game()
        lost = [os.path.splitext(x)[1] for x in kept if x not in self.kept(name)]
        if lost:
            raise Fault(f"saves that were there are gone: {lost}")
        self.same(place)
        return said

    def to_systems(self):
        node = next(n for n, r in self.rows.items() if r["id"] == "play.systems")
        self.trail(node)
        at = self.move("A", 5)
        if at[0] != SYSTEMS:
            raise Fault(f"A on Systems opened {at}")
        return at

    def system(self, number):
        at = self.to_systems()
        for _ in range(140):
            if at[2] == number:
                break
            at = self.move("D")
        at = self.move("A", 5)
        if at[0] != GAMES:
            raise Skip("no list of games behind this row")
        for _ in range(self.chance.randrange(4)):
            self.move("D")
        return self.game()

    def games(self):
        systems = []

        def look():
            self.to_systems()
            systems.extend(self.rows_here())
            return dict(systems=len(systems))
        self.step("systems", look)
        for number in systems:
            self.step(f"game of system {number}", lambda: self.system(number))
            self.step("well", self.well)

    # In a game

    def in_last_game(self, do):
        """DO in the game that Recent has on top, then out of it."""
        node = next(n for n, r in self.rows.items() if r["id"] == "recent")
        self.trail(node)
        self.move("A", 5)
        if self.place()[0] == MENU_VIEW:
            raise Skip("nothing was played yet")
        said = self.start_game()
        self.play(3, False)
        said.update(do() or {})
        said.update(self.leave_game())
        return said

    def menu_in_game(self):
        if self.deaf:
            raise Skip("the stand-in for the emulator has no menu")
        shown = lambda: bool(self.m.alive("bird-game-menu"))
        self.keys(["MENU"])
        opened = self.wait(shown, 3, "Menu didn't open the menu in the game")
        self.shot("game-menu")
        self.m.sleep(1)
        self.keys(["MENU"])
        closed = self.wait(lambda: not shown(), 3, "Menu didn't close the menu in the game")
        self.wait(self.sound, 3, "no sound after the menu in the game")
        self.play(2, False)
        return dict(opened=opened, closed=closed)

    def state_in_game(self):
        if self.deaf:
            raise Skip("the stand-in for the emulator has no states")
        game = self.last_played()
        was = self.kept(game)
        self.keys(["MENU", "R1"])
        wrote = self.wait(lambda: any(s and s[0] and was.get(x) != s for x, s in self.kept(game).items()), 15, "Menu + R1 wrote no state")
        self.play(3)
        self.keys(["MENU", "L1"])
        self.play(4, False)
        return dict(wrote=wrote)

    def switch_in_game(self):
        """Menu held, Select tapped: the game before this one. The same again comes back."""
        word = self.m.run+"game-switch"
        made = not self.m.exists(word)
        if made:
            self.m.write(word, "")
        try:
            said, games = {}, [self.last_played()]
            for way in ("there", "back"):
                session = self.session()
                self.keys(["MENU", "SELECT"])
                try:
                    said[way] = self.wait(lambda: self.session() not in (None, session), 30, "x")
                except Fault:
                    if self.session() != session:
                        raise Fault("the switch ended one game and started no other") from None
                    raise Skip("nothing to switch to, or this build has no switch") from None
                self.wait(lambda: self.sound() or not self.session(), 45, "no sound from the game after the switch")
                self.play(3, False)
                games.append(self.last_played())
            if games[1] == games[0] or games[2] != games[0]:
                raise Fault("the switch went to the wrong game")
            return said
        finally:
            if made:
                self.m.remove(word)

    def ingame(self):
        for what, do in (("menu in a game", self.menu_in_game), ("state in a game", self.state_in_game),
                         ("switch of games", self.switch_in_game)):
            self.step(what, lambda: self.in_last_game(do))
            self.leave_all()
            self.step("well", self.well)

    def leave_all(self):
        """A step that was skipped halfway leaves its game open."""
        if self.session():
            self.leave_game()

    # Wi-Fi

    def join(self):
        script = "/flash/bird/bird-network.sh"
        if not self.m.exists(script):
            raise Skip("no bird-network.sh")
        start = self.m.now()
        code = self.m.command("bash", script, "start")
        if code == 69:
            raise Skip("Wi-Fi is switched off on this card, or there is no radio")
        if code:
            raise Fault(f"bird-network.sh start ended with {code}")
        joined = round((self.m.now()-start)*1000)
        place = self.place()
        self.same(place)
        self.m.command("bash", script, "stop")
        return dict(joined=joined)

    def wifi(self):
        for _ in range(3):
            self.step("join Wi-Fi", self.join)
        self.step("well", self.well)

    # The end of the battery

    def low(self, do):
        place = "/sys/class/power_supply/battery/"
        if not self.deaf:
            raise Skip("only on the emulated handheld")
        if not self.m.exists(place+"capacity"):
            raise Skip("no battery on this board")
        covered = []
        try:
            for name, body in (("capacity", "12\n"), ("status", "Discharging\n")):
                fake = self.m.run+"walk-"+name
                self.m.write(fake, body)
                if self.m.command("mount", "--bind", fake, place+name):
                    raise Skip(f"can't cover {name}")
                covered.append(place+name)
            return do()
        finally:
            for path in reversed(covered):
                self.m.command("umount", path)

    def low_at_menu(self):
        place = self.home()
        self.m.sleep(50)    # bird-powerstate looks every 40 s
        self.same(place)
        self.shot("low-battery")

    def low_in_game(self):
        return self.in_last_game(lambda: self.play(50, False))

    def battery(self):
        self.step("low battery at the menu", lambda: self.low(self.low_at_menu))
        self.step("low battery in a game", lambda: self.low(self.low_in_game))
        self.leave_all()
        self.m.sleep(50)    # back to the real reading before the next look
        self.step("well", self.well)

    # Sleep

    def lid(self, shut):
        self.pressed.append("lid shut" if shut else "lid open")
        self.m.event("gpio-keys-lid", 5, 0, int(shut))

    def nap(self, seconds):
        light = lambda: max([int(self.m.text(x) or 0) for x in self.m.names("/sys/class/backlight/*/actual_brightness")] or [0])
        if not light():
            raise Skip("no screen light to watch")
        self.lid(True)
        try:
            dark = self.wait(lambda: not light(), 5, "the screen stayed lit with the lid shut")
            self.m.sleep(seconds)
            if light():
                raise Fault("the screen came on behind the shut lid")
        finally:
            self.lid(False)
        return dict(dark=dark, lit=self.wait(light, 5, "the screen stayed dark with the lid open"))

    def asleep_at_menu(self, seconds=6):
        place = self.home()
        said = self.nap(seconds)
        self.same(place)
        return said

    def asleep_in_game(self, seconds=6):
        node = next(n for n, r in self.rows.items() if r["id"] == "recent")
        self.trail(node)
        self.move("A", 5)
        place = self.place()
        if place[0] == MENU_VIEW:
            raise Skip("nothing was played yet")
        said = self.start_game()
        self.play(3, False)
        session = self.session()
        said.update(self.nap(seconds))
        if self.session() != session:
            raise Fault("the game didn't live through the sleep")
        said["sound"] = self.wait(self.sound, 5, "no sound after the sleep")
        self.play(3, False)
        said.update(self.leave_game())
        return said

    def sleep(self):
        self.step("sleep at the menu", self.asleep_at_menu)
        self.step("sleep in a game", self.asleep_in_game)
        self.step("well", self.well)

    def mix(self, minutes, rounds):
        nodes = self.known()
        opens = [n for n in nodes if (r := self.rows.get(n)) and r["kind"] == "open" and r["id"] not in NOT_OPENED]
        opens += [n for n in nodes if n not in self.rows and self.page_of[n]]
        sets = [n for n in nodes if (r := self.rows.get(n)) and r["kind"] == "setting" and r["setting"] not in LEAVE_ALONE]
        systems = []

        def look():
            self.to_systems()
            systems.extend(self.rows_here())
        self.step("systems", look)
        end, count = self.m.now()+minutes*60, 0
        while self.m.now() < end and (not rounds or count < rounds):
            count += 1
            kind = self.chance.choices(("game", "open", "set", "nap", "browse"), (40, 25, 15, 8, 12))[0]
            node = self.chance.choice(nodes)
            if kind == "game" and systems:
                number = self.chance.choice(systems)
                self.step(f"game of system {number}", lambda: self.system(number))
            elif kind == "open" and opens:
                node = self.chance.choice(opens)
                self.step("open "+self.name(node), lambda: self.program(node))
            elif kind == "set" and sets:
                node = self.chance.choice(sets)
                self.step("setting "+self.name(node), lambda: self.setting(node))
            elif kind == "nap":
                self.step("sleep at the menu", self.asleep_at_menu)
            else:
                self.step("go to "+self.name(node), lambda: self.trail(node) and None)
            self.step("well", self.well)
        self.step("growth", self.growth)

    def growth(self):
        found = grown(self.samples)
        if found:
            raise Fault("only grows: "+", ".join(f"{k} {a} to {b}" for k, a, b in found))
        return dict(looks=len(self.samples))

    def end(self):
        a = sorted(self.answers)
        if a:
            self.say(answers=len(a), median=a[len(a)//2], p99=a[min(len(a)-1, len(a)*99//100)], longest=a[-1])
        self.say(end=True, faults=self.faults)


def grown(samples):
    """(what, before, after) for everything whose lowest in the last third is clearly over its highest in the first third.
    Caches fill in the beginning, so the first fifth doesn't count."""
    use = samples[len(samples)//5:]
    if len(use) < 9:
        return []
    third, found = len(use)//3, []
    for key in sorted({k for s in use for k in s}):
        values = [s.get(key, 0) for s in use]
        first, middle, last = max(values[:third]), min(values[third:2*third]), min(values[2*third:])
        slack = 2048 if key in ("used", "slab", "shmem") else 256 if key.endswith("KiB") else 2
        if last > first+slack and middle >= min(values[:third]) and last > middle:
            found.append((key, first, last))
    return found


def report(run, earlier=None):
    def load(path):
        steps, faults, skips, lines = collections.defaultdict(list), [], [], [json.loads(x) for x in Path(path).read_text().splitlines()]
        for x in lines:
            if x.get("ok"):
                steps[x["step"]].append(x["ms"])
            elif "fault" in x:
                faults.append(x)
            elif "skip" in x:
                skips.append(x)
        return steps, faults, skips, lines
    steps, faults, skips, lines = load(run)
    print(f"{sum(map(len, steps.values()))} steps passed, {len(faults)} failed, {len(skips)} not there"
          + ("" if any("end" in x for x in lines) else ". THE RUN DIDN'T FINISH"))
    times = collections.Counter((x["step"], x["fault"]) for x in faults)
    for (step, fault), n in times.most_common():
        first = next(x for x in faults if (x["step"], x["fault"]) == (step, fault))
        print(f"\nFAULT {n} of {n+len(steps.get(step, []))}: {step}\n  {fault}\n  presses: {first.get('presses', '')}")
    for x in skips:
        print(f"not there: {x['step']}: {x['skip']}")
    for x in lines:
        if "answers" in x:
            print(f"menu: {x['answers']} presses answered, median {x['median']} ms, 99% within {x['p99']}, longest {x['longest']}")
    if earlier:
        middle = lambda v: sorted(v)[len(v)//2]
        for step, now in sorted(steps.items()):
            was = load(earlier)[0].get(step)
            if was and middle(now) > middle(was)*1.25+50:
                print(f"slower: {step} {middle(was)} to {middle(now)} ms")
    return bool(faults) or not any("end" in x for x in lines)


def allowed(machine, real):
    """Why not, or None."""
    policy = machine.raw(machine.card+"Bird/state/battery-policy")
    battery = int(machine.text("/sys/class/power_supply/battery/capacity") or -1)
    if 0 <= battery < 20:
        return f"battery at {battery}%"
    if policy[:2] != b"B1" or len(policy) < 3 or policy[2] > 70:
        return "the charge limit isn't set to 70% or less"
    if not real and "bird-shadow" not in machine.text("/proc/self/mountinfo"):
        return "nothing covers the saves: shadow.sh on, or --real for a card with test data only"
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("tree", "report", "run"))
    parser.add_argument("file")
    parser.add_argument("parts", nargs="*")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--minutes", type=float, default=30)
    parser.add_argument("--rounds", type=int, default=0)
    parser.add_argument("--shots")
    parser.add_argument("--real", action="store_true")
    parser.add_argument("--guest", action="store_true", help="the emulated handheld: no battery, no sound of a game, nobody's saves")
    o = parser.parse_args()
    if o.what == "tree":
        Path(o.file).write_text(json.dumps(tree(Path(__file__).resolve().parents[2], *o.parts[:1]), indent=0)+"\n")
        return 0
    if o.what == "report":
        return report(o.file, *o.parts[:1])
    wrong = set(o.parts)-{"menu", "settings", "tools", "games", "ingame", "sleep", "wifi", "battery", "mix"}
    if wrong or not o.parts:
        parser.error(f"no such part: {sorted(wrong)}" if wrong else "which parts?")
    machine = Machine()
    why = None if o.guest else allowed(machine, o.real)
    if why:
        sys.exit("refused: "+why)
    rows = {int(k): v for k, v in json.loads(Path(__file__).with_name("tree.json").read_text()).items()}
    if o.shots:
        os.makedirs(o.shots, exist_ok=True)
    with open(o.file, "w") as out:
        walk = Walk(machine, rows, out, o.seed, o.shots, o.guest)
        walk.say(run=o.parts, seed=o.seed, build=machine.text("/proc/cmdline"))
        if not walk.menu_up():
            sys.exit("the menu isn't up")
        try:
            for part in o.parts:
                walk.mix(o.minutes, o.rounds) if part == "mix" else getattr(walk, part)()
        finally:
            walk.end()
    return walk.faults > 0


if __name__ == "__main__":
    sys.exit(main())
