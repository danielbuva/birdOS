#!/usr/bin/env python3
"""What each menu setting draws from the battery, in milliwatts, on the handheld.

The power chip cannot measure the current that leaves the battery. It measures
battery voltage, which more draw pulls lower, and the current that enters it.
So this runs in two parts, and a person only unplugs and plugs in once:

1. Unplugged. Each setting is switched on and off every few seconds, in ABBA
   order. The battery's own fall is the same for both, so what is left is the
   setting's voltage. A minute per setting, as before, drowned in that fall.
2. Plugged into a computer and charging. The port gives a fixed current, so
   what the console leaves over goes into the battery, where the chip measures
   it. Switching the first setting there gives its current and its voltage: the
   battery's resistance, which turns part 1 into milliwatts.

Without part 2, or when the charging current does not follow the load, the
answer stays in millivolts and says why. Start it over SSH at the menu with 40
to 60% battery, unplug, leave it alone, plug in at the time it prints. The screen
changes brightness and goes dark meanwhile. Every setting goes back at the end.
A low battery, closed lid, game or changed screen ends it.

    systemd-run --unit=bird-idle-power python3 /tmp/idle_power.py OUT.json light=25 ARM...
    python3 /tmp/idle_power.py asleep    # read only: what has power now

An ARM is NAME=VALUE, compared with the settings as they are. Put a large one
first, such as light. light is the raw brightness, dark=1 the backlight off as in
standby, governor the CPU governor, floor the lowest CPU clock in kHz, poll
the stick interval in ms. rest=1 lets idle cores 1 to 3 lose power, with the
menu kept on core 0 so that a press never waits for one (IDLE_POWER.md). It needs
the trial loader and kernel, never on unit C. Only ordinary runtime settings: nothing
here touches charging or a voltage.
"""
import argparse
import json
import math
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
SETTLE, MEASURE, STEP = 2, 4, .25  # seconds
CALIBRATE = 30  # blocks of part 2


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
                      "governor": self.root / CPU / "scaling_governor",
                      "floor": self.root / CPU / "scaling_min_freq"}
        self.original = {k: p.read_text().strip() for k, p in self.knobs.items()}
        self.states = [self.root / f"sys/devices/system/cpu/cpu{n}/cpuidle/state1" for n in (1, 2, 3)]
        self.disabled = [(p / "disable").read_text().strip() for p in self.states if p.exists()]
        self.menu = {}
        self.dims = False
        self.lit = self.screen = self.light()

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
        self.lit = self.screen = self.light()

    def light(self):
        return self.read(LIGHT + "brightness"), self.read(LIGHT + "bl_power")

    def show(self, level, power):
        """The panel needs a tenth of full brightness to light up again, so
        dark is refused below that and needs no strike here."""
        for name, value in (("brightness", level), ("bl_power", power)):
            if self.read(LIGHT + name) != value:
                (self.root / LIGHT / name).write_text(value + "\n")
        self.screen = level, power

    def arm(self, text):
        """Parse one arm and refuse a value the kernel would not take."""
        name, _, value = text.partition("=")
        if name == "rest" and len(self.disabled) < 3:
            raise SystemExit("rest needs the trial loader and kernel")
        full = int(self.read(LIGHT + "max_brightness"))
        if name == "dark" and int(self.light()[0]) * 10 < full:
            raise SystemExit("dark needs at least 10% brightness")
        allowed = {"poll": {"0", "3", "5", "10"}, "rest": {"1"}, "dark": {"1"},
                   "governor": {"performance", "ondemand"},
                   "light": {str(n) for n in range(25, full + 1)},
                   "floor": set(self.read(CPU + "scaling_available_frequencies").split())}
        if name not in allowed or value not in allowed[name]:
            raise SystemExit(f"unknown arm {text}")
        now = {**self.original, "light": self.light()[0]}
        if now.get(name) == value:
            raise SystemExit(f"{text} is the setting already")
        return {name: value}

    def apply(self, arm):
        for name, path in self.knobs.items():
            value = arm.get(name, self.original[name])
            if path.read_text().strip() != value:
                path.write_text(value + "\n")
            if path.read_text().strip() != value:
                raise Stop(f"{name} did not take {value}")
        self.show(arm.get("light", self.lit[0]), "4" if "dark" in arm else self.lit[1])
        if self.disabled:
            self.rest("rest" in arm)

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
        self.show(*self.lit)
        if self.dims:
            self.dim("on")

    def plugged(self):
        return self.read("sys/class/power_supply/axp20x-usb/online") != "0"

    def check(self, cable):
        want = "Charging" if cable else "Discharging"
        if self.plugged() != cable or self.read(BATTERY + "status") != want:
            raise Stop("not charging" if cable else "not on battery")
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
        for n, state in enumerate(self.states, 1):
            if self.disabled:
                found[f"core {n} without power, us"] = int((state / "time").read_text())
        return found

    def sample(self):
        """Battery millivolts, and what the chip says in milliamps."""
        return [int(self.read(BATTERY + name)) / 1000 for name in ("voltage_now", "current_now")]


def window(console, arm, cable, rates, sleep, clock):
    """Mean voltage and current reading with one arm applied."""
    console.apply(arm)
    sleep(SETTLE)
    console.check(cable)
    before, start, samples = console.counters(), clock(), []
    while clock() - start < MEASURE:
        sleep(STEP)
        samples.append(console.sample())
    elapsed, after = clock() - start, console.counters()
    console.check(cable)
    rates["seconds"] = rates.get("seconds", 0) + elapsed
    for name, value in after.items():
        rates[name] = rates.get(name, 0) + value - before.get(name, 0)
    return [statistics.fmean(x) for x in zip(*samples)]


def block(console, arm, cable, rates, sleep, clock):
    """Off, on, on, off. A steady fall of the battery cancels exactly.
    Returns what the arm adds to voltage and current, and the off level."""
    off, on, on2, off2 = (window(console, a, cable, rates[bool(a)], sleep, clock)
                          for a in ({}, arm, arm, {}))
    return {"mv": (on[0] + on2[0] - off[0] - off2[0]) / 2,
            "ma": (on[1] + on2[1] - off[1] - off2[1]) / 2,
            "off_mv": (off[0] + off2[0]) / 2, "off_ma": (off[1] + off2[1]) / 2}


def mean(values):
    """The mean and its 95% margin."""
    if len(values) < 2:
        return statistics.fmean(values), math.inf
    return statistics.fmean(values), 2 * statistics.stdev(values) / math.sqrt(len(values))


def per_second(rates):
    found = {k: round(v / rates["seconds"], 1) for k, v in rates.items() if k != "seconds"}
    return {k: v for k, v in sorted(found.items(), key=lambda x: -x[1]) if v >= .1}


def summary(result):
    """Milliwatts each arm adds to the draw, or why there are none."""
    out, parts = {}, result["blocks"]
    ohm = None
    if len(result["charging"]) >= 4:
        ma, ma_margin = mean([b["ma"] for b in result["charging"]])
        mv, mv_margin = mean([b["mv"] for b in result["charging"]])
        if abs(ma) > 5 * ma_margin and abs(mv) > 3 * mv_margin and ma * mv > 0:
            ohm = mv / ma
            wrong = math.hypot(ma_margin / ma, mv_margin / mv)
            out["battery"] = {"milliohm": round(ohm * 1000), "margin": round(ohm * 1000 * wrong)}
        else:
            out["no_milliwatts"] = "the charging current did not follow the load"
    else:
        out["no_milliwatts"] = "no part 2: " + result["ended"]
    for name, blocks in parts.items():
        if not blocks:
            continue
        mv, margin = mean([b["mv"] for b in blocks])
        out[name] = {"blocks": len(blocks), "adds_mv": round(mv, 2), "margin_mv": round(margin, 2)}
        if ohm:
            volts = statistics.fmean(b["off_mv"] for b in blocks) / 1000
            draw = -mv / ohm * volts  # lower voltage is more draw
            out[name] |= {"adds_mw": round(draw),
                          "margin_mw": round(math.hypot(margin / ohm * volts, draw * wrong))}
    return out


def run(console, names, out, blocks, calibrate=CALIBRATE, wait=900, sleep=time.sleep, clock=time.monotonic):
    arms = {n: console.arm(n) for n in names}
    rates = {n: ({}, {}) for n in names}
    result = {"screen": console.lit, "original": console.original,
              "blocks": {n: [] for n in names}, "charging": [], "ended": "complete"}

    def until(cable, seconds, why):
        start = clock()
        while console.plugged() != cable or console.read(BATTERY + "status") != \
                ("Charging" if cable else "Discharging"):
            if clock() - start > seconds:
                raise Stop(why)
            sleep(1)

    try:
        console.keep_lit()
        result["screen"] = console.lit
        until(False, wait, "the cable stayed in")
        sleep(30)  # the battery settles fastest just after the cable leaves
        for i in range(blocks):
            for name in names if i % 2 == 0 else names[::-1]:
                result["blocks"][name].append(block(console, arms[name], False, rates[name], sleep, clock))
        console.apply({})
        until(True, wait, "it was not charging within 15 minutes")
        sleep(30)
        for i in range(calibrate):
            result["charging"].append(block(console, arms[names[0]], True, ({}, {}), sleep, clock))
    except Stop as reason:
        result["ended"] = str(reason)
    finally:
        console.restore()
        result["per_second"] = {n: {"off": per_second(a), "on": per_second(b)}
                                for n, (a, b) in rates.items() if a and b}
        result["summary"] = summary(result)
        Path(out).write_text(json.dumps(result, indent=1) + "\n")
    return result


def asleep(root="/"):
    """What has power now. Reads only."""
    root = Path(root)

    def text(path):
        try:
            return path.read_text().strip()
        except OSError:
            return ""

    lines = []
    for status in sorted(root.glob("sys/devices/platform/**/power/runtime_status")):
        state = text(status)
        if state in ("active", "suspended") and (status.parents[1] / "driver").exists():
            lines.append(f"{state:10}{status.parents[1].name}")
    for supply in sorted(root.glob("sys/class/regulator/*/state")):
        users = text(supply.with_name("num_users"))
        lines.append(f"{text(supply):10}{text(supply.with_name('name'))}, {users} users, "
                     f"{text(supply.with_name('microvolts')) or '?'} uV")
    for pcm in sorted(root.glob("proc/asound/card*/pcm*p/sub0/status")):
        lines.append(f"{(text(pcm).splitlines() or ['?'])[0]:18}{pcm.parts[-4]}")
    for radio in sorted(root.glob("sys/class/rfkill/*/soft")):
        lines.append(f"{'off' if text(radio) == '1' else 'on':10}{text(radio.with_name('name'))} radio")
    for clock in text(root / "sys/kernel/debug/clk/clk_summary").splitlines()[3:]:
        word = clock.split()
        if len(word) > 4 and word[1].isdigit() and word[1] != "0":
            lines.append(f"{'clock on':10}{word[0]} {word[4]} Hz")
    return lines


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("out")
    p.add_argument("arms", nargs="*")
    p.add_argument("--blocks", type=int, default=12, help="per arm, 24 seconds each")
    args = p.parse_args()
    if args.out == "asleep":
        print("\n".join(asleep()))
        return
    if not args.arms or len(set(args.arms)) != len(args.arms) or args.blocks < 4:
        p.error("name each arm once and use at least four blocks")
    # Losing SSH with the cable must not end it. A stop still restores.
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(SystemExit("stopped")))
    minutes = math.ceil(len(args.arms) * args.blocks * 4 * (SETTLE + MEASURE) * 1.05 / 60 + 1)
    print(f"unplug now. Plug into a computer after {minutes} minutes and leave it "
          f"for another {math.ceil(CALIBRATE * 4 * (SETTLE + MEASURE) * 1.05 / 60 + 1)}.", flush=True)
    result = run(Console(), args.arms, args.out, args.blocks)
    print(result["ended"], json.dumps(result["summary"]))


if __name__ == "__main__":
    main()
