#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Track the exact game buffer through a threaded swap and a compositor."""
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/a53/press"))
import psp


def test(directory):
    rows, wp = [], []
    cross = 16384
    interval = 16666666
    for frame in range(10):
        now = (frame + 1) * interval
        down = int(3 <= frame < 6)
        address = 0x04000000 + (frame % 2) * 0x88000
        slot = frame % 2
        if frame in (3, 6):
            rows.extend([f"I {now-12} {down}", f"C {now-10} {down*cross}"])
        events = [("B", interval), ("K", down*cross), ("G", down*cross),
                  ("F", address), ("L", address), ("E", 1), ("W", slot), ("P", slot),
                  ("T", slot), ("S", slot), ("V", slot), ("H", slot)]
        for i, (kind, arg) in enumerate(events):
            rows.append(f"{kind} {now+i*10} {arg}")
        wp.append(f"V {now+91} {now+120} {frame+1} 3")
    trace = directory / "psp"
    presented = directory / "presented"
    text = "\n".join(rows) + f"\nend {len(rows)}\n"
    trace.write_text(text)
    panel = "\n".join(wp) + "\nend 10\n"
    presented.write_text(panel)
    a = psp.report(trace, presented, 0)
    assert a["speed_percent"] == 100 and a["edges"] == 2 and a["early"] == 5
    assert a["panel_reports"] == 10 and a["estimated_refreshes"] == {1: 2}
    assert a["trend_percent"] == 100 and not a["headless"]
    assert psp.trend([(50, 10), (70, 15), (100, 10)]) == 50
    assert a["end"] == "presentation" and psp.report(trace, skip=0)["end"] == "swap"
    assert a["older"] == {0: 2} and a["emulated_vblanks"] == {1: 2}
    a = psp.report(trace, skip=2, span=4)
    assert a["vblanks"] == 5 and a["nominal_ns"] == 4*interval and a["elapsed_ns"] == 4*interval
    assert a["early_in_window"] == 2 and a["frame_slots"] == [0, 1]
    control = dict(a, early=0, early_in_window=0)
    assert not psp.speed_failures(control, a)
    assert psp.speed_failures(control, dict(a, elapsed_ns=4*interval+1)) == ["elapsed_ns"]
    assert psp.speed_failures(control, dict(a, trend_percent=99.99)) == ["trend_percent"]
    assert psp.speed_failures(control, dict(a, skipped_swaps=1, discarded=1)) == ["skipped_swaps", "discarded"]
    assert psp.speed_failures(control, dict(a, early_in_window=0))
    for other in (a, dict(control, frame_slots=[0]), dict(control, nominal_ns=4*interval+1)):
        try:
            psp.speed_failures(other, a)
        except ValueError:
            continue
        raise AssertionError("accepted an unmatched PSP speed control")
    try:
        psp.report(trace, skip=4, span=6)
    except ValueError:
        pass
    else:
        raise AssertionError("accepted a partial speed window")
    # Discards outside the response and a pending tail are distinguishable.
    discard = f"D {wp[4].split()[1]} 0 0 0"
    pending = f"Q {wp[-1].split()[1]} 0 0 0"
    presented.write_text(panel.replace(wp[4], discard).replace(wp[-1], pending))
    a = psp.report(trace, presented, 0)
    assert (a["panel_reports"], a["discarded"], a["pending"]) == (8, 1, 1)

    def rejected():
        try:
            psp.report(trace, presented, 0)
        except ValueError:
            return
        raise AssertionError("accepted broken PSP trace")

    for bad in (panel.replace(wp[3], f"D {wp[3].split()[1]} 0 0 0"),
                panel.replace(wp[3], f"Q {wp[3].split()[1]} 0 0 0"), panel[:-3],
                panel.replace("end", "invalid"), panel.replace("V ", "Q ", 1),
                panel.replace(wp[2], wp[1]), panel.replace(" 3 3\n", " 2 3\n")):
        presented.write_text(bad)
        rejected()
    headless = [" ".join(x.split()[:3]) + " 0 0" for x in wp]
    presented.write_text("\n".join(headless) + "\nend 10\n")
    rejected()
    b = psp.report(trace, presented, 0, headless=True)
    assert b["headless"] and b["end"] == "headless" and "estimated_refreshes" not in b
    assert b["older"] == {0: 2}
    presented.write_text(panel)
    try:
        psp.report(trace, presented, 0, headless=True)
    except ValueError:
        pass
    else:
        raise AssertionError("accepted a refresh counter as a headless clock")
    for bad in (text.replace("I ", "! ", 1), text[:-4],
                text.replace(f"T {interval+80} 0", f"T {interval+80} 1"),
                text.replace(f"L {4*interval+40} {0x04088000}", f"L {4*interval+40} {0x04000000}"),
                text.replace(f"K {4*interval+10} {cross}", f"K {4*interval+10} 0").replace(
                    f"K {5*interval+10} {cross}", f"K {5*interval+10} 0").replace(
                    f"K {6*interval+10} {cross}", f"K {6*interval+10} 0")):
        trace.write_text(bad)
        rejected()


with tempfile.TemporaryDirectory() as folder:
    test(Path(folder))
print("PSP observation tests passed")
