#!/usr/bin/env python3
"""The sleeper a charger start runs (docs/CHARGER_START.md): the real
bird-standby built with BIRD_CHARGER_START=1, static, in a disposable chroot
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
subprocess.run(["gcc", "-static", "-O2", "-Wall", "-Wextra", "-Werror", "-DBIRD_CHARGER_START=1", *INCLUDE,
                ROOT / "tools/system/bird-standby.c", "-o", f"{TMP}/bird-standby"], check=True)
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
    '#include <fcntl.h>\n#include <string.h>\n#include <unistd.h>\nint main(int c,char**v){'
    'int f=open("/run/calls",O_WRONLY|O_CREAT|O_APPEND,0600);for(int i=1;i<c;i++){(void)!write(f,v[i],strlen(v[i]));'
    '(void)!write(f," ",1);}(void)!write(f,"\\n",1);if(c>1&&!strcmp(v[1],"audible"))(void)!write(1,"sink",4);return 0;}\n')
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
