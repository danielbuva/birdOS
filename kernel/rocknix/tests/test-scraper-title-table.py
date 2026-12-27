#!/usr/bin/env python3
"""Offline name matcher against an independent table of invented game titles."""
import importlib.util
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
APP = ROOT / "apps/scraper"
COLLECTION = "Nintendo - Super Nintendo Entertainment System"
NAMES = (
    "Copper Kite (USA)", "Copper Kite (Japan)", "Copper Kite (Europe)",
    "Copper Kite (USA) (Rev 1)", "Copper Kite (USA) (Rev 2)",
    "Glass Orchard (USA) (Disc 1)", "Glass Orchard (USA) (Disc 2)",
    "Moon Loom II (USA)", "Moon Loom III (USA)",
    "Amber Ferry ~ Kohaku no Watashi (Japan)",
    "Café Voyage (Europe)", "Río de Papel (Europe)",
    "青い庭 (Japan)", "별빛 항구 (Korea)", "Лесная тропа (Europe)",
    "River and Reed, The (USA)", "Paint-Box (USA)", "Clockwork Bros (USA)",
    "Tide Runner (USA)", "Tide Runner (USA) (Beta)",
    "Tide Runner (USA) (Hack)", "Doctor Finch (USA)",
    "Pocket Meadow - Spring (USA)", "Pocket Meadow - Autumn (USA)",
)
# User-facing desired choices, not output inferred from the matcher.
# None means no unambiguous corresponding title exists in this collection.
CASES = (
    ("Copper Kite (USA)", "Copper Kite (USA)"),
    ("Copper Kite (Japan)", "Copper Kite (Japan)"),
    ("Copper Kite (Europe)", "Copper Kite (Europe)"),
    ("Copper Kite (U)", "Copper Kite (USA)"),
    ("Copper Kite (J)", "Copper Kite (Japan)"),
    ("Copper Kite (France)", "Copper Kite (Europe)"),
    ("Copper Kite (USA) (Rev 1)", "Copper Kite (USA) (Rev 1)"),
    ("Copper Kite (USA) (Rev 2)", "Copper Kite (USA) (Rev 2)"),
    ("Glass Orchard (USA) (Disc 1)", "Glass Orchard (USA) (Disc 1)"),
    ("Glass Orchard (USA) (Disc 2)", "Glass Orchard (USA) (Disc 2)"),
    ("Glass Orchard (USA) (CD 2)", "Glass Orchard (USA) (Disc 2)"),
    ("Moon Loom 2 (USA)", "Moon Loom II (USA)"),
    ("Moon Loom 3 (USA)", "Moon Loom III (USA)"),
    ("Kohaku no Watashi (Japan)", "Amber Ferry ~ Kohaku no Watashi (Japan)"),
    ("Kohaku no Watashi (Japan) [T-En]", "Amber Ferry ~ Kohaku no Watashi (Japan)"),
    ("Cafe Voyage (Europe)", "Café Voyage (Europe)"),
    ("Cafe\u0301 Voyage (Europe)", "Café Voyage (Europe)"),
    ("Rio de Papel (Europe)", "Río de Papel (Europe)"),
    ("青い庭 (Japan)", "青い庭 (Japan)"),
    ("별빛 항구 (Korea)", "별빛 항구 (Korea)"),
    ("Лесная тропа (Europe)", "Лесная тропа (Europe)"),
    ("The River & Reed (USA)", "River and Reed, The (USA)"),
    ("PaintBox (USA)", "Paint-Box (USA)"),
    ("Clockwork Brothers (USA)", "Clockwork Bros (USA)"),
    ("Dr. Finch (USA)", "Doctor Finch (USA)"),
    ("0123 - Doctor Finch (USA)", "Doctor Finch (USA)"),
    ("Tide Runner (USA) (Beta)", "Tide Runner (USA) (Beta)"),
    ("Tide Runner (USA) (Hack)", "Tide Runner (USA) (Hack)"),
    ("Tide Runner (USA)", "Tide Runner (USA)"),
    ("Pocket Meadow Spring", "Pocket Meadow - Spring (USA)"),
    ("Pocket Meadow Autumn", "Pocket Meadow - Autumn (USA)"),
    ("Pocket Meadow", None),
    ("Moon Loom 4 (USA)", None),
    ("Velvet Comet (Japan)", None),
)


class MatchTable(unittest.TestCase):
    def test_name_table(self):
        spec = importlib.util.spec_from_file_location("local_picture_index", APP / "picture-index.py")
        index = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(index)
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            tool = index.Tool(work)
            database = work / "empty-database"
            database.mkdir()
            file = work / "index.bin"
            sets = {COLLECTION: {name: ("B", name) for name in NAMES}}
            file.write_bytes(index.build(sets, {COLLECTION: b"0" * 40}, database, tool))
            rows = tool.run([query for query, _ in CASES], "match", file, "SNES")
        correct = misses = wrong = 0
        for (query, expected), row in zip(CASES, rows):
            fields = row.split("\t")
            actual = None if row == "-" else fields[3]
            if actual == expected:
                correct += 1
            elif actual is None:
                misses += 1
            else:
                wrong += 1
            print(f"{query}\t{expected}\t{actual}")
        print(f"{correct}/{len(CASES)} correct; {misses} misses; {wrong} wrong matches")
        self.assertEqual(correct, len(CASES))


if __name__ == "__main__":
    if not shutil.which("cc"):
        print("SKIP: the name matcher needs a host C compiler")
        sys.exit(77)
    unittest.main()
