#!/usr/bin/env python3
"""Actual catalog and ordinary verified-backup recommendation tests."""
import copy
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest

from adapters import classifier
from core import MigrationError, backup, inventory
from selection import recommend_manifest, recommend_selection

REPO = Path(os.environ.get("BIRD_SELECTION_REPO", Path(__file__).resolve().parents[2])).resolve()
CATALOG = REPO / "site/catalog.json"


def record(category, logical=None, path=None, destination=True):
    prefix = {"game": "ROMS", "media": "MEDIA", "bios": "ROMS/bios"}.get(category)
    return {"category": category, "path": path or logical or "misc/record",
            "logical_path": logical, "destination": f"{prefix}/{logical}" if destination and logical and prefix else None}


def manifest(rows, firmware="knulli"):
    return {"files": rows, "firmware": firmware, "target_firmware": "birdos"}


class SelectionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog_bytes = CATALOG.read_bytes()
        cls.catalog = json.loads(cls.catalog_bytes)
        cls.digest = hashlib.sha256(cls.catalog_bytes).hexdigest()
        cls.choices = {c["id"]: c for c in cls.catalog["offer"]["choices"]}

    def preview(self, rows, firmware="knulli", catalog=None):
        return recommend_manifest(manifest(rows, firmware), catalog or self.catalog, self.digest)

    def test_actual_catalog_shared_parts_and_base(self):
        result = self.preview([record("game", "CPS1/one.zip"), record("game", "CPS2/two.zip"),
                               record("game", "GBA/demo.gba"), record("media", "READ/book.epub"),
                               record("media", "LISTEN/song.flac"), record("media", "WATCH/movie.mp4")])
        self.assertEqual(result["catalog_sha256"], self.digest)
        self.assertFalse(result["download_available"])
        self.assertEqual(result["offer"]["download_status"], "not_offered")
        self.assertEqual(result["card_part_choices"], ["arcade", "books", "core-mgba", "movies", "music"])
        self.assertEqual([p["part"] for p in result["card_parts"]], ["arcade", "core-mgba", "koreader", "mpv"])
        self.assertEqual(result["card_parts_bytes"], sum(self.choices[c]["bytes"] for c in ("arcade", "books", "core-mgba", "music")))
        self.assertEqual(result["source_option_selections"], ["movies", "music", "sys-cps1", "sys-cps2", "sys-gba"])
        observed = {o["logical_system"]: o for o in result["observed"]}
        self.assertEqual(observed["GBA"]["card"]["kind"], "optional")
        self.assertEqual(observed["LISTEN"]["card"]["kind"], "optional")
        self.assertEqual(observed["WATCH"]["card"]["kind"], "optional")
        self.assertEqual(observed["READ"]["card"]["kind"], "optional")
        self.assertFalse(observed["READ"]["source"]["selectable"])
        arcade = next(c for c in result["card_part_candidates"] if c["choice"] == "arcade")
        self.assertEqual(arcade["required_by_observed_options"], ["sys-cps1", "sys-cps2"])
        self.assertNotIn("nds", result["card_part_choices"])
        self.assertFalse(result["source_offer_available"])
        self.assertIn("Do not deselect unobserved", result["notice"])

    def test_bios_exact_path_and_untried_distinct(self):
        result = self.preview([record("game", "DREAMCAST/demo.chd"), record("game", "LYNX/demo.lnx"),
                               record("game", "PS/demo.chd"), record("game", "UNLISTED/demo.zip"),
                               record("bios", "dc/dc_boot.bin"), record("bios", "dc/DC_FLASH.BIN"),
                               record("bios", "lynxboot.img", destination=False)])
        observed = {o["logical_system"]: o for o in result["observed"]}
        dreamcast = observed["DREAMCAST"]
        self.assertEqual(dreamcast["bios_missing_from_backup"], ["dc/dc_flash.bin"])
        self.assertEqual(dreamcast["bios_case_variants"], {"dc/dc_flash.bin": ["dc/DC_FLASH.BIN"]})
        lynx = observed["LYNX"]
        self.assertEqual(lynx["status"], "untested")
        self.assertFalse(lynx["tried"])
        self.assertEqual(lynx["bios_missing_from_backup"], [])
        self.assertEqual(lynx["bios_retained_only"], ["lynxboot.img"])
        self.assertEqual(observed["PS"]["status"], "untested")
        self.assertTrue(observed["PS"]["tried"])
        self.assertEqual(observed["UNLISTED"]["card"]["kind"], "unsupported")
        self.assertEqual(observed["UNLISTED"]["status"], "unsupported")

    def test_save_import_candidate_hidden_and_only_battery_layouts(self):
        rows = [record("save", path="saves/snes/game.srm", destination=False),
                record("save", path="saves/snes/standalone.dsv", destination=False),
                record("save_state", path="saves/snes/game.state1", destination=False)]
        result = self.preview(rows)
        save = result["save_import"]
        self.assertEqual(save["retained_save_files"], 2)
        self.assertEqual(save["candidate_battery_paths"], 1)
        self.assertTrue(save["source_layout_supported"])
        self.assertFalse(save["compatibility_proven"])
        self.assertEqual(result["card_part_choices"], [])
        self.assertEqual(result["card_part_candidates"][0]["choice"], "save-import")
        self.assertTrue(result["card_part_candidates"][0]["hidden"])
        self.assertFalse(result["card_part_candidates"][0]["proposed"])
        self.assertEqual(result["observed"][0]["card"]["kind"], "hidden_or_unavailable")
        unsupported = self.preview(rows, firmware="plorp")
        self.assertEqual(unsupported["save_import"]["candidate_battery_paths"], 0)
        self.assertEqual(unsupported["card_part_candidates"], [])
        self.assertEqual(self.preview([rows[-1]])["observed"], [])
        visible_catalog = copy.deepcopy(self.catalog)
        visible_catalog["offer"]["hidden"].remove("save-import")
        visible = self.preview(rows, catalog=visible_catalog)
        self.assertEqual(visible["card_part_choices"], ["save-import"])

    def test_required_choices_and_required_source_options_only(self):
        catalog = copy.deepcopy(self.catalog)
        next(o for o in catalog["options"] if o["id"] == "sys-cps1")["requires"] = ["sys-gba"]
        next(c for c in catalog["offer"]["choices"] if c["id"] == "arcade")["requires"] = ["books"]
        result = self.preview([record("game", "CPS1/one.zip")], catalog=catalog)
        self.assertEqual(result["card_part_choices"], ["arcade", "books", "core-mgba"])
        self.assertEqual(result["source_option_selections"], ["sys-cps1", "sys-gba"])
        self.assertEqual(len(result["observed"]), 1)
        catalog["offer"]["hidden"].append("books")
        blocked = self.preview([record("game", "CPS1/one.zip")], catalog=catalog)
        self.assertEqual(blocked["card_part_choices"], [])
        self.assertEqual(blocked["observed"][0]["card"]["hidden_choices"], ["books"])
        self.assertEqual(blocked["source_option_selections"], ["sys-cps1", "sys-gba"])
        catalog["offer"]["hidden"].append("sys-gba")
        hidden = self.preview([record("game", "CPS1/one.zip")], catalog=catalog)
        self.assertEqual(hidden["source_option_selections"], [])

    def test_legacy_mode_does_not_guess_card_parts(self):
        catalog = copy.deepcopy(self.catalog)
        catalog["offer"]["parts"]["zip"] = True
        catalog["offer"]["parts"]["source"] = True
        catalog["offer"]["download"] = {"release": "fixture", "sha256": "fixture"}
        result = self.preview([record("game", "CPS1/demo.zip")], catalog=catalog)
        self.assertEqual(result["offer"]["mode"], "legacy_zip")
        self.assertEqual(result["card_part_choices"], [])
        self.assertEqual(result["card_part_candidates"], [])
        self.assertEqual(result["observed"][0]["card"]["kind"], "legacy_zip")
        self.assertEqual(result["source_option_selections"], ["sys-cps1"])
        self.assertTrue(result["source_offer_available"])
        self.assertTrue(result["download_available"])
        self.assertEqual(result["offer"]["download_status"], "catalog_declared_unverified")

    def test_unknown_or_unmapped_stays_review_only(self):
        result = self.preview([record("unknown", path="roms/gba/game.gba"), record("game", path="unmapped", destination=False)], firmware="unknown")
        self.assertEqual(result["source_firmware"], "unknown")
        self.assertEqual(result["unmapped_files"], {"game": 1})
        self.assertEqual(result["source_option_selections"], [])
        self.assertEqual(result["card_part_choices"], [])

    def test_actual_verified_backup_is_read_only(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            src, bk = root / "source", root / "backup"
            files = {"system/knulli.conf": b"# fixture\n", "roms/cps1/one.zip": b"one",
                     "roms/cps2/two.zip": b"two", "roms/gba/demo.gba": b"game",
                     "saves/snes/game.srm": b"ordinary save fixture"}
            for relative, content in files.items():
                p = src / relative
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(content)
            saved = inventory(src, classifier("knulli"), firmware="knulli")
            backup(src, bk, saved)
            def digests(tree):
                return {str(p.relative_to(tree)): hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in tree.rglob("*") if p.is_file()}
            before = digests(bk)
            result = recommend_selection(bk, CATALOG)
            self.assertEqual(result["catalog_sha256"], self.digest)
            self.assertEqual(result["card_part_choices"], ["arcade", "core-mgba"])
            self.assertEqual(result["source_option_selections"], ["sys-cps1", "sys-cps2", "sys-gba"])
            self.assertEqual(result["save_import"]["candidate_battery_paths"], 1)
            self.assertEqual(digests(bk), before)
            self.assertEqual(CATALOG.read_bytes(), self.catalog_bytes)
            self.assertEqual({str(p.relative_to(src)): p.read_bytes() for p in src.rglob("*") if p.is_file()}, files)
            # A changed ordinary object is not a verified backup; no preview.
            obj = next((bk / "objects").iterdir())
            obj.write_bytes(b"changed")
            with self.assertRaises(MigrationError):
                recommend_selection(bk, CATALOG)


if __name__ == "__main__":
    unittest.main()
