#!/usr/bin/env python3
"""The reader of a boot_waits=1 kernel's log: names, sums, and a log with lines missing is refused."""
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
TOOL = ROOT / "tools/a53/bird-waits.py"
tool = runpy.run_path(str(TOOL))
MAP = """ffff800080000000 T _text
ffff800080001000 T schedule
ffff800080002000 T wait_for_completion
ffff800080003000 T devtmpfs_create_node
ffff800080004000 T device_add
ffff800080005000 T msleep
ffff800080006000 t panel_wake
ffff800080007000 D not_code
"""
LOG = """[    1.0] bird_waits 3
[    1.0] bird_wait 1000 S 25 0 1 swapper/0 1010 2010 3010 4010 ffff7fff80000000 ffff7fff80000000 ffff7fff80000000
[    1.0] bird_wait 9000 S 35 2 1 swapper/0 1010 2010 3010 4010 ffff7fff80000000 ffff7fff80000000 ffff7fff80000000
[    1.0] bird_wait 5000 m 10000 1 41 kworker/u16:2 5010 6010 ffff7fff80000000 ffff7fff80000000 ffff7fff80000000 ffff7fff80000000 ffff7fff80000000
"""
rows = list(tool["waits"](LOG, tool["symbols"](MAP)))
assert [row["chain"] for row in rows] == [["schedule", "wait_for_completion", "devtmpfs_create_node", "device_add"]] * 2 + [["msleep", "panel_wake"]]
assert tool["grouped"](rows[:2]) == [(60, 2, 1000, 9000, "S", "devtmpfs_create_node < device_add")]
with tempfile.TemporaryDirectory() as folder:
    log, table = Path(folder, "log"), Path(folder, "map")
    table.write_text(MAP)
    log.write_text(LOG)
    run = [sys.executable, "-B", str(TOOL), str(log), str(table)]
    said = subprocess.run(run, capture_output=True, text=True, check=True).stdout
    assert "The start's own thread: 2 waits, 0.1 ms" in said and "panel_wake" in said, said
    log.write_text("\n".join(LOG.splitlines()[:-1]))
    assert subprocess.run(run, capture_output=True, text=True).returncode == 1
print("ok - waits are named, added up, and a cut log is refused")
