#!/usr/bin/env python3
"""V3: actual isolated Licenses list with fictional in-memory entries."""
from pathlib import Path
import sys
from app_first_picture_budget import check_first_picture
def prepare(at):
    # Deliberately create the same fictional names in reverse order.
    folder=at/"licenses";folder.mkdir()
    names=("00 Original System.txt","Alpha.txt","Bird Fixture.txt","Canvas.txt","Draw.txt",
           "Example.txt","Frame.txt","Guide.txt","Illustration.txt","List.txt","Menu.txt","Notice.txt")
    contents={name:("Original fixture: "+name+"\n").encode() for name in names}
    for name in reversed(names):
        (folder/name).write_bytes(contents[name])
    def verify():
        assert sorted(p.name for p in folder.iterdir())==sorted(names)
        assert all((folder/name).read_bytes()==contents[name] for name in names)
    return ["-DLICENSES_ACQUIRE"],[folder],verify

check_first_picture("licenses", [Path(__file__).with_name("licenses-first-picture-host.c")],
                    prepare=prepare if "--syscalls" in sys.argv else None)
