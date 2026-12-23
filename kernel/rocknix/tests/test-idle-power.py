#!/usr/bin/env python3
"""The menu power recorder on a fake console with a battery that has resistance,
falls unevenly and is read with noise: order, answers, limits and restoring."""
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/a53"))
import idle_power as ip

PAD = "sys/class/input/event4/device/"
USB = "sys/class/power_supply/axp20x-usb/online"
OHM = .15
OFFSET = 449  # what the chip reads with nothing going in


class Fake(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.random = random.Random(7)
        self.time = 0.0
        self.irqs = 0.0
        self.noise = 1.0
        self.limited = True
        self.at = {}
        self.seen = []
        for path, text in {
            PAD + "name": "H700 Gamepad", PAD + "poll": "3",
            "sys/class/input/event0/device/name": "axp20x-pek",
            ip.CPU + "scaling_min_freq": "480000", ip.CPU + "scaling_governor": "ondemand",
            ip.CPU + "scaling_available_frequencies": "480000 720000 936000 1416000",
            ip.BATTERY + "status": "Charging", ip.BATTERY + "capacity": "60",
            ip.LIGHT + "brightness": "900", ip.LIGHT + "bl_power": "0",
            ip.LIGHT + "max_brightness": "2499", USB: "1", "run/bird/x": "",
        }.items():
            self.put(path, text)
        self.meter()

    def put(self, path, text):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text + "\n")

    def get(self, path):
        return (self.root / path).read_text().strip()

    def cable(self, on):
        self.put(USB, "1" if on else "0")
        self.put(ip.BATTERY + "status", "Charging" if on else "Discharging")

    def load(self):
        """Milliamps. Sticks cost nothing, as far as anyone knows."""
        light = 0 if self.get(ip.LIGHT + "bl_power") == "4" else int(self.get(ip.LIGHT + "brightness"))
        return 200 + light * .1 + (8 if self.get(ip.CPU + "scaling_governor") == "performance" else 0)

    def meter(self):
        """The cell falls 1.5 mV a minute, slower later. A port that gives
        450 mA charges with the rest, a wall charger with a fixed 1000 mA."""
        cell = 3900 - 1.5 * (self.time / 60) ** .9
        into = -self.load()
        if self.get(USB) == "1":
            into = 450 + into if self.limited else 1000
        volts = cell + into * OHM + self.random.gauss(0, self.noise)
        amps = OFFSET + max(into, 0) + self.random.gauss(0, self.noise)
        self.put(ip.BATTERY + "voltage_now", str(round(volts) * 1000))
        self.put(ip.BATTERY + "current_now", str(round(amps) * 1000))
        self.put("proc/interrupts", f"   CPU0\n 45: {int(self.irqs)} GICv2 77 Level 5070000.adc\nIPI0: 7 Rescheduling")
        self.put("proc/stat", f"cpu 1 2\nctxt {int(self.irqs) * 2}")

    def sleep(self, seconds):
        self.time += seconds
        self.irqs += seconds * {0: 0, 3: 600, 10: 300}[int(self.get(PAD + "poll"))]
        if seconds == ip.SETTLE:
            self.seen.append((self.get(PAD + "poll"), self.get(ip.LIGHT + "brightness"), self.get(ip.LIGHT + "bl_power")))
        for when in sorted(self.at):
            if self.time >= when:
                self.at.pop(when)()
        self.meter()

    def record(self, arms, blocks=4, **more):
        out = self.root / "out.json"
        result = ip.run(ip.Console(self.root), arms, out, blocks,
                        sleep=self.sleep, clock=lambda: self.time, **more)
        self.assertEqual(json.loads(out.read_text())["ended"], result["ended"])
        self.assertEqual([self.get(p) for p in (PAD + "poll", ip.CPU + "scaling_min_freq", ip.CPU + "scaling_governor",
                                                ip.LIGHT + "brightness", ip.LIGHT + "bl_power")],
                         ["3", "480000", "ondemand", "900", "0"])
        return result

    def test_milliwatts(self):
        """One unplug and one replug give the draw of each arm within its margin."""
        self.at = {30: lambda: self.cable(False), 60 + 4 * 12 * 24 + 60: lambda: self.cable(True)}
        r = self.record(["light=25", "governor=performance", "poll=0", "dark=1"], 12)
        self.assertEqual((r["ended"], len(r["charging"])), ("complete", ip.CALIBRATE))
        s = r["summary"]
        self.assertAlmostEqual(s["battery"]["milliohm"], 150, delta=s["battery"]["margin"])
        for name, ma in {"light=25": -87.5, "governor=performance": 8, "poll=0": 0, "dark=1": -90}.items():
            self.assertAlmostEqual(s[name]["adds_mw"], ma * 3.86, delta=s[name]["margin_mw"] * 1.5, msg=name)
        self.assertLess(s["poll=0"]["margin_mw"], 10)
        self.assertLess(s["light=25"]["margin_mw"], 40)
        self.assertEqual(r["per_second"]["poll=0"], {"off": {"context switches": 1200, "5070000.adc": 600}, "on": {}})

    def test_order(self):
        self.cable(False)
        self.record(["poll=10", "poll=0"], 2, wait=0)
        self.assertEqual([poll for poll, *_ in self.seen],
                         "3 10 10 3 3 0 0 3 3 0 0 3 3 10 10 3".split())

    def test_no_milliwatts_without_a_fixed_port(self):
        """A charger that covers the load tells nothing, and it says so."""
        self.limited = False
        self.cable(False)
        self.at[60 + 4 * 24] = lambda: self.cable(True)
        s = self.record(["light=25"])["summary"]
        self.assertIn("did not follow", s["no_milliwatts"])
        self.assertNotIn("adds_mw", s["light=25"])
        self.setUp()
        self.cable(False)
        s = self.record(["light=25"], wait=5)["summary"]
        self.assertIn("not charging within", s["no_milliwatts"])
        self.assertAlmostEqual(s["light=25"]["adds_mv"], 87.5 * OHM, delta=1)

    def test_dimming_is_off_meanwhile(self):
        """It starts on a dimmed menu and puts the choice back."""
        tool = self.root / "usr/bin/bird-dim"
        tool.parent.mkdir(parents=True)
        tool.write_text(f"""#!/bin/sh
cd {self.root}
case $1 in
    status) echo on dimmed ;;
    off) echo 900 >{ip.LIGHT}brightness ;;
esac
echo $1 >>calls
""")
        tool.chmod(0o755)
        self.put(ip.LIGHT + "brightness", "25")
        self.cable(False)
        r = self.record(["poll=0"], wait=0)
        self.assertEqual((len(r["blocks"]["poll=0"]), r["screen"][0]), (4, "900"))
        self.assertEqual(self.get("calls").split(), ["status", "off", "on"])

    def test_every_end_restores(self):
        for reason, change in {
            "not on battery": lambda: self.cable(True),
            "battery low": lambda: self.put(ip.BATTERY + "capacity", "19"),
            "not at the menu": lambda: self.put("run/lid-closed.flag", ""),
            "the screen changed": lambda: self.put(ip.LIGHT + "brightness", "50"),
        }.items():
            for arm in ("light=400", "dark=1"):
                with self.subTest(reason, arm=arm):
                    self.setUp()
                    self.cable(False)
                    self.at[30 + 24 + 9] = change
                    r = self.record([arm, "floor=936000"])
                    self.assertEqual((r["ended"], len(r["blocks"][arm])), (reason, 1))

    @unittest.skipUnless(hasattr(os, "sched_getaffinity"), "needs Linux CPU masks")
    def test_cores_without_power(self):
        """rest=1 keeps the menu on core 0 first, and every end undoes both."""
        with self.assertRaises(SystemExit):  # today's loader and kernel
            ip.Console(self.root).arm("rest=1")
        menu = subprocess.Popen(["sleep", "60"])
        self.addCleanup(menu.wait)
        self.addCleanup(menu.kill)
        cores = os.sched_getaffinity(menu.pid)
        self.put(f"proc/{menu.pid}/comm", "bird-launcher")
        states = [f"sys/devices/system/cpu/cpu{n}/cpuidle/state1/" for n in (1, 2, 3)]
        for state in states:
            self.put(state + "disable", "1")
            self.put(state + "time", "0")
        plain, seen = self.sleep, []

        def sleep(seconds):
            on = [self.get(state + "disable") == "0" for state in states]
            self.assertEqual(len(set(on)), 1)
            seen.append((on[0], os.sched_getaffinity(menu.pid) == {0}))
            for state in states if on[0] else []:
                self.put(state + "time", str(int(self.get(state + "time")) + int(seconds * 750000)))
            plain(seconds)

        self.sleep = sleep
        self.cable(False)
        r = self.record(["rest=1"], wait=0)["per_second"]["rest=1"]
        self.assertEqual([r["on"][f"core {n} without power, us"] for n in (1, 2, 3)], [750000] * 3)
        self.assertNotIn("core 1 without power, us", r["off"])
        self.assertIn((True, True), seen)
        if cores != {0}:
            self.assertEqual({pinned for on, pinned in seen if not on}, {False})
        self.at[self.time + 30 + 9] = lambda: self.cable(True)
        self.assertEqual(self.record(["rest=1"])["ended"], "not on battery")
        self.assertEqual({self.get(state + "disable") for state in states}, {"1"})
        self.assertEqual(os.sched_getaffinity(menu.pid), cores)

    def test_cable_never_removed(self):
        r = self.record(["poll=0"])
        self.assertEqual((r["ended"], r["blocks"]), ("the cable stayed in", {"poll=0": []}))

    def test_only_known_values(self):
        console = ip.Console(self.root)
        for arm in ("poll=1", "poll=3", "floor=2000000", "governor=powersave", "light=24", "light=900",
                    "light=2500", "dark=0", "poll", "base"):
            with self.assertRaises(SystemExit, msg=arm):
                console.arm(arm)
        self.put(ip.LIGHT + "brightness", "200")  # the panel could not light again
        with self.assertRaises(SystemExit):
            ip.Console(self.root).arm("dark=1")

    def test_asleep_only_reads(self):
        gpu = "sys/devices/platform/soc/1800000.gpu/"
        for path, text in {gpu + "power/runtime_status": "suspended", gpu + "driver/x": "",
                           "sys/devices/platform/bare/power/runtime_status": "active",
                           "sys/class/regulator/regulator.4/state": "enabled",
                           "sys/class/regulator/regulator.4/name": "vcc-spkr-amp",
                           "sys/class/regulator/regulator.4/num_users": "0",
                           "proc/asound/card0/pcm0p/sub0/status": "state: RUNNING\nowner_pid : 9",
                           "sys/class/rfkill/rfkill0/soft": "1", "sys/class/rfkill/rfkill0/name": "phy0",
                           "sys/kernel/debug/clk/clk_summary": "a\nb\n--\n osc24M 3 3 0 24000000 0 0 50000 Y\n"
                                                               "  bus-idle 0 0 0 200000000 0 0 50000 N"}.items():
            self.put(path, text)
        before = {p: p.stat().st_mtime_ns for p in self.root.rglob("*") if p.is_file()}
        self.assertEqual([" ".join(x.split()) for x in ip.asleep(self.root)], [
            "suspended 1800000.gpu", "enabled vcc-spkr-amp, 0 users, ? uV", "state: RUNNING card0",
            "off phy0 radio", "clock on osc24M 24000000 Hz"])
        self.assertEqual(before, {p: p.stat().st_mtime_ns for p in self.root.rglob("*") if p.is_file()})


if __name__ == "__main__":
    unittest.main()
