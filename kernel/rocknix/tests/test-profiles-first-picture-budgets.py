#!/usr/bin/env python3
"""V3: actual Profiles first list paint; display-only fictional people."""
from pathlib import Path
from app_first_picture_budget import check_first_picture
check_first_picture("profiles", [Path(__file__).with_name("profiles-first-picture-host.c")],
                    extra=["-DKIT_PAGE", "-DKIT_PROFILE_LIST"])
