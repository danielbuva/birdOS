#!/usr/bin/env python3
"""V3: actual moonlight isolated presentation, no external service access."""
from pathlib import Path
from app_first_picture_budget import ROOT,check_first_picture
check_first_picture("moonlight",[Path(__file__).with_name("moonlight-first-picture-host.c")],
                    extra=["-I",ROOT/"tools/phone"])
