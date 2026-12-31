#!/usr/bin/env python3
"""V3: real game-menu draw on an embedded canvas, fictional battery values."""
from pathlib import Path
from app_first_picture_budget import ROOT, check_first_picture

def prepare(at):
    values = {"capacity": b"62\n", "minutes": b"180\n"}
    for name, data in values.items():
        (at / name).write_bytes(data)

    def unchanged():
        for name, data in values.items():
            assert (at / name).read_bytes() == data

    return [], [at / name for name in values], unchanged

check_first_picture("game-menu", [Path(__file__).with_name("game-menu-first-picture-host.c")],
                    extra=["-I", ROOT / "tools/system", "-I", ROOT / "tools/phone"],
                    prepare=prepare)
