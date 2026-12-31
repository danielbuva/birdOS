#!/usr/bin/env python3
"""V3b: actual Calculator entry to the first visible wait in three sizes."""
from pathlib import Path
from app_first_picture_budget import check_first_picture

check_first_picture("calculator",[Path(__file__).with_name("calculator-first-picture-host.c")])
