"""Ordinary source and prepared target collection fixtures."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from adapters import classifier
from collections_knulli import retarget_collections
from core import backup, inventory, verify_backup
from retarget import retarget

CLI = Path(__file__).with_name("migrate.py")


class NativeCollections(unittest.TestCase):
    def setUp(self):
        fixture = tempfile.TemporaryDirectory()
        self.addCleanup(fixture.cleanup)
        root = Path(fixture.name)
        self.source, self.archive, self.target = (root / name for name in ("source", "backup", "knulli"))
        self.source.mkdir()
        self.target.mkdir()
        self.put(self.target, "system/knulli.conf", b"# existing configuration\n")
        self.folder = self.target / "system/configs/emulationstation/collections"
        self.folder.mkdir(parents=True)
        (self.target / "roms/gb").mkdir(parents=True)
        self.settings = self.put(self.target, "system/configs/emulationstation/es_settings.cfg", b"existing choices")

    def put(self, root, path, payload):
        file = root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(payload)
        return file

    def prepare(self, kind, lists):
        base = "Roms/Game Boy (GB)" if kind == "minui" else "roms/gb"
        for name in ("A.gb", "B.gb"):
            self.put(self.source, f"{base}/{name}", name.encode())
        for name, rows in lists.items():
            path = (f"Collections/{name}.txt" if kind == "minui"
                    else f"system/configs/emulationstation/collections/custom-{name}.cfg")
            self.put(self.source, path, ("\n".join(rows) + "\n").encode())
        manifest = inventory(self.source, classifier(kind), firmware=kind)
        backup(self.source, self.archive, manifest)
        return manifest

    def test_minui_to_knulli_complete_native_collection(self):
        self.put(self.source, "Roms/Game Boy (GB)/map.txt", b"A.gb\tOriginal name\n")
        manifest = self.prepare("minui", {"My Order": ["/Roms/Game Boy (GB)/B.gb", "/Roms/Game Boy (GB)/A.gb"]})
        before = retarget_collections(self.archive, self.target, apply=True)
        self.assertEqual(before["collections"][0]["status"], "retained")
        self.assertEqual(list(self.folder.iterdir()), [])
        retarget(self.archive, self.target, apply=True)
        preview = retarget_collections(self.archive, self.target)
        self.assertEqual(preview["collections"][0]["status"], "planned")
        self.assertEqual(list(self.folder.iterdir()), [])
        result = subprocess.run([sys.executable, "-B", str(CLI), "collections-knulli",
                                 str(self.archive), str(self.target), "--apply"],
                                capture_output=True, text=True, check=True)
        report = json.loads(result.stdout)
        self.assertEqual(report["collections"][0]["status"], "restored")
        self.assertTrue(report["review_pending"])
        self.assertEqual([row["source_path"] for row in report["other_metadata_retained"]],
                         ["Roms/Game Boy (GB)/map.txt"])
        path = self.folder / "custom-My Order.cfg"
        expected = b"./roms/gb/B.gb\n./roms/gb/A.gb\n"
        self.assertEqual(path.read_bytes(), expected)
        self.assertEqual(report["collections"][0]["target_sha256"], hashlib.sha256(expected).hexdigest())
        self.assertEqual(retarget_collections(self.archive, self.target, apply=True)["collections"][0]["status"], "unchanged")
        self.assertEqual(self.settings.read_bytes(), b"existing choices")
        self.assertEqual(verify_backup(self.archive), manifest)

    def test_incomplete_duplicate_conflicting_and_builtin_collections_held(self):
        manifest = self.prepare("knulli", {
            "Missing": ["./roms/gb/A.gb", "./roms/gb/Missing.gb"],
            "Duplicate": ["./roms/gb/A.gb", "./roms/gb/A.gb"],
            "Edited": ["./roms/gb/B.gb"],
            "Existing": ["./roms/gb/A.gb"],
            "favorites": ["./roms/gb/A.gb"],
            "Filtered": ["./roms/gb/A.gb"],
        })
        retarget(self.archive, self.target, apply=True)
        (self.target / "roms/gb/B.gb").write_bytes(b"other game")
        existing = self.folder / "custom-Existing.cfg"
        existing.write_bytes(b"original collection\n")
        (self.folder / "Filtered.xcc").write_bytes(b"<existing/>")
        report = retarget_collections(self.archive, self.target, apply=True)
        statuses = {row["name"]: row["status"] for row in report["collections"]}
        self.assertEqual(statuses, {"Missing": "retained", "Duplicate": "retained",
                                    "Edited": "retained", "Existing": "conflict",
                                    "favorites": "retained", "Filtered": "retained"})
        self.assertEqual({p.name for p in self.folder.iterdir()}, {"custom-Existing.cfg", "Filtered.xcc"})
        self.assertEqual(existing.read_bytes(), b"original collection\n")
        self.assertEqual(verify_backup(self.archive), manifest)


if __name__ == "__main__":
    unittest.main()
