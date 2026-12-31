#!/usr/bin/env python3
"""V3: actual signed-out Achievements summary; pinned headers required."""
import os
from pathlib import Path
import sys
from app_first_picture_budget import ROOT,check_first_picture
path=os.environ.get("BIRD_RC_HEADERS")
if not path or not (Path(path)/"rc_api_runtime.h").is_file():
    print("SKIP: use headers from the pinned rcheevos source in apps/achievements/upstream.tsv")
    sys.exit(77)
check_first_picture("achievements",[Path(__file__).with_name("achievements-first-picture-host.c")],
                    extra=["-I",path,"-I",ROOT/"apps/achievements","-I",ROOT/"tools/phone"])
