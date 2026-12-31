#!/usr/bin/env python3
"""V3: isolated actual screen initial paint from the ordinary in-memory fixture."""
from pathlib import Path
from app_first_picture_budget import ROOT,check_first_picture
check_first_picture("screen",[Path(__file__).with_name("screen-redraw-work-host.c")],
                    extra=["-I",ROOT/"tools/phone"])
