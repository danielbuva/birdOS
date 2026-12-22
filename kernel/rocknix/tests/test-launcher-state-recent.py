#!/usr/bin/env python3
"""Ordinary recent history journeys; mocked guest, no cut simulation."""
import importlib
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/cloud"))


def copy_part(source, target, offset, size):
    with source.open("rb") as card, target.open("wb") as trial:
        card.seek(offset)
        trial.write(card.read(size))


with patch.dict(sys.modules, {"check-grow-guest": SimpleNamespace(sparse_copy=copy_part)}):
    g = importlib.import_module("check-launcher-state-guest")

FAVORITES = g.FILES["favorites"][0]
OLD = {FAVORITES: g.sha(b"my favorite"), "Saves/disposable.sav": g.sha(b"my progress")}
BEFORE = {"old": [2, 1], "empty": []}


def seed(history):
    result = dict(OLD)
    if history == "old":
        result[g.RECENT] = g.sha(b"previous launches")
    return result


def after(history):
    return g.sha((history + " and new launch").encode())


def report(target, other, view):
    return "".join(f"{token} {digest}  ./{name}\n"
                   for token, rows in (("TARGET", target), ("OTHER", other))
                   for name, digest in rows.items()) + "RECENT_VIEW" + "".join(
                       f" {n}" for n in view) + "\nSTATE_OK\n"


def fixture(tree, *, recent):
    assert tree.name == "recent-" + recent
    return seed(recent), {"recent": after(recent)}


class Guest:
    def __init__(self, work):
        self.work = work
        self.stages = {}

    def card(self, name, tree):
        history = tree.name.removeprefix("recent-")
        assert name == f"recent-{history}.img"
        card = self.work / name
        card.write_text(history)
        return card

    def boot(self, card, stage, *, fs, writer):
        assert writer == "recent" and stage in ("inspect", "probe")
        history = card.read_text()
        steps = self.stages.setdefault((history, fs), [])
        assert (tuple(steps), stage) in (
            ((), "inspect"), (("inspect",), "probe"),
            (("inspect", "probe", "check"), "inspect"))
        steps.append(stage)
        old = seed(history)
        if len(steps) == 1:
            return report(old, old, BEFORE[history])
        return report(dict(old, **{g.RECENT: after(history)}), old,
                      [0, *BEFORE[history]])

    def check_volumes(self, card):
        history = card.read_text()
        active = [steps for (h, _), steps in self.stages.items()
                  if h == history and steps == ["inspect", "probe"]]
        assert len(active) == 1
        active[0].append("check")


with tempfile.TemporaryDirectory(prefix="recent-normal-host-") as temp:
    work = Path(temp)
    guest = Guest(work)
    with patch.object(g, "fixture", side_effect=fixture):
        g.recent_normal(guest, work, ["vfat", "exfat"])
    assert guest.stages == {(h, fs): ["inspect", "probe", "check", "inspect"]
                             for h in BEFORE for fs in ("vfat", "exfat")}

# Build the real authored fixtures through the normal host indexer too.
with tempfile.TemporaryDirectory(prefix="recent-normal-fixture-") as temp:
    for history in BEFORE:
        tree = Path(temp) / history
        before, changes = g.fixture(tree, recent=history)
        log = tree / "data" / g.RECENT
        raw = log.read_bytes() if log.exists() else b""
        assert (g.RECENT in before) == (history == "old")
        names = sorted((tree / "data/ROMS/GBA").iterdir())
        first = "/storage/roms/GBA/" + names[0].name
        assert changes["recent"] == g.sha(raw + ("\n" + first + "\n").encode())
        assert before[FAVORITES] == g.sha((tree / "data" / FAVORITES).read_bytes())
        assert before == g.inventory(tree / "boot")


# A normal readback must still reject lost Favorites (on either partition),
# a wrong view, or an unexpected log. It does not decide power-cut recovery.
old = seed("old")
new = dict(old, **{g.RECENT: after("old")})
for target, other, view in ((dict(new, **{FAVORITES: g.sha(b"different")}), old, [0, 2, 1]),
                            (new, dict(old, **{FAVORITES: g.sha(b"different")}), [0, 2, 1]),
                            (new, old, [2, 1]), (old, old, [0, 2, 1])):
    try:
        g.verify_recent(report(target, other, view), old, after("old"), [0, 2, 1])
    except AssertionError:
        pass
    else:
        raise AssertionError("inexact ordinary recent readback passed")
print("PASS ordinary recent append and reopen wiring; Favorites and saves stay exact")
