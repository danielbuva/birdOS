#!/usr/bin/env python3
"""V3e: actual Shortcuts entry, one original read-only settings record."""
from pathlib import Path
from app_first_picture_budget import check_first_picture

def prepare(at):
    state=at/"state";state.mkdir()
    data=b"hold select\nsave r1\n"
    record=state/"shortcuts";record.write_bytes(data)
    def verify():
        assert record.read_bytes()==data and sorted(x.name for x in state.iterdir())==["shortcuts"]
    return [],[state],verify

check_first_picture("shortcuts",[Path(__file__).with_name("shortcuts-first-picture-host.c")],prepare=prepare)
