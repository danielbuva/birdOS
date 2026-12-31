#!/usr/bin/env python3
"""V3: actual Guide text wrapping and isolated first picture (original guide)."""
from pathlib import Path
from app_first_picture_budget import ROOT,check_first_picture
check_first_picture("guide-text",[Path(__file__).with_name("guide-text-first-picture-host.c")],
                    extra=["-I",ROOT/"tools/phone"])
