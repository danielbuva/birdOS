#!/usr/bin/env python3
"""Compare the menu's battery draw between settings, on the handheld itself.

The power chip has no discharge current reading (current_now only follows its
charger channel's offset), so arms are compared by battery voltage: more draw
pulls it lower. It also falls as the battery drains, which the ABBA order
cancels. Differences under about 1 mV are noise.

The cable feeds the console, so nothing can be learned while it is plugged in.
Start this over SSH, unplug, leave the menu alone and plug in again after the
time it prints. It changes one setting at a time, in ABBA order, and puts every
value back. Menu dimming is off meanwhile. A cable, low battery, closed lid, game or changed screen ends it.

    systemd-run --unit=bird-idle-power python3 /tmp/idle_power.py OUT.json ARM...

An ARM is `base` or NAME=VALUE. poll is the stick interval in ms, floor the
lowest CPU clock in kHz. rest=1 lets idle cores 1 to 3 lose power, with the
menu kept on core 0 so that a press never waits for one (IDLE_POWER.md). It needs
the trial loader and kernel, never on unit C. Only ordinary runtime settings.
"""
import argparse
import json
import os
from pathlib import Path
import signal
import statistics
import subprocess
import time

CPU = "sys/devices/system/cpu/cpufreq/policy0/"
BATTERY = "sys/class/power_supply/battery/"
LIGHT = "sys/class/backlight/backlight/"
MINIMUM = 20  # percent


class Stop(Exception):
    """The conditions no longer hold. The settings still go back."""


class Console:
    def __init__(self, root="/"):
        self.root = Path(root)
        pads = [p.parent for p in self.root.glob("sys/class/input/event*/device/name")
                if p.read_text().strip() == "H700 Gamepad"]
        if len(pads) != 1:
            raise SystemExit("expected one built-in pad")
        self.knobs = {"poll": pads[0] / "poll",
                      "floor": self.root / CPU / "scaling_min_freq"}
        self.original = {k: p.read_text().strip() for k, p in self.knobs.items()}
        self.states = [self.root / f"sys/devices/system/cpu/cpu{n}/cpuidle/state1" for n in (1, 2, 3)]
        self.disabled = [(p / "disable").read_text().strip() for p in self.states if p.exists()]
        self.menu = {}
        self.dims = False
        self.screen = self.light()

    def dim(self, verb):
        """The menu's own dimming. Builds before it have no such command."""
        program = self.root / "usr/bin/bird-dim"
        if not program.exists():
            return ""
        return subprocess.run([program, verb], check=True, text=True, stdout=subprocess.PIPE).stdout

    def read(self, path):
        return (self.root / path).read_text().strip()

    def keep_lit(self):
        if self.dim("status").startswith("on "):
            self.dims = True
            self.dim("off")
        self.screen = self.light()

    def light(self):
        return self.read(LIGHT + "brightness"), self.read(LIGHT + "bl_power")

    def arm(self, text):
        """Parse one arm and refuse a value the kernel would not take."""
        if text == "base":
            return {}
        name, _, value = text.partition("=")
        if name == "rest" and len(self.disabled) < 3:
            raise SystemExit("rest needs the trial loader and kernel")
        allowed = {"poll": {"0", "3", "5", "10"}, "rest": {"0", "1"},
                   "floor": set(self.read(CPU + "scaling_available_frequencies").split())}
        if name not in allowed or value not in allowed[name]:
            raise SystemExit(f"unknown arm {text}")
        return {name: value}

    def apply(self, arm):
        for name, path in self.knobs.items():
            value = arm.get(name, self.original[name])
            if path.read_text().strip() != value:
                path.write_text(value + "\n")
            if path.read_text().strip() != value:
                raise Stop(f"{name} did not take {value}")
        if self.disabled:
            self.rest(arm.get("rest") == "1")

    def rest(self, on):
        """Menu first onto core 0, then the cores. Back in the other order."""
        if on:
            self.keep_menu_on_core_0()
        for state in self.states:
            (state / "disable").write_text("0\n" if on else "1\n")
        if not on:
            self.free_menu()

    def keep_menu_on_core_0(self):
        for name in self.root.glob("proc/[0-9]*/comm"):
            pid = int(name.parent.name)
            try:
                if name.read_text().strip() == "bird-launcher" and pid not in self.menu:
                    self.menu[pid] = os.sched_getaffinity(pid)
                    os.sched_setaffinity(pid, {0})
            except OSError:
                pass  # it ended meanwhile
        if not self.menu:
            raise Stop("no menu to keep on core 0")

    def free_menu(self):
        for pid, cores in self.menu.items():
            try:
                os.sched_setaffinity(pid, cores)
            except OSError:
                pass
        self.menu = {}

    def restore(self):
        for state, value in zip(self.states, self.disabled):
            (state / "disable").write_text(value + "\n")
        self.free_menu()
        for name, path in self.knobs.items():
            path.write_text(self.original[name] + "\n")
        if self.dims:
            self.dim("on")

    def unplugged(self):
        return self.read("sys/class/power_supply/axp20x-usb/online") == "0"

    def check(self):
        if not self.unplugged() or self.read(BATTERY + "status") != "Discharging":
            raise Stop("not on battery")
        if int(self.read(BATTERY + "capacity")) < MINIMUM:
            raise Stop("battery low")
        run = self.root / "run"
        if any((run / p).exists() for p in
               ("lid-closed.flag", "bird/standby.state", "bird/content-session.pid")):
            raise Stop("not at the menu")
        if self.light() != self.screen:
            raise Stop("the screen changed")

    def counters(self):
        """Interrupts by source and context switches, both since boot."""
        found = {}
        for line in self.read("proc/interrupts").splitlines()[1:]:
            name, *rest = line.split()
            counts = [int(x) for x in rest if x.isdigit()][:os.cpu_count()]
            label = rest[-1] if name[:-1].isdigit() else name[:-1]
            found[label] = found.get(label, 0) + sum(counts)
        for line in self.read("proc/stat").splitlines():
            if line.startswith("ctxt "):
                found["context switches"] = int(line.split()[1])
        return found

    def without_power(self):
        """Microseconds each of cores 1 to 3 has spent without power."""
        return [int((state / "time").read_text()) for state in self.states] if self.disabled else []

    def sample(self):
        """Battery voltage in millivolts."""
        return int(self.read(BATTERY + "voltage_now")) / 1000


def window(console, arm, settle, seconds, step, sleep, clock):
    console.apply(arm)
    sleep(settle)
    console.check()
    before, down, start, volts = console.counters(), console.without_power(), clock(), []
    while clock() - start < seconds:
        sleep(step)
        console.check()
        volts.append(console.sample())
    elapsed = clock() - start
    after, up = console.counters(), console.without_power()
    rates = {k: round((v - before.get(k, 0)) / elapsed, 2) for k, v in after.items()}
    return {"mean_mv": round(statistics.fmean(volts), 2), "samples": len(volts),
            "min_mv": min(volts), "max_mv": max(volts),
            "without_power_pct": [round((b - a) / elapsed / 1e4, 1) for a, b in zip(down, up)],
            "temperature_mc": int(console.read("sys/class/thermal/thermal_zone0/temp")),
            "per_second": {k: v for k, v in sorted(rates.items(), key=lambda x: -x[1]) if v >= .1}}


def summary(windows, names):
    """Each arm against the first, round by round. Above zero draws less."""
    arms = {}
    for w in windows:
        arms.setdefault(w["arm"], []).append(w["mean_mv"])
    out = {}
    for name, values in arms.items():
        over = [a - b for a, b in zip(values, arms.get(names[0], []))]
        out[name] = {"windows": len(values)}
        if over and name != names[0]:
            out[name] |= {"over_first_mv": round(statistics.fmean(over), 2),
                          "range_mv": [round(min(over), 2), round(max(over), 2)]}
    return out


def run(console, names, out, rounds, settle=15, seconds=60, step=2, wait=900,
        sleep=time.sleep, clock=time.monotonic):
    arms = {n: console.arm(n) for n in names}
    result = {"screen": console.screen, "governor": console.read(CPU + "scaling_governor"),
              "original": console.original, "windows": [], "ended": "complete"}
    try:
        console.keep_lit()
        result["screen"] = console.screen
        start = clock()
        while not console.unplugged():
            if clock() - start > wait:
                raise Stop("the cable stayed in")
            sleep(1)
        for i in range(rounds):
            for name in names if i % 2 == 0 else names[::-1]:
                result["windows"].append(
                    {"arm": name, **window(console, arms[name], settle, seconds, step, sleep, clock)})
    except Stop as reason:
        result["ended"] = str(reason)
    finally:
        console.restore()
        result["summary"] = summary(result["windows"], names)
        Path(out).write_text(json.dumps(result, indent=1) + "\n")
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("out")
    p.add_argument("arms", nargs="+")
    p.add_argument("--rounds", type=int, default=6)
    args = p.parse_args()
    if len(set(args.arms)) != len(args.arms) or args.rounds < 2 or args.rounds % 2:
        p.error("name each arm once and use an even number of rounds")
    # Losing SSH with the cable must not end it. A stop still restores.
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(SystemExit("stopped")))
    print(f"unplug now. Plug in again after {len(args.arms) * args.rounds * 75 // 60 + 1} minutes.", flush=True)
    result = run(Console(), args.arms, args.out, args.rounds)
    print(result["ended"], json.dumps(result["summary"]))


if __name__ == "__main__":
    main()
