#!/usr/bin/env python3
"""V3: actual tv first prepared group-list frame; network-starting home excluded."""
from pathlib import Path
from app_first_picture_budget import ROOT,check_first_picture
check_first_picture("tv",[Path(__file__).with_name("tv-redraw-work-host.c"),ROOT/"apps/tv/list.c",ROOT/"apps/tv/guide.c",ROOT/"apps/radio/radio-data.c",ROOT/"apps/radio/radio-player.c"],extra=["-I",ROOT/"tools/phone","-I",ROOT/"apps/radio","-I",ROOT/"launcher"])
