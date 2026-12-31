#!/usr/bin/env python3
"""V3: actual photos first blank preview grid; album scan/decoder excluded."""
from pathlib import Path
from app_first_picture_budget import ROOT,check_first_picture
check_first_picture("photos",[Path(__file__).with_name("photos-redraw-work-host.c")],extra=["-I",ROOT/"tools/phone"])
