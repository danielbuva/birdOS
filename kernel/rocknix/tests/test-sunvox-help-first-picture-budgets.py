#!/usr/bin/env python3
"""V3: actual isolated SunVox help rectangles, not SDL driver or app startup."""
import os
from pathlib import Path
import subprocess
import sys
from app_first_picture_budget import check_first_picture
source = os.environ.get("BIRD_SDL2_SOURCE")
if not source:
    print("SKIP: pinned SDL2 checkout required (BIRD_SDL2_SOURCE)")
    sys.exit(77)
sdk = Path(source).resolve()
def git(*args):
    return subprocess.check_output(["git", "-C", sdk, *args], text=True).strip()
assert git("rev-parse", "HEAD") == "8236e01a9f758d15927624925c6043f84d8a261f"
assert git("rev-parse", "HEAD:include") == "8c3028a5e7a5d0f9f3f2dddf9ff38384db0f9ad9"
assert not git("status", "--porcelain", "--untracked-files=all", "--", "include")
check_first_picture("sunvox-help", [Path(__file__).with_name("sunvox-help-first-picture-host.c")],
                    extra=["-I",sdk/"include"])
