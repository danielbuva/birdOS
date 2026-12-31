#!/usr/bin/env python3
"""O2b: actual gaming summary for original logical counters; no GPU/device."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
with tempfile.TemporaryDirectory(prefix="bird-gsum-") as temp:
    path = Path(temp) / "original.jsonl"
    trace = dict(arm="ordinary", seconds=2,
                 pictures=dict(shown=100, stays=[80, 20], late=2, longest_stay=2,
                               refreshes_not_looked_at=1),
                 cpu=dict(clock_pct=80, busy_pct=50, all_idle_exits_per_s=12,
                          switches_per_s=34),
                 threads=[dict(process="retroarch", cpu_pct=60),
                          dict(process="bird-kiosk", cpu_pct=10),
                          dict(process="other", cpu_pct=80)])
    row = dict(label="original", mem=[{"pss": {"retroarch:main": 2048, "bird-kiosk:main": 1024,
                                                   "other": 1024}},
                                        {"pss": {"retroarch:main": 3072, "other": 4096}}],
               dry=json.dumps(dict(card_xrun_ms=0, least_left_ms=12, quantum=128, cycle_ms_max=3)),
               trace=[json.dumps(trace)])
    path.write_text(json.dumps(row) + "\n")
    out = subprocess.check_output([sys.executable, "-B", ROOT / "tools/a53/gaming-trial/gsum.py", path],
                                  text=True)
    assert out.splitlines() == [
        "",
        "## original  PSS game MB 3.0 all 7.0",
        "  sound: xrun 0 least left 12 quantum 128 cycle max 3",
        "   ordinary 80 pics/s 50.0 stays [80, 20] late 2 longest 2 unseen 1 | busy 50 | game core 60.0% = 12.00 ms/pic, busiest 60.0% | wakes/s idle 12 switches 34",
    ], out
print("PASS actual gaming summary: PSS grouping, maximum aggregate, picture rate and CPU normalization")
