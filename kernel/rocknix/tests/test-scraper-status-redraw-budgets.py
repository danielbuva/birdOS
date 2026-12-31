#!/usr/bin/env python3
"""Ordinary progress and text change after the first Scraper picture."""
from pathlib import Path
from app_first_picture_budget import check_first_picture
check_first_picture("scraper-status-redraw", [Path(__file__).with_name("scraper-status-first-picture-host.c")],
                    extra=["-DKIT_STATUS_SPACING", "-DSCRAPER_REDRAW"])
