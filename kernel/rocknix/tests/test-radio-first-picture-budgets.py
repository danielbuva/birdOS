#!/usr/bin/env python3
"""V3: isolated actual radio initial paint from the ordinary in-memory fixture."""
from pathlib import Path
from app_first_picture_budget import ROOT,check_first_picture
check_first_picture("radio",[Path(__file__).with_name("radio-redraw-work-host.c")],
                    extra=["-I",ROOT/"tools/phone"])
