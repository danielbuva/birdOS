#!/usr/bin/env python3
"""AB7: ordinary integrated HARD-2 eligibility policy, no actual launch or GPU."""
from pathlib import Path
import os
import runpy
import shutil
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
# The owner removed the old launch helper on main c1e27952. Do not
# reconstruct it or claim coverage from this now-held fixture.
helper=HERE/"test-game-launch.py"
if not helper.is_file():
    print("SKIP: owner retired the launch-policy fixture dependency")
    sys.exit(77)
helpers=runpy.run_path(str(helper))
cc=shutil.which("cc")
if not cc or sys.platform!="linux":
    print("SKIP: Linux/native compiler required")
    sys.exit(77)
text=helpers["postimage"](ROOT/"tools/system/bird-game-launch.patch")
def between(first,last):
    start=text.index(first)
    end=text.index(last,start)
    code=text[start:end]
    assert "\n@@" not in code
    return code
# Actual normal selection and preparation blocks, no changed provider rules.
selection=between('      const char *dir = getenv("BIRD_PROVIDER_DIR");\n',
                  '      if (argc < 0)\n')
video=between('   if (bird_game_start)\n   {\n      bird_main_session = true;\n','#ifdef __APPLE__')
audio=between('   bird_wait_for_gl = false;\n   {\n      audio_driver_state_t *sound',
              '#ifdef HAVE_COMMAND')
gles=helpers["section"](text,"void bird_gles_requested(void)")
with tempfile.TemporaryDirectory(prefix="bird-launch-policy-") as temp:
    at=Path(temp)
    (at/"selection.inc").write_text(selection)
    (at/"video.inc").write_text(video)
    (at/"audio.inc").write_text(audio)
    (at/"gles.inc").write_text(gles)
    exe=at/"policy"
    subprocess.run([cc,"-std=gnu11","-O2","-Wall","-Wextra","-Werror","-I",at,
                    HERE/"game-launch-policy-host.c","-o",exe],check=True)
    subprocess.run([exe],check=True,timeout=10)
