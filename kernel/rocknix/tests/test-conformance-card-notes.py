#!/usr/bin/env python3
"""BA2: original Notes card files through the public Notes program."""
import json
from pathlib import Path
import sys
import tempfile

FIXTURES = Path(__file__).resolve().parent / "conformance/notes"
sys.path.insert(0, str(FIXTURES))
from adapter import Notes

meaning = json.loads((FIXTURES / "meaning.json").read_text())
game = meaning["game"]

with tempfile.TemporaryDirectory(prefix="bird-conformance-notes-") as temp:
    notes = Notes(Path(temp))
    dest = notes.data / meaning["card_relative_path"]
    dest.parent.mkdir(parents=True)
    assert not notes.has(game)
    absent = notes.observe(game)

    def sample(name, position=None):
        data = (FIXTURES / name).read_bytes()
        assert data.decode().splitlines() == meaning["samples"][name]["notes"]
        dest.write_bytes(data)
        assert notes.has(game) == meaning["samples"][name]["has_file"]
        if position == "first":
            # The public list begins with two add choices, then the notes.
            pixels = notes.observe(game, ("down", "down", "a"), backs=2)
        elif position == "last":
            pixels = notes.observe(game, ("up", "a"), backs=2)
        else:
            pixels = notes.observe(game)
        assert dest.read_bytes() == data, "viewing did not preserve exact sample"
        return pixels

    assert sample("empty.txt") == absent
    ordinary = sample("ordinary.txt", "first")
    accent = sample("non-ascii.txt", "first")
    assert accent != ordinary
    assert accent == sample("non-ascii-no-final-lf.txt", "first")
    historical = sample("historical.txt", "first")
    assert historical == sample("historical-control.txt", "first")
    assert historical != ordinary
    assert len(meaning["samples"]["limit.txt"]["notes"]) == meaning["maximum"]["notes"]
    assert len(meaning["samples"]["limit.txt"]["notes"][-1].encode()) == meaning["maximum"]["bytes_per_note"]
    first = sample("limit.txt", "first")
    last = sample("limit.txt", "last")
    assert first == sample("first.txt", "first")
    assert last == sample("last.txt", "first")
    assert first != last

print("PASS: original Notes file presence, empty view, non-ASCII/end-of-line equivalence, historical writer bytes and first/last at the documented limits; viewed fixtures unchanged.")
