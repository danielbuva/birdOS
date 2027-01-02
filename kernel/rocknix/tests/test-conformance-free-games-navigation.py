#!/usr/bin/env python3
"""BB3: external offline Free Games browsing, never a download request."""
import json
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
DATA = Path(__file__).resolve().parent / "conformance/free-games-navigation"
sys.path.insert(0, str(DATA))
sys.dont_write_bytecode = True
from adapter import GamesUI, PLACEHOLDER, build


def snapshot(card):
    return {str(p.relative_to(card)): (p.stat().st_mode, p.stat().st_mtime_ns,
            None if p.is_dir() else p.read_bytes())
            for p in [card, *sorted(card.rglob("*"))]}


def route(exe, work, card):
    with GamesUI(exe, work, card) as ui:
        gb = ui.frame()
        aurora = ui.changed("a")
        beacon = ui.changed("down")
        assert ui.changed("up") == aurora
        assert ui.changed("down") == beacon
        assert ui.changed("b") == gb
        assert ui.changed("a") == aurora  # reopening starts at first game
        assert ui.changed("b") == gb

        gbc = ui.changed("down")
        cedar = ui.changed("a")
        drift = ui.changed("down")
        fable = ui.changed("down")
        assert ui.changed("up") == drift
        assert ui.changed("up") == cedar
        assert ui.changed("down") == drift
        assert ui.changed("b") == gbc
        assert ui.changed("a") == cedar
        assert ui.changed("b") == gbc

        chip = ui.changed("down")
        grove = ui.changed("a")
        assert ui.changed("b") == chip
        assert ui.changed("up") == gbc
        assert ui.changed("up") == gb
        ui.close()
    frames = (gb, aurora, beacon, gbc, cedar, drift, fable, chip, grove)
    assert len(set(frames)) == len(frames)
    return frames


def main():
    if sys.platform != "linux" or not (shutil.which("gcc") or shutil.which("clang")):
        print("SKIP: Free Games needs Linux and a native compiler")
        return 77
    meaning = json.loads((DATA / "meaning.json").read_text())
    with tempfile.TemporaryDirectory(prefix="bird-conformance-free-games-") as tmp:
        work = Path(tmp)
        exe = build(ROOT, work, meaning)
        cards = [work / name for name in ("empty", "one-present")]
        for card in cards:
            for system in meaning["systems"]:
                (card / system["id"]).mkdir(parents=True)
        (cards[1] / meaning["present"]).write_bytes(PLACEHOLDER)

        compared = []
        for card in cards:
            before = snapshot(card)
            compared.append(route(exe, work, card))
            assert snapshot(card) == before
            assert not (work / "notifier").exists()

        # The only different input is the original marker on the second
        # card. All three pictures of that system change (the list contains
        # the marked row); unrelated systems and the outer selection keep
        # the same appearance. No absolute layout coordinates are needed.
        assert [i for i, (a, b) in enumerate(zip(*compared)) if a != b] == [4, 5, 6]
    print("PASS nine distinct Free Games screens per card, system and game selection reversals, reopened list, isolated on-card presence indication, and unchanged simulated card")
    return 0


if __name__ == "__main__":
    sys.exit(main())
