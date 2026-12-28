#!/usr/bin/env python3
"""The GPU governor after standby when a game with a power mode ends meanwhile
(tools/system/bird-standby.c, bird-perf.h): the real program, static, in a
disposable chroot with fake sysfs files."""
import os, shutil, subprocess, sys, tempfile, time
from pathlib import Path

if not sys.platform.startswith("linux") or os.getuid():
    print("SKIP: needs Linux and root for a chroot")
    sys.exit(77)
ROOT = Path(__file__).resolve().parents[3]
TMP = tempfile.mkdtemp(prefix="bird-standby-perf-")
GOVERNOR = "/sys/devices/platform/soc/1800000.gpu/devfreq/1800000.gpu/governor"
RECORD = "/run/bird/perf.state"

def build(name, source=None):
    path = source or f"{TMP}/{name}.c"
    subprocess.run(["gcc", "-static", "-O2", "-Wall", "-Wextra", "-Werror", "-DLID_GRACE_MS=1500",
                    f"-I{ROOT}/launcher", f"-I{ROOT}/tools/system", path, "-o", f"{TMP}/{name}"], check=True)

build("bird-standby", ROOT / "tools/system/bird-standby.c")
Path(TMP + "/bird-gain.c").write_text('#include <unistd.h>\nint main(void){return write(1, "sink", 4) != 4;}\n')
Path(TMP + "/fails.c").write_text("int main(void){return 1;}\n")
Path(TMP + "/works.c").write_text("int main(void){return 0;}\n")
# The game is told to leave: its owner puts the governor back and removes the record.
Path(TMP + "/exit.c").write_text('''#include <fcntl.h>
#include <string.h>
#include <unistd.h>
int main(void) {
    int f = open("%s", O_WRONLY | O_TRUNC);
    if (f < 0 || write(f, "simple_ondemand\\n", 16) != 16) return 1;
    return unlink("%s") || unlink("/run/bird/content-session.pid");
}
''' % (GOVERNOR, RECORD))
for tool in ("bird-gain", "fails", "works", "exit"):
    build(tool)

def handheld():
    root = tempfile.mkdtemp(prefix="root-", dir=TMP)
    def put(p, v):
        p = root + p
        os.makedirs(os.path.dirname(p), exist_ok=True)
        Path(p).write_text(v + "\n")
    for p, v in {"/sys/class/backlight/backlight/brightness": "50",
                 "/sys/class/backlight/backlight/max_brightness": "100",
                 "/sys/class/backlight/backlight/bl_power": "0",
                 "/sys/class/leds/green:power/brightness": "1", "/sys/class/leds/red:status/brightness": "0",
                 "/storage/.config/system/configs/system.cfg": "system.shutdown_delay=900",
                 GOVERNOR: "performance", RECORD: "version=1 cpu=0 gpu=simple_ondemand"}.items():
        put(p, v)
    for d in ("/run/bird-powerstate", "/usr/bin", "/flash/bird", "/dev/input", "/storage/bird-data/Bird/log"):
        os.makedirs(root + d, exist_ok=True)
    Path(root + "/run/bird/application-contract-ready").touch()
    for tool, stands_for in (("bird-standby", "usr/bin/bird-standby"), ("bird-gain", "usr/bin/bird-gain"),
                             ("fails", "usr/bin/systemctl"), ("works", "usr/bin/bird-scope"),
                             ("exit", "flash/bird/bird-fixed-control-exit.sh")):
        shutil.copy(f"{TMP}/{tool}", f"{root}/{stands_for}")
    def standby(*a):
        return subprocess.Popen(["chroot", root, "/usr/bin/bird-standby", "native", *a])
    return root, standby

def read(root, p):
    return Path(root + p).read_text().strip()

def asleep(root):
    for _ in range(200):
        if read(root, GOVERNOR) == "powersave":
            return
        time.sleep(.02)
    raise AssertionError("never went to sleep: " + read(root, GOVERNOR))

# A game that goes on gets its governor back.
root, standby = handheld()
sleeper = standby("lid", "close")
asleep(root)
assert standby("lid", "open").wait(10) == 0 and sleeper.wait(10) == 0
assert read(root, GOVERNOR) == "performance", read(root, GOVERNOR)
print("a game still running: its governor is back")

# The lid closed as the game was quitting: it ends while the handheld sleeps.
root, standby = handheld()
sleeper = standby("lid", "close")
asleep(root)
Path(root + GOVERNOR).write_text("simple_ondemand\n")
os.remove(root + RECORD)
assert standby("lid", "open").wait(10) == 0 and sleeper.wait(10) == 0
assert read(root, GOVERNOR) == "simple_ondemand", read(root, GOVERNOR)
print("a game that ended during sleep: the old governor stays")

# Standby ends the game to switch off, and the switch-off is called off.
root, standby = handheld()
Path(root + "/run/bird/content-session.pid").write_text("1\n")
assert standby("power", "hold").wait(30) == 0
assert not os.path.exists(root + RECORD), "the game was not told to leave"
assert read(root, GOVERNOR) == "simple_ondemand", read(root, GOVERNOR)
print("switch-off called off after the game ended: the old governor stays")
shutil.rmtree(TMP)
