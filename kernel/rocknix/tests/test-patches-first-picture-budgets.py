#!/usr/bin/env python3
"""V3: actual patches initial result-list paint from original metadata; scan excluded."""
from pathlib import Path
from app_first_picture_budget import ROOT,check_first_picture
check_first_picture("patches",[Path(__file__).with_name("patches-redraw-work-host.c")],extra=["-I",ROOT/"tools/phone"])
