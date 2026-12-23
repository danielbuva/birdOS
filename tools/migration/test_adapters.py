#!/usr/bin/env python3
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from adapters import classifier, detect

CLI = Path(__file__).with_name("migrate.py")


class Adapters(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.backup = self.root / "backup"
        self.target = self.root / "target"
        self.target.mkdir()
        self.write(self.target, "Bird/layout", b"bird-layout-v1-A\n")

    def write(self, root, path, data):
        file = root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)

    def run_cli(self, *args, success=True):
        proc = subprocess.run([sys.executable, "-B", CLI, *map(str, args)],
                              capture_output=True, text=True)
        if success:
            self.assertEqual(proc.returncode, 0, proc.stderr)
            return json.loads(proc.stdout)
        self.assertNotEqual(proc.returncode, 0)
        return proc

    def test_knulli_detect_and_safe_copy(self):
        paths = {
            "system/knulli.conf": b"settings=original",
            "roms/sfc/My Game.sfc": b"game bytes",
            "roms/sfc/My Game.cue": b"sidecar bytes",
            "roms/sfc/images/My Game.png": b"art",
            "roms/sfc/gamelist.xml": b"catalog",
            "bios/BIOS.bin": b"bios bytes",
            "saves/sfc/My Game.srm": b"save bytes",
            "saves/sfc/My Game.state.auto": b"state bytes",
            "screenshots/game.png": b"capture bytes",
            "roms/ports/run.sh": b"not installed",
            "unknown/personal-notes.txt": b"notes",
        }
        for name, data in paths.items():
            self.write(self.source, name, data)
        self.assertEqual(detect(self.source)["firmware"], "knulli")
        planned = self.run_cli("plan", self.source)
        self.assertEqual(planned["summary"]["files"], len(paths))
        self.assertEqual(planned["summary"]["automatic"], 4)
        observed = self.run_cli("backup", self.source, self.backup)
        self.assertTrue(observed["verified"])
        manifest = json.loads((self.backup / "manifest.json").read_text())
        for row in manifest["files"]:
            self.assertEqual((self.backup / "objects" / row["sha256"]).read_bytes(),
                             paths[row["path"]])
        self.assertTrue(self.run_cli("verify", self.backup)["verified"])
        self.write(self.target, "ROMS/SNES/My Game.sfc", b"existing different save")
        restored = self.run_cli("restore", self.backup, self.target)
        statuses = {row["path"]: row["status"] for row in restored["files"]}
        self.assertEqual(statuses["roms/sfc/My Game.sfc"], "conflict")
        self.assertEqual(statuses["saves/sfc/My Game.srm"], "retained")
        self.assertEqual(statuses["roms/sfc/images/My Game.png"], "retained")
        self.assertEqual((self.target / "ROMS/SNES/My Game.sfc").read_bytes(),
                         b"existing different save")
        self.assertEqual((self.target / "ROMS/SNES/My Game.cue").read_bytes(), b"sidecar bytes")
        self.assertEqual((self.target / "ROMS/bios/BIOS.bin").read_bytes(), b"bios bytes")
        self.assertEqual((self.target / "ROMS/screenshots/game.png").read_bytes(), b"capture bytes")
        self.assertFalse((self.target / "Saves").exists())
        for name, data in paths.items():
            self.assertEqual((self.source / name).read_bytes(), data)
        self.assertTrue(self.run_cli("restore", self.backup, self.target)["files"])

    def test_muos_generations_and_conflicting_markers(self):
        (self.source / "MUOS/pickles").mkdir(parents=True)
        (self.source / "MUOS/wasabi").mkdir()
        self.assertEqual(detect(self.source)["firmware"], "muos")
        self.assertEqual(classifier("muos")("MUOS/bios/gb.bin").destination, "ROMS/bios/gb.bin")
        self.assertEqual(classifier("muos")("MUOS/pickles/game.state").category, "save_state")
        self.assertEqual(classifier("muos")("MUOS/wasabi/settings.cfg").destination, None)
        (self.source / "MUOS/save/file").mkdir(parents=True)
        self.assertEqual(detect(self.source)["firmware"], "muos")
        self.write(self.source, "system/knulli.conf", b"settings")
        self.assertEqual(detect(self.source)["firmware"], "unknown")
        self.run_cli("backup", self.source, self.backup, "--from", "muos", success=False)

    def test_ambiguous_rocknix_requires_explicit_source(self):
        self.write(self.source, ".config/retroarch/retroarch.cfg", b"custom")
        self.write(self.source, ".config/emulationstation/es_settings.cfg", b"settings")
        self.write(self.source, "roms/gb/Test.gb", b"game")
        self.write(self.source, "roms/gb/Test.srm", b"battery")
        record = self.run_cli("detect", self.source)
        self.assertEqual(record["firmware"], "unknown")
        self.assertTrue(record["hints"])
        self.assertEqual(self.run_cli("plan", self.source)["summary"]["automatic"], 0)
        plan = self.run_cli("plan", self.source, "--from", "rocknix")
        paths = {row["path"]: row for row in plan["manifest"]["files"]}
        self.assertEqual(paths["roms/gb/Test.gb"]["destination"], "ROMS/GB/Test.gb")
        self.assertIsNone(paths["roms/gb/Test.srm"]["destination"])

    def test_paperplane_menu_explicit_data_layout(self):
        self.write(self.source, "PaperPlane/settings.txt", b"original")
        self.write(self.source, "Roms/GBA/Game.gba", b"game")
        self.write(self.source, "Roms/GBA/boxart/Game.png", b"art")
        self.write(self.source, "Bios/PS/bios.bin", b"bios")
        self.write(self.source, "Saves/GBA/Game.sav", b"progress")
        self.assertEqual(detect(self.source)["firmware"], "paperplane")
        records = {r["path"]:r for r in self.run_cli("plan", self.source)["manifest"]["files"]}
        self.assertEqual(records["Roms/GBA/Game.gba"]["destination"], "ROMS/GBA/Game.gba")
        self.assertIsNone(records["Roms/GBA/boxart/Game.png"]["destination"])
        self.assertEqual(records["Bios/PS/bios.bin"]["destination"], "ROMS/bios/PS/bios.bin")
        self.assertIsNone(records["Saves/GBA/Game.sav"]["destination"])

    def test_minui_family_tag_and_collection(self):
        self.write(self.source, ".system/rg35xxplus/paks/MinUI.pak/launch.sh", b"marker")
        (self.source / ".userdata/rg35xxplus").mkdir(parents=True)
        self.write(self.source, "Roms/Custom display name (GB)/Game.gb", b"game")
        self.write(self.source, "Collections/Best.txt", b"/Roms/Custom display name (GB)/Game.gb")
        self.assertEqual(detect(self.source)["firmware"], "minui")
        plan = self.run_cli("plan", self.source)["manifest"]["files"]
        records = {r["path"]:r for r in plan}
        self.assertEqual(records["Roms/Custom display name (GB)/Game.gb"]["destination"], "ROMS/GB/Game.gb")
        self.assertEqual(records["Collections/Best.txt"]["category"], "favorite_collection")
        self.assertIsNone(records["Collections/Best.txt"]["destination"])

    def test_nextui_hint_only(self):
        self.write(self.source, ".system/h700/paks/MinUI.pak/launch.sh", b"marker")
        (self.source / ".userdata/h700").mkdir(parents=True)
        self.write(self.source, "Roms/Game Boy (GB)/Game.gb", b"game")
        self.assertEqual(detect(self.source)["firmware"], "unknown")
        self.assertTrue(detect(self.source)["hints"])
        explicit = self.run_cli("plan", self.source, "--from", "nextui")
        self.assertEqual(explicit["summary"]["automatic"], 1)

    def test_plorp_baseos_media_preserve(self):
        (self.source / "plorpOS").mkdir()
        (self.source / "Saves").mkdir()
        self.write(self.source, "Roms/GB/Game.gb", b"game")
        self.write(self.source, "Roms/GB/.media/Game.png", b"art")
        self.write(self.source, "Music/song.mp3", b"music")
        self.write(self.source, "Audiobooks/book.mp3", b"book")
        self.assertEqual(detect(self.source)["firmware"], "plorp")
        records = {r["path"]:r for r in self.run_cli("plan", self.source)["manifest"]["files"]}
        self.assertEqual(records["Music/song.mp3"]["destination"], "MEDIA/LISTEN/Music/song.mp3")
        self.assertEqual(records["Audiobooks/book.mp3"]["destination"], "MEDIA/LISTEN/Audiobooks/book.mp3")
        self.assertIsNone(records["Roms/GB/.media/Game.png"]["destination"])

    def test_full_cli_compatible_battery_and_favorites(self):
        paths = {"system/knulli.conf": b"gb.core=gambatte\naudio.volume=45\n",
                 "roms/gb/Test.gb": b"fixture game",
                 "roms/gb/gamelist.xml": b"<gameList><game><path>./Test.gb</path><favorite>true</favorite></game></gameList>",
                 "saves/gb/Test.srm": b"verified progress",
                 "saves/gb/Test.state.auto": b"unconverted state"}
        for name, data in paths.items():
            self.write(self.source, name, data)
        self.write(self.target, "Bird/state/save-profile", b"bird-saves-v1\n")
        (self.target / "Saves").mkdir()
        (self.target / "States").mkdir()
        routes = self.root / "core-routes.tsv"
        routes.write_text("bird-core-routes\t1\tdisposable-fixture\n"
                          f"GB\tgambatte\tcore-gambatte\t{'9'*64}\t{'a'*64}\t{'b'*64}\n")
        self.run_cli("backup", self.source, self.backup)
        self.source.rename(self.root / "unavailable-source")
        self.run_cli("restore", self.backup, self.target)
        preview = self.run_cli("save-import", self.backup, self.target, routes)
        self.assertTrue(preview["items"]["import"])
        self.assertFalse(preview["applied"])
        applied = self.run_cli("save-import", self.backup, self.target, routes, "--apply")
        self.assertTrue(applied["items"]["copied"])
        self.assertEqual((self.target / "Saves/gambatte_p2/GB/Test.gb/Test.srm").read_bytes(),
                         b"verified progress")
        self.assertEqual(list((self.target / "States").iterdir()), [])
        self.assertEqual(self.run_cli("favorites", self.backup, self.target)["status"], "planned")
        self.assertEqual(self.run_cli("favorites", self.backup, self.target, "--apply")["status"],
                         "restored")
        self.assertEqual((self.target / "Bird/state/favorites.txt").read_text(),
                         "/storage/roms/GB/Test.gb\n")
        self.assertEqual(self.run_cli("favorites", self.backup, self.target, "--apply")["status"],
                         "unchanged")
        self.assertTrue(self.run_cli("verify", self.backup)["verified"])
        recommendation = self.run_cli("recommend", self.backup)
        catalog = CLI.parents[2] / "site/catalog.json"
        self.assertEqual(recommendation["catalog_sha256"], hashlib.sha256(catalog.read_bytes()).hexdigest())
        self.assertEqual(recommendation["download_available"],
                         json.loads(catalog.read_text())["offer"]["download"] is not None)
        storage = self.root / "storage"
        self.write(storage, ".bird-storage", b"bird-storage-v1\n")
        self.assertEqual(self.run_cli("settings-volume", self.backup, storage)["status"], "planned")
        self.assertEqual(self.run_cli("settings-volume", self.backup, storage, "--apply")["status"],
                         "restored")
        self.assertEqual((storage / ".config/system/configs/system.cfg").read_text(), "audio.volume=45\n")
        reverse = self.root / "reverse"
        self.write(reverse, "system/knulli.conf", b"prepared target")
        (reverse / "roms/gb").mkdir(parents=True)
        roundtrip = self.root / "roundtrip-backup"
        self.run_cli("backup", self.target, roundtrip)
        preview = self.run_cli("retarget-knulli", roundtrip, reverse)
        self.assertTrue(any(r["status"] == "planned" for r in preview["files"]))
        self.run_cli("retarget-knulli", roundtrip, reverse, "--apply")
        self.assertEqual((reverse / "roms/gb/Test.gb").read_bytes(), b"fixture game")
        self.assertFalse((reverse / "saves").exists())
        self.assertTrue(self.run_cli("verify", roundtrip)["verified"])
        for name, data in paths.items():
            self.assertEqual((self.root / "unavailable-source" / name).read_bytes(), data)
        original_tree = self.root / "recovered-original"
        report = self.run_cli("recover-original", self.backup, original_tree)
        self.assertFalse(report["applied"])
        self.assertFalse(original_tree.exists())
        report = self.run_cli("recover-original", self.backup, original_tree, "--apply")
        self.assertTrue(report["applied"])
        for name, data in paths.items():
            self.assertEqual((original_tree / name).read_bytes(), data)
        self.assertTrue(self.run_cli("verify", self.backup)["verified"])

    def test_unknown_backup_preserves_all_regular_data(self):
        self.write(self.source, "ROMS/GB/test.gb", b"unknown card")
        self.assertEqual(self.run_cli("detect", self.source)["firmware"], "unknown")
        report = self.run_cli("backup", self.source, self.backup)
        self.assertEqual(report["summary"]["backup_only"], 1)
        digest = hashlib.sha256(b"unknown card").hexdigest()
        self.assertEqual((self.backup / "objects" / digest).read_bytes(), b"unknown card")
        self.assertEqual(self.run_cli("restore", self.backup, self.target)["files"][0]["status"],
                         "retained")


if __name__ == "__main__":
    unittest.main()
