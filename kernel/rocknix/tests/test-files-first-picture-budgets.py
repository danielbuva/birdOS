#!/usr/bin/env python3
"""V3: initial file list with the same modification time on every host."""
from pathlib import Path
from app_first_picture_budget import ROOT,check_first_picture
check_first_picture("files",[Path(__file__).with_name("files-redraw-work-host.c")],extra=["-I",ROOT/"tools/phone"],
    # Fixed original November timestamps were rendered in UTC-08:00.
    # POSIX TZ needs no installed geographic timezone database.
    fixture_timezone="PST8",fixture_rasters={
        "720x480":"9c205e99fbf1d44e408593c1d97dcec63c6006660a8dae5119983f3b6b81a85b",
        "640x480":"216fc6239db9d1d6bfe13c14ff42b32ee813296918ac9564497971d9a03c639a",
        "720x720":"7fe41ed2fbc417c931fc64179994a13ffadd593ea8a7180dcd1ac158d78eab09",
    })
