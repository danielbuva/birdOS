#!/usr/bin/env python3
"""V3d: actual Notes first picture, original local read-only notes."""
from pathlib import Path
from app_first_picture_budget import ROOT,check_first_picture

def prepare(at):
    folder=at/"notes"/"GB";folder.mkdir(parents=True)
    original=b"First original note.\nSecond original note.\n"
    record=folder/"Original.txt";record.write_bytes(original)
    def verify():
        assert record.read_bytes()==original and sorted(x.name for x in folder.iterdir())==["Original.txt"]
    return ["-I",ROOT/"tools/phone"],[folder.parent],verify

check_first_picture("notes",[Path(__file__).with_name("notes-first-picture-host.c")],prepare=prepare)
