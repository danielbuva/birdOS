#!/usr/bin/env python3
"""H4: local default declarations and native left-stick mode selection."""
import configparser
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CC = shutil.which("clang") or shutil.which("gcc")
if not CC or sys.platform != "linux":
    print("SKIP: native default decision needs Linux and compiler")
    sys.exit(77)

ds = configparser.ConfigParser(inline_comment_prefixes=("#",))
assert ds.read(ROOT / "tools/dsperate/birdos.ini")
assert ds["pad"]["stylus_axis"] == "right"
assert ds["pad"]["stylus_button"] == "rightstick"
assert ds["padhotkeys"]["pause"] == "leftstick"

profile = (ROOT / "kernel/rocknix/stock-root/bird-controller-profile").read_text()
fields = dict(re.findall(r'^DEVICE_BTN_(\w+)="([^"]*)"$', profile, re.M))
expected = {"THUMBL": "11", "THUMBR": "12",
            "DPAD_UP": "13", "DPAD_DOWN": "14", "DPAD_LEFT": "15", "DPAD_RIGHT": "16",
            "AL_LEFT": "0-", "AL_RIGHT": "0+", "AL_UP": "1-", "AL_DOWN": "1+",
            "AR_LEFT": "2-", "AR_RIGHT": "2+", "AR_UP": "3-", "AR_DOWN": "3+"}
assert all(fields[k] == v for k, v in expected.items())
# This is the advertised common profile, not the physical capability.
print("PASS 3 DS default settings and 14 common controller bindings")

with tempfile.TemporaryDirectory(prefix="bird-stickless-defaults-") as tmp:
    exe = Path(tmp) / "defaults"
    subprocess.run([CC, "-std=gnu11", "-O1", "-ffunction-sections",
                    "-fdata-sections", "-Wl,--gc-sections", "-o", exe,
                    Path(__file__).with_name("stickless-defaults-host.c")], check=True)
    subprocess.run([exe], check=True, timeout=10)
