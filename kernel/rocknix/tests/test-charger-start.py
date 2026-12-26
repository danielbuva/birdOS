#!/usr/bin/env python3
"""The sleeper a charger start runs (docs/CHARGER_START.md): the real
bird-standby, static, in a disposable chroot
with fake panel, battery and cable files. No input devices: a press during the
battery picture is stood in for by a wake."""
import os, shutil, subprocess, sys, tempfile, time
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
root = tempfile.mkdtemp(prefix="root-", dir=TMP)


def put(p, v):
    p = root + p
    os.makedirs(os.path.dirname(p), exist_ok=True)
    Path(p).write_text(v + "\n")


def read(p):
    return Path(root + p).read_text().strip() if os.path.exists(root + p) else ""


light = "/sys/class/backlight/backlight/bl_power"
usb = "/sys/class/power_supply/axp20x-usb/online"
for p, v in {"/sys/class/backlight/backlight/brightness": "50", "/sys/class/backlight/backlight/max_brightness": "100",
             light: "0", "/sys/class/leds/green:power/brightness": "1", "/sys/class/leds/red:status/brightness": "0",
             usb: "1", "/sys/class/power_supply/battery/status": "Charging",
             "/sys/class/power_supply/battery/capacity": "45", "/run/bird-powerstate/charge-ready": "",
             "/run/bird/application-contract-ready": "",
             "/storage/.config/system/configs/system.cfg": "system.shutdown_delay=900"}.items():
    put(p, v)
for d in ("/usr/bin", "/dev/input", "/storage/bird-data/Bird/log"):
    os.makedirs(root + d, exist_ok=True)
shutil.copy(TMP + "/bird-standby", root + "/usr/bin/bird-standby")
# One static program stands in for bird-gain and systemctl.
Path(TMP + "/stub.c").write_text(
    '#include <fcntl.h>\n#include <signal.h>\n#include <string.h>\n#include <unistd.h>\nint main(int c,char**v){'
    'int f=open("/run/calls",O_WRONLY|O_CREAT|O_APPEND,0600);for(int i=1;i<c;i++){(void)!write(f,v[i],strlen(v[i]));'
    '(void)!write(f," ",1);}(void)!write(f,"\\n",1);if(c>1&&!strcmp(v[1],"audible"))(void)!write(1,"sink",4);'
    # bird-init ending everything before systemctl has answered.
    'if(c>1&&!strcmp(v[1],"--no-block")&&!access("/run/ending",F_OK)){kill(getppid(),SIGTERM);sleep(5);}return 0;}\n')
subprocess.run(["gcc", "-static", TMP + "/stub.c", "-o", root + "/usr/bin/bird-gain"], check=True)
shutil.copy(root + "/usr/bin/bird-gain", root + "/usr/bin/systemctl")
# The framebuffer: a file of the menu's own pixels.
MENU = b"\x11\x22\x33\x00" * (720 * 480)
Path(root + "/dev/fb0").write_bytes(MENU)


def screen():
    return Path(root + "/dev/fb0").read_bytes()


def standby(*a):
    return subprocess.Popen(["chroot", root, "/usr/bin/bird-standby", "native", *a])


def until(fn, seconds=8):
    end = time.monotonic() + seconds
    while not fn():
        assert time.monotonic() < end, (read(light), read("/run/calls"))
        time.sleep(.05)


def picture_then_dark():
    child = standby("power", "charger")
    until(lambda: screen() != MENU, 3)
    assert read(light) == "0", "the panel went dark before the battery was seen"
    until(lambda: read(light) == "4")
    until(lambda: screen() == MENU, 2)
    return child


child = picture_then_dark()
assert child.poll() is None and "poweroff" not in read("/run/calls")
print("ok - the battery, then dark, with the menu's picture back underneath")
assert standby("power").wait(5) == 0 and child.wait(5) == 0
assert read(light) == "0" and not os.path.exists(root + "/run/power-fake-suspend-active.flag")
print("ok - Power brings the menu")

child = picture_then_dark()
put(usb, "0")
time.sleep(4)
put(usb, "1")  # back in time: it stays
time.sleep(9)
assert child.poll() is None and "poweroff" not in read("/run/calls")
print("ok - a cable out for a moment changes nothing")
put(usb, "0")
assert child.wait(25) == 0 and "start poweroff.target" in read("/run/calls")
print("ok - the cable gone: off")
for f in ("/run/calls", "/run/power-fake-suspend-active.flag", "/run/bird/standby.state"):
    if os.path.exists(root + f):
        os.remove(root + f)
put(usb, "1")
put(light, "0")

child = standby("power", "charger")
until(lambda: screen() != MENU, 3)
assert standby("power").wait(5) == 0 and child.wait(5) == 0
assert screen() == MENU and read(light) == "0" and read("/run/calls") == ""
assert not os.path.exists(root + "/run/bird/standby.state")
print("ok - a wake during the battery: an ordinary start, nothing touched")

for what, path in (("a shut lid", "/run/lid-closed.flag"), ("a game", "/run/bird/content-session.pid")):
    put(path, "1")
    assert standby("power", "charger").wait(5) == 0 and screen() == MENU and read(light) == "0"
    os.remove(root + path)
    print(f"ok - left alone: {what}")

flag, lid = "/run/bird/standby.charger", "/run/lid-closed.flag"
def fresh():
    for f in ("/run/calls", "/run/power-fake-suspend-active.flag", "/run/bird/standby.state", flag, lid):
        if os.path.exists(root + f):
            os.remove(root + f)
    put(usb, "1")
    put(light, "0")


# Shut during the battery, and volume works behind a shut lid: the lid is not forgotten.
fresh()
child = standby("power", "charger")
until(lambda: screen() != MENU, 3)
assert standby("lid", "close").wait(5) == 0
assert standby("power").wait(5) == 0  # ignored behind a shut lid
fd = os.open(root + "/run/bird/standby.wake", os.O_WRONLY | os.O_NONBLOCK)
os.write(fd, b"w")  # stands for the button
os.close(fd)
until(lambda: read(light) == "4" and screen() == MENU)
assert os.path.exists(root + lid) and os.path.exists(root + flag)
put(usb, "0")
assert child.wait(25) == 0 and "start poweroff.target" in read("/run/calls")
print("ok - a lid shut during the battery stays dark, and the cable's end still switches off")

# The lid's sleeper came first, and OFF AFTER is off, so it polls with no end.
fresh()
put("/storage/bird-data/Bird/state/off-after", "0")
put("/storage/.config/system/configs/system.cfg", "system.suspend.enable_timed_shutdown=0")
child = standby("lid", "close")
until(lambda: read(light) == "4")
time.sleep(1)
assert standby("power", "charger").wait(5) == 0
put(usb, "0")
assert child.wait(25) == 0 and "start poweroff.target" in read("/run/calls")
print("ok - a lid known to be shut: its sleeper switches off when the cable goes")

# Opened by hand, it is an ordinary session again.
fresh()
child = standby("lid", "close")
until(lambda: read(light) == "4")
assert standby("power", "charger").wait(5) == 0
assert standby("lid", "open").wait(8) == 0 and child.wait(8) == 0
assert read(light) == "0" and not os.path.exists(root + flag)
child = standby("lid", "close")
until(lambda: read(light) == "4")
put(usb, "0")
time.sleep(14)
assert child.poll() is None and "poweroff" not in read("/run/calls")
assert standby("lid", "open").wait(8) == 0 and child.wait(8) == 0
print("ok - after a wake by hand, pulling the cable switches nothing off")

# Where nothing sleeps, no note stays: hours later it would switch off the first sleep.
tv = "/sys/module/bird_tv/parameters/picture"
for shut in (False, True):
    fresh()
    put(tv, "connected")
    if shut:
        put(lid, "1")
    assert standby("power", "charger").wait(5) == 0 and screen() == MENU and read(light) == "0"
    assert not os.path.exists(root + flag)
os.remove(root + tv)
fresh()
put(lid, "1")  # shut, and nothing asleep for it
assert standby("power", "charger").wait(5) == 0 and not os.path.exists(root + flag)
print("ok - with a TV, or a shut lid nobody sleeps for, no note of the cable stays")

fresh()
child = standby("power", "charger")
until(lambda: screen() != MENU, 3)
put("/run/bird/content-session.pid", "1")
assert child.wait(12) == 0 and read(light) == "0" and screen() == MENU
assert not os.path.exists(root + flag) and not os.path.exists(root + "/run/bird/standby.state")
os.remove(root + "/run/bird/content-session.pid")
print("ok - a game that came during the battery is not covered")

# Nearly empty on a weak cable: the cable stays in, the battery still runs down.
asked, going = "/run/bird/empty-asked", "/run/bird/standby.going"
def weak():
    fresh()
    for f in (asked, going):
        if os.path.exists(root + f):
            os.remove(root + f)
    put("/sys/class/power_supply/battery/status", "Discharging")


weak()
child = picture_then_dark()
put(asked, "")  # as bird-powerstate does before it speaks
assert standby("power", "empty").wait(30) == 0 and child.wait(30) == 0
assert "start poweroff.target" in read("/run/calls") and os.path.exists(root + going)
print("ok - empty battery while dark from a charger start: off, with the cable still in")

weak()
child = standby("power", "charger")
until(lambda: screen() != MENU, 3)
put(asked, "")
assert standby("power", "empty").wait(30) == 0 and child.wait(30) == 0
assert "start poweroff.target" in read("/run/calls") and screen() == MENU
print("ok - empty said during the battery picture: straight on to off")

# The same, ended by bird-init while it asks: that is the switch-off, so nothing is
# taken back. The screen stays dark and the note of the cable stays for bird-init.
weak()
child = picture_then_dark()
put("/run/ending", "")
put(asked, "")
assert standby("power", "empty").wait(30) == 0 and child.wait(30) == 0
assert os.path.exists(root + "/run/bird/standby.charger") and read(light) == "4" and os.path.exists(root + going)
print("ok - ended while asking to switch off: still a switch-off")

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
