#!/usr/bin/env python3
"""BB4: ordinary valid empty inputs and unsupported suffix, offline only."""
import csv
from pathlib import Path
import shutil
import sys
import tempfile
import zipfile

FIXTURES = Path(__file__).resolve().parent / "conformance/benign-input"
sys.path.insert(0, str(FIXTURES))
from adapter import build, catalogue, empty_readers

with tempfile.TemporaryDirectory(prefix="bird-benign-boundaries-") as temp:
    work = Path(temp)
    before = {p.name: p.read_bytes() for p in FIXTURES.iterdir() if p.is_file()}
    build(work)
    radio, tv = empty_readers(work, FIXTURES)
    assert radio == (0, ""), radio
    assert tv == (1, ""), tv

    card = work / "card"
    roms = card / "ROMS" / "SNES"
    roms.mkdir(parents=True)
    name = "Original Café Route.sfc"
    content = roms / name
    content.write_text("Fictional address-only placeholder; never executed.\n")
    sidecar = roms / "Original Route.txt"
    shutil.copyfile(FIXTURES / "sidecar.txt", sidecar)
    lists = card / "Bird/state"
    lists.mkdir(parents=True)
    favorites = lists / "favorites.txt"
    favorites.write_text("/storage/roms/SNES/" + name + "\n/storage/roms/SNES/Original Route.txt\n")
    originals = {p: p.read_bytes() for p in (content, sidecar, favorites)}
    with catalogue(card).open(newline="", encoding="utf-8") as inventory:
        rows = list(csv.DictReader(inventory, delimiter="\t"))
    assert [row["relative_path"] for row in rows] == ["ROMS/SNES/" + name], rows
    assert all(p.read_bytes() == b for p, b in originals.items())
    assert all((FIXTURES / name).read_bytes() == data for name, data in before.items())

    # Corpus-only valid archive shape; deliberately not handed to any
    # emulator, extractor or update path.
    with zipfile.ZipFile(work / "empty.zip", "w"):
        pass
    with zipfile.ZipFile(work / "empty.zip") as sample:
        assert sample.namelist() == []

print("PASS ordinary empty CSV/playlist handling, original recognized Unicode address, unsupported sidecar retained")
print("VALID FIXTURE ONLY: zero-member ZIP; no archive reader, security, failure injection or malformed-input claim")
