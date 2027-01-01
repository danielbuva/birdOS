#!/usr/bin/env python3
"""X6: actual ordinary license list, not About or license-body reading."""
from app_idle_poll import ROOT,check_idle

def prepare(at):
    folder=at/"licenses";folder.mkdir()
    names=("00 Original System.txt","Alpha.txt","Bird Fixture.txt")
    contents={name:("Original fixture: "+name+"\n").encode() for name in names}
    for name in reversed(names):(folder/name).write_bytes(contents[name])
    def verify():
        assert sorted(p.name for p in folder.iterdir())==sorted(names)
        assert all((folder/name).read_bytes()==contents[name] for name in names)
    return {},verify

check_idle([ROOT/"tools/system/bird-licenses.c"],prepare=prepare,arguments=lambda at:[at/"licenses"])
