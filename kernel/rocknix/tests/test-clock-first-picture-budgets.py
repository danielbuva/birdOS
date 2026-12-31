#!/usr/bin/env python3
"""V3: actual Clock home first picture at a fixed ordinary UTC time."""
import os
from pathlib import Path
import shlex
from app_first_picture_budget import ROOT,check_first_picture

# The matched cross sysroot's static math library, used by the real ring
# object. No sound is started by the ordinary no-alarm fixture.
cc=shlex.split(os.environ.get("BIRD_Q8_CC",""))
sysroot=next((Path(f.split("=",1)[1]) for f in cc if f.startswith("--sysroot=")),None)
math=[] if not cc else [sysroot/"lib/libm-2.41.a",sysroot/"lib/libmvec.a"]
check_first_picture("clock",[Path(__file__).with_name("clock-first-picture-host.c"),
                            ROOT/"apps/clock/clock-data.c",ROOT/"apps/clock/ring.c",*math])
