#!/usr/bin/env python3
"""V3/V4: actual Terminal's initial in-memory libvterm/kit page, no shell."""
import runpy
from pathlib import Path
import tempfile
from app_first_picture_budget import check_first_picture

HERE=Path(__file__).resolve().parent
helpers=runpy.run_path(str(HERE/"test-terminal-native-ordinary.py"))
d=helpers["pinned_sources"]()
with tempfile.TemporaryDirectory(prefix="bird-terminal-picture-src-") as temp:
    work=Path(temp)
    sources=helpers["prepare"](work,d)
    check_first_picture("terminal",[HERE/"terminal-native-ordinary-host.c",*sources],
                        extra=["-I",work,"-I",work/"libvterm/include","-I",work/"libvterm/src","-lutil"])
