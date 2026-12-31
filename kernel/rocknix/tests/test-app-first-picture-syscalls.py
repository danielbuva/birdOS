#!/usr/bin/env python3
"""X4: original app preparation syscall counts, independent of dispatch budgets."""
import os
from pathlib import Path
import subprocess
import sys

if not os.environ.get("BIRD_Q8_CC") or not os.environ.get("BIRD_Q8_QEMU"):
    print("SKIP: first-picture syscall counts need matched ARM64 Clang/LLD and QEMU-user")
    sys.exit(77)
for app in ("notes", "shortcuts", "games", "game-menu", "licenses"):
    subprocess.run(
        [sys.executable, "-B", Path(__file__).with_name(f"test-{app}-first-picture-budgets.py"), "--syscalls"],
        check=True,
    )
