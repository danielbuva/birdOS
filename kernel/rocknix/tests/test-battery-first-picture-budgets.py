#!/usr/bin/env python3
"""V3: isolated actual battery initial paint from the ordinary in-memory fixture."""
from pathlib import Path
from app_first_picture_budget import ROOT,check_first_picture
check_first_picture("battery",[Path(__file__).with_name("battery-redraw-work-host.c")],
                    extra=["-I",ROOT/"tools/phone"])
