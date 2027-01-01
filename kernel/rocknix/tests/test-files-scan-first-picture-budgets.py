#!/usr/bin/env python3
"""X4: actual Files read-only directory scan and first drawing; no startup."""
import os
from pathlib import Path
import sys
from app_first_picture_budget import ROOT,check_first_picture

def prepare(at):
    folder=at/"original";folder.mkdir()
    downloads=folder/"Downloads";downloads.mkdir()
    dirs=("Alpha folder","Beta folder")
    names=("Original item 00.txt","Original item 01.txt",
           "Original long document name for ordinary status display.txt","Zeta.txt")
    contents={name:bytes([65+i])*(1000+i) for i,name in enumerate(names)}
    for name in reversed(names):
        path=downloads/name
        path.write_bytes(contents[name])
        timestamp=1700000000+names.index(name)*3600
        os.utime(path,(timestamp,timestamp))
    for name in reversed(dirs):(downloads/name).mkdir()
    def verify():
        assert sorted(p.name for p in downloads.iterdir())==sorted((*dirs,*names))
        assert all((downloads/name).is_dir() and not list((downloads/name).iterdir()) for name in dirs)
        assert all((downloads/name).read_bytes()==contents[name] and
                   (downloads/name).stat().st_mtime==1700000000+i*3600 for i,name in enumerate(names))
    return [],[folder],verify

# This acquisition fixture has its own reference raster, not the prepared V3 list.
if "--syscalls" not in sys.argv: sys.argv.append("--syscalls")
check_first_picture("files-scan",[Path(__file__).with_name("files-scan-first-picture-host.c")],
                    extra=["-I",ROOT/"tools/phone"],prepare=prepare)
