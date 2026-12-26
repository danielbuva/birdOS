#!/usr/bin/env python3
"""Compare the power model with birdOS's own bird-standby.

usage: replay.py [--runs N] [--steps N] [--seed S]

The real program, static, in a disposable chroot of plain files: random orders
of the lid, the power button, a cable, a TV, games, saves that end well or badly
and apps or music that hold a lock. replay.blood has to allow the state after every step.
The same logs then have to refute the model with one of its rules left out. Its
long waits (30 s after a refused power off, 5 min for a ringing app, 5 s between
looks at a lock, 30 s after its end) are made short. Deep sleep, the buttons' program and
bird-powerstate are not in it. Needs Linux, root, cc and Blood.
"""
import argparse
import concurrent.futures
import fcntl
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
POWER = "/sys/class/power_supply"
PANEL = "/sys/class/backlight/backlight"
TV = "/sys/module/bird_tv/parameters/picture"
FILES = {PANEL+"/brightness": "50", PANEL+"/max_brightness": "100", PANEL+"/bl_power": "0",
         "/sys/class/leds/green:power/brightness": "1", "/sys/class/leds/red:status/brightness": "0",
         POWER+"/axp20x-usb/online": "0", POWER+"/battery/status": "Discharging", POWER+"/battery/capacity": "50",
         TV: "disconnected", "/run/bird-powerstate/charge-ready": "", "/run/bird/application-contract-ready": ""}
# bird-scope, bird-gain, systemctl and the game's exit, as one program.
STUB = r"""
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#define SESSION "/run/bird/content-session.pid"
#define UNSAVED "/run/bird/unsaved-1"
#define is(what) !strcmp(v[1], what)
static void touch(const char *p) { close(open(p, O_CREAT | O_WRONLY, 0600)); }
static int there(const char *p) { return !access(p, F_OK); }
int main(int c, char **v) {
    if (strstr(v[0], "exit.sh")) {
        if (there("/run/exit-fails")) return 1;
        touch(UNSAVED);
        return unlink(SESSION);
    }
    if (c < 2) return 1;
    if (strstr(v[0], "systemctl")) { touch("/run/off"); return 0; }
    if (strstr(v[0], "gain")) return is("audible") ? write(1, "sink", 4) != 4 : 0;
    if (is("pause")) { touch("/run/bird/standby.scope"); return 0; }
    if (is("resume")) return unlink("/run/bird/standby.scope");
    if (is("save") && there(UNSAVED)) {
        int f = open("/run/saving", O_CREAT | O_WRONLY | O_TRUNC, 0600);
        dprintf(f, "%d", getpid());
        close(f);
        for (;; usleep(5000)) {
            if (there("/run/save-fails")) { unlink("/run/save-fails"); unlink("/run/saving"); return 1; }
            if (!there(UNSAVED)) { unlink("/run/saving"); return 0; }
        }
    }
    return 0;
}
"""
CLOSE, OPEN, PRESS, HOLD, PLUG, UNPLUG, TV_ON, TV_OFF, START, QUIT, SAVED, FAILS, PLAY, SILENT, RING, QUIET, FRESH = range(17)


def build(tmp):
    text = (ROOT/"tools/system/bird-standby.c").read_text()
    for long, short in (("#define STAY_ON_AGAIN 300000", "#define STAY_ON_AGAIN 100"), ("DEEP_SETTLE : 30000)", "DEEP_SETTLE : 100)"),
                        ("plugged == 1 ? 1000 : 5000;", "50;"), ("#define LID_GRACE_MS 30000", "#define LID_GRACE_MS 100")):
        assert text.count(long) == 1, long
        text = text.replace(long, short)
    (tmp/"standby.c").write_text(text)
    (tmp/"stub.c").write_text(STUB)
    subprocess.run(["cc", "-static", "-O1", "-Wall", "-Wextra", "-Werror", f"-I{ROOT}/launcher", f"-I{ROOT}/tools/system",
                    tmp/"standby.c", "-o", tmp/"bird-standby"], check=True)
    subprocess.run(["cc", "-static", "-O1", tmp/"stub.c", "-o", tmp/"stub"], check=True)


class Unit:
    def __init__(self, tmp, home):
        self.root = home
        for name, text in FILES.items():
            self.put(name, text)
        for name in ("/usr/bin", "/flash/bird", "/dev/input", "/storage/bird-data/Bird/log", "/storage/.config/system/configs"):
            (home/name[1:]).mkdir(parents=True, exist_ok=True)
        shutil.copy(tmp/"bird-standby", home/"usr/bin")
        for name in ("usr/bin/bird-scope", "usr/bin/bird-gain", "usr/bin/systemctl", "flash/bird/bird-fixed-control-exit.sh"):
            shutil.copy(tmp/"stub", home/name)
        self.locks, self.running = {}, []

    def put(self, name, text):
        path = self.root/name[1:]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + "\n")

    def there(self, name):
        return (self.root/name[1:]).exists()

    def drop(self, name):
        (self.root/name[1:]).unlink(missing_ok=True)

    def read(self, name):
        return (self.root/name[1:]).read_text().strip()

    def dispatch(self, *what):
        self.running.append(subprocess.Popen(["chroot", self.root, "/usr/bin/bird-standby", "native", *what],
                                             stderr=subprocess.DEVNULL))

    def saving(self):
        """A cancelled save leaves its file."""
        try:
            return Path("/proc", self.read("/run/saving"), "cmdline").read_bytes().find(b"save") > 0
        except (FileNotFoundError, ProcessLookupError):
            return False

    def look(self):
        asleep = self.read(PANEL+"/bl_power") == "4"
        return [2 if self.there("/run/off") else int(asleep), self.there("/run/lid-closed.flag"),
                self.there("/run/power-fake-suspend-active.flag"), self.there("/run/bird/content-session.pid"),
                self.there("/run/bird/unsaved-1"), self.saving()]

    def settle(self):
        """Until nothing has changed for a while."""
        seen, since, end = None, 0, time.monotonic() + 20
        while time.monotonic() < end:
            try:
                now = self.look()
            except FileNotFoundError:
                now = None
            if now is None or now != seen:
                seen, since = now, time.monotonic()
            elif time.monotonic() - since > .6:
                return now
            time.sleep(.02)
        raise SystemExit("never settles")

    def end(self):
        for lock in self.locks.values():
            os.close(lock)
        for one in self.running:
            one.kill()
            one.wait()


def life(unit, dice, steps, log):
    lid = cable = tv = False
    while steps > 0:
        steps -= 1
        game, unsaved = (unit.there("/run/bird/"+n) for n in ("content-session.pid", "unsaved-1"))
        awake = unit.look()[0] == 0
        can = [OPEN if lid else CLOSE]*2 + [PRESS, HOLD, UNPLUG if cable else PLUG]
        if dice.random() < .3:
            can += [TV_OFF if tv else TV_ON]
        if awake and not lid:
            can += [QUIT]*2 if game else [] if unsaved else [START]*3
        if unsaved:
            can += [SAVED]*2
        if unit.saving():
            can += [FAILS]*3
        for one, on, name in ((PLAY, SILENT, "stay-awake"), (RING, QUIET, "stay-on")):
            if name in unit.locks:
                can += [on]
            elif awake:
                can += [one]
        # Now and then two things at once.
        both = [dice.choice(can)]
        if dice.random() < .2 and both[0] in (PRESS, HOLD, SAVED, FAILS):
            both.append(dice.choice([OPEN if lid else CLOSE, SAVED if unsaved else PRESS]))
        # What the next power off meets, and whether the next sleep is a long one.
        (unit.put if dice.random() < .3 else lambda n, _: unit.drop(n))("/run/exit-fails", "")
        unit.put("/storage/.config/system/configs/system.cfg", "\n".join(
            f"system.{n}={0 if long else 900}" for long in [dice.random() < .6]
            for n in ("shutdown_delay", "shutdown_delay_running_game")))
        for what in both:
            if what in (CLOSE, OPEN):
                lid = what == CLOSE
                unit.dispatch("lid", "close" if lid else "open")
            elif what == PRESS:
                unit.dispatch("power")
            elif what == HOLD:
                unit.dispatch("power", "hold")
            elif what in (PLUG, UNPLUG):
                cable = what == PLUG
                unit.put(POWER+"/axp20x-usb/online", str(int(cable)))
                unit.put(POWER+"/battery/status", "Not charging" if cable else "Discharging")
            elif what in (TV_ON, TV_OFF):
                tv = what == TV_ON
                unit.put(TV, "connected" if tv else "disconnected")
                if not tv and unit.there("/run/lid-closed.flag"):       # bird-dev's picture_moved
                    unit.dispatch("lid", "still")
            elif what == START:
                unit.put("/run/bird/content-session.pid", "1")
            elif what == QUIT:
                unit.put("/run/bird/unsaved-1", "")
                unit.drop("/run/bird/content-session.pid")
            elif what == SAVED:
                unit.drop("/run/bird/unsaved-1")
            elif what == FAILS:
                unit.put("/run/save-fails", "")
            elif what in (PLAY, RING):
                name = "stay-awake" if what == PLAY else "stay-on"
                file = "music-awake" if what == PLAY and dice.random() < .5 else name
                unit.locks[name] = os.open(unit.root/"run/bird"/file, os.O_WRONLY | os.O_CREAT, 0o600)
                fcntl.flock(unit.locks[name], fcntl.LOCK_EX)
            else:
                os.close(unit.locks.pop("stay-awake" if what == SILENT else "stay-on"))
        seen = unit.settle()
        unit.drop("/run/save-fails")
        log += [both[0], both[1] if len(both) > 1 else FRESH, *seen]
        if seen[0] == 2:
            break
    return steps


def record(job):
    tmp, seed, steps = job
    dice, log = random.Random(seed), []
    while steps > 0:
        home = Path(tempfile.mkdtemp(prefix="unit-", dir=tmp))
        unit = Unit(tmp, home)
        log += [FRESH] + [0]*7
        try:
            steps = life(unit, dice, steps, log)
        finally:
            unit.end()
        shutil.rmtree(home)
    return "".join(chr(97 + int(x)) for x in log)


def main():
    ask = argparse.ArgumentParser()
    ask.add_argument("--runs", type=int, default=200)
    ask.add_argument("--steps", type=int, default=40)
    ask.add_argument("--seed", type=int, default=1)
    ask = ask.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix="replay-"))
    try:
        build(tmp)
        with concurrent.futures.ThreadPoolExecutor(6 * (os.cpu_count() or 1)) as pool:
            logs = list(pool.map(record, [(tmp, ask.seed + n, ask.steps) for n in range(ask.runs)]))
        out = ["namespace pw", "pub fn recorded(n: u32) -> str {"]
        out += [f'    if n == {n}u32 {{ return "{log}" }}' for n, log in enumerate(logs)]
        out += ['    ""', "}",
                f'test "replay: the model allows what the code did" {{ assert refused({len(logs)}u32, 0u8, true) == 0u32 }}',
                'test "replay: a rule less is noticed" {',
                f"    for how: u8 in 1u8..4u8 {{ assert refused({len(logs)}u32, how, false) != 0u32 }}", "}"]
        shutil.copytree(HERE, tmp/"model", ignore=shutil.ignore_patterns("*_tests.blood", "__pycache__", ".blood"))
        (tmp/"model/logs.blood").write_text("\n".join(out) + "\n")
        print(f"{len(logs)} runs, {len(logs)*ask.steps} steps")
        subprocess.run(["blood", "pkg", "lock"], cwd=tmp/"model", check=True, capture_output=True)
        found = subprocess.run(["blood", "test", "-k", "replay", "--show-output", "--timeout=600"], cwd=tmp/"model",
                               capture_output=True, text=True)
        print("\n".join(dict.fromkeys((found.stdout + found.stderr).splitlines())))
        return found.returncode
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    if not sys.platform.startswith("linux") or os.getuid():
        sys.exit("needs Linux and root for a chroot")
    sys.exit(main())
