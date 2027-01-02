#!/usr/bin/env python3
"""BA3: ordinary previous/current Notes writer and reader crossings."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

FIXTURES = Path(__file__).resolve().parent / "conformance/notes"
sys.path.insert(0, str(FIXTURES))
from adapter import Notes
from history import ROOT, REVISION, build_previous

# A shallow checkout may not contain the independently pinned earlier
# writer. Never substitute the current build or fetch implicitly in a test.
if subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", REVISION + "^{commit}"],
                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
    print("SKIP: pinned historical Notes revision unavailable")
    sys.exit(77)

meaning = json.loads((FIXTURES / "meaning.json").read_text())
game = meaning["game"]
with tempfile.TemporaryDirectory(prefix="bird-notes-roundtrip-") as temp:
    work = Path(temp)
    notes = Notes(work)
    current = notes.program
    previous = build_previous(work)
    destination = notes.data / meaning["card_relative_path"]
    # Each arm starts in a new ordinary synthetic card directory. No existing
    # save or file is replaced in place outside this fixture.
    for first, second in ((previous, current), (current, previous)):
        notes.data = work / ("old-first" if first == previous else "current-first")
        notes.notes = notes.data / "Bird/notes"
        notes.env["BIRD_NOTES"] = str(notes.notes)
        destination = notes.data / meaning["card_relative_path"]
        notes.program = first
        assert not notes.has(game)
        notes.observe(game, ("a", "a", "a", "start"))
        assert destination.read_bytes() == b"11\n"
        # Both releases can open the first note and leave it unchanged.
        notes.program = second
        assert notes.has(game)
        before = destination.read_bytes()
        notes.observe(game, ("down", "down", "a"), backs=2)
        assert destination.read_bytes() == before
        # Write a distinct next note through the other release's UI.
        notes.observe(game, ("a", "a", "start"))
        assert destination.read_bytes() == b"11\n1\n"
        # Reload the same file in both directions, view both records, and
        # preserve the complete two-line text. No pixel equality across
        # different code generations is required.
        for program in (first, second):
            notes.program = program
            first_picture = notes.observe(game, ("down", "down", "a"), backs=2)
            second_picture = notes.observe(game, ("up", "a"), backs=2)
            assert first_picture != second_picture
            assert destination.read_bytes() == b"11\n1\n"
        print("PASS", "previous -> current" if first == previous else "current -> previous")
print("PASS ordinary complete writes and cross-version reads; no interruption or recovery-safety claim")
