#!/usr/bin/env python3
"""V2: same ordinary launcher press fixtures at three compile-time sizes.

Normalized dispatches per framebuffer pixel are a comparison metric, not
retired instructions, pixels actually written, or handheld latency.
"""
import argparse
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).parent
cc = os.environ.get("BIRD_Q8_CC")
qemu = os.environ.get("BIRD_Q8_QEMU")
nm = os.environ.get("BIRD_Q8_NM", "nm")
if not cc or not qemu:
    print("SKIP: V2a needs matched ARM64 Clang/LLD and QEMU-user")
    sys.exit(77)
assert "clang version 19.1.7" in subprocess.check_output([*shlex.split(cc), "--version"], text=True)
assert "version 10.0.13" in subprocess.check_output([qemu, "--version"], text=True)

def read_budget(path):
    return {key: int(value) for key, value in (line.split("\t") for line in
            path.read_text().splitlines() if line and not line.startswith("#"))}

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--library", action="store_true", help="use the original catalog-backed press fixtures")
args = parser.parse_args()
group = "library" if args.library else "page"
base = read_budget(HERE / f"launcher-{group}-budgets.tsv")
actual_base = None
for width, height, suffix in ((720, 480, ""), (640, 480, "-640"), (720, 720, "-square")):
    path = HERE / f"launcher-{group}-budgets{suffix}.tsv"
    budget = read_budget(path)
    assert budget.keys() == base.keys()
    result = subprocess.run([sys.executable, "-B", ROOT / "tools/cloud/check-launcher-actions.py",
                    "--cc", cc, "--qemu", qemu, "--nm", nm, "--screen", f"{width}x{height}",
                    f"--{group}-moves", "--budget-file", path], check=True, text=True, stdout=subprocess.PIPE)
    print(result.stdout, end="", flush=True)
    actual = {name: int(count) for name, count in re.findall(
        r"^([a-z0-9:-]+) marked_guest_instruction_dispatches=(\d+)$", result.stdout, re.M)}
    assert actual.keys() == budget.keys()
    if actual_base is None:
        actual_base = actual
    for name, count in actual.items():
        if count * 720 * 480 > actual_base[name] * width * height:
            print(f"{width}x{height} higher dispatches per pixel: {name} "
                  f"{count}/{width * height} vs {actual_base[name]}/{720 * 480}", flush=True)
