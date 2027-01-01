#!/usr/bin/env python3
"""X2f: actual Playtime system page with eight fictional rows."""
from pathlib import Path
from app_first_picture_budget import ROOT,check_first_picture
check_first_picture("playtime-long",[Path(__file__).with_name("playtime-redraw-work-host.c")],
                    extra=["-I",ROOT/"tools/phone","-DBIRD_PLAYTIME_LONG_FIRST"])
