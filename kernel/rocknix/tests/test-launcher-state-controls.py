#!/usr/bin/env python3
"""Normal control fixtures and reopen wiring; no guest, no cuts."""
import importlib
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/cloud"))


def copy_part(source, target, offset, size):
    assert offset == 0 and size == source.stat().st_size
    shutil.copyfile(source, target)


with patch.dict(sys.modules, {"check-grow-guest": SimpleNamespace(sparse_copy=copy_part)}):
    g = importlib.import_module("check-launcher-state-guest")

FAV, DIM, POWER = (g.FILES[key][0] for key in ("favorites", "menu-dim", "power-mode"))


def report(target, other, view):
    return "".join(f"{token} {digest}  ./{name}\n"
                   for token, rows in (("TARGET", target), ("OTHER", other))
                   for name, digest in rows.items()) + (
                       "CONTROL_VIEW " + " ".join(map(str, view)) + "\nSTATE_OK\n")


class Guest:
    def __init__(self, work):
        self.work = work
        self.inputs, self.progress = {}, {}

    def card(self, name, tree):
        history = tree.name.removeprefix("controls-")
        old = g.inventory(tree / "data")
        assert old == g.inventory(tree / "boot")
        expected = g.sha(b"") if history == "empty" else None
        assert all(old.get(file) == expected for file in (FAV, DIM, POWER))
        first = sorted((tree / "data/ROMS/GBA").iterdir())[0].name
        selected = dict(old, **{FAV: g.sha(("/storage/roms/GBA/" + first + "\n").encode()),
                                DIM: g.sha(b"D10"), POWER: g.sha(b"performance")})
        cleared = dict(selected, **{FAV: g.sha(b""), DIM: g.sha(b"D11")})
        del cleared[POWER]
        self.inputs[history] = (old, selected, cleared)
        card = self.work / name
        card.write_text(history)
        return card

    def boot(self, card, stage, *, fs, writer):
        assert writer == "controls"
        history = card.read_text()
        old, selected, cleared = self.inputs[history]
        steps = self.progress.setdefault((history, fs), [])
        sequence = (("inspect", old, (0, 0, 1, 0)), ("balanced", old, (0, 0, 1, 0)),
                    ("set", selected, (1, 1, 0, 1)), ("check", None, None),
                    ("inspect", selected, (1, 1, 0, 1)), ("clear", cleared, (0, 0, 1, 0)),
                    ("check", None, None), ("inspect", cleared, (0, 0, 1, 0)),
                    ("balanced", cleared, (0, 0, 1, 0)))
        expected_stage, want, view = sequence[len(steps)]
        assert stage == expected_stage
        steps.append(stage)
        return report(want, old, view)

    def check_volumes(self, card):
        active = [steps for (history, _), steps in self.progress.items()
                  if history == card.read_text() and steps[-1] in ("set", "clear")]
        assert len(active) == 1
        active[0].append("check")


with tempfile.TemporaryDirectory(prefix="controls-normal-host-") as temp:
    work = Path(temp)
    guest = Guest(work)
    g.controls_normal(guest, work, ["vfat", "exfat"])
    assert len(guest.progress) == 4 and all(len(steps) == 9 for steps in guest.progress.values())
    old, _, cleared = guest.inputs["empty"]
    # An absent balanced record must not be mistaken for an empty explicit
    # record. Neither loss of an unrelated save nor a wrong decoded view is valid.
    for target, other, view in (
        (dict(cleared, **{POWER: g.sha(b"")}), old, (0, 0, 1, 0)),
        (cleared, {k: v for k, v in old.items() if k != "Saves/disposable.sav"}, (0, 0, 1, 0)),
        (cleared, old, (0, 0, 1, 1)),
    ):
        try:
            g.verify_controls(report(target, other, view), old, cleared, (0, 0, 1, 0))
        except AssertionError:
            pass
        else:
            raise AssertionError("inexact ordinary control state passed")
print("PASS normal controls absent/empty fixtures, canonical updates, and exact unrelated bytes")
