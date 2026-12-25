#!/usr/bin/env python3
"""A cable that arrives while bird-standby is on its way into deep sleep
(tools/system/bird-deep.h): the real program, static, in a disposable chroot.
The clock's wake alarm is a FIFO here, which stops the program between
stopping the charger and sleeping."""
import os, shutil, stat, subprocess, sys, tempfile, threading, time
from pathlib import Path

if not sys.platform.startswith("linux") or os.getuid():
    print("SKIP: needs Linux and root for a chroot")
    sys.exit(77)
ROOT = Path(__file__).resolve().parents[3]
TMP = tempfile.mkdtemp(prefix="bird-deep-")
subprocess.run(["gcc", "-static", "-O2", "-Wall", "-Wextra", "-Werror", f"-I{ROOT}/launcher", f"-I{ROOT}/tools/system",
                ROOT / "tools/system/bird-standby.c", "-o", f"{TMP}/bird-standby"], check=True)
open(TMP + "/stub.c", "w").write("int main(void){return 1;}\n")
subprocess.run(["gcc", "-static", TMP + "/stub.c", "-o", f"{TMP}/stub"], check=True)

def attempt(name, meanwhile):
    root = tempfile.mkdtemp(prefix="root-", dir=TMP)
    def put(p, v):
        p = root + p; os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "w").write(v + "\n")
    read = lambda p: open(root + p).read().strip()
    supply = "/sys/class/power_supply"
    for p, v in {"/sys/class/backlight/backlight/brightness": "50", "/sys/class/backlight/backlight/max_brightness": "100",
                 "/sys/class/backlight/backlight/bl_power": "0", "/sys/class/leds/green:power/brightness": "1",
                 "/sys/class/leds/red:status/brightness": "0", "/storage/.config/system/configs/system.cfg": "system.shutdown_delay=0",
                 supply + "/axp20x-usb/online": "0", supply + "/axp20x-usb/power/wakeup": "disabled",
                 supply + "/battery/status": "Discharging", supply + "/battery/capacity": "50",
                 supply + "/battery/charge_behaviour": "[auto] inhibit-charge", "/sys/power/mem_sleep": "s2idle [deep]",
                 "/sys/power/wakeup_count": "7", "/sys/power/state": ""}.items():
        put(p, v)
    for d in ("/run/bird", "/run/bird-powerstate", "/usr/bin", "/dev/input", "/storage/bird-data/Bird/log", "/sys/class/rtc/rtc0"):
        os.makedirs(root + d, exist_ok=True)
    open(root + "/run/bird-powerstate/charge-ready", "w").close()
    open(root + "/run/bird/application-contract-ready", "w").close()
    shutil.copy(TMP + "/bird-standby", root + "/usr/bin/bird-standby")
    for tool in ("bird-gain", "systemctl", "bird-scope"):
        shutil.copy(TMP + "/stub", root + "/usr/bin/" + tool)
    alarm = root + "/sys/class/rtc/rtc0/wakealarm"
    os.mkfifo(alarm)
    reached = threading.Event()

    def clock():
        said = ""
        while "+" not in said:          # disarm, then arm
            with open(alarm) as f:
                said += f.read()
        meanwhile(put)                  # the program now waits to read it back
        time.sleep(.05)
        with open(alarm, "w") as f:
            f.write("1\n")
        reached.set()
        while True:                     # disarm after the attempt
            with open(alarm) as f:
                f.read()

    threading.Thread(target=clock, daemon=True).start()
    standby = lambda *a: subprocess.Popen(["chroot", root, "/usr/bin/bird-standby", "native", *a])
    sleeper = standby("lid", "close")
    assert reached.wait(10), name + ": never tried to sleep"
    time.sleep(.3)
    state = read("/sys/power/state")
    assert standby("lid", "open").wait(5) == 0 and sleeper.wait(5) == 0, name
    return state

def cable(put):
    put("/sys/class/power_supply/axp20x-usb/online", "1")

def cable_and_gone(put):
    # bird-powerstate saw it and let the charger go on before it left again.
    put("/sys/class/power_supply/battery/charge_behaviour", "[auto] inhibit-charge")

assert attempt("nothing", lambda put: None) == "mem"
print("undisturbed: sleeps deeply")
for name, what in (("cable", cable), ("charger back on", cable_and_gone)):
    state = attempt(name, what)
    assert state == "", f"{name}: went into deep sleep with the charger unwatched ({state})"
    print(name + " in the gap: stays in ordinary standby")
shutil.rmtree(TMP)
