#!/usr/bin/env python3
"""X6: ordinary standalone Notes list on a fake panel, no edit actions."""
from app_idle_poll import ROOT,check_idle

def prepare(at):
    folder=at/"notes";folder.mkdir()
    system=folder/"GB";system.mkdir()
    record=system/"Original.txt"
    data=b"First original note.\nSecond original note.\n"
    record.write_bytes(data)
    absent=at/"normal-owner"
    def verify():
        assert sorted(p.name for p in system.iterdir())==["Original.txt"]
        assert record.read_bytes()==data and not absent.exists()
    return {"BIRD_NOTES":str(folder),"BIRD_LOCK":str(absent)},verify

# The game string is only a key for the generated note filename.
check_idle([ROOT/"apps/notes/notes-main.c",ROOT/"apps/notes/notes.c"],
           extra=["-I",ROOT/"tools/phone"],prepare=prepare,
           arguments=lambda at:["/storage/roms/GB/Original.gb"])
