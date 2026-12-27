#!/usr/bin/env python3
"""Settings > Network says beside Wi-Fi and Bluetooth how they stand
(launcher/bird-link-rows.h)."""
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]

with tempfile.TemporaryDirectory() as tmp:
    program = Path(tmp) / "link-rows"
    subprocess.run([os.environ.get("CC", "clang"), "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror",
                    "-fsanitize=address,undefined", "-fno-sanitize-recover=undefined",
                    "-I", ROOT / "launcher", "-o", program, HERE / "link-rows-host.c"], check=True)
    subprocess.run([program], check=True, env=dict(os.environ, ASAN_OPTIONS="detect_leaks=0"))
print("PASS link-rows")
