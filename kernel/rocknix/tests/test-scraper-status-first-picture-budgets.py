#!/usr/bin/env python3
"""V3: actual isolated Scraper status presentation, not worker startup."""
from pathlib import Path
from app_first_picture_budget import check_first_picture
check_first_picture("scraper-status", [Path(__file__).with_name("scraper-status-first-picture-host.c")],
                    extra=["-DKIT_STATUS_SPACING"])
