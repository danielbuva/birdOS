#!/usr/bin/env python3
"""bird-standby's "Stay awake" hook (docs/APPS.md) in a disposable chroot: the
real program, static, with fake panel files and a recording bird-gain."""
import fcntl, os, shutil, subprocess, sys, time, tempfile
from pathlib import Path

if not sys.platform.startswith("linux") or os.getuid():
    print("SKIP: needs Linux and root for a chroot")
    sys.exit(77)
ROOT = Path(__file__).resolve().parents[3]
TMP = tempfile.mkdtemp(prefix="bird-awake-")
subprocess.run(["gcc", "-static", "-O2", "-Wall", "-Wextra", "-Werror", f"-I{ROOT}/launcher", f"-I{ROOT}/tools/system",
                ROOT / "tools/system/bird-standby.c", "-o", f"{TMP}/bird-standby"], check=True)
root = tempfile.mkdtemp(prefix="root-", dir=TMP)
def put(p, v):
    p = root + p; os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "w").write(v + "\n")
for p, v in {"/sys/class/backlight/backlight/brightness": "50", "/sys/class/backlight/backlight/max_brightness": "100",
             "/sys/class/backlight/backlight/bl_power": "0", "/sys/class/leds/green:power/brightness": "1",
             "/sys/class/leds/red:status/brightness": "0", "/storage/.config/system/configs/system.cfg": "system.shutdown_delay=900"}.items():
    put(p, v)
for d in ("/run/bird", "/run/bird-powerstate", "/usr/bin", "/dev/input", "/storage/bird-data/Bird/log"):
    os.makedirs(root + d, exist_ok=True)
shutil.copy(TMP + "/bird-standby", root + "/usr/bin/bird-standby")
# bird-gain stands in as a static program that records each call
open(TMP + "/gain.c", "w").write('#include <fcntl.h>\n#include <string.h>\n#include <unistd.h>\nint main(int c,char**v){int f=open("/run/calls",O_WRONLY|O_CREAT|O_APPEND,0600);(void)!write(f,v[1],strlen(v[1]));(void)!write(f,"\\n",1);if(!strcmp(v[1],"audible"))(void)!write(1,"sink",4);return 0;}\n')
subprocess.run(["gcc", "-static", TMP + "/gain.c", "-o", root + "/usr/bin/bird-gain"], check=True)
open(root + "/run/bird/application-contract-ready", "w").close()
read = lambda p: open(root + p).read().strip() if os.path.exists(root + p) else ""
def standby(*a):
    return subprocess.Popen(["chroot", root, "/usr/bin/bird-standby", "native", *a])
lock = os.open(root + "/run/bird/stay-awake", os.O_WRONLY | os.O_CREAT, 0o600)
fcntl.flock(lock, fcntl.LOCK_EX)
s = standby("lid", "close"); time.sleep(0.5)
assert s.poll() is None and read("/sys/class/backlight/backlight/bl_power") == "4" and read("/run/calls") == "", read("/run/calls")
print("playing: screen off, sound untouched")
assert standby("lid", "open").wait(5) == 0 and s.wait(5) == 0
assert read("/sys/class/backlight/backlight/bl_power") == "0" and read("/run/calls") == ""
print("lid open: screen back")
s = standby("lid", "close"); time.sleep(0.5)
os.close(lock); time.sleep(0.5)
assert s.poll() is None and "mute" in read("/run/calls"), read("/run/calls")
print("sound stopped: ordinary standby (muted)")
assert standby("lid", "open").wait(5) == 0 and s.wait(5) == 0
assert "wake" in read("/run/calls") and read("/sys/class/backlight/backlight/bl_power") == "0"
os.remove(root + "/run/calls")
s = standby("lid", "close"); time.sleep(0.5)
assert "mute" in read("/run/calls")
print("no lock held (file left over): as before")
assert standby("lid", "open").wait(5) == 0 and s.wait(5) == 0
lock = os.open(root + "/run/bird/stay-awake", os.O_WRONLY)
fcntl.flock(lock, fcntl.LOCK_EX)
os.remove(root + "/run/calls")
s = standby("lid", "close"); time.sleep(0.5)
assert read("/run/calls") == ""
fcntl.flock(lock, fcntl.LOCK_UN); time.sleep(6)
assert "mute" in read("/run/calls"), read("/run/calls")
print("unlocked but still open: noticed within seconds")
assert standby("lid", "open").wait(5) == 0 and s.wait(5) == 0
os.close(lock)
# A low battery ends it, unless a cable charges (docs/MUSIC.md).
lock = os.open(root + "/run/bird/stay-awake", os.O_WRONLY)
fcntl.flock(lock, fcntl.LOCK_EX)
put("/sys/class/power_supply/battery/capacity", "9")
put("/sys/class/power_supply/battery/status", "Charging")
os.remove(root + "/run/calls")
s = standby("lid", "close"); time.sleep(0.5)
assert read("/run/calls") == "", read("/run/calls")
put("/sys/class/power_supply/battery/status", "Discharging"); time.sleep(6)
assert s.poll() is None and "mute" in read("/run/calls"), read("/run/calls")
assert standby("lid", "open").wait(5) == 0 and s.wait(5) == 0
os.close(lock)
os.remove(root + "/sys/class/power_supply/battery/capacity")
print("low battery: the sound ends, the handheld sleeps")
# A TV holds the picture (docs/HDMI.md): the lid does nothing until it lets go.
tv, light = "/sys/module/bird_tv/parameters/picture", "/sys/class/backlight/backlight/bl_power"
put(tv, "connected")
assert standby("lid", "close").wait(5) == 0 and read(light) == "0"
put(tv, "disconnected")
s = standby("lid", "still"); time.sleep(0.5)
assert s.poll() is None and read(light) == "4"
assert standby("lid", "open").wait(5) == 0 and s.wait(5) == 0 and read(light) == "0"
assert standby("lid", "still").wait(5) == 0 and read(light) == "0"
print("TV unplugged behind a shut lid: sleeps, but not once the lid is open")
# Power held in a game, the lid shut while its save is written, and the save
# fails: it sleeps on. With the lid open the screen comes back.
open(TMP + "/scope.c", "w").write('#include <string.h>\n#include <unistd.h>\nint main(int c,char**v){if(c>1&&!strcmp(v[1],"save"))while(access("/run/failed",F_OK))usleep(9999);return 0;}\n')
subprocess.run(["gcc", "-static", TMP + "/scope.c", "-o", root + "/usr/bin/bird-scope"], check=True)
put("/run/bird/unsaved-1", "")
for shut in (True, False):
    s = standby("power", "hold"); time.sleep(0.5)
    assert not shut or standby("lid", "close").wait(5) == 0
    put("/run/failed", ""); time.sleep(1)
    assert (s.poll() is None) == shut and read("/sys/class/backlight/backlight/bl_power") == ("4" if shut else "0"), shut
    if shut:
        os.remove(root + "/run/failed")
        assert standby("lid", "open").wait(5) == 0 and s.wait(5) == 0
    assert read("/sys/class/backlight/backlight/bl_power") == "0"
print("switching off failed: asleep behind a shut lid, lit with an open one")
# bird-init ends everything before systemctl has answered. That is the switch-off:
# the note that brings the person back into the game stays.
os.remove(root + "/run/bird/unsaved-1")
open(TMP + "/ends.c", "w").write('#include <signal.h>\n#include <unistd.h>\nint main(void){kill(getppid(),SIGTERM);sleep(5);return 0;}\n')
os.makedirs(root + "/flash/bird", exist_ok=True)
subprocess.run(["gcc", "-static", TMP + "/ends.c", "-o", root + "/usr/bin/systemctl"], check=True)
open(TMP + "/exit.c", "w").write('#include <unistd.h>\nint main(void){return unlink("/run/bird/content-session.pid");}\n')
subprocess.run(["gcc", "-static", TMP + "/exit.c", "-o", root + "/flash/bird/bird-fixed-control-exit.sh"], check=True)
put("/storage/bird-data/Bird/state/recent.txt", "/storage/roms/GB/Game.gb")
put("/run/bird/osd-target", "retroarch")
put("/run/bird/content-session.pid", "1")
assert standby("power", "hold").wait(10) == 0
assert read("/storage/bird-data/Bird/state/resume") == "/storage/roms/GB/Game.gb"
assert read("/sys/class/backlight/backlight/bl_power") == "4"
print("ended while asking to switch off: the game's note stays")
shutil.rmtree(TMP)
