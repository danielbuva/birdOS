#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""A memory start has to share an origin with its own Linux clock reading."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import re
import runpy
import struct
import tempfile

report = runpy.run_path(str(Path(__file__).resolve().parents[2] / "uboot-fast/jump/trial-report.py"))
bench = report["bench"]
arms = ["left", "right"]


def start(folder, number, menu, tree):
    # A different time spent in the previous boot, but the same 35 ms from
    # loader entry to jump and 9 ms from there to the boot clock origin.
    entry = 1000 * number
    stamps = [0, 1, 1, 1, 2, 20, 30, 27 if tree else 30, None, 30, 34, 34, 35]
    ticks = struct.pack(">14Q", 24_000_000, *(0 if n is None else (entry+n)*24000 for n in stamps)).hex()
    identity = dict(boot_id=f"boot-{number}", release_id="v1", kernel_release="linux", manifest_sha256="e"*64)
    now = (entry + 44 + 4000)*24000
    clock = bench["clock_measurement"](struct.pack("<QQqqQ", 24_000_000, now, 4, 0, now+48))
    loader = b"bird-boot 1\0".hex()
    card = struct.pack(">7Q", *((entry+n)*24000 for n in (4, 5, 6, 7, 8, 9, 10))).hex()
    log = ("direct launcher start boot_ms=10\ninput /dev/input/event0 name=pad map=pad ready_boot_ms=11\n"
           f"first_frame_visible boot_ms={menu} input_ready=1\nstorage_ready boot_ms=120\n")
    app = "contract_revision=bird-application-v1\npublished_uptime=0.15\n"
    sample = dict(**identity, **bench["parse_boot"](log, app), launcher_log=log, application_contract=app,
                  kind="boot", systemd_state="running", failed_units=[], failed_autostart_steps=[],
                  boot_clock=dict(**identity, **clock), native_init_ms=dict(initial_schedule_done_boottime=141),
                  uboot_ticks={"bird,boot-ticks": ticks, "bird,boot-loader": loader, "panel_named": tree},
                  trial_image=("b" if tree else "c")*64, device_and_card="d"*64, helper_cpus=3 if tree else 1)
    held = "0000000000000001000000004bff1000"
    if tree:
        held += "0000000000000002000000004bff20000000000000000003000000004bff3000"
    folder.mkdir()
    if tree:  # Earlier collectors kept these only in the trial log.
        sample["uboot_ticks"]["bird,card-ticks"] = card
    (folder/"good").touch()
    (folder/"sample.json").write_text(json.dumps(sample))
    (folder/"trial.txt").write_text(f"""Kernel command line: bird_release=v1 bird.trial=1 bird.card18=150
smp: Brought up 1 node, 4 CPUs
[ 0.015] panel-mipi spi0.0: Modeline "720x480": 60
[ 0.017] sun4i-drm display-engine: bound 1280000.mixer
bird-late: all 60 blocks in place at 100 ms, 2 misses, longest 300 us
bird-late: Linux read on from sector 0x100, 20 parts, 0 errors, 0 slept
bird-late: the middle part: 300 KB
0.011 boot-mark initial-schedule-done uptime_us=141000
bird,boot-loader {loader}
bird,boot-ticks {ticks}
bird,card-ticks {card}
bird,held-core {held}
bird,card-mhz 00000096aabbccdd
""")


def refused(reason, count=3, legacy=False):
    try:
        report["collect"](root, arms, count, legacy)
    except ValueError as error:
        assert reason in str(error), str(error)
    else:
        raise AssertionError(reason)


with tempfile.TemporaryDirectory() as name:
    root = Path(name)
    for i, pair in enumerate(((60, 61), (90, 91), (100, 70)), 1):
        for j, arm in enumerate(arms):
            start(root/f"{arm}-{i:02d}", 2*i+j, pair[j], bool(j))
    rows = report["collect"](root, arms, 3)
    assert round(rows["right"][1]["menu"], 3) == 105.001
    assert rows["left"][2]["jump"] == 35
    assert rows["left"][2]["to_card"] == 2 and rows["right"][3]["to_kernel"] == 10
    with redirect_stdout(io.StringIO()) as answer:
        report["report"](rows)
    line, = [line for line in answer.getvalue().splitlines() if line.split()[:2] == ["right", "menu"]]
    assert line.split()[-3:] == ["-30.00", "1.00", "1.00"], line  # Difference of medians would be -20.
    # Old and new logs use the same contract. Never compare a precise
    # application time with a rounded one, even in one pair.
    assert "publish" not in answer.getvalue()
    assert "card_setup" in answer.getvalue() and rows["left"][2]["card_setup"] == 6
    assert "unknown 3" in answer.getvalue() and "both full" not in answer.getvalue()
    full = "[    0.1] fsck: fsck.fat 4.2 (2021-01-31)\n"
    clean = "[    0.1] fsck: fsck.fat skipped: BIRD unchanged since its last clean check\n"
    assert report["fat_check"](full+clean) == report["fat_check"](clean*2) == "unknown"
    for arm, modes in (("left", (full, clean, full)), ("right", (full, clean, clean))):
        for n, mark in enumerate(modes, 1):
            with (root/f"{arm}-{n:02d}"/"trial.txt").open("a") as log:
                log.write(mark)
    checks = report["collect"](root, arms, 3)
    checks["right"][1]["storage"] += 4
    checks["right"][2]["storage"] -= 2
    checks["right"][3]["storage"] += 99
    with redirect_stdout(io.StringIO()) as answer:
        report["report"](checks)
    assert "both full, 1 of 3 pairs, median ms  storage 4.00" in answer.getvalue()
    assert "both unchanged, 1 of 3 pairs, median ms  storage -2.00" in answer.getvalue()
    assert re.search(r"^right +storage +.*99\.00$", answer.getvalue(), re.M)
    for folder in root.glob("*-0?"):
        path = folder/"sample.json"
        current = json.loads(path.read_text())
        current["contract_stamps"] = dict(finish="0.159876")
        current["metrics"]["application_publish"] = 159.876
        path.write_text(json.dumps(current))
    fine = report["collect"](root, arms, 3)
    assert abs(fine["left"][1]["publish"] - rows["left"][1]["applications"] - 9.876) < .00001
    with redirect_stdout(io.StringIO()) as answer:
        report["report"](fine)
    assert "publish" in answer.getvalue()
    del fine["left"][1]["publish"]
    with redirect_stdout(io.StringIO()) as answer:
        report["report"](fine)
    assert "publish" not in answer.getvalue()
    refused("expected 4 starts", count=4)
    refused("legacy comparison", legacy=True)
    folder = root/"right-03"
    sample, log = folder/"sample.json", folder/"trial.txt"
    original, text = json.loads(sample.read_text()), log.read_text()
    for key, value, why in (("boot_id", "boot-2", "mismatched boot_id"),
                            ("helper_cpus", 2, "CPU handoff"),
                            ("device_and_card", "a"*64, "equipment"),
                            ("trial_image", "a"*64, "trial image"),
                            ("contract_stamps", dict(finish="0.160000"), "application stamp"),
                            ("boot_clock", dict(original["boot_clock"], counter_window_ticks=1), "bad clock"),
                            ("failed_units", ["unit"], "unhealthy start")):
        sample.write_text(json.dumps({**original, key: value}))
        refused(why)
    sample.write_text(json.dumps({**original, "boot_id": "boot-2", "boot_clock": dict(original["boot_clock"], boot_id="boot-2")}))
    refused("repeated boot")
    sample.write_text(json.dumps(original))
    for old, new, why in (("0 errors", "2 errors", "card"), ("4 CPUs", "3 CPUs", "CPU"),
                          ("4bff1000", "4bff2000", "CPU handoff"), ("bird,held-core ", "other ", "CPU handoff"),
                          ("00000096aa", "00000032aa", "card clock"), ("141000", "142000", "PID 1"),
                          ("bird,boot-ticks ", "bird,boot-ticks aa", "loader marks"),
                          ("bird,card-ticks ", "bird,card-ticks aa", "card marks")):
        log.write_text(text.replace(old, new))
        refused(why)
    log.write_text(text)
    (folder/"good").unlink()
    refused("unfinished")
print("ok - start times use paired clocks and complete rounds of healthy trials")
