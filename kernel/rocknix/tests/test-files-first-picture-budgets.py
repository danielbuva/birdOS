#!/usr/bin/env python3
"""V3: actual files first file-list paint."""
from pathlib import Path
from app_first_picture_budget import ROOT,check_first_picture
check_first_picture("files",[Path(__file__).with_name("files-redraw-work-host.c")],extra=["-I",ROOT/"tools/phone"])
