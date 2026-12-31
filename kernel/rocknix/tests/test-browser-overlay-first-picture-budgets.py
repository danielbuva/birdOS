#!/usr/bin/env python3
"""V3: isolated actual browser text overlay; not WPE or full app startup."""
from pathlib import Path
from app_first_picture_budget import check_first_picture
check_first_picture("browser-overlay", [Path(__file__).with_name("browser-display-ordinary-host.c")])
