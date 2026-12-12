#!/usr/bin/env python3
"""Tests for the on-device library indexer and the runtime catalogue file."""

from __future__ import annotations

import importlib.util
import io
import json
import os
import pathlib
import struct
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[3]


def load(name: str, path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


INDEX = load("bird_library_index", ROOT / "bird-library-index.py")
CATALOG = INDEX.CATALOG

OLD = time.time() - 3600


def touch(path: pathlib.Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"")


def age_tree(root: pathlib.Path) -> None:
    """Make every folder's mtime old enough for the indexer to trust."""

    for directory, _subdirectories, _files in os.walk(root):
        os.utime(directory, (OLD, OLD))


def run_index(*args: str) -> str:
    output = io.StringIO()
    with redirect_stdout(output):
        assert INDEX.main(list(args)) == 0
    return output.getvalue()


class IndexerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.card = pathlib.Path(self.temporary.name) / "card"
        self.catalog = self.card / "Bird" / "state" / "library.catalog"

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def summary(self, output: str) -> dict[str, str]:
        line = output.strip().splitlines()[-1]
        return dict(part.split("=", 1) for part in line.split() if "=" in part)

    def test_matches_full_generator_scan(self) -> None:
        for name in (
            "ROMS/SNES/Zelda (USA).sfc",
            "ROMS/SNES/sub/Deep.smc",
            "ROMS/SNES/imgs/Zelda.png",
            "ROMS/SNES/.hidden.sfc",
            "ROMS/GBA/Pokémon.gba",
            "ROMS/Ports/Game.sh",
            "ROMS/Ports/Game/helper.sh",
            "MEDIA/LISTEN/Album/Song.mp3",
            "MEDIA/LISTEN/Loose.flac",
            "MEDIA/READ/Book.epub",
        ):
            touch(self.card / name)
        run_index("--no-normalize", str(self.card))
        systems = CATALOG.discover(self.card / "ROMS", None)
        media = CATALOG.discover_media(self.card / "MEDIA")
        self.assertEqual(self.catalog.read_bytes(), CATALOG.render_binary(systems, media))
        inventory = (self.card / "Bird/library/inventory.tsv").read_text()
        self.assertEqual(inventory, CATALOG.render_inventory(systems, media))
        self.assertNotIn("helper.sh", inventory)
        self.assertNotIn("Zelda.png", inventory)

    def test_optional_secondary_library(self) -> None:
        tf2 = load("secondary", ROOT / "kernel/rocknix/provision/secondary.py")
        other = self.card.parent/"secondary"
        touch(self.card/"ROMS/GB/Duplicate.gb")
        touch(other/"ROMS/GB/Duplicate.gb")
        touch(other/"ROMS/Ports/Do not import.sh")
        touch(other/"MEDIA/LISTEN/Album/song.mp3")
        self.assertRaises(ValueError, list, tf2.plan(CATALOG, other, self.card))
        tf2.mark(other)
        self.assertRaises(FileExistsError, tf2.mark, other)
        views = list(tf2.plan(CATALOG, other, self.card))
        self.assertEqual(len(views), 2)
        self.assertEqual(views[0][1].name, views[1][1].name)
        # Simulate the two visible read-only directory trees at the indexer.
        for source, dest, app in views:
            self.assertEqual(app.name, dest.name)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.symlink_to(source)
        run_index("--no-normalize", "--force", str(self.card))
        before = self.catalog.read_bytes()
        self.assertIn(views[0][1].name.encode(), before)
        self.assertIn(b"/storage/roms/GB/Duplicate.gb", before)
        self.assertNotIn(b"Do not import", before)
        state = self.card/"Bird/state"
        favorite = f"/storage/roms/GB/{views[0][1].name}/Duplicate.gb\n"
        (state/"favorites.txt").write_text(favorite)
        for _, dest, _ in views:
            dest.unlink()
        run_index("--no-normalize", "--force", str(self.card))
        self.assertNotIn(views[0][1].name.encode(), self.catalog.read_bytes())
        self.assertEqual((state/"favorites.txt").read_text(), favorite)
        self.assertTrue((other/"ROMS/GB/Duplicate.gb").exists())

    def test_unchanged_library_reuses_every_folder(self) -> None:
        touch(self.card / "ROMS/SNES/A.sfc")
        touch(self.card / "ROMS/SNES/deep/B.sfc")
        touch(self.card / "MEDIA/LISTEN/Album/Song.mp3")
        age_tree(self.card)
        first = self.summary(run_index(str(self.card)))
        before = self.catalog.stat().st_mtime_ns
        age_tree(self.card)
        with patch.object(INDEX, "build_model", side_effect=AssertionError("rebuilt model")), \
             patch.object(CATALOG, "render_binary", side_effect=AssertionError("rebuilt binary")), \
             patch.object(CATALOG, "write_atomic", side_effect=AssertionError("wrote cache")):
            second = self.summary(run_index(str(self.card)))
        for field in ("games", "systems", "media", "id"):
            self.assertEqual(second[field], first[field])
        self.assertEqual(second["catalog"], "unchanged")
        self.assertEqual(second["folders_listed"], "0")
        self.assertEqual(self.catalog.stat().st_mtime_ns, before)

    def test_deleted_root_invalidates_reuse_without_a_relist(self) -> None:
        game = self.card / "ROMS/GBA/A.gba"
        touch(game)
        touch(self.card / "ROMS/SNES/B.sfc")
        age_tree(self.card)
        run_index(str(self.card))
        game.unlink()
        game.parent.rmdir()
        result = self.summary(run_index(str(self.card)))
        self.assertEqual(result["folders_listed"], "0")
        self.assertEqual(result["games"], "1")
        self.assertEqual(result["catalog"], "written")

    def test_old_state_mismatched_catalogue_and_truncation(self) -> None:
        touch(self.card / "ROMS/SNES/A.sfc")
        age_tree(self.card)
        run_index(str(self.card))
        expected = self.catalog.read_bytes()
        state_path = self.card / "Bird/library/index-state.json"
        state = json.loads(state_path.read_bytes())
        del state["catalog_id"]
        state_path.write_text(json.dumps(state))
        inventory = self.card / "Bird/library/inventory.tsv"
        inventory.write_text("stale inventory")
        run_index(str(self.card))
        self.assertIn("ROMS/SNES/A.sfc", inventory.read_text())
        self.assertEqual(json.loads(state_path.read_bytes())["catalog_id"],
                         CATALOG.catalog_binary_id(expected).hex())
        for invalid in (CATALOG.render_binary([], []), expected[:128]):
            self.catalog.write_bytes(invalid)
            self.assertEqual(self.summary(run_index(str(self.card)))["catalog"], "written")
            self.assertEqual(self.catalog.read_bytes(), expected)
        inventory.unlink()
        run_index(str(self.card))
        self.assertIn("ROMS/SNES/A.sfc", inventory.read_text())
        self.catalog.write_bytes(expected[:-1] + bytes([expected[-1] ^ 1]))
        self.assertEqual(self.summary(run_index("--force", str(self.card)))["catalog"], "written")
        self.assertEqual(self.catalog.read_bytes(), expected)

    def test_added_and_removed_files_are_picked_up(self) -> None:
        touch(self.card / "ROMS/SNES/A.sfc")
        touch(self.card / "ROMS/GBA/C.gba")
        age_tree(self.card)
        run_index(str(self.card))
        touch(self.card / "ROMS/SNES/B.sfc")
        (self.card / "ROMS/GBA/C.gba").unlink()
        result = self.summary(run_index(str(self.card)))
        self.assertEqual(result["catalog"], "written")
        self.assertEqual(result["games"], "2")
        inventory = (self.card / "Bird/library/inventory.tsv").read_text()
        self.assertIn("ROMS/SNES/B.sfc", inventory)
        self.assertNotIn("C.gba", inventory)

    def test_racy_folder_is_listed_again(self) -> None:
        touch(self.card / "ROMS/SNES/A.sfc")
        run_index(str(self.card))  # folders were just modified: not trusted
        result = self.summary(run_index(str(self.card)))
        self.assertNotEqual(result["folders_listed"], "0")

    def test_other_layouts_are_converted(self) -> None:
        touch(self.card / "ROMS/sfc/Mario.smc")
        touch(self.card / "ROMS/megadrive/Sonic.md")
        touch(self.card / "ROMS/SNES/Zelda.sfc")
        touch(self.card / "ROMS/loose.gba")
        touch(self.card / "ROMS/mystery.zip")
        touch(self.card / "MEDIA/Music/Song.mp3")
        touch(self.card / "MEDIA/clip.mkv")
        run_index(str(self.card))
        self.assertTrue((self.card / "ROMS/SNES/Mario.smc").exists())
        self.assertTrue((self.card / "ROMS/MD/Sonic.md").exists())
        self.assertTrue((self.card / "ROMS/GBA/loose.gba").exists())
        self.assertTrue((self.card / "ROMS/mystery.zip").exists())
        self.assertTrue((self.card / "MEDIA/LISTEN/Song.mp3").exists())
        self.assertTrue((self.card / "MEDIA/WATCH/clip.mkv").exists())
        self.assertFalse((self.card / "ROMS/sfc").exists())
        moves = (self.card / "Bird/library/moves.tsv").read_text()
        self.assertIn("ROMS/megadrive\tROMS/MD", moves)
        report = (self.card / "Bird/library/report.txt").read_text()
        self.assertIn("ROMS/mystery.zip", report)
        inventory = (self.card / "Bird/library/inventory.tsv").read_text()
        self.assertIn("ROMS/SNES/Mario.smc", inventory)

    def test_conversion_never_overwrites(self) -> None:
        touch(self.card / "ROMS/SNES/Same.sfc")
        (self.card / "ROMS/sfc").mkdir(parents=True)
        (self.card / "ROMS/sfc/Same.sfc").write_bytes(b"other")
        run_index(str(self.card))
        self.assertEqual((self.card / "ROMS/SNES/Same.sfc").read_bytes(), b"")
        self.assertEqual((self.card / "ROMS/sfc/Same.sfc").read_bytes(), b"other")
        report = (self.card / "Bird/library/report.txt").read_text()
        self.assertIn("target exists", report)

    def test_keep_layout_and_dry_run_move_nothing(self) -> None:
        touch(self.card / "ROMS/megadrive/Sonic.md")
        run_index("--dry-run", str(self.card))
        self.assertTrue((self.card / "ROMS/megadrive/Sonic.md").exists())
        self.assertFalse(self.catalog.exists())
        touch(self.card / "Bird/library/keep-layout")
        run_index(str(self.card))
        self.assertTrue((self.card / "ROMS/megadrive/Sonic.md").exists())

    def test_empty_card_gets_folders_and_empty_catalogue(self) -> None:
        self.card.mkdir()
        run_index(str(self.card))
        self.assertTrue((self.card / "ROMS").is_dir())
        self.assertTrue((self.card / "MEDIA").is_dir())
        data = self.catalog.read_bytes()
        counts = struct.unpack_from("<IIII", data, 20)
        self.assertEqual(counts, (0, 0, 0, 0))

    def test_header_output_compiles_the_same_identity(self) -> None:
        touch(self.card / "ROMS/SNES/A.sfc")
        age_tree(self.card)
        run_index(str(self.card))
        header = pathlib.Path(self.temporary.name) / "catalog.h"
        run_index("--header-output", str(header), str(self.card))
        content_id = CATALOG.catalog_binary_id(self.catalog.read_bytes())
        text = header.read_text()
        self.assertIn(
            f"CATALOG_CONTENT_ID_A 0x{int.from_bytes(content_id[:8], 'little'):016x}UL",
            text,
        )


class BinaryFormatTests(unittest.TestCase):
    def test_header_layout(self) -> None:
        system = CATALOG.SYSTEMS[0]
        data = CATALOG.render_binary(
            [(system, [("A", f"/storage/roms/{system.directory}/a.a26", "a")])], []
        )
        self.assertEqual(data[:8], b"BIRDCAT\0")
        version, header_bytes, file_bytes = struct.unpack_from("<III", data, 8)
        self.assertEqual((version, header_bytes, file_bytes), (1, 128, len(data)))
        # Identity is SHA-256 of the file with the identity field zeroed.
        zeroed = bytearray(data)
        zeroed[64:80] = bytes(16)
        import hashlib

        self.assertEqual(hashlib.sha256(bytes(zeroed)).digest()[:16], data[64:80])

    def test_committed_header_matches_inventory(self) -> None:
        systems, media = CATALOG.load_inventory(ROOT / "launcher/library.inventory.tsv")
        self.assertEqual(
            CATALOG.render(systems, media),
            (ROOT / "launcher/catalog.generated.h").read_text(),
        )

    def test_empty_catalogue_header_compiles_shape(self) -> None:
        rendered = CATALOG.render([], [])
        self.assertIn("catalog_entry_name_offsets[1] = { 0U };", rendered)
        self.assertIn("#define CATALOG_ENTRY_COUNT 0U", rendered)


if __name__ == "__main__":
    unittest.main()
