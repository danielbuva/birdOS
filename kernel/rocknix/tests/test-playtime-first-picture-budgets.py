#!/usr/bin/env python3
"""V3: actual playtime initial game totals from original in-memory data."""
from pathlib import Path
from app_first_picture_budget import ROOT,check_first_picture
check_first_picture("playtime",[Path(__file__).with_name("playtime-redraw-work-host.c")],extra=["-I",ROOT/"tools/phone"])
