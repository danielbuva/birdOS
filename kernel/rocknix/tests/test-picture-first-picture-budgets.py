#!/usr/bin/env python3
"""V3: actual picture initial systems list paint."""
from pathlib import Path
from app_first_picture_budget import ROOT,check_first_picture
check_first_picture("picture",[Path(__file__).with_name("picture-redraw-work-host.c")],extra=["-DKIT_PICTURE_LIST"])
