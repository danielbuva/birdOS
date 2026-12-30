#!/usr/bin/env python3
"""Headless tests for desktop workflow and command/report boundary."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest

from desktop import (DesktopError, FIRMWARES, REVIEW_ACTIONS, ImageRehearsal, Workflow,
                     call_cli, report_lines, separate)


class DesktopWorkflowTest(unittest.TestCase):
    def test_unverified_namespace_blocks_followup_writes(self):
        w = Workflow(backup="/tmp/backup", target="/tmp/target", routes="/tmp/routes")
        w.completed("verify", {"verified": True})
        self.assertTrue(w.ready("favorites-preview"))
        report = {"namespace_verified": False, "all_mapped_files_verified": False,
                  "namespace_issues": [{"directory": "ROMS/GB", "reason": "unexpected name"}],
                  "files": []}
        w.completed("restore", report)
        self.assertTrue(w.ready("restore"))
        self.assertFalse(w.ready("favorites-preview"))
        self.assertFalse(w.ready("save-preview"))
        self.assertIn("Target namespace changed", "\n".join(report_lines("restore", report)))
        w.completed("restore", {"namespace_verified": True, "all_mapped_files_verified": True})
        self.assertTrue(w.ready("favorites-preview"))
        self.assertTrue(w.ready("save-preview"))

    def test_original_volume_inventory_is_separate_and_read_only(self):
        w = Workflow(backup="/tmp/backup", target="/tmp/target", volume_workspace="/tmp/work")
        self.assertFalse(w.ready("volume-inventory"))
        w.completed("verify", {"verified": True})
        self.assertEqual(w.arguments("volume-inventory"),
                         ["volume-inventory", "/tmp/backup", "--workdir", "/tmp/work"])
        w.volume_workspace = "/tmp/backup/work"
        with self.assertRaises(DesktopError):
            w.arguments("volume-inventory")
        w.volume_workspace = "/tmp/work"
        report = {"backup_kind": "knulli-pair", "volumes": [
            {"role": "SD1", "partition_number": 3, "selected_data": False,
             "filesystem": {"type": "ext4"}, "status": "inventoried",
             "regular_files_inventoried": True, "files": [{"path": "saves/game.sav"}],
             "extent_sha256": "a" * 64},
            {"role": "SD2", "partition_number": 1, "selected_data": True,
             "status": "unsupported_filesystem", "regular_files_inventoried": False}]}
        lines = "\n".join(report_lines("volume-inventory", report))
        for phrase in ("SD1 partition 3", "other retained volume", "SD2 partition 1",
                       "selected data", "No complete file inventory", "No inactive data is merged",
                       "a" * 64):
            self.assertIn(phrase, lines)
        w.completed("volume-inventory", report)
        self.assertEqual(w.target, "/tmp/target")
        w.backup = "/tmp/different"
        self.assertFalse(w.ready("volume-inventory"))

    def test_volume_recovery_requires_matching_inventory_and_preview(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            w = Workflow(backup=str(root / "backup"), target=str(root / "active"),
                         volume_workspace=str(root / "work"))
            w.completed("verify", {"verified": True})
            first, second = "a" * 64, "b" * 64
            w.completed("volume-inventory", {"schema": "bird-migration-volume-inventory-v1",
                "simulated": True, "volumes": [
                    {"role": "SD1", "partition_number": 3, "extent_sha256": first,
                     "regular_files_inventoried": True, "selected_data": False},
                    {"role": "SD2", "partition_number": 1, "extent_sha256": second,
                     "regular_files_inventoried": True, "selected_data": True},
                    {"role": "SD1", "partition_number": 1,
                     "regular_files_inventoried": False, "selected_data": False}]})
            self.assertEqual(w.volume_options, (("SD1", 3, first, False), ("SD2", 1, second, True)))
            self.assertFalse(w.ready("volume-apply"))
            w.volume_selection = w.volume_options[0]
            w.volume_target = str(root / "active" / "old-save")
            with self.assertRaises(DesktopError):
                w.arguments("volume-preview")
            w.volume_target = str(root / "recovered")
            preview = w.arguments("volume-preview")
            self.assertEqual(preview[-6:], ["--role", "SD1", "--partition", "3", "--extent-sha256", first])
            self.assertFalse(w.ready("volume-apply"))
            response = {"schema": "bird-migration-volume-recovery-v1", "simulated": True,
                        "installed": False, "role": "SD1", "partition_number": 3,
                        "extent_sha256": first, "selected_data": False,
                        "original_recovery": {"applied": False, "files": [{"path": "save.srm", "status": "planned"}]}}
            w.completed("volume-preview", response)
            self.assertTrue(w.ready("volume-apply"))
            self.assertEqual(w.arguments("volume-apply")[1:], preview[1:] + ["--apply"])
            self.assertIn("No files are merged", "\n".join(report_lines("volume-preview", response)))
            w.volume_selection = w.volume_options[1]
            self.assertFalse(w.ready("volume-apply"))
            w.arguments("volume-preview")
            w.completed("volume-preview", response)
            self.assertFalse(w.ready("volume-apply"))
            w.volume_selection = w.volume_options[0]
            w.arguments("volume-preview")
            w.completed("volume-preview", response)
            w.volume_target = str(root / "different")
            self.assertFalse(w.ready("volume-apply"))
            w.volume_target = str(root / "recovered")
            self.assertTrue(w.ready("volume-apply"))
            Path(w.volume_target).mkdir()
            with self.assertRaises(DesktopError):
                w.arguments("volume-apply")
            w.failed("volume-apply")
            self.assertFalse(w.ready("volume-preview"))

    def test_simulated_whole_card_rehearsal_separate_paths_and_result(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source, seed, second = (root / name for name in ("source.img", "seed.img", "second.img"))
            for path in (source, seed, second):
                path.write_bytes(path.name.encode())
            backup, output, private = root / "backup", root / "result.img", root / "private"
            private.mkdir()
            digest = hashlib.sha256(seed.read_bytes()).hexdigest()
            w = Workflow(rehearsal=ImageRehearsal(str(source), str(seed), digest, str(backup), str(output)))
            self.assertTrue(w.ready("rehearse-card"))
            self.assertFalse(w.ready("rehearse-knulli"))
            self.assertEqual(w.arguments("rehearse-card"),
                             ["rehearse-card", str(source), str(seed), digest, str(backup), str(output)])
            w.rehearsal = ImageRehearsal(str(source), str(seed), digest, str(backup), str(source))
            with self.assertRaises(DesktopError):
                w.arguments("rehearse-card")
            w.rehearsal = ImageRehearsal(str(source), str(source), digest, str(backup), str(output))
            with self.assertRaises(DesktopError):
                w.arguments("rehearse-card")
            w.rehearsal = ImageRehearsal(str(source), str(seed), digest, str(backup), str(output),
                                         knulli=True, sd2=str(second), workspace=str(private))
            self.assertEqual(w.arguments("rehearse-knulli")[-4:],
                             ["--workdir", str(private), "--sd2", str(second)])
            report = {"simulated": True, "verified": True, "source_and_seed_unchanged": True,
                      "original_image_preserved": True, "outside_extent_byte_exact": True,
                      "all_presented_roles_preserved": True, "inactive_data_not_merged": True,
                      "seed_sha256": digest, "backup": str(backup), "output": str(output)}
            w.completed("rehearse-knulli", report)
            self.assertEqual(w.verified, str(backup))
            self.assertIsNone(w.rehearsal)
            self.assertIn("no physical disk flashed", "\n".join(report_lines("rehearse-knulli", report)))
            w = Workflow(rehearsal=ImageRehearsal(str(source), str(seed), digest, str(backup), str(output),
                                                  knulli=True, sd2=str(second), workspace=str(private)))
            w.completed("rehearse-knulli", {**report, "all_presented_roles_preserved": False})
            self.assertIsNone(w.verified)

    def test_minarch_probe_and_explicit_writer_plan_binding(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            route = root / "core-routes.tsv"
            route.write_text("reviewed route fixture")
            sha = hashlib.sha256(route.read_bytes()).hexdigest()
            w = Workflow(backup=str(root / "backup"), target=str(root / "target"), routes=str(route))
            w.completed("verify", {"verified": True})
            self.assertFalse(w.ready("minarch-save-preview"))
            self.assertEqual(w.arguments("minarch-probe")[0], "minarch-preview")
            evidence = {"schema": "bird-migration-minarch-preview-v1", "applied": False,
                        "routes_sha256": sha, "items": [{"source_path": "Saves/GB/Game.gb.sav",
                                                         "current_core": "gambatte", "status": "retained"}]}
            w.completed("minarch-probe", evidence)
            self.assertEqual(w.minarch_suggestions, (("GB", "gambatte"),))
            self.assertIn("current core: gambatte", "\n".join(report_lines("minarch-probe", evidence)))
            self.assertFalse(w.ready("minarch-save-preview"))
            w.minarch_declarations = (("GB", "mgba"),)
            self.assertFalse(w.ready("minarch-save-preview"))
            w.minarch_declarations = (("GB", "gambatte"),)
            self.assertEqual(w.arguments("minarch-save-preview")[-2:], ["--source-core", "GB=gambatte"])
            plan = "a" * 64
            response = {"schema": "bird-migration-minarch-import-v1", "applied": False,
                        "routes_sha256": sha, "plan_sha256": plan, "items": [{"status": "planned"}]}
            w.completed("minarch-save-preview", response)
            self.assertTrue(w.ready("minarch-save-apply"))
            self.assertEqual(w.arguments("minarch-save-apply")[-3:], ["--apply", "--expected-plan", plan])
            route.write_text("changed route")
            with self.assertRaises(DesktopError):
                w.arguments("minarch-save-apply")
            self.assertFalse(w.ready("minarch-save-apply"))

    def test_restore_requires_current_verified_backup(self):
        w = Workflow(backup='/tmp/backup', target='/tmp/target')
        self.assertFalse(w.ready('restore'))
        self.assertTrue(w.ready('verify'))
        w.completed('verify', {'verified': False})
        self.assertFalse(w.ready('restore'))
        w.completed('verify', {'verified': True})
        self.assertEqual(w.arguments('restore'), ['restore', '/tmp/backup', '/tmp/target'])
        w.backup = '/tmp/new-backup'
        self.assertFalse(w.ready('restore'))
        w.completed('verify', {'verified': True})
        w.failed('verify')
        self.assertFalse(w.ready('restore'))

    def test_preview_requires_same_firmware_and_source(self):
        w = Workflow(source='/tmp/source with space', firmware='muos', backup='/tmp/backup')
        self.assertFalse(w.ready('backup'))
        self.assertEqual(w.arguments('plan'), ['plan', '/tmp/source with space', '--from', 'muos'])
        w.completed('plan', {})
        self.assertEqual(w.arguments('backup'), ['backup', '/tmp/source with space', '/tmp/backup', '--from', 'muos'])
        w.firmware = 'auto'
        self.assertFalse(w.ready('backup'))
        w.completed('plan', {})
        self.assertEqual(w.arguments('backup'), ['backup', '/tmp/source with space', '/tmp/backup'])
        w.source = '/tmp/different'
        self.assertFalse(w.ready('backup'))

    def test_busy_blocks_every_operation(self):
        w = Workflow('/tmp/source', 'muos', '/tmp/backup', '/tmp/target',
                     ('/tmp/source', 'muos'), '/tmp/backup', busy=True)
        for action in ('plan', 'backup', 'verify', 'recommend', 'metadata', 'volume-inventory', 'volume-preview', 'volume-apply', 'rehearse-card', 'rehearse-knulli', 'restore', 'inspect-image', *REVIEW_ACTIONS):
            with self.subTest(action=action):
                self.assertFalse(w.ready(action))
                with self.assertRaises(DesktopError):
                    w.arguments(action)

    def test_separate_directories(self):
        self.assertFalse(separate('/tmp/source', '/tmp/source/child'))
        self.assertFalse(separate('/tmp/source/child', '/tmp/source'))
        self.assertTrue(separate('/tmp/source', '/tmp/source-other'))
        w = Workflow('/tmp/source', 'auto', '/tmp/source/backup', '/tmp/source',
                     ('/tmp/source', 'auto'), '/tmp/source/backup')
        with self.assertRaises(DesktopError):
            w.arguments('backup')
        with self.assertRaises(DesktopError):
            w.arguments('restore')

    def test_explicit_report(self):
        plan = {'summary': {'firmware': 'knulli', 'files': 2, 'bytes': 5,
                            'automatic': 1, 'backup_only': 1, 'unique_bytes': 3, 'unsupported': 1, 'directories': 3,
                            'categories': {'game': 1, 'save': 1}},
                'detection': {'evidence': ['marker'], 'hints': ['hint']},
                'manifest': {'files': [{'path':'cart.sav', 'category':'save', 'destination': None, 'reason':'provider mismatch'}],
                             'unsupported': [{'path':'link', 'reason':'metadata only'}]}}
        report = '\n'.join(report_lines('plan', plan))
        for phrase in ('knulli', 'marker', 'hint', 'Backup only: 1', 'provider mismatch', 'metadata only', 'Backup content: 3 bytes', 'Directories recorded: 3'):
            self.assertIn(phrase, report)
        verified = '\n'.join(report_lines('verify', {'summary': plan['summary'], 'verified': True}))
        self.assertIn('Non-regular entries (metadata only): 1', verified)
        self.assertIn('Backup content: 3 bytes', verified)
        self.assertIn('Backup verified', verified)
        result = {'files': [{'path': 'game', 'status': 'restored'},
                            {'path': 'save', 'status': 'conflict', 'reason': 'retain backup'}], 'unsupported': [{}]}
        report = '\n'.join(report_lines('restore', result))
        for phrase in ('restored: 1', 'conflict: 1', 'retain backup', 'metadata only'):
            self.assertIn(phrase, report)

    def test_save_preview_apply_requires_verified_matching_route(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            route = root / "routes.txt"
            route.write_text("reviewed route fixture")
            w = Workflow(backup=str(root / "backup"), target=str(root / "target"), routes=str(route))
            self.assertFalse(w.ready("save-preview"))
            w.completed("verify", {"verified": True})
            self.assertTrue(w.ready("save-preview"))
            self.assertFalse(w.ready("save-apply"))
            self.assertEqual(w.arguments("save-preview"), ["save-import", w.backup, w.target, w.routes])
            digest = hashlib.sha256(route.read_bytes()).hexdigest()
            result = {"items": {"import": [{"source": "game.sav", "dest": "game.srm"}]},
                      "applied": False, "routes_sha256": digest}
            w.completed("save-preview", result)
            self.assertTrue(w.ready("save-apply"))
            self.assertEqual(w.arguments("save-apply"), ["save-import", w.backup, w.target, w.routes, "--apply"])
            w.target = str(root / "another")
            self.assertFalse(w.ready("save-apply"))
            w.target = str(root / "target")
            route.write_text("changed route fixture")
            with self.assertRaisesRegex(DesktopError, "Route file changed"):
                w.arguments("save-apply")
            self.assertFalse(w.ready("save-apply"))

    def test_save_no_eligible_or_wrong_hash(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            route = root / "routes.txt"
            route.write_text("reviewed route fixture")
            w = Workflow(backup=str(root / "backup"), target=str(root / "target"), routes=str(route))
            w.completed("verify", {"verified": True})
            digest = hashlib.sha256(route.read_bytes()).hexdigest()
            for result in ({"items": {"retained": [{}]}, "applied": False, "routes_sha256": digest},
                           {"items": {"import": []}, "applied": False, "routes_sha256": digest},
                           {"items": {"import": [{}]}, "applied": False, "routes_sha256": "wrong"},
                           {"items": {"import": [{}]}, "applied": True, "routes_sha256": digest}):
                with self.subTest(result=result):
                    w.arguments("save-preview")
                    w.completed("save-preview", result)
                    self.assertFalse(w.ready("save-apply"))
            w.arguments("save-preview")
            route.write_text("changed after preview")
            w.completed("save-preview", {"items": {"import": [{}]}, "applied": False, "routes_sha256": digest})
            self.assertFalse(w.ready("save-apply"))

    def test_favorites_conflicts_never_enable_apply(self):
        w = Workflow(backup="/tmp/backup", target="/tmp/target")
        self.assertFalse(w.ready("favorites-preview"))
        w.completed("verify", {"verified": True})
        for result in ({"status": "conflict", "proposed_entries": ["game"], "applied": False},
                       {"status": "unsupported", "proposed_entries": ["game"], "applied": False},
                       {"status": "planned", "proposed_entries": [], "applied": False},
                       {"status": "planned", "proposed_entries": ["game"], "applied": True}):
            w.arguments("favorites-preview")
            w.completed("favorites-preview", result)
            self.assertFalse(w.ready("favorites-apply"))
        self.assertEqual(w.arguments("favorites-preview"), ["favorites", w.backup, w.target])
        w.completed("favorites-preview", {"status": "planned", "proposed_entries": ["game"], "applied": False})
        self.assertEqual(w.arguments("favorites-apply"), ["favorites", w.backup, w.target, "--apply"])
        w.completed("favorites-apply", {"status": "restored", "applied": True})
        self.assertFalse(w.ready("favorites-apply"))

    def test_review_lifecycle_and_separate_target(self):
        w = Workflow(source="/tmp/source", backup="/tmp/backup", target="/tmp/source")
        w.completed("verify", {"verified": True})
        with self.assertRaises(DesktopError):
            w.arguments("favorites-preview")
        w.target = "/tmp/target"
        w.arguments("favorites-preview")
        w.completed("favorites-preview", {"status": "planned", "proposed_entries": ["game"], "applied": False})
        w.backup = "/tmp/another"
        self.assertFalse(w.ready("favorites-apply"))
        w.backup = "/tmp/backup"
        w.completed("verify", {"verified": True})
        self.assertFalse(w.ready("favorites-apply"))
        w.arguments("favorites-preview")
        w.completed("favorites-preview", {"status": "planned", "proposed_entries": ["game"], "applied": False})
        w.failed("favorites-apply")
        self.assertFalse(w.ready("favorites-preview"))

    def test_compatibility_reports_and_new_firmware_names(self):
        report = {"firmware": "unknown", "applied": False, "routes_sha256": "fixture-sha",
                  "items": {"import": [{"source": "old.sav", "dest": "new.srm", "reason": "reviewed"}]},
                  "retained": [{"path": "other.sav", "reason": "incompatible"}], "review_pending": True,
                  "states_left": 2, "other_files": 1, "importer_exit": 3}
        text = "\n".join(report_lines("save-preview", report))
        for phrase in ("unknown", "nothing copied", "not independently authenticated", "import: 1", "old.sav", "Retained: 1", "incompatible", "Review pending: yes", "Applied: no", "States left: 2", "Other files: 1", "Importer result code: 3", "fixture-sha"):
            self.assertIn(phrase, text)
        report = {"status": "conflict", "applied": False, "proposed_entries": ["ROMs/game.gba"],
                  "retained": [{"reason": "missing target"}], "collections_retained": ["collection.txt"],
                  "review_pending": True}
        text = "\n".join(report_lines("favorites-preview", report))
        for phrase in ("conflict", "Proposed entries: 1", "missing target", "Collections retained: 1", "collection.txt", "Existing files are not overwritten"):
            self.assertIn(phrase, text)
        self.assertTrue({"paperplane", "minui", "nextui", "plorp"}.issubset(FIRMWARES))

    def test_recommend_requires_verified_backup_and_reports_availability(self):
        w = Workflow(backup="/tmp/backup")
        self.assertFalse(w.ready("recommend"))
        w.completed("verify", {"verified": True})
        self.assertEqual(w.arguments("recommend"), ["recommend", "/tmp/backup"])
        w.backup = "/tmp/other"
        self.assertFalse(w.ready("recommend"))
        w.backup = "/tmp/backup"
        result = {"source_firmware": "knulli", "catalog_sha256": "fixture", "offer": {"mode": "card_parts"},
                  "download_available": False, "card_part_choices": ["arcade"], "card_parts_bytes": 100,
                  "source_option_selections": ["sys-cps1"], "source_offer_available": False,
                  "observed": [{"logical_system": "CPS1", "status": "supported", "card": {"kind": "optional", "choice_ids": ["arcade"]}, "observed_files": 1},
                               {"logical_system": "LYNX", "status": "untested", "card": {"kind": "base"}, "bios_missing_from_backup": ["lynxboot.img"]}],
                  "card_part_candidates": [{"choice": "save-import", "hidden": True, "proposed": False}],
                  "save_import": {"retained_save_files": 1, "candidate_battery_paths": 1}}
        text = "\n".join(report_lines("recommend", result))
        for phrase in ("Release download: not offered", "arcade", "100 bytes", "optional", "untested; base", "lynxboot.img", "Existing part save-import: hidden", "Source configurator mode: not offered", "Do not deselect"):
            self.assertIn(phrase, text)
        w.failed("recommend")
        self.assertFalse(w.ready("recommend"))

    def test_metadata_preview_requires_current_verified_backup(self):
        w = Workflow(backup="/tmp/backup", target="/tmp/target")
        self.assertFalse(w.ready("metadata"))
        w.completed("verify", {"verified": True})
        self.assertEqual(w.arguments("metadata"), ["metadata", "/tmp/backup"])
        report = {"firmware": "knulli", "collections": [{"name": "Order", "entries": [
                  {"status": "proposed"}, {"status": "unresolved"}]}],
                  "gamelists": [{"system": "gb", "games": [{"assets": [{"status": "proposed"}]}]}],
                  "display_maps": [], "retained": []}
        text = "\n".join(report_lines("metadata", report))
        for phrase in ("no metadata installed", "Order", "unresolved: 1", "gb", "proposed assets: 1"):
            self.assertIn(phrase, text)
        w.backup = "/tmp/new-backup"
        self.assertFalse(w.ready("metadata"))

    def test_image_inspection_is_independent_and_read_only(self):
        with tempfile.TemporaryDirectory() as directory:
            image = Path(directory) / "simulated card.img"
            image.write_bytes(b"ordinary image fixture")
            w = Workflow(source="/tmp/source", backup="/tmp/backup", target="/tmp/target", image=str(image))
            self.assertTrue(w.ready("inspect-image"))
            self.assertFalse(w.ready("restore"))
            self.assertEqual(w.arguments("inspect-image"), ["inspect-image", str(image.resolve())])
            report = {"firmware": "unknown", "status": "partitioned", "partition_table": "mbr", "sector_size_bytes": 512, "size_bytes": 4096,
                      "whole_image": {"status": "unrecognized"},
                      "partitions": [{"index": 1, "partition_number": 3, "start_sector": 1, "sectors": 4, "size_bytes": 2048, "partition_type": "c", "partition_name": "fixture", "filesystem": {"status": "identified", "type": "vfat", "label": "TEST", "uuid": "ABCD-1234"}}],
                      "notes": ["fixture-only note"]}
            text = "\n".join(report_lines("inspect-image", report))
            for phrase in ("read-only", "Firmware: unknown", "Partition table: mbr", "Sector size: 512 bytes", "start sector 1", "4 sectors", "Partition type: c", "type: vfat", "label: TEST", "filesystem UUID: ABCD-1234", "Partition 3 (record 1)", "fixture-only note"):
                self.assertIn(phrase, text)
            w.completed("inspect-image", report)
            self.assertEqual((w.source, w.backup, w.target), ("/tmp/source", "/tmp/backup", "/tmp/target"))
            self.assertFalse(w.ready("restore"))
            self.assertEqual(image.read_bytes(), b"ordinary image fixture")
            w.image = directory
            with self.assertRaises(DesktopError):
                w.arguments("inspect-image")
            w.completed("verify", {"verified": True})
            w.failed("inspect-image")
            self.assertTrue(w.ready("restore"))

    def test_actual_cli_workflow(self):
        cli = Path(os.environ.get("BIRD_DESKTOP_CLI", Path(__file__).with_name("migrate.py"))).resolve()
        if not cli.is_file():
            self.skipTest("migration CLI is not adjacent to the desktop module")
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            old = root / "projection"
            files = {"system/knulli.conf": b"# fixture\n",
                     "roms/snes/original.sfc": b"original game fixture",
                     "saves/snes/original.srm": b"ordinary save fixture",
                     "bios/test.bin": b"bios fixture"}
            for relative, value in files.items():
                path = old / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(value)
            target = root / "fresh"
            (target / "Bird").mkdir(parents=True)
            (target / "Bird/layout").write_text("bird-layout-v1-A\n")
            w = Workflow(str(old), "auto", str(root / "backup"), str(target))
            for action in ("plan", "backup", "verify", "restore"):
                report = call_cli(w.arguments(action), cli=cli)
                w.completed(action, report)
            self.assertEqual((target / "ROMS/SNES/original.sfc").read_bytes(), files["roms/snes/original.sfc"])
            self.assertEqual((target / "ROMS/bios/test.bin").read_bytes(), files["bios/test.bin"])
            for relative, value in files.items():
                self.assertEqual((old / relative).read_bytes(), value)
            self.assertEqual({row["path"] for row in report["files"] if row["status"] == "retained"},
                             {"system/knulli.conf", "saves/snes/original.srm"})

    def test_cli_invocation_preserves_path_and_unicode(self):
        with tempfile.TemporaryDirectory() as d:
            script = Path(d) / 'fixture CLI.py'
            script.write_text('import json, sys\nprint(json.dumps({"args":sys.argv[1:]}, ensure_ascii=False))\n')
            self.assertEqual(call_cli(['plan', '/tmp/Library ポケモン'], cli=script),
                             {'args': ['plan', '/tmp/Library ポケモン']})
            script.write_text('import sys\nprint("could not verify", file=sys.stderr)\nsys.exit(1)\n')
            with self.assertRaisesRegex(DesktopError, 'could not verify'):
                call_cli(['verify', '/tmp/backup'], cli=script)


if __name__ == '__main__':
    unittest.main()
