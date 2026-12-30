#!/usr/bin/env python3
"""P2: actual native settings mapping on independent starts, original records."""
from pathlib import Path
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CC = shutil.which("clang") or shutil.which("gcc")
if not CC or sys.platform != "linux":
    print("SKIP: native session fixture needs Linux and compiler")
    sys.exit(77)
# Reuse the existing host harness's provider-table stand-in verbatim.
source = (ROOT / "kernel/rocknix/tests/test-source-system.sh").read_text()
defaults, = re.findall(r"cat >bird_defaults.h <<'EOF'\n(.*?)\nEOF", source, re.S)
settings = b"""system.autohotkeys=1
global.ratio=core
global.smooth=0
global.integerscale=0
global.integerscaleoverscale=0
global.rotation=0
global.analogue=1
global.autosave=1
global.incrementalsavestates=1
global.maxincrementalsaves=4
global.rewind=0
global.runahead=0
global.showFPS=0
audiolatency=64
gb.smooth=1
gb.integerscale=1
gb.audiolatency=80
gba.rotation=2
gba.maxincrementalsaves=8
snes.runahead=2
snes.rewind=1
snes.showFPS=1
"""
with tempfile.TemporaryDirectory(prefix="bird-settings-reopen-") as tmp:
    temp = Path(tmp)
    (temp / "bird_defaults.h").write_text(defaults + "\n")
    exe = temp / "session"
    subprocess.run([CC, "-std=c11", "-D_GNU_SOURCE", "-O1", "-Wall", "-Wextra",
                    "-Werror", "-I", temp, "-I", ROOT / "apps/achievements/emulator",
                    "-o", exe, ROOT / "tools/system/check-session.c"], check=True)
    fixture = temp / "system.cfg"
    fixture.write_bytes(settings)
    common = {"video_scale_integer_overscale": "0", "savestate_auto_load": "true",
              "savestate_auto_save": "true", "savestate_auto_index": "true",
              "input_player1_analog_dpad_mode": "1", "aspect_ratio_index": "22"}
    variants = [
        ("gb", "gambatte", {"video_smooth": "1", "video_scale_integer": "1",
                            "audio_latency": "80", "video_rotation": "0",
                            "savestate_max_keep": "4", "run_ahead_frames": "0",
                            "rewind_enable": "false", "fps_show": "0"}),
        ("gba", "mgba", {"video_smooth": "0", "video_scale_integer": "0",
                         "audio_latency": "64", "video_rotation": "2",
                         "savestate_max_keep": "8", "run_ahead_frames": "0",
                         "rewind_enable": "false", "fps_show": "0"}),
        ("snes", "snes9x", {"video_smooth": "0", "video_scale_integer": "0",
                            "audio_latency": "64", "video_rotation": "0",
                            "savestate_max_keep": "4", "run_ahead_frames": "2",
                            "rewind_enable": "true", "fps_show": "1"}),
    ]
    count = 0
    env = {k: v for k, v in os.environ.items() if not k.startswith("BIRD_")}
    for platform, core, expected in variants:
        frames = []
        for _ in range(2):
            with fixture.open("rb") as stdin:
                run = subprocess.run([exe, platform, core], stdin=stdin, cwd=temp,
                                     env=env, capture_output=True, text=True, check=True, timeout=10)
            result = dict(re.findall(r'^([^ ]+) = "(.*)"$', run.stdout, re.M))
            for key, value in (common | expected).items():
                assert result[key] == value, (platform, key, result[key], value)
                count += 1
            frames.append(run.stdout)
            assert fixture.read_bytes() == settings
        assert frames[0] == frames[1], platform
    print(f"PASS {count} mapped settings, three independent reopens, source bytes unchanged")
