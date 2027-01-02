#!/usr/bin/env python3
"""The quick panel's hidden picture: only what it drew is copied, and no pixel differs."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
cc = shutil.which(os.environ.get("CC", "clang"))
if not cc:
    print("SKIP: the quick panel copy test needs clang")
    sys.exit(77)
# Looks with our panel in their colours, letters and round corners, and looks
# that draw a panel of their own.
looks = sorted(p.parent.name for p in ROOT.glob("launcher/*/look.h")
               if re.search(r"^#define LOOK_PANEL(_DRAWS)? 1", p.read_text(), re.M))
assert looks
SP = [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"',
      f'-DBIRD_THEME_HEADER="{ROOT}/devices/rg35xxsp/theme.generated.h"']
SQUARE = [f'-DBIRD_CONTRACT_HEADER="{HERE}/square-display-contract.h"']
cases = [("plain", ["-DFILM_PLAIN"]), ("plain 640x480", ["-DFILM_PLAIN", *SP]),
         ("plain 720x720", ["-DFILM_PLAIN", *SQUARE]),
         ("plain, editable", ["-DFILM_PLAIN", "-DBIRD_EDITABLE_QUICK_PANEL=1"]),
         *((look, [f'-DBIRD_LOOK="{look}/look.h"']) for look in looks)]
with tempfile.TemporaryDirectory(prefix="bird-quick-copy-") as tmp:
    card = Path(tmp) / "card"
    words = card / "storage/bird-data/Bird/languages"
    words.mkdir(parents=True)
    subprocess.run([sys.executable, "-B", ROOT / "generate-launcher-menu.py", "--languages", words], check=True)
    (card / "original-brightness").write_text("64\n")
    def run(case):
        name, flags = case
        exe = Path(tmp) / name.replace(" ", "-")
        subprocess.run([cc, "-std=gnu11", "-O1", "-w", *flags, "-I", ROOT / "apps/kit",
                        HERE / "quick-panel-copy-host.c", "-o", exe, "-lm"], check=True)
        got = subprocess.run([exe, card], capture_output=True, text=True, timeout=120)
        exe.unlink()
        return name, got

    failed = []
    with ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        for name, got in pool.map(run, cases):
            print(f"{'ok' if not got.returncode else 'FAILED'} - {name}: "
                  f"{(got.stdout or got.stderr).strip()[-200:]}")
            if got.returncode:
                failed.append(name)
    assert not failed, failed
