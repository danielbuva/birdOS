#!/usr/bin/env python3
"""What a frame has to give: energy for each picture on the H700, as a model.

The arithmetic of docs/FRAME_POWER.md, so that every number there can be made
again and moves when a unit measures one of the guesses.

  frame_power.py                  the table: light, middle and heavy systems
  frame_power.py --bin 0          the same for another speed bin (B is bin 5)
  frame_power.py --json           the table as one JSON object
  frame_power.py steps            what each speed bin offers, and what a step is worth
  frame_power.py read RUN.jsonl   what frame-rest measured on a unit, its verdict,
                                  and the table again with its numbers

A model, not a measurement: no milliwatt has been measured on a handheld
(docs/IDLE_POWER.md). The guesses carry a range, and the table gives the middle
90% of 4000 draws from them.
"""
import argparse
import json
import math
from pathlib import Path
import random
import re
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
PERF = ROOT / "tools/system/bird-perf.h"
PERIOD_MS = 813 * 533 / 26000           # the panel: 26 MHz over 813 x 533
DRAWS = 4000

# What nobody has measured: (least, likely, most). All at the battery.
GUESSES = {
    # One core flat out at the top step. Two ways agree: B's menu-to-game drop of
    # 10 mV over a battery of 0.08 to 0.25 ohm, and 189 mW a core measured by
    # others on a 20 nm A53 at 1300 MHz, scaled to 28 nm and through a regulator.
    "core_mw": (200, 350, 500),
    # The four cores and their cache at 1.10 V with every clock stopped, and how
    # much less that is at 0.90 V. No idle state cuts power in a game.
    "leak_mw": (8, 25, 60),
    "leak_ratio": (1.6, 2.0, 2.5),
    # The clock that idle cores still carry, at the top step.
    "clock_mw": (3, 10, 20),
    # A core that waits for memory, against one that computes.
    "stall": (0.3, 0.5, 0.7),
    # Processor time of one step change: the bus interrupts and the clock code.
    "switch_ms": (0.06, 0.10, 0.20),
    # The step up starts this long before the pad is read, and the voltage is
    # down this long after a flip (source: 0.29 ms on the bus, 0.31 ms of ramp,
    # the clock's lock; a unit has to give the slowest one).
    "budget_ms": (1.0, 1.5, 2.5),
    "down_ms": (0.6, 0.9, 1.5),
    # The whole handheld in a light game: B used 7% of its charge in 45 minutes
    # (about 1.1 W), the maker promises six hours (about 2 W).
    "total_mw": (1000, 1400, 2000),
    "battery_mwh": (11000, 12200, 12500),
    # A press changes the buttons in this share of the frames (draft frames).
    "changed": (0.05, 0.10, 0.20),
    # The share of a frame's own work that may run slowly once it is sure to fit.
    "safe_tail": (0.2, 0.4, 0.5),
}

# The systems, per frame in ms at 1416 MHz. fixed and scaled are fits to "CPU
# time a picture" on B at four clocks (GAMING_STACK.md, G3): time = fixed +
# scaled * 1416 / MHz, within 0.1 ms of every point. other is the rest of the
# processor's use in the first baselines. window is the time between a flip and
# the next read of the pad when late reading has settled (C, build 17:
# hand-over 13.4 to 14.0 ms after the flip, 1.9 to 10.2 ms after the read), or
# the idle end of a typical frame where it finds no room.
SYSTEMS = {
    "light": dict(
        name="light (Game Boy, NES, Master System, PC Engine)",
        fixed=0.86, scaled=1.24, heavier=(1.0, 1.3, 2.2), other=(1.0, 1.7, 2.4),
        window=(8.4, 10.4, 12.1), room=True, exact=True, index=0.23),
    "middle": dict(
        name="middle with room (Super Nintendo, Mega Drive)",
        fixed=2.12, scaled=6.18, heavier=(0.75, 1.0, 1.0), other=(0.2, 1.0, 2.0),
        window=(3.2, 3.5, 7.2), room=True, exact=True, index=0.51),
    "full": dict(
        name="middle without room (Game Boy Advance, PlayStation)",
        fixed=1.32, scaled=5.38, heavier=(0.9, 1.1, 1.5), other=(0.5, 1.5, 3.7),
        window=(3.0, 6.0, 8.5), room=False, exact=False, index=0.50),
    "heavy": dict(
        name="heavy (Nintendo 64, Dreamcast, PSP, Saturn)",
        fixed=2.0, scaled=11.5, heavier=(1.0, 1.1, 1.3), other=(2.0, 6.0, 12.0),
        window=(0.0, 0.0, 0.0), room=False, exact=False, index=0.88),
}
LIGHT_INDEX = SYSTEMS["light"]["index"]
LEAD_MS = 1.5                            # bird-pace.h: picture ready to the blank
STATE = 0.032                            # saving a position, of a frame (Snes9x, the dearest)
WAYS = {
    "rest": "rest at the lowest voltage between frames",
    "tail": "and finish each frame there once it is sure to fit",
    "draft": "draft frames at the lowest voltage (a second copy of the core)",
    "cap": "the lowest voltage all the time (saver mode)",
    "schedutil": "Linux's schedutil governor",
}


# Bin 5 as Linux has it, and as this study was made and measured on B. bird-perf.h now holds
# the maker's voltages for it (tools/system/cpu-volts.dtso).
STUDIED = [(480000, 900000), (720000, 900000), (1008000, 900000), (1104000, 950000),
           (1200000, 1020000), (1320000, 1100000), (1416000, 1100000)]


def steps(text=None):
    """bird-perf.h's table by speed bin: {bin: [(kHz, microvolts), ...]}."""
    text = PERF.read_text() if text is None else text
    table = re.search(r"perf_steps\[\] = \{(.*?)\n\};", text, re.S)
    if not table:
        raise SystemExit("bird-perf.h has no table of steps")
    bins = {b: [] for b in range(6)}
    for khz, mask, uv in re.findall(r"\{\s*(\d+),\s*(0x[0-9a-fA-F]+),\s*\{([^}]*)\}\s*\}", table[1]):
        uv = [int(x) for x in uv.split(",")]
        for b in bins:
            if int(mask, 16) >> b & 1:
                bins[b].append((int(khz), uv[b]))
    if not all(bins.values()):
        raise SystemExit("bird-perf.h: a speed bin without steps")
    return {b: sorted(rows) for b, rows in bins.items()}


def useful(rows):
    """The fastest step of each voltage: a slower one at the same voltage costs
    the same for a cycle and takes longer."""
    best = {}
    for khz, uv in rows:
        best[uv] = max(best.get(uv, 0), khz)
    return sorted((khz, uv) for uv, khz in best.items())


def worth(step, top, leak_ratio=2.0):
    """A step against the top one: speed, the cost of a cycle, of an idle
    second's clock and of its leak."""
    speed = step[0] / top[0]
    cycle = (step[1] / top[1]) ** 2
    return dict(speed=speed, cycle=cycle, clock=speed * cycle,
                leak=leak_ratio ** (-(top[1] - step[1]) / 200000))


def likely():
    return {name: value[1] for name, value in GUESSES.items()}


def draw(rng):
    """One set of guesses: each from a triangle over its range, on a log scale."""
    out = {}
    for name, (low, mid, high) in GUESSES.items():
        out[name] = math.exp(rng.triangular(math.log(low), math.log(high), math.log(mid)))
    return out


def pick(value, rng):
    if not isinstance(value, tuple):
        return value
    if rng is None or value[0] == value[2]:
        return value[1]
    return rng.triangular(value[0], value[2], value[1])


def governor_step(rows, top, share):
    """schedutil when it has settled: the lowest step at or above 1.25 times the
    busiest core's share of the top clock (kernel/sched/cpufreq_schedutil.c)."""
    want = 1.25 * top[0] * share
    return next((row for row in rows if row[0] >= want), top)


def frame(system, guess, rows, rng=None):
    """One system under every way: milliwatts saved against today's fixed top
    step, how much later a press shows, and step changes a second."""
    top, low = max(rows), max(useful(rows)[:1])
    w = worth(low, top, guess["leak_ratio"])
    heavier = pick(system["heavier"], rng)
    fixed, scaled = system["fixed"] * heavier, system["scaled"] * heavier
    other, window = pick(system["other"], rng), pick(system["window"], rng)
    core, stall = guess["core_mw"], guess["stall"]
    idle_top = guess["clock_mw"] + guess["leak_mw"]
    idle_low = guess["clock_mw"] * w["clock"] + guess["leak_mw"] * w["leak"]
    own_top = core * (stall * fixed + scaled)                    # the frame's own work, uJ
    own_low = core * w["cycle"] * (stall * fixed * w["speed"] + scaled)
    work_top, work_low = fixed + scaled, fixed + scaled / w["speed"]
    today = (own_top + core * other) / PERIOD_MS + idle_top       # the cluster, mW
    total = guess["total_mw"] + (system["index"] - LIGHT_INDEX) * core
    out = {}

    def row(way, saved_uj, later=0.0, switches=0, note=""):
        saved = saved_uj / PERIOD_MS
        hours = guess["battery_mwh"] / total
        out[way] = dict(mw=saved, cluster_pct=100 * saved / today, pct=100 * saved / total,
                        minutes=60 * hours * saved / (total - saved), later_ms=later,
                        switches=switches, note=note)

    # Rest: the top step from just before the read until the flip, the lowest
    # voltage for what is left of the window. Other threads' work that falls
    # into it runs there too. Two changes a frame.
    dwell = window - guess["budget_ms"] - guess["down_ms"]
    changes = 2 * core * guess["switch_ms"]
    rest = dwell * (idle_top - idle_low) + core * (1 - w["cycle"]) * other * dwell / PERIOD_MS - changes
    if dwell < 1 or rest <= 0:
        row("rest", 0, note="no room to rest" if dwell < 1 else "the changes cost more than the rest saves")
        rest = 0
    else:
        row("rest", rest, switches=120)

    # Tail: where late reading finds no room the read stays at the flip, and the
    # end of a frame may run slowly once what is left is sure to fit.
    if not system["room"] and window > 0:
        share = guess["safe_tail"]
        longer = share * (work_low - work_top)
        tail = share * (own_top - own_low) + max(0.0, dwell - longer + share * work_low) * (idle_top - idle_low) \
            + core * (1 - w["cycle"]) * other * max(0.0, dwell) / PERIOD_MS - changes
        row("tail", max(tail, rest), switches=120, note="needs a mark of progress in every core")

    # Draft frames: the next frame with the buttons as they are, at the lowest
    # voltage, on a second copy of the core. A changed button throws it away
    # and the first copy runs at the top step, so a press waits no longer.
    if system["exact"]:
        p = guess["changed"]
        ready = max(0.0, min(1.0, (PERIOD_MS - LEAD_MS - work_top - guess["budget_ms"]) / work_low))
        spent = own_low * (1 - p + p * ready + 2 * STATE) + own_top * p
        low_time = PERIOD_MS - guess["budget_ms"] - guess["down_ms"] - 0.5 - p * (work_top + LEAD_MS)
        saved = own_top - spent + low_time * (idle_top - idle_low) \
            + core * (1 - w["cycle"]) * other * low_time / PERIOD_MS - changes
        row("draft", max(saved, 0), switches=120,
            note="costs memory for a second copy of the core: dani's decision")

    # The lowest voltage always. With late reading the read moves earlier by
    # what the work takes longer; where it finds no room a slow frame is late.
    fits = work_low * 1.2 + LEAD_MS <= PERIOD_MS and system["window"][2] > 0
    if fits:
        saved = own_top - own_low + core * (1 - w["cycle"]) * other + PERIOD_MS * (idle_top - idle_low)
        row("cap", saved, later=work_low - work_top if system["room"] else 0.0,
            note="" if system["room"] else "late pictures in a scene that fills the frame at the top step")
    else:
        row("cap", 0, note="loses pictures (measured on B: N64 and Dreamcast)")

    share = work_top / PERIOD_MS
    chosen = governor_step(rows, top, min(1.0, share))
    if chosen == top or not fits:
        row("schedutil", 0, note="stays at the top step" if chosen == top else "loses pictures")
    else:
        g = worth(chosen, top, guess["leak_ratio"])
        work = fixed + scaled / g["speed"]
        saved = own_top - core * g["cycle"] * (stall * fixed * g["speed"] + scaled) \
            + core * (1 - g["cycle"]) * other \
            + PERIOD_MS * (idle_top - guess["clock_mw"] * g["clock"] - guess["leak_mw"] * g["leak"])
        row("schedutil", saved, later=work - work_top if system["room"] else 0.0,
            note=f"settles at {chosen[0] // 1000} MHz; late pictures when a scene gets heavier")
    return out


def table(rows, draws=DRAWS, seed=1, guesses=None):
    """Every system and way: the likely value and the middle 90% of the draws."""
    rng = random.Random(seed)
    fixed = dict(likely(), **(guesses or {}))
    result = {}
    sets = []
    for _ in range(draws):
        guess = draw(rng)
        guess.update(guesses or {})
        sets.append(guess)
    for key, system in SYSTEMS.items():
        mid = frame(system, fixed, rows)
        many = [frame(system, guess, rows, rng) for guess in sets]
        result[key] = {}
        for way, value in mid.items():
            entry = dict(value)
            for field in ("mw", "pct", "cluster_pct", "minutes", "later_ms"):
                values = sorted(run[way][field] for run in many)
                entry[field + "_range"] = [values[len(values) // 20], values[len(values) * 19 // 20]]
            result[key][way] = entry
    return result


def known(rows, guess=None):
    """The one thing a unit has measured, as the model sees it: Vagrant Story at
    1008 instead of 1416 MHz on B read 2.9 mV higher (1.0 to 4.4) and ran 1.2 to
    1.6 degrees cooler (IDLE_POWER.md, first unplugged run)."""
    guess = guess or likely()
    top, low = max(rows), max(useful(rows)[:1])
    w = worth(low, top, guess["leak_ratio"])
    idle = guess["clock_mw"] * (1 - w["clock"]) + guess["leak_mw"] * (1 - w["leak"])
    saved = guess["core_mw"] * 0.52 * (1 - w["cycle"]) + idle
    return dict(mw=saved, mv=[saved / 3900 * ohm * 1000 for ohm in (0.08, 0.15, 0.25)],
                cooler=[saved / guess["core_mw"] * slope for slope in (7.0, 8.5, 10.0)],
                idle_mw=idle, measured_mv=[1.0, 2.9, 4.4], measured_cooler=[1.2, 1.6])


def text_steps(bins):
    lines = ["Steps by speed bin, from tools/system/bird-perf.h. A cycle costs voltage squared; the",
             "fastest step of a voltage is the only one worth using (marked *).", ""]
    for b, rows in bins.items():
        top, keep = max(rows), useful(rows)
        cells = []
        for row in rows:
            w = worth(row, top)
            cells.append(f"{row[0] // 1000}{'*' if row in keep else ''} MHz {row[1] / 1e6:.2f} V "
                         f"(cycle {w['cycle']:.2f})")
        lines.append(f"bin {b}: " + ", ".join(cells))
    return "\n".join(lines)


def span(entry, field, digits=1):
    low, high = entry[field + "_range"]
    return f"{entry[field]:.{digits}f} ({low:.{digits}f} to {high:.{digits}f})"


def text_table(result, rows, title="What a frame has to give (model, nothing here is measured in milliwatts)"):
    top, low = max(rows), max(useful(rows)[:1])
    w = worth(low, top)
    lines = [title, "",
             f"Top step {top[0] // 1000} MHz at {top[1] / 1e6:.2f} V, lowest voltage {low[0] // 1000} MHz at "
             f"{low[1] / 1e6:.2f} V: {w['speed']:.2f} of the speed,",
             f"{w['cycle']:.2f} of the cost of a cycle. Saved against today's game, which holds the top step.",
             "Likely value, and the middle 90% of the guesses in brackets.", ""]
    for key, ways in result.items():
        lines.append(SYSTEMS[key]["name"])
        for way, entry in ways.items():
            if entry["mw"] <= 0:
                lines.append(f"  {WAYS[way]}: nothing. {entry['note'][:1].upper() + entry['note'][1:]}.")
                continue
            later = "a press shows no later" if entry["later_ms"] < 0.05 else \
                f"a press shows {span(entry, 'later_ms')} ms later with late reading"
            lines.append(f"  {WAYS[way]}:")
            lines.append(f"    {span(entry, 'pct')} % of the handheld's draw, {span(entry, 'minutes', 0)} minutes "
                         f"of a charge, {span(entry, 'mw', 0)} mW")
            lines.append(f"    {later}; {entry['switches']} step changes a second"
                         + (f"; {entry['note']}" if entry["note"] else ""))
        lines.append("")
    seen = known(rows)
    lines += ["The one measurement there is, for comparison: Vagrant Story at the lowest voltage on B read",
              f"{seen['measured_mv'][1]} mV higher ({seen['measured_mv'][0]} to {seen['measured_mv'][2]}) and ran "
              f"{seen['measured_cooler'][0]} to {seen['measured_cooler'][1]} degrees cooler. The model's likely values give",
              f"{seen['mw']:.0f} mW, which is {seen['mv'][1]:.1f} mV ({seen['mv'][0]:.1f} to {seen['mv'][2]:.1f} over a "
              f"battery of 0.08 to 0.25 ohm) and {seen['cooler'][1]:.1f} degrees ({seen['cooler'][0]:.1f} to "
              f"{seen['cooler'][2]:.1f})."]
    return "\n".join(lines)


# ---- what frame-rest measured on a unit -------------------------------------

METERS = ("zone", "battery_mv", "usb_mv")
PAIRS = {"low": ("top", "low"), "park": ("top", "park"), "rest": ("frame", "rest"), "cap": ("frame", "cap")}
MIN_SIGNAL = 8.0        # the known work against the standard error of its own repeats
SURE = 2.0              # standard errors that a result must be away from its mark
CARRIED = 0.30          # of the arm before still in a window: more, and the order no longer cancels it
ALIVE = 0.03            # of one busy core: about 10 mW, under 1% of the draw
GO_ON = 0.05            # an idle chip must save this much for a rest to reach ALIVE


def mean(values):
    values = [v for v in values if v is not None]
    return statistics.fmean(values) if values else None


def reading(window, meter):
    """Degrees for the processor's thermometer, millivolts for the two voltages."""
    if meter == "zone":
        return window["zone_mc"][window.get("zone", 0)] / 1000 if window.get("samples") else None
    return window[meter[:-3] + "_uv"] / 1000 if window.get("volts") else None


def fit(rows, values):
    """Least squares: the weights of each row's numbers that come closest to values."""
    size = len(rows[0])
    a = [[sum(r[i] * r[j] for r in rows) for j in range(size)] + [sum(r[i] * v for r, v in zip(rows, values))]
         for i in range(size)]
    for i in range(size):
        pivot = max(range(i, size), key=lambda k: abs(a[k][i]))
        if abs(a[pivot][i]) < 1e-12:
            return None
        a[i], a[pivot] = a[pivot], a[i]
        for k in range(size):
            if k != i:
                scale = a[k][i] / a[i][i]
                a[k] = [x - scale * y for x, y in zip(a[k], a[i])]
    return [a[i][size] / a[i][i] for i in range(size)]


def settled(windows, meter):
    """One run's readings of a meter with two things taken out that the order
    of the arms cancels from every mean but not from every single window: the
    meter's drift, as a line in time, and what a window still holds of the arm
    before it. Each window's reading, less its arm's mean, is fitted to its
    place in time and to how far the arm before was from the arms that usually
    come before. Returns the readings, and the share of the arm before that a
    window held (0 to 1, None when the run is too short to say)."""
    values = [reading(w, meter) for w in windows]
    arms = sorted({w["arm"] for w in windows})
    if len(arms) < 2 or len(windows) < 12 or None in values or any(w["after"] not in arms for w in windows):
        return values, None
    level = {arm: mean([v for v, w in zip(values, windows) if w["arm"] == arm]) for arm in arms}
    usual = {arm: mean([level[w["after"]] for w in windows if w["arm"] == arm]) for arm in arms}
    middle = (len(windows) - 1) / 2
    rows = [[1.0, i - middle, level[w["after"]] - usual[w["arm"]]] for i, w in enumerate(windows)]
    weights = fit(rows, [v - level[w["arm"]] for v, w in zip(values, windows)])
    if not weights:
        return values, None
    drift, slope = weights[1], weights[2]
    other = sum(w["after"] != w["arm"] for w in windows) / len(windows)
    lost = other * len(arms) / (len(arms) - 1)      # what a share of 1 would take from every difference
    share = slope / (1 + lost * slope) if 1 + lost * slope > 0 else None
    return [v - drift * row[1] - slope * row[2] for v, row in zip(values, rows)], share


def judge(runs):
    """What the unit's runs say: each meter's differences, in its own unit and
    in busy cores where the known work can be seen in it, the step changes'
    times, the verdict. More draw reads warmer and reads a lower voltage. A
    difference is taken inside one order of the arms (frame-rest's "block"),
    and its error is the standard error over the orders."""
    by_arm, held = {}, []
    for number, run in enumerate(runs):
        names = run["unit"].get("zones", [])
        zone = next((i for i, name in enumerate(names) if "cpu" in name), 0)
        windows = [dict(w, block=(number, w["block"]), zone=zone, settled={}) for w in run["windows"]]
        for meter in METERS:
            values, share = settled(windows, meter)
            for window, value in zip(windows, values):
                window["settled"][meter] = value
            if meter == "zone" and share is not None:
                held.append(share)
        for window in windows:
            by_arm.setdefault(window["arm"], []).append(window)
    out = dict(arms=sorted(by_arm), meters={}, changes={}, problems=[], notes=[], plan=runs[0]["plan"],
               unit=runs[0]["unit"])
    out["carried"] = max(held) if held else None
    states = sorted({w["status"] for windows in by_arm.values() for w in windows})
    if len(states) > 1:
        out["notes"].append("the charger changed between " + " and ".join(states) + ": its heat is in the thermometer")
    for run in runs:
        said = []
        if run.get("ended") != "ok":
            said.append(f"a run ended with: {run.get('ended')}")
        if not run.get("restored", False):
            said.append("a run did not put the unit back")
        if any(run["plan"][key] != out["plan"][key] for key in ("period_ns", "work_us", "budget_us")) or \
                any(run["unit"][key] != out["unit"][key] for key in ("top_khz", "top_uv", "low_khz", "low_uv")):
            said.append("the runs are not the same work on the same steps")
        out["problems"] += [text for text in said if text not in out["problems"]]
    frames = [w for w in by_arm.get("frame", []) if w["frames"]]
    duty = mean([w["sprint_ns"]["p50"] for w in frames]) / out["plan"]["period_ns"] if frames else None
    out["duty"] = duty

    def difference(meter, base, tried):
        """base minus tried, order by order: the mean and its standard error."""
        sign = 1 if meter == "zone" else -1
        each = []
        for block in sorted({w["block"] for w in by_arm.get(tried, [])}):
            a = mean([w["settled"][meter] for w in by_arm.get(base, []) if w["block"] == block])
            b = mean([w["settled"][meter] for w in by_arm[tried] if w["block"] == block])
            if a is not None and b is not None:
                each.append(sign * (a - b))
        if not each:
            return None
        error = statistics.stdev(each) / math.sqrt(len(each)) if len(each) > 1 else None
        return dict(mean=statistics.fmean(each), error=error, orders=len(each))

    for meter in METERS:
        entry = dict(raw={}, cores={}, cores_error={}, trusted=False)
        yard = difference(meter, "frame", "top")            # what the known work adds
        if yard and duty:
            entry["yardstick"] = yard["mean"]
            entry["error"] = yard["error"]
            entry["orders"] = yard["orders"]
            entry["trusted"] = yard["error"] is not None and yard["mean"] > 0 and \
                yard["mean"] >= MIN_SIGNAL * yard["error"]
        for arm, (base, tried) in PAIRS.items():
            found = difference(meter, base, tried)
            if not found:
                continue
            entry["raw"][arm] = found
            if entry["trusted"]:
                entry["cores"][arm] = found["mean"] / yard["mean"] * duty
                entry["cores_error"][arm] = None if found["error"] is None else math.hypot(
                    found["error"], found["mean"] * yard["error"] / yard["mean"]) / yard["mean"] * duty
        if entry["raw"] or "yardstick" in entry:
            out["meters"][meter] = entry
    for arm in ("frame", "rest", "cap"):
        windows = [w for w in by_arm.get(arm, []) if w["frames"]]
        if not windows:
            continue
        out["changes"][arm] = dict(
            frames=sum(w["frames"] for w in windows), late=sum(w["late"] for w in windows),
            late_max_us=max(w["late_max_ns"] for w in windows) / 1000,
            sprint_p50_us=statistics.median(w["sprint_ns"]["p50"] for w in windows) / 1000,
            sprint_p99_us=statistics.median(w["sprint_ns"]["p99"] for w in windows) / 1000,
            up_p50_us=mean([w["up_ns"]["p50"] for w in windows]) / 1000,
            up_p99_us=max(w["up_ns"]["p99"] for w in windows) / 1000,
            up_max_us=max(w["up_ns"]["max"] for w in windows) / 1000,
            down_p50_us=mean([w["down_ns"]["p50"] for w in windows]) / 1000,
            down_max_us=max(w["down_ns"]["max"] for w in windows) / 1000)
    out["verdict"] = verdict(out)
    return out


def margin(error):
    return "" if error is None else f" (± {error:.3f})"


def verdict(found):
    """The marks of docs/FRAME_POWER.md, in order. The first that fails decides."""
    if found["problems"]:
        return "No verdict: " + "; ".join(found["problems"]) + "."
    lines = []
    rest, frames = found["changes"].get("rest"), found["changes"].get("frame")
    if rest and frames:
        budget = found["plan"]["budget_us"]
        if rest["late"]:
            return (f"KILLED by the step up: {rest['late']} of {rest['frames']} frames began before the top step was "
                    f"back, the worst {rest['late_max_us']:.0f} us late, with {budget} us allowed.")
        if rest["sprint_p50_us"] > frames["sprint_p50_us"] * 1.02 + 20 or \
                rest["sprint_p99_us"] > frames["sprint_p99_us"] * 1.10 + 50:
            return (f"KILLED by the work itself: after a rest it takes {rest['sprint_p50_us']:.0f} us (slowest 1% "
                    f"{rest['sprint_p99_us']:.0f}), without {frames['sprint_p50_us']:.0f} us "
                    f"({frames['sprint_p99_us']:.0f}).")
        lines.append(f"The step up is in time: 0 of {rest['frames']} frames late, the slowest change "
                     f"{rest['up_max_us']:.0f} us of {budget} us, and the work takes as long as without a rest.")
    trusted = {name: m for name, m in found["meters"].items() if m["trusted"]}
    if found.get("carried") is not None and found["carried"] > CARRIED and set(trusted) <= {"zone"}:
        plan = found["plan"]
        lines.append(f"No verdict on power: a window still held {100 * found['carried']:.0f}% of the arm before on the "
                     f"thermometer, more than the order of the arms can cancel. Longer windows: --seconds "
                     f"{2 * plan['seconds']} --settle {2 * plan['settle']}.")
        return " ".join(lines)
    if not trusted:
        lines.append("No verdict on power: no meter saw the known work clearly (it must stand out from its own "
                     f"repeats by {MIN_SIGNAL:.0f} standard errors). Longer windows, more rounds, or the battery run.")
        return " ".join(lines)
    name = "zone" if "zone" in trusted else sorted(trusted)[0]
    cores, errors = trusted[name]["cores"], trusted[name]["cores_error"]
    said = {"low": "an idle second at the lowest voltage", "park": "two parked cores",
            "rest": "resting between frames", "cap": "the lowest voltage all the time"}
    lines.append("By " + ("the thermometer" if name == "zone" else name) + ": " + ", ".join(
        f"{said[arm]} saves {cores[arm]:+.3f}{margin(errors[arm])} of a busy core" for arm in said if arm in cores) + ".")
    arm, mark = ("rest", ALIVE) if "rest" in cores else ("low", GO_ON) if "low" in cores else (None, None)
    if arm:
        value, error = cores[arm], errors[arm] or 0.0
        if value - SURE * error >= mark:
            lines.append("ALIVE: worth the battery run." if arm == "rest" else "GO ON to the rest arm.")
        elif value + SURE * error < mark:
            lines.append(f"KILLED by its size: resting saves under {ALIVE} of a busy core, about 10 mW."
                         if arm == "rest" else
                         f"KILLED by its size: an idle chip saves under {GO_ON} of a busy core at the lowest voltage, "
                         f"so a rest between frames cannot reach {ALIVE}.")
        else:
            lines.append(f"TOO CLOSE TO CALL: the mark is {mark} of a busy core and the result is within "
                         f"{SURE:.0f} standard errors of it. More rounds (--rounds 2 or 3) decide.")
    return " ".join(lines)


def guesses_from(found):
    """The model's guesses that a trusted meter replaces: the idle saving as a
    share of a busy core, split as the likely guesses split it."""
    trusted = [m for m in found.get("meters", {}).values() if m["trusted"] and "low" in m["cores"]]
    if not trusted:
        return {}
    share = max(0.0, statistics.fmean(m["cores"]["low"] for m in trusted))
    mid = likely()
    rows = STUDIED
    w = worth(max(useful(rows)[:1]), max(rows), mid["leak_ratio"])
    was = (mid["clock_mw"] * (1 - w["clock"]) + mid["leak_mw"] * (1 - w["leak"])) / mid["core_mw"]
    scale = share / was if was else 0
    return dict(leak_mw=mid["leak_mw"] * scale, clock_mw=mid["clock_mw"] * scale)


def text_read(found, ohm=None):
    lines = [f"frame-rest on a unit: arms {', '.join(found['arms'])}"]
    if found.get("duty"):
        lines.append(f"The known work is {100 * found['duty']:.1f}% of one core.")
    units = {"zone": "degrees", "battery_mv": "mV", "usb_mv": "mV"}
    for name, meter in found["meters"].items():
        if "yardstick" in meter:
            lines.append(f"  {name}: the known work moves it {meter['yardstick']:+.3f}{margin(meter['error'])} "
                         f"{units[name]} over {meter['orders']} orders: {'trusted' if meter['trusted'] else 'not trusted'}")
        else:
            lines.append(f"  {name}:")
        for arm, raw in meter["raw"].items():
            more = ""
            if arm in meter["cores"]:
                more += f", {meter['cores'][arm]:+.3f}{margin(meter['cores_error'][arm])} of a busy core"
            if ohm and name == "battery_mv":
                more += f", {raw['mean'] / ohm * 3.9:+.0f} mW over {ohm} ohm"
            lines.append(f"    {arm}: saves {raw['mean']:+.3f}{margin(raw['error'])} {units[name]}{more}")
    if found.get("carried") is not None:
        lines.append(f"  a window still held {100 * found['carried']:.0f}% of the arm before on the thermometer "
                     "(the order of the arms cancels it)")
    for arm, c in found["changes"].items():
        lines.append(f"  {arm}: {c['frames']} frames, work {c['sprint_p50_us']:.0f} us (slowest 1% {c['sprint_p99_us']:.0f}), "
                     f"step up {c['up_p50_us']:.0f} us (worst {c['up_max_us']:.0f}), step down {c['down_p50_us']:.0f} us "
                     f"(worst {c['down_max_us']:.0f}), late {c['late']}")
    lines += ["  note: " + note for note in found["notes"]]
    lines += ["", found["verdict"]]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", nargs="?", default="table", choices=("table", "steps", "read"))
    parser.add_argument("file", nargs="?")
    parser.add_argument("--bin", type=int, default=5, choices=range(6))
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--draws", type=int, default=DRAWS)
    parser.add_argument("--ohm", type=float, help="read: the battery's resistance, for milliwatts (idle_power.py finds it)")
    args = parser.parse_args(argv)
    bins = steps()
    rows = bins[args.bin]
    if args.what == "steps":
        print(json.dumps({b: useful(r) for b, r in bins.items()}) if args.json else text_steps(bins))
        return 0
    if args.what == "read":
        if not args.file:
            parser.error("read needs the file frame-rest wrote")
        runs = [json.loads(line) for line in Path(args.file).read_text().splitlines() if line.strip()]
        runs = [run for run in runs if run.get("tool") == "frame-rest" and run.get("version") == 2]
        if not runs:
            raise SystemExit("no frame-rest line of version 2 in " + args.file)
        found = judge(runs)
        measured = guesses_from(found)
        if args.json:
            print(json.dumps(dict(found=found, table=table(rows, args.draws, guesses=measured) if measured else None)))
            return 0
        print(text_read(found, args.ohm))
        if measured:
            print()
            print(text_table(table(rows, args.draws, guesses=measured), rows,
                             "The table with the unit's idle saving in place of the guess"))
        return 0
    result = table(rows, args.draws)
    print(json.dumps(dict(bin=args.bin, top=max(rows), low=max(useful(rows)[:1]), systems=result,
                          known=known(rows))) if args.json else text_table(result, rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
