#!/usr/bin/env python3
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from adapters import classifier
from core import backup, inventory, restore, verify_backup
from favorites import _existing_path, import_favorites


def tree(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


def xml(*rows):
    """Ordinary authored ES metadata fixture with true/false entries."""
    from xml.etree.ElementTree import Element, SubElement, tostring
    document = Element("gameList")
    for path, favorite in rows:
        game = SubElement(document, "game")
        SubElement(game, "path").text = path
        SubElement(game, "favorite").text = favorite
    return tostring(document, encoding="utf-8", xml_declaration=True)


class FavoriteMigration(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root/"source"
        self.source.mkdir()
        self.archive = self.root/"backup"
        self.target = self.root/"target"
        self.target.mkdir()
        (self.target/"Bird/state").mkdir(parents=True)
        self.put(self.target, "Bird/layout", b"bird-layout-v1-A\n")
        self.put(self.source, "system/knulli.conf", b"gb.core=gambatte\n")

    def put(self, root, path, content):
        file = root/path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(content)
        return file

    def prepare(self):
        manifest = inventory(self.source, classifier("knulli"), firmware="knulli")
        backup(self.source, self.archive, manifest)
        restore(self.archive, self.target)
        return manifest

    def test_private_backup_preview_apply_retry(self):
        self.put(self.source, "roms/gb/sub/雪 & é.gb", b"first game")
        self.put(self.source, "roms/gb/Second.gb", b"second game")
        self.put(self.source, "roms/gba/Third.gba", b"third game")
        self.put(self.source, "roms/gb/gamelist.xml", xml(("./sub/雪 & é.gb", "true"),
                                                        ("./Second.gb", "false"),
                                                        ("./NotFound.gb", "true")))
        self.put(self.source, "system/configs/emulationstation/gamelists/gba/gamelist.xml",
                 xml(("./Third.gba", "true")))
        coll = "system/configs/emulationstation/collections/custom-Picks.cfg"
        self.put(self.source, coll, b"./roms/gb/Second.gb\n")
        manifest = self.prepare()
        source_before, archive_before, target_before = tree(self.source), tree(self.archive), tree(self.target)
        self.source.rename(self.root/"original-store-not-available")
        result = import_favorites(self.archive, self.target)
        self.assertEqual(result["status"], "planned")
        self.assertEqual(result["proposed_entries"],
                         ["/storage/roms/GB/sub/雪 & é.gb", "/storage/roms/GBA/Third.gba"])
        self.assertIn("roms/gb/NotFound.gb", {row["path"] for row in result["retained"]})
        self.assertEqual(result["collections_retained"][0]["path"], coll)
        self.assertTrue(result["review_pending"])
        self.assertEqual(tree(self.target), target_before)
        result = import_favorites(self.archive, self.target, apply=True)
        self.assertEqual(result["status"], "restored")
        favorites = self.target/"Bird/state/favorites.txt"
        self.assertEqual(favorites.read_text(), "/storage/roms/GB/sub/雪 & é.gb\n/storage/roms/GBA/Third.gba\n")
        self.assertEqual(import_favorites(self.archive, self.target, apply=True)["status"], "unchanged")
        self.assertEqual(tree(self.archive), archive_before)
        self.assertEqual(verify_backup(self.archive), manifest)
        self.assertEqual(tree(self.root/"original-store-not-available"), source_before)

    def test_different_existing_favorites_are_never_modified(self):
        self.put(self.source, "roms/gb/Test.gb", b"game")
        self.put(self.source, "roms/gb/gamelist.xml", xml(("./Test.gb", "true")))
        self.prepare()
        existing = self.put(self.target, "Bird/state/favorites.txt", b"/storage/roms/GB/Existing.gb\n")
        for apply in (False, True):
            result = import_favorites(self.archive, self.target, apply=apply)
            self.assertEqual(result["status"], "conflict")
            self.assertEqual(result["proposed_entries"], ["/storage/roms/GB/Test.gb"])
            self.assertTrue(result["review_pending"])
            self.assertEqual(existing.read_bytes(), b"/storage/roms/GB/Existing.gb\n")

    def test_target_rom_byte_identity_and_game_catalog_required(self):
        self.put(self.source, "roms/gb/Changed.gb", b"original")
        self.put(self.source, "roms/gb/Removed.gb", b"original")
        self.put(self.source, "roms/gb/notes.txt", b"sidecar")
        self.put(self.source, "roms/gb/gamelist.xml",
                 xml(("./Changed.gb", "true"), ("./Removed.gb", "true"),
                     ("./notes.txt", "true"), ("/userdata/roms/gb/Removed.gb", "true")))
        self.prepare()
        (self.target/"ROMS/GB/Changed.gb").write_bytes(b"different")
        (self.target/"ROMS/GB/Removed.gb").unlink()
        result = import_favorites(self.archive, self.target, apply=True)
        self.assertEqual(result["status"], "nothing-to-import")
        self.assertEqual(result["proposed_entries"], [])
        self.assertEqual(len(result["retained"]), 3)
        self.assertFalse((self.target/"Bird/state/favorites.txt").exists())

    def test_multiple_gamelists_disagreement_held(self):
        self.put(self.source, "roms/gb/Agree.gb", b"first")
        self.put(self.source, "roms/gb/Disagree.gb", b"second")
        self.put(self.source, "roms/gb/gamelist.xml",
                 xml(("./Agree.gb", "true"), ("./Disagree.gb", "true")))
        self.put(self.source, "system/configs/emulationstation/gamelists/gb/gamelist.xml",
                 xml(("./Agree.gb", "true"), ("./Disagree.gb", "false")))
        self.prepare()
        result = import_favorites(self.archive, self.target, apply=True)
        self.assertEqual(result["proposed_entries"], ["/storage/roms/GB/Agree.gb"])
        self.assertIn("roms/gb/Disagree.gb", {row["path"] for row in result["retained"]})

    def test_documented_card_absolute_favorite_path(self):
        self.put(self.source, "roms/gb/Test.gb", b"ordinary game")
        self.put(self.source, "roms/gb/gamelist.xml",
                 xml(("/userdata/roms/gb/Test.gb", "true")))
        self.prepare()
        result = import_favorites(self.archive, self.target)
        self.assertEqual(result["proposed_entries"], ["/storage/roms/GB/Test.gb"])

    def test_exact_source_name_no_stem_guess(self):
        self.put(self.source, "roms/gb/One/Test.gb", b"one")
        self.put(self.source, "roms/gb/Two/Test.gb", b"two")
        self.put(self.source, "roms/gb/gamelist.xml", xml(("./Test.gb", "true"), ("./Two/Test.gb", "true")))
        self.prepare()
        result = import_favorites(self.archive, self.target)
        self.assertEqual(result["proposed_entries"], ["/storage/roms/GB/Two/Test.gb"])
        self.assertEqual(result["retained"][0]["path"], "roms/gb/Test.gb")

    def test_decomposed_name_needs_actual_canonical_target(self):
        source_name = "e\u0301.gb"
        canonical = "ROMS/GB/é.gb"
        self.put(self.source, "roms/gb/"+source_name, b"one")
        self.put(self.source, "roms/gb/gamelist.xml", xml(("./"+source_name, "true")))
        self.prepare()

        def check_missing():
            result = import_favorites(self.archive, self.target)
            self.assertEqual(result["proposed_entries"], [])
            self.assertIn("canonical catalog path is absent", result["retained"][0]["reason"])

        # Some file systems open the same file under both spellings.
        self.assertEqual((self.target/"ROMS/GB"/source_name).read_bytes(), b"one")
        if not (self.target/canonical).is_file():
            check_missing()
            self.put(self.target, canonical, b"one")
        result = import_favorites(self.archive, self.target)
        self.assertEqual(result["proposed_entries"], ["/storage/roms/GB/é.gb"])
        self.assertEqual(result["retained"], [])

        # Give every host a target where only the decomposed spelling opens.
        def exact_name(root, relative):
            if relative == canonical:
                return self.root/"missing"/relative
            return _existing_path(root, relative)

        with patch("favorites._existing_path", exact_name):
            check_missing()


if __name__ == "__main__":
    unittest.main()
