#!/usr/bin/env python3
"""V3: actual isolated bird-ask ordinary list from original in-memory rows."""
from pathlib import Path
from app_first_picture_budget import check_first_picture
check_first_picture("ask", [Path(__file__).with_name("ask-first-picture-host.c")])
