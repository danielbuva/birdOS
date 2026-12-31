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

check_first_picture("notes",[Path(__file__).with_name("notes-first-picture-host.c")],prepare=prepare,
    fixture_timezone="UTC",fixture_rasters={
        "720x480":"0634de9af0c71a8ffdd5dda9eb80237596a60e4f68232e06a02e81af94c1cc58",
        "640x480":"a8abab0cd28090776e6d529f83d76ab752966b51d1cf598d2aa4d916d4b1f365",
        "720x720":"2bc30c45ba0adb7475ccb4dfe607277bc8ee9578382ef45b4956eb047a272cde",
    })
