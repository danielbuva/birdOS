#!/usr/bin/env python3
"""The recorder and report for the end of the battery (tools/a53/battery_end.py)."""
import runpy
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
tool = runpy.run_path(str(ROOT / "tools/a53/battery_end.py"))

with tempfile.TemporaryDirectory() as tmp:
    battery = Path(tmp) / "sys/class/power_supply/battery"
    battery.mkdir(parents=True)
    out = Path(tmp) / "log.tsv"
    now, waits = [100.0], []

    class Dead(Exception):
        pass

    def show(percent, status="Discharging"):
        (battery / "capacity").write_text(f"{percent}\n")
        (battery / "voltage_now").write_text(f"{3000000 + percent * 40000}\n")
        (battery / "status").write_text(status + "\n")

    def sleep(seconds):
        waits.append(seconds)
        now[0] += seconds
        left = 1000 - now[0]
        if left <= 0:
            raise Dead
        show(max(1, min(12, int(left // 60))))

    show(12)
    try:
        tool["record"](out, tmp, sleep, lambda: now[0])
    except Dead:
        pass
    assert set(waits) == {10}  # 12% and down is always the quick pace
    text = out.read_text()
    said = tool["report"](text)
    assert "Last line: 1%" in said and "Lowest percentage with 5 minutes left: 5%." in said, said
    assert "started below 15%" in said and "went up" not in said
    # Half a last line, an earlier stretch and time on the cable change nothing.
    before = "5\t50\t3900\tDischarging\n65\t49\t3890\tDischarging\n125\t49\t4000\tCharging\n"
    assert tool["report"](tool["HEAD"] + before + text + "99") == said
    assert tool["report"]("") == "No stretch on battery in this file."
    assert "Levels: EMPTY_PERCENT 5, EMPTY_LOW_MV 3240, EMPTY_HIGH_MV 3300." in said, said
    # Far from empty it writes once a minute, and a low voltage alone quickens it.
    waits.clear()
    for percent, expected in ((80, 60), (30, 60), (20, 10)):
        show(percent)
        now[0] = 999
        try:
            tool["record"](out, tmp, sleep, lambda: now[0])
        except Dead:
            pass
        assert waits[-1] == expected, (percent, waits)
    (battery / "voltage_now").write_text("3600000\n")
    (battery / "capacity").write_text("50\n")
    now[0] = 999
    try:
        tool["record"](out, tmp, sleep, lambda: now[0])
    except Dead:
        pass
    assert waits[-1] == 10
print("PASS battery end recorder and report")
