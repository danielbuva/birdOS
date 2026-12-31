#!/usr/bin/env python3
"""V3p: actual Guide initial bitmap page with an original in-memory picture."""
from pathlib import Path
from app_first_picture_budget import ROOT,check_first_picture

check_first_picture("guide",[Path(__file__).with_name("guide-first-picture-host.c")],
                    extra=["-I",ROOT/"tools/phone"])
