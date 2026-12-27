#!/usr/bin/env python3
"""The processor voltages of cpu-volts.dtso reach the tree, and bird-perf.h holds the same table.

Applies the overlay to a tree with Linux's table for speed grade 5 and compares each step's voltage, as
Linux picks it (opp-microvolt-speed5 before opp-microvolt), with column 5 of bird-perf.h.
"""

from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
OVERLAY = ROOT / "tools/system/cpu-volts.dtso"
# MHz: the maker's voltage for this chip where Linux has less, else Linux's.
WANT = {480: 900000, 720: 900000, 1008: 950000, 1104: 1000000, 1200: 1050000, 1320: 1100000, 1416: 1150000}
MOST = 1160000    # regulator-max-microvolt of vdd-cpu
LINUX = {480: "opp-microvolt = <900000>", 720: "opp-microvolt = <900000>", 1008: "opp-microvolt-speed5 = <900000>",
         1104: "opp-microvolt-speed5 = <950000>", 1200: "opp-microvolt-speed5 = <1020000>",
         1320: "opp-microvolt = <1100000>", 1416: "opp-microvolt = <1100000>"}

for tool in ("dtc", "fdtoverlay", "fdtget"):
    if not shutil.which(tool):
        print(f"SKIP: {tool} is missing")
        sys.exit(77)

with tempfile.TemporaryDirectory(prefix="bird-cpu-volts-") as tmp:
    base, overlay, tree = (Path(tmp) / name for name in ("base.dtb", "volts.dtbo", "tree.dtb"))
    nodes = "".join(f"opp-{mhz}000000 {{ {volts}; }};" for mhz, volts in LINUX.items())
    subprocess.run(["dtc", "-q", "-@", "-O", "dtb", "-o", base], text=True, check=True,
                   input=f"/dts-v1/; / {{ cpu_opp_table: opp-table-cpu {{ {nodes} }}; }};")
    subprocess.run(["dtc", "-q", "-@", "-O", "dtb", "-o", overlay, OVERLAY], check=True)
    subprocess.run(["fdtoverlay", "-i", base, "-o", tree, overlay], check=True)

    def volts(mhz):
        for name in ("opp-microvolt-speed5", "opp-microvolt"):
            value = subprocess.check_output(
                ["fdtget", "-t", "u", "-d", "0", tree, f"/opp-table-cpu/opp-{mhz}000000", name], text=True).strip()
            if value != "0":
                return int(value)
        raise AssertionError(f"{mhz} MHz has no voltage")

    listed = subprocess.check_output(["fdtget", "-l", tree, "/opp-table-cpu"], text=True).split()
    assert sorted(listed) == sorted(f"opp-{mhz}000000" for mhz in WANT), f"the overlay added a step: {listed}"
    got = {mhz: volts(mhz) for mhz in WANT}
assert got == WANT, got
assert max(got.values()) <= MOST and list(got.values()) == sorted(got.values())

table = {}
for khz, bins, uv in re.findall(r"\{\s*(\d+), (0x[0-9a-f]+), \{([^}]*)\} \}", (ROOT / "tools/system/bird-perf.h").read_text()):
    if int(bins, 16) >> 5 & 1:
        table[int(khz) // 1000] = int(uv.split(",")[5])
assert table == WANT, table
print("cpu volts: ok")
