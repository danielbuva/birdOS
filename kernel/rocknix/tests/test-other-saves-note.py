#!/usr/bin/env python3
"""A damaged list of what was taken over from a second card can hold half a
character, in the ledger or in a date that goes into the text list. Both files
are still written."""
# SPDX-License-Identifier: GPL-2.0-or-later
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "provision"))
import other_saves  # noqa: E402

HALF = "\ud800"
BYTE = "\udcff"  # a name's byte that is no UTF-8, as the file system gives it

for where in ("ledger", "date"):
    saves = object.__new__(other_saves.Finder)
    saves.data, saves.again, saves.second, saves.mark = Path("/card"), False, {"id": "one"}, "mark"
    saves.ledger = {"cards": {}, "taken": {}}
    saves.said = [f"copied    Game{BYTE}.srm"]
    if where == "ledger":
        saves.ledger["taken"]["Saves/Game.srm"] = ["00", f"Game{HALF}.srm", "2026-12-30"]
    else:
        saves.said.append(f"left      Game.srm  (copied {HALF}, and deleted here since)")
    saves.system_name = lambda: "another system"
    written = {}
    saves.note(lambda path, data: written.__setitem__(path.name, data))
    ledger, listed = (written[Path(name).name] for name in (other_saves.LEDGER, other_saves.LIST))
    assert json.loads(ledger)["taken"] == saves.ledger["taken"], where
    assert b"copied    Game" in listed, where
    if where == "ledger":
        assert b"Game\xff.srm" in listed  # the ordinary way keeps a name's own bytes
print("PASS a second card's lists are written with half a character in them")
