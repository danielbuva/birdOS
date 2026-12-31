#!/usr/bin/env python3
"""V3: actual welcome isolated presentation, no external service access."""
from pathlib import Path
from app_first_picture_budget import ROOT,check_first_picture
check_first_picture("welcome",[Path(__file__).with_name("welcome-first-picture-host.c")],
                    extra=["-I",ROOT/"tools/phone"])
