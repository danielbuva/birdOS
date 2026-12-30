#!/usr/bin/env python3
"""Q2 resource counts for ordinary actual native render/return loops."""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
KIT = ROOT / "apps/kit"
CC = shutil.which("clang") or shutil.which("gcc")
if not CC or sys.platform != "linux":
    print("SKIP: app resource counts need Linux and compiler")
    sys.exit(77)
probe = subprocess.run([CC, "-x", "c", "-fsyntax-only", "-"], input=
                       "#include <malloc.h>\nint main(void){return mallinfo2().uordblks==0;}\n",
                       text=True, capture_output=True)
if probe.returncode:
    print("SKIP: glibc mallinfo2 unavailable")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-app-render-memory-") as tmp:
    temp = Path(tmp)
    terminal, = re.findall(r"static void draw_help\(void\)\n\{.*?\n\}",
                           (ROOT / "apps/terminal/terminal.c").read_text(), re.S)
    (temp / "terminal-help-fixture.h").write_text(terminal+"\n")
    cases = ("FILES", "PHOTOS", "NOTES", "TERMINAL")
    if sys.argv[1:] == ["--settings"]:
        cases = ("CLOCK", "CALCULATOR", "PICTURE", "SCREEN", "BATTERY")
    elif sys.argv[1:]:
        raise SystemExit("expected --settings or no arguments")
    for app in cases:
        exe = temp / app
        extra = []
        if app == "CLOCK":
            clock = ROOT / "apps/clock"
            extra = [clock / "clock-data.c", clock / "ring.c",
                     *["-Wl,--wrap="+n for n in ("clock_gettime","clock_next","clock_saved_as",
                                                "clock_timer_left","clock_boot_ms","clock_wakes")]]
        subprocess.run([CC, "-std=gnu11", "-O2", "-ffunction-sections",
                        "-fdata-sections", "-Wl,--gc-sections", "-I", KIT, "-I", ROOT / "tools/phone", "-I", temp,
                        f"-D{app}_CASE", "-o", exe,
                        Path(__file__).with_name("app-render-memory-host.c"),
                        KIT / "bird-kit.c", KIT / "qrcodegen.c", "-lm", "-pthread", *extra], check=True)
        print(app, flush=True)
        subprocess.run([exe], check=True, timeout=90)
