#!/usr/bin/env python3
"""X6: ordinary read-only Shortcuts navigation and idle poll behavior."""
from app_idle_poll import ROOT,check_idle

def prepare(at):
    state=at/"state";state.mkdir()
    record=state/"shortcuts"
    data=b"hold select\nsave r1\n"
    record.write_bytes(data)
    def verify():
        assert sorted(p.name for p in state.iterdir())==["shortcuts"]
        assert record.read_bytes()==data
    return {"BIRD_STATE":str(state)},verify

check_idle([ROOT/"apps/shortcuts/shortcuts.c"],prepare=prepare)
