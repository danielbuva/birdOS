#!/usr/bin/env python3
"""V3: actual isolated Licenses list with fictional in-memory entries."""
from pathlib import Path
from app_first_picture_budget import check_first_picture
check_first_picture("licenses", [Path(__file__).with_name("licenses-first-picture-host.c")])
