#!/usr/bin/env python3
"""X6: ordinary Files root and idle poll, no file operations."""
from pathlib import Path
import tempfile
from app_idle_poll import ROOT,check_idle

with tempfile.TemporaryDirectory(prefix="bird-files-idle-root-") as tmp:
    folder=Path(tmp)
    names=("ROMS","MEDIA","Saves","Downloads")
    for name in names:(folder/name).mkdir()
    def prepare(at):
        def verify():
            assert sorted(p.name for p in folder.iterdir())==sorted(names)
            assert all((folder/name).is_dir() and not list((folder/name).iterdir()) for name in names)
        return {},verify
    check_idle([Path(__file__).with_name("files-idle-poll-host.c")],
               extra=["-I",ROOT/"tools/phone",f'-DFILES_ROOT="{folder}"'],prepare=prepare)
