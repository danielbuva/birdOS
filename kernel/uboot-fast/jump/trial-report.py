#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare completed split-kernel starts from trial.py --sample in OUT/ARM-ROUND.

The first arm is the reference. Subtract within a round before taking medians.
The counter keeps running across a jump. Each start has its own clock origin.
"""
import argparse
import json
import math
from pathlib import Path
import re
import runpy
from statistics import median
import struct

trial = runpy.run_path(str(Path(__file__).with_name("trial.py")))
bench = trial["benchmark"]()
stages = ("jump", "menu", "storage", "schedule", "applications", "screen", "misses", "longest")
card_intervals = {"to_card": "uboot_choice_to_card", "card_setup": "uboot_card_setup",
                  "to_kernel": "uboot_card_to_kernel"}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def one(text, pattern, label):
    found = re.findall(pattern, text, re.M)
    require(len(found) == 1, "missing or repeated " + label)
    return found[0]


def offset(sample, entry, jump):
    """Milliseconds from loader entry to Linux's boot clock origin."""
    clock = sample["boot_clock"]
    seconds, ns = divmod(clock["boottime_ns"], 1_000_000_000)
    record = struct.pack("<QQqqQ", clock["cntfrq_hz"], clock["cntvct_before_ticks"],
                         seconds, ns, clock["cntvct_after_ticks"])
    require(clock["cntfrq_hz"] == 24_000_000 and
            all(clock[k] == v for k, v in bench["clock_measurement"](record).items()), "bad clock reading")
    bench["pair_boot_clock"](sample, clock)
    origin = sample["metrics"]["counter_minus_boottime"] - entry
    require(origin >= jump, "Linux clock origin before the jump")
    return origin


def fat_check(text):
    """An absent or repeated mark is not evidence of either path."""
    matches = re.findall(r"\bfsck: fsck\.fat ([^\n]*)$", text, re.M)
    if len(matches) == 1:
        if matches[0] == "skipped: BIRD unchanged since its last clean check":
            return "unchanged"
        if re.match(r"\d+\.\d+\b", matches[0]):
            return "full"
    return "unknown"


def read(folder, legacy):
    require((folder/"good").is_file() and not (folder/"failed").exists(), "unfinished or failed start")
    s = json.loads((folder/"sample.json").read_text())
    text = (folder/"trial.txt").read_text()
    require(s["kind"] == "boot" and s["valid"] is True and s["missing"] == [] and s["boot_id"]
            and s["systemd_state"] == "running" and s["failed_units"] == [] and s["failed_autostart_steps"] == []
            and not s.get("diagnostic_request"), "incomplete or unhealthy start")
    require(trial["handed_over"](text, 1 if legacy else s.get("helper_cpus")), "CPU handoff differs from START")
    require("bird-late: the middle part:" in text
            and re.search(r"bird-late: Linux read on .*?, 0 errors,", text)
            and not re.search(trial["CARD_ERRORS"], text, re.I), "CPU, card or late code check failed")
    misses, longest = one(text, r"bird-late: all \d+ blocks in place .*? (\d+) misses, longest (\d+) us", "late code")
    words = one(text, r"Kernel command line: (.+)$", "arguments").split()
    require("bird.trial=1" in words and "bird_release=" + s["release_id"] in words, "another start")
    rate = int(one(text, r"^bird,card-mhz ([0-9a-f]{8})[0-9a-f]*$", "card clock"), 16)
    require(rate in (100, 150) and [w for w in words if w.startswith("bird.card18=")] == [f"bird.card18={rate}"],
            "card clock differs from the request")

    raw = s["uboot_ticks"]
    ticks = one(text, r"^bird,boot-ticks ([0-9a-f]+)$", "loader marks")
    loader = one(text, r"^bird,boot-loader ([0-9a-f]+)$", "loader")
    require(ticks == raw["bird,boot-ticks"] and int(ticks[:16], 16) == 24_000_000
            and bytes.fromhex(loader) == b"bird-boot 1\0", "different loader marks")
    if not legacy:
        require(raw["bird,boot-loader"] == loader and all(re.fullmatch("[0-9a-f]{64}", s[key])
                for key in ("device_and_card", "trial_image")), "missing trial identity")
    else:
        require("boot_clock" not in s and "device_and_card" not in s, "clock pair in a legacy comparison")
    # Older samples have this property only in the accompanying printout.
    card = "bird,card-ticks"
    if raw.get(card) is not None or re.search(r"^bird,card-ticks\b", text, re.M):
        stamp = one(text, r"^bird,card-ticks ([0-9a-f]+)$", "card marks")
        require(card not in raw or raw[card] == stamp, "different card marks")
        raw = {**raw, card: stamp, "bird,boot-loader": loader}
    measured = bench["parse_uboot_ticks"](raw)
    entry = measured["uboot_init_f"]
    jump = measured["uboot_fdt_fixup"] - entry
    require(jump > 0, "invalid loader interval")
    origin = jump if legacy else offset(s, entry, jump)
    ready = bench["parse_boot"](s["launcher_log"], s["application_contract"], stamps=s.get("contract_stamps"))
    m = ready["metrics"]
    require(ready["valid"] and all(v == s["metrics"][k] for k, v in m.items()), "different menu marks")
    require(m.get("application_publish") == s["metrics"].get("application_publish"), "different application stamp")
    schedule = int(one(text, r"^.* boot-mark initial-schedule-done uptime_us=(\d+)$", "PID 1 schedule")) / 1000
    if not legacy:
        require(schedule == s["native_init_ms"]["initial_schedule_done_boottime"], "different PID 1 schedule")
        require(s["boot_clock"]["boottime_ns"] >= max(schedule, *m.values()) * 1e6, "clock read before readiness")
    # The first mode announced by the panel and the first binding of the
    # display engine. A later modeset must not hide a delayed first one.
    panel = re.search(r'\[ *([\d.]+)\] panel-mipi .*?Modeline "720x480": 60', text)
    mixer = re.search(r"\[ *([\d.]+)\] .*?bound 1280000\.mixer", text)
    require(panel and mixer and float(mixer[1]) >= float(panel[1]), "missing display marks")
    values = (jump, origin + m["usable"], origin + m["storage_ready"], origin + schedule,
              origin + m["application_ready"], 1000*(float(mixer[1])-float(panel[1])), int(misses), int(longest)/1000)
    identity = (s["release_id"], s["manifest_sha256"], s["kernel_release"], rate, s.get("device_and_card"))
    require(all(identity[:3]), "missing release identity")
    row = dict(zip(stages, values))
    if raw.get(card) is not None:
        require(all(key in measured for key in card_intervals.values()), "invalid card interval")
        row.update({name: measured[key] for name, key in card_intervals.items()})
    row["check"] = fat_check(text)
    if "application_publish" in m:
        row["publish"] = origin + m["application_publish"]
    return s["boot_id"], identity, s.get("trial_image"), row


def collect(root, arms, rounds, legacy=False):
    require(rounds > 0 and arms and len(set(arms)) == len(arms), "need distinct arms and a positive round count")
    require(not (root/"read-error").exists(), "card error in this run")
    rows = {arm: {} for arm in arms}
    boots, identities, images = set(), set(), {}
    for folder in sorted(root.iterdir()):
        arm, _, number = folder.name.rpartition("-")
        if arm not in rows or not number.isdecimal() or not folder.is_dir():
            continue
        n = int(number)
        try:
            require(1 <= n <= rounds and n not in rows[arm], "unexpected or duplicate round")
            boot, identity, image, row = read(folder, legacy)
            require(boot not in boots, "repeated boot")
            boots.add(boot)
            identities.add(identity)
            require(len(identities) == 1, "different build, card speed or equipment")
            require(images.setdefault(arm, image) == image, "trial image changed within an arm")
            rows[arm][n] = row
        except (ValueError, KeyError, TypeError, OSError, struct.error) as error:
            raise ValueError(f"{folder.name}: {error}") from error
    for arm, runs in rows.items():
        require(len(runs) == rounds, f"{arm}: expected {rounds} starts, found {len(runs)}")
    return rows


def report(rows):
    base = next(iter(rows))
    precise = all("publish" in row for runs in rows.values() for row in runs.values())
    print("Times in ms from bird-boot entry. Menu and storage use 1 ms steps, applications 10 ms.")
    if precise:
        print("Publish is the same application mark with the fraction kept by bird-ready.")
    split = all("card_setup" in row for runs in rows.values() for row in runs.values())
    if split:
        print("The last three intervals divide the time from build choice to kernel read.")
        print("Card setup includes any kernel data read during the speed check.")
    print("Screen is the mode-to-mixer interval. Misses are counts. Longest is a wait in ms.")
    print(f"Paired differences subtract {base} in the same round. They include rounding.")
    print("arm                 stage          min   median      p95      max   paired min   median      max")
    for arm, runs in rows.items():
        for key in stages + (("publish",) if precise else ()) + (tuple(card_intervals) if split else ()):
            values = sorted(row[key] for row in runs.values())
            tail = values[math.ceil(.95 * len(values)) - 1]
            print(f"{arm:20}{key:13}{values[0]:8.2f}{median(values):9.2f}{tail:9.2f}{values[-1]:9.2f}", end="")
            if arm != base:
                pairs = [round(row[key] - rows[base][n][key], 6) for n, row in runs.items()]
                print(f"{min(pairs):13.2f}{median(pairs):9.2f}{max(pairs):9.2f}", end="")
            print()
        print(f"{sum(row['screen'] > 5 for row in runs.values())} of {len(runs)} screen intervals over 5 ms")
        counts = [sum(row["check"] == mode for row in runs.values()) for mode in ("unchanged", "full", "unknown")]
        print(f"BIRD checks in {arm}  unchanged {counts[0]}  full {counts[1]}  unknown {counts[2]}")
    # Keep every round above. A single full fsck can outweigh a small change after the menu.
    for arm, runs in rows.items():
        if arm == base:
            continue
        for mode in ("unchanged", "full"):
            pairs = [n for n in runs if runs[n]["check"] == rows[base][n]["check"] == mode]
            if not pairs or len(pairs) == len(runs):
                continue
            keys = ("storage", "schedule", "applications") + (("publish",) if precise else ())
            values = [f"{k} {median(runs[n][k] - rows[base][n][k] for n in pairs):.2f}" for k in keys]
            print(f"{arm} minus {base}, both {mode}, {len(pairs)} of {len(runs)} pairs, median ms  " + "  ".join(values))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("arms", nargs="+")
    parser.add_argument("--rounds", type=int, required=True)
    parser.add_argument("--legacy", action="store_true", help="older starts without clock or equipment pairs only")
    args = parser.parse_args()
    try:
        rows = collect(args.root, args.arms, args.rounds, args.legacy)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    if args.legacy:
        print("Legacy lower bounds omit the jump to Linux clock origin. Equipment was not recorded.")
    report(rows)


if __name__ == "__main__":
    main()
