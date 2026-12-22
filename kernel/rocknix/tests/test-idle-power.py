#!/usr/bin/env python3
"""The menu power recorder on a fake console: order, limits and restoring."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/a53"))
import idle_power as ip

PAD = "sys/class/input/event4/device/"
USB = "sys/class/power_supply/axp20x-usb/online"


class Fake(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.time = 0.0
        self.irqs = 0
        self.at = {}
        for path, text in {
            PAD + "name": "H700 Gamepad", PAD + "poll": "3",
            "sys/class/input/event0/device/name": "axp20x-pek",
            ip.CPU + "scaling_min_freq": "480000", ip.CPU + "scaling_governor": "ondemand",
            ip.CPU + "scaling_available_frequencies": "480000 720000 936000 1416000",
            ip.BATTERY + "status": "Discharging", ip.BATTERY + "capacity": "60",
            ip.BATTERY + "voltage_now": "4000000",
            ip.LIGHT + "brightness": "900", ip.LIGHT + "bl_power": "0", USB: "1",
            "sys/class/thermal/thermal_zone0/temp": "35000", "run/bird/x": "",
        }.items():
            self.put(path, text)
        self.count()

    def put(self, path, text):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text + "\n")

    def count(self):
        self.put("proc/interrupts", f"   CPU0\n 45: {self.irqs} GICv2 77 Level 5070000.adc\nIPI0: 7 Rescheduling")
        self.put("proc/stat", f"cpu 1 2\nctxt {self.irqs * 2}")

    def sleep(self, seconds):
        self.time += seconds
        poll = int((self.root / PAD / "poll").read_text())
        self.irqs += int(seconds * {0: 0, 3: 600, 10: 300}[poll])
        self.put(ip.BATTERY + "voltage_now", str(4000000 - {0: 0, 3: 8000, 10: 4000}[poll]))
        self.count()
        for when in sorted(self.at):
            if self.time >= when:
                self.at.pop(when)()

    def record(self, arms, rounds=2):
        out = self.root / "out.json"
        result = ip.run(ip.Console(self.root), arms, out, rounds, seconds=20,
                        sleep=self.sleep, clock=lambda: self.time)
        self.assertEqual(json.loads(out.read_text())["ended"], result["ended"])
        self.assertEqual((self.root / PAD / "poll").read_text().strip(), "3")
        self.assertEqual((self.root / ip.CPU / "scaling_min_freq").read_text().strip(), "480000")
        return result

    def test_order_and_rates(self):
        self.at[30] = lambda: self.put(USB, "0")
        r = self.record(["base", "poll=10", "poll=0"])
        self.assertEqual([w["arm"] for w in r["windows"]],
                         ["base", "poll=10", "poll=0", "poll=0", "poll=10", "base"])
        self.assertEqual({k: (v["windows"], v.get("over_first_mv"), v.get("range_mv"))
                          for k, v in r["summary"].items()},
                         {"base": (2, None, None), "poll=10": (2, 4, [4, 4]),
                          "poll=0": (2, 8, [8, 8])})
        self.assertEqual(r["windows"][0]["per_second"], {"context switches": 1200, "5070000.adc": 600})
        self.assertEqual(r["windows"][2]["per_second"], {})
        self.assertEqual(r["ended"], "complete")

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
        self.put(USB, "0")
        r = self.record(["base", "poll=0"])
        self.assertEqual((r["ended"], r["screen"][0]), ("complete", "900"))
        self.assertEqual((self.root / "calls").read_text().split(), ["status", "off", "on"])

    def test_every_end_restores(self):
        for reason, change in {
            "not on battery": lambda: self.put(USB, "1"),
            "battery low": lambda: self.put(ip.BATTERY + "capacity", "19"),
            "not at the menu": lambda: self.put("run/lid-closed.flag", ""),
            "the screen changed": lambda: self.put(ip.LIGHT + "brightness", "50"),
        }.items():
            with self.subTest(reason):
                self.setUp()
                self.put(USB, "0")
                self.at[45] = change
                r = self.record(["floor=936000", "poll=0"])
                self.assertEqual((r["ended"], len(r["windows"])), (reason, 1))

    def test_cable_never_removed(self):
        r = self.record(["base", "poll=0"])
        self.assertEqual((r["ended"], r["windows"]), ("the cable stayed in", []))

    def test_only_known_values(self):
        console = ip.Console(self.root)
        for arm in ("poll=1", "floor=2000000", "governor=powersave", "poll"):
            with self.assertRaises(SystemExit):
                console.arm(arm)


if __name__ == "__main__":
    unittest.main()
