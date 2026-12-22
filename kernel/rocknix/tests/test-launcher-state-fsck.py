#!/usr/bin/env python3
"""Host-only observation wiring; no filesystem edits or guest boot."""
import importlib
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/cloud"))
# The checker wiring has no need for the grow runner's FATtools stack.
# Mock only its extraction helper, retaining real read-only byte slices.
def copy_part(source, target, offset, size):
    with source.open("rb") as card, target.open("xb") as part:
        card.seek(offset)
        part.write(card.read(size))


with patch.dict(sys.modules, {"check-grow-guest": SimpleNamespace(sparse_copy=copy_part)}):
    g = importlib.import_module("check-launcher-state-guest")

with tempfile.TemporaryDirectory(prefix="launcher-state-fsck-") as temp:
    root = Path(temp)
    card = root / "trial.img"
    boot, data = b"boot fixture", b"data fixture"
    prefix = b"card fixture"
    original = prefix + boot + data
    card.write_bytes(original)
    extracted = []

    def check(disks, *, normalize, allow_fsinfo):
        assert normalize is False and allow_fsinfo is True
        assert len(disks) == 2 and disks[0] != disks[1]
        assert all(d != card and d.parent.parent == root for d in disks)
        assert disks[0].read_bytes() == boot and disks[1].read_bytes() == data
        assert card.read_bytes() == original
        extracted.extend(disks)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    with (patch.object(g.rescue, "FAT_AT", len(prefix)),
          patch.object(g.rescue, "FAT_SIZE", len(boot)),
          patch.object(g.rescue, "DATA_SIZE", len(data)),
          patch.object(g, "check_disposable_cut", side_effect=check) as proof):
        for outcome in ("clean", g.DIRTY, g.ACCOUNTING, ValueError("unexpected filesystem damage"),
                        "unreviewed result"):
            try:
                got = g.Guest.observe_fsck(None, card)
            except (ValueError, AssertionError) as error:
                if isinstance(outcome, Exception):
                    assert error is outcome
                else:
                    assert (outcome == "unreviewed result" and isinstance(error, AssertionError)
                            and str(error) == outcome)
            else:
                assert outcome in ("clean", g.DIRTY, g.ACCOUNTING) and got == outcome
            assert card.read_bytes() == original
            assert list(root.iterdir()) == [card]  # no leftovers, even on failure
            assert len(extracted) % 2 == 0 and all(not p.exists() for p in extracted)
        assert proof.call_count == 5 and len(extracted) == 10

# Counts must retain each class and the two phases independently.
assert g.fsck_summary(
    {"clean": 1, g.DIRTY: 2, g.ACCOUNTING: 3},
    {"clean": 4, g.DIRTY: 1, g.ACCOUNTING: 1},
) == ("clean before=1 after=4, FAT dirty bit only before=2 after=1, "
      "FAT FSInfo accounting only before=3 after=1")

print("PASS launcher state checker uses clean/dirty/FSInfo accounting-only proof on extracted copies; failures stay fatal")
