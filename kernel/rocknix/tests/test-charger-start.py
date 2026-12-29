#!/usr/bin/env python3
"""The sleeper a charger start runs (docs/CHARGER_START.md): the real
bird-standby, static, in a disposable chroot
with fake panel, battery and cable files. No input devices: a press during the
battery picture is stood in for by a wake."""
import os, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

if not sys.platform.startswith("linux") or os.getuid():
    print("SKIP: needs Linux and root for a chroot")
    sys.exit(77)
ROOT = Path(__file__).resolve().parents[3]
TMP = tempfile.mkdtemp(prefix="bird-charger-")
INCLUDE = [f"-I{ROOT}/launcher", f"-I{ROOT}/tools/system"]
# With the empty battery on: it switches off what the cable started.
subprocess.run(["gcc", "-static", "-O2", "-Wall", "-Wextra", "-Werror", "-DBIRD_BATTERY_EMPTY=1",
                *INCLUDE, ROOT / "tools/system/bird-standby.c", "-o", f"{TMP}/bird-standby"], check=True)
# One static program stands in for bird-gain and systemctl.
Path(TMP + "/stub.c").write_text(
    '#include <fcntl.h>\n#include <signal.h>\n#include <string.h>\n#include <unistd.h>\nint main(int c,char**v){'
    'int f=open("/run/calls",O_WRONLY|O_CREAT|O_APPEND,0600);for(int i=1;i<c;i++){(void)!write(f,v[i],strlen(v[i]));'
    '(void)!write(f," ",1);}(void)!write(f,"\\n",1);if(c>1&&!strcmp(v[1],"audible"))(void)!write(1,"sink",4);'
    # bird-init ending everything before systemctl has answered.
    'if(c>1&&!strcmp(v[1],"--no-block")&&!access("/run/ending",F_OK)){kill(getppid(),SIGTERM);sleep(5);}return 0;}\n')
subprocess.run(["gcc", "-static", TMP + "/stub.c", "-o", TMP + "/stub"], check=True)
MENU = b"\x11\x22\x33\x00" * (720 * 480)  # The framebuffer: a file of the menu's own pixels.
LIGHT = "/sys/class/backlight/backlight/bl_power"
USB = "/sys/class/power_supply/axp20x-usb/online"
FLAG, LID = "/run/bird/standby.charger", "/run/lid-closed.flag"
ASKED, GOING = "/run/bird/empty-asked", "/run/bird/standby.going"


class Unit:
    """A handheld of its own for one case, so the cases can wait side by side."""

    def __init__(self, timed=True):
        self.root = tempfile.mkdtemp(prefix="root-", dir=TMP)
        for p, v in {"/sys/class/backlight/backlight/brightness": "50",
                     "/sys/class/backlight/backlight/max_brightness": "100", LIGHT: "0",
                     "/sys/class/leds/green:power/brightness": "1", "/sys/class/leds/red:status/brightness": "0",
                     USB: "1", "/sys/class/power_supply/battery/status": "Charging",
                     "/sys/class/power_supply/battery/capacity": "45", "/run/bird-powerstate/charge-ready": "",
                     "/run/bird/application-contract-ready": "",
                     "/storage/.config/system/configs/system.cfg": "system.shutdown_delay=900"}.items():
            self.put(p, v)
        for d in ("/usr/bin", "/dev/input", "/storage/bird-data/Bird/log"):
            os.makedirs(self.root + d, exist_ok=True)
        for made, name in (("bird-standby", "bird-standby"), ("stub", "bird-gain"), ("stub", "systemctl")):
            os.link(f"{TMP}/{made}", f"{self.root}/usr/bin/{name}")  # A copy could still be open for writing when it starts.
        Path(self.root + "/dev/fb0").write_bytes(MENU)
        if not timed:  # OFF AFTER is off
            self.put("/storage/bird-data/Bird/state/off-after", "0")
            self.put("/storage/.config/system/configs/system.cfg", "system.suspend.enable_timed_shutdown=0")

    def put(self, p, v):
        p = self.root + p
        os.makedirs(os.path.dirname(p), exist_ok=True)
        Path(p).write_text(v + "\n")

    def read(self, p):
        return Path(self.root + p).read_text().strip() if self.has(p) else ""

    def has(self, p):
        return os.path.exists(self.root + p)

    def remove(self, p):
        os.remove(self.root + p)

    def screen(self):
        return Path(self.root + "/dev/fb0").read_bytes()

    def standby(self, *a):
        return subprocess.Popen(["chroot", self.root, "/usr/bin/bird-standby", "native", *a])

    def until(self, fn, seconds=8):
        end = time.monotonic() + seconds
        while not fn():
            assert time.monotonic() < end, (self.read(LIGHT), self.read("/run/calls"))
            time.sleep(.05)

    def picture_then_dark(self):
        child = self.standby("power", "charger")
        self.until(lambda: self.screen() != MENU, 3)
        assert self.read(LIGHT) == "0", "the panel went dark before the battery was seen"
        self.until(lambda: self.read(LIGHT) == "4")
        self.until(lambda: self.screen() == MENU, 2)
        return child


CASES = []


def case(said):
    def add(run):
        CASES.append((said, run))
        return run
    return add


@case("the battery, then dark, with the menu's picture back underneath, and Power brings the menu")
def battery():
    u = Unit()
    for _ in range(2):  # and the same once more after it
        child = u.picture_then_dark()
        assert child.poll() is None and "poweroff" not in u.read("/run/calls")
        assert u.standby("power").wait(5) == 0 and child.wait(5) == 0
        assert u.read(LIGHT) == "0" and not u.has("/run/power-fake-suspend-active.flag")


@case("a cable out for a moment changes nothing, and the cable gone switches off")
def cable():
    u = Unit()
    child = u.picture_then_dark()
    u.put(USB, "0")
    time.sleep(4)
    u.put(USB, "1")  # back in time: it stays
    time.sleep(9)
    assert child.poll() is None and "poweroff" not in u.read("/run/calls")
    u.put(USB, "0")
    assert child.wait(25) == 0 and "start poweroff.target" in u.read("/run/calls")


@case("a wake during the battery: an ordinary start, nothing touched")
def woken():
    u = Unit()
    child = u.standby("power", "charger")
    u.until(lambda: u.screen() != MENU, 3)
    assert u.standby("power").wait(5) == 0 and child.wait(5) == 0
    assert u.screen() == MENU and u.read(LIGHT) == "0" and u.read("/run/calls") == ""
    assert not u.has("/run/bird/standby.state")


@case("left alone: a shut lid and a game")
def left_alone():
    u = Unit()
    for path in (LID, "/run/bird/content-session.pid"):
        u.put(path, "1")
        assert u.standby("power", "charger").wait(5) == 0 and u.screen() == MENU and u.read(LIGHT) == "0", path
        u.remove(path)


# Shut during the battery, and volume works behind a shut lid: the lid is not forgotten.
@case("a lid shut during the battery stays dark, and the cable's end still switches off")
def shut_meanwhile():
    u = Unit()
    child = u.standby("power", "charger")
    u.until(lambda: u.screen() != MENU, 3)
    assert u.standby("lid", "close").wait(5) == 0
    assert u.standby("power").wait(5) == 0  # ignored behind a shut lid
    fd = os.open(u.root + "/run/bird/standby.wake", os.O_WRONLY | os.O_NONBLOCK)
    os.write(fd, b"w")  # stands for the button
    os.close(fd)
    u.until(lambda: u.read(LIGHT) == "4" and u.screen() == MENU)
    assert u.has(LID) and u.has(FLAG)
    u.put(USB, "0")
    assert child.wait(25) == 0 and "start poweroff.target" in u.read("/run/calls")


# The lid's sleeper came first, and OFF AFTER is off, so it polls with no end.
@case("a lid known to be shut: its sleeper switches off when the cable goes")
def lid_first():
    u = Unit(timed=False)
    child = u.standby("lid", "close")
    u.until(lambda: u.read(LIGHT) == "4")
    time.sleep(1)
    assert u.standby("power", "charger").wait(5) == 0
    u.put(USB, "0")
    assert child.wait(25) == 0 and "start poweroff.target" in u.read("/run/calls")


# Opened by hand, it is an ordinary session again.
@case("after a wake by hand, pulling the cable switches nothing off")
def by_hand():
    u = Unit(timed=False)
    child = u.standby("lid", "close")
    u.until(lambda: u.read(LIGHT) == "4")
    assert u.standby("power", "charger").wait(5) == 0
    assert u.standby("lid", "open").wait(8) == 0 and child.wait(8) == 0
    assert u.read(LIGHT) == "0" and not u.has(FLAG)
    child = u.standby("lid", "close")
    u.until(lambda: u.read(LIGHT) == "4")
    u.put(USB, "0")
    time.sleep(14)
    assert child.poll() is None and "poweroff" not in u.read("/run/calls")
    assert u.standby("lid", "open").wait(8) == 0 and child.wait(8) == 0


# Where nothing sleeps, no note stays: hours later it would switch off the first sleep.
@case("with a TV, or a shut lid nobody sleeps for, no note of the cable stays")
def no_note():
    tv = "/sys/module/bird_tv/parameters/picture"
    for shut in (False, True):
        u = Unit(timed=False)
        u.put(tv, "connected")
        if shut:
            u.put(LID, "1")
        assert u.standby("power", "charger").wait(5) == 0 and u.screen() == MENU and u.read(LIGHT) == "0"
        assert not u.has(FLAG)
    u = Unit(timed=False)
    u.put(LID, "1")  # shut, and nothing asleep for it
    assert u.standby("power", "charger").wait(5) == 0 and not u.has(FLAG)


@case("a game that came during the battery is not covered")
def game_came():
    u = Unit(timed=False)
    child = u.standby("power", "charger")
    u.until(lambda: u.screen() != MENU, 3)
    u.put("/run/bird/content-session.pid", "1")
    assert child.wait(12) == 0 and u.read(LIGHT) == "0" and u.screen() == MENU
    assert not u.has(FLAG) and not u.has("/run/bird/standby.state")


# Nearly empty on a weak cable: the cable stays in, the battery still runs down.
def weak():
    u = Unit(timed=False)
    u.put("/sys/class/power_supply/battery/status", "Discharging")
    return u


@case("empty battery while dark from a charger start: off, with the cable still in")
def empty_dark():
    u = weak()
    child = u.picture_then_dark()
    u.put(ASKED, "")  # as bird-powerstate does before it speaks
    assert u.standby("power", "empty").wait(30) == 0 and child.wait(30) == 0
    assert "start poweroff.target" in u.read("/run/calls") and u.has(GOING)


@case("empty said during the battery picture: straight on to off")
def empty_picture():
    u = weak()
    child = u.standby("power", "charger")
    u.until(lambda: u.screen() != MENU, 3)
    u.put(ASKED, "")
    assert u.standby("power", "empty").wait(30) == 0 and child.wait(30) == 0
    assert "start poweroff.target" in u.read("/run/calls") and u.screen() == MENU


# The same, ended by bird-init while it asks: that is the switch-off, so nothing is
# taken back. The screen stays dark and the note of the cable stays for bird-init.
@case("ended while asking to switch off: still a switch-off")
def ended():
    u = weak()
    child = u.picture_then_dark()
    u.put("/run/ending", "")
    u.put(ASKED, "")
    assert u.standby("power", "empty").wait(30) == 0 and child.wait(30) == 0
    assert u.has(FLAG) and u.read(LIGHT) == "4" and u.has(GOING)


with ThreadPoolExecutor(len(CASES)) as pool:
    for said, done in [(said, pool.submit(run)) for said, run in CASES]:
        done.result()
        print("ok - " + said)

# The guard against a loop, as bird-init decides it (bird-charger-start.h): a weak
# cable that reads 0 at an ordinary start's empty power off must not undo it.
Path(TMP + "/guard.c").write_text(
    '#include <assert.h>\n#include <stdio.h>\n#include "bird-charger-start.h"\nint main(void){'
    # empty, cable, sleeper, guarded
    'assert(charger_guards(1,0,1,0));'   # dark and empty, the cable reads 0
    'assert(charger_guards(1,0,0,1));'   # the ordinary start after it, cable reads 0 again
    'assert(!charger_guards(1,0,0,0));'  # played until empty, no cable
    'assert(!charger_guards(0,1,1,1));'  # a battery that isn't empty clears it
    'return 0;}\n')
subprocess.run(["gcc", "-Wall", "-Werror", *INCLUDE, TMP + "/guard.c", "-o", TMP + "/guard"], check=True)
subprocess.run([TMP + "/guard"], check=True)
print("ok - the guard outlasts an empty power off with no cable seen")

# The row writes the file that bird-powerstate reads, and a release build says so
# to both.
header = (ROOT / "launcher/bird-charger-start.h").read_text()
setting = header.split('#define CHARGER_START_SETTING "')[1].split('"')[0]
assert f'"{setting}",' in (ROOT / "launcher/menu.generated.h").read_text()
payload = (ROOT / "kernel/rocknix/provision/payload.py").read_text()
assert 'BIRD_RELEASE_BUILD="1"' in payload
print("ok - the menu's row and bird-powerstate name one file")
