#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the host fetcher and real label builder with a temporary card, offline."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "firmware"))
import cart_labels  # noqa: E402
import cart_theme  # noqa: E402

FAKE = """
import argparse
import os
from pathlib import Path
import shutil

assert __name__ == "__main__"
prefix = "test"
SYSTEMS = {"NES": prefix + "1", "GBA": None, "PS1": None}
ap = argparse.ArgumentParser()
ap.add_argument("--card", type=Path, required=True)
ap.add_argument("--only")
ap.add_argument("--limit", type=int)
ap.add_argument("--by-name", action="store_true")
ap.add_argument("--dry-run", action="store_true")
args = ap.parse_args()
assert os.environ.get("SS_DEVID") == "fixture-id"
print(args.only, args.limit, args.by_name, args.dry_run)
games = args.card / "Games"
assert {p.name for p in games.iterdir()} == set(SYSTEMS)
for rom in games.rglob("*"):
    assert not rom.name.startswith(".")
    if rom.is_dir():
        continue
    assert rom.is_symlink() and rom.read_bytes() == b"fixture"
    system = rom.parent.name
    dest = args.card / "Labels" / system / (rom.stem + ".png")
    dest.parent.mkdir(parents=True, exist_ok=True)
    # Even on dry runs, to check that the wrapper independently prevents writes.
    shutil.copyfile(Path(__file__).with_name("sample.png"), dest)
    if system == "PS1":
        (dest.parent / "disc").mkdir(exist_ok=True)
        shutil.copyfile(dest, dest.parent / "disc/x.png")
(args.card / "Labels/cart_shell.txt").write_text("fixture")
if args.only == "fail":
    raise SystemExit(9)
"""


class FetchCartLabels(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.scratch = root / "scratch"
        self.scratch.mkdir()
        self.upstream = root / "upstream"
        self.script = self.upstream / "tools/fetch-labels.py"
        self.script.parent.mkdir(parents=True)
        self.script.write_text(FAKE)
        self.sample = self.script.with_name("sample.png")
        cart_theme.write_png(self.sample, 1, 1, b"\x12\x34\x56\x00")
        self.data = root / "BIRD-DATA"
        self.bird = self.data / "Bird"
        self.labels = self.bird / "labels"
        self.pack = self.bird / "themes/cart.birdtheme"
        self.output = self.pack.with_suffix(".birdlabels")
        self.inventory = self.bird / "library/inventory.tsv"
        self.games = ["FC/First game.nes", "GBA/Second.gba", "PS/Third.chd", "UNKNOWN/Fourth.bin"]
        for name in [*self.games, "FC/._First game.nes", "GBA/.hidden.gba"]:
            rom = self.data / "ROMS" / name
            rom.parent.mkdir(parents=True, exist_ok=True)
            rom.write_bytes(b"fixture")

    def fetch(self, *flags, data=None, success=True):
        result = subprocess.run(
            [sys.executable, ROOT / "tools/fetch-cart-labels.py", "--upstream", self.upstream,
             "--data", data or self.data, *flags], text=True, capture_output=True,
            env=dict(os.environ, TMPDIR=str(self.scratch), SS_DEVID="fixture-id"))
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        self.assertNotIn("fixture-id", result.stdout + result.stderr)
        self.assertEqual(list(self.scratch.iterdir()), [])
        return result.stdout + result.stderr

    def test_fetch_and_build(self):
        self.pack.parent.mkdir(parents=True)
        self.pack.write_bytes(cart_theme.build("cart-bird", "gb")[0])
        self.inventory.parent.mkdir(parents=True)
        self.inventory.write_text("section\trelative_path\n" + "".join(
            f"PLAY\tROMS/{game}\n" for game in self.games))
        log = self.fetch("--only", "NES", "--by-name", "--limit", "2", "--dry-run")
        self.assertIn("NES 2 True True", log)
        self.assertFalse(self.labels.exists())
        self.assertFalse(self.output.exists())

        existing = self.labels / "FC/First game.png"
        existing.parent.mkdir(parents=True)
        cart_theme.write_png(existing, 1, 1, bytes(4))
        before = existing.read_bytes()
        self.assertIn("2 copied, 1 skipped", self.fetch("--no-build"))
        self.assertFalse(self.output.exists())
        self.assertEqual(existing.read_bytes(), before)
        self.assertIn("3 copied, 0 skipped", self.fetch("--force"))
        self.assertFalse((self.labels / "PS/disc").exists())
        self.assertFalse((self.labels / "cart_shell.txt").exists())
        expected = {"FC/First game.png", "GBA/Second.png", "PS/Third.png"}
        self.assertEqual({str(p.relative_to(self.labels)) for p in self.labels.rglob("*") if p.is_file()},
                         expected)
        for name in expected:
            self.assertEqual((self.labels / name).read_bytes(), self.sample.read_bytes())
        labels = cart_labels.Labels(self.output.read_bytes())
        self.assertEqual({key[0] for key in labels.entries},
                         {cart_labels.fnv1a(game.encode()) for game in self.games[:3]})

    def test_missing_inputs(self):
        self.assertIn("Deploy a cart theme", self.fetch())
        self.assertTrue((self.labels / "GBA/Second.png").is_file())
        self.pack.parent.mkdir(parents=True)
        self.pack.touch()
        self.assertIn("Let the library index run", self.fetch())
        self.assertFalse(self.output.exists())

    def test_refuse_wrong_volume_and_escaping_symlink(self):
        boot = self.data.parent / "BIRD"
        (boot / "Bird").mkdir(parents=True)
        self.assertIn("BIRD-DATA", self.fetch(data=boot, success=False))
        self.assertIn("BIRD-DATA", self.fetch(data=self.data.parent, success=False))
        self.bird.symlink_to(boot / "Bird")
        self.assertIn("outside BIRD-DATA", self.fetch(success=False))
        self.assertEqual(list((boot / "Bird").iterdir()), [])

    def test_failure_before_copy(self):
        self.assertIn("exit status 9", self.fetch("--only", "fail", success=False))
        self.script.write_text("SYSTEMS = dict()\nraise RuntimeError('should never run')\n")
        self.assertIn("expected a SYSTEMS dictionary", self.fetch(success=False))
        self.assertFalse(self.bird.exists())


if __name__ == "__main__":
    unittest.main()
