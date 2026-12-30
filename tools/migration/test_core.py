#!/usr/bin/env python3
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from core import MigrationError, Mapping, inventory, backup, verify_backup, restore


def classify(path):
    if path.startswith('games/'):
        suffix = path.removeprefix('games/')
        return Mapping('game', 'ROMS/' + suffix, 'exact filename', suffix)
    if path.startswith('states/'):
        return Mapping('state', None, 'provider compatibility unverified', path.removeprefix('states/'))
    return Mapping('unknown', None, 'unknown file')


class MigrationCoreTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name).resolve()
        self.source = self.root / 'source'
        self.source.mkdir()
        self.destination = self.root / 'destination'
        self.destination.mkdir()
        self.archive = self.root / 'archive'

    def add(self, path, data, root=None):
        file = (root or self.source) / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)
        return file

    def inventory(self):
        return inventory(self.source, classify, firmware='fixture-one')

    def test_inventory_backup_restore_and_retry(self):
        game = self.add('games/GBA/雪.gba', b'original game')
        self.add('states/GBA/雪.state', b'original state')
        self.add('settings/unknown.cfg', b'private custom settings')
        m = self.inventory()
        self.assertEqual(m, self.inventory())
        self.assertEqual(m['target_firmware'], 'birdos')
        self.assertEqual(m['files'][0]['logical_path'], 'GBA/雪.gba')
        backup(self.source, self.archive, m)
        self.assertEqual(verify_backup(self.archive), m)
        self.assertEqual(json.loads((self.archive/'manifest.json').read_text()), m)
        success = restore(self.archive, self.destination)
        self.assertEqual([r['status'] for r in success['files']], ['restored', 'retained', 'retained'])
        copied = self.destination/'ROMS/GBA/雪.gba'
        self.assertEqual(copied.read_bytes(), game.read_bytes())
        self.assertEqual(copied.stat().st_mtime_ns, game.stat().st_mtime_ns)
        self.assertEqual(len(list(self.destination.rglob('*'))), 3)
        retry = restore(self.archive, self.destination)
        self.assertEqual(retry['files'][0]['status'], 'unchanged')
        self.assertEqual([r['status'] for r in retry['files'][1:]], ['retained', 'retained'])
        self.assertEqual(game.read_bytes(), b'original game')

    def test_changed_file_incomplete_backup_and_retry(self):
        file = self.add('games/a.gba', b'before')
        manifest = self.inventory()
        file.write_bytes(b'after')
        with self.assertRaises(MigrationError):
            backup(self.source, self.archive, manifest)
        self.assertFalse((self.archive/'manifest.json').exists())
        with self.assertRaises(MigrationError):
            verify_backup(self.archive)
        with self.assertRaises(MigrationError):
            backup(self.source, self.archive, self.inventory())
        retry = self.root/'retry'
        backup(self.source, retry, self.inventory())
        self.assertEqual(restore(retry, self.destination)['files'][0]['status'], 'restored')
        self.assertEqual((self.destination/'ROMS/a.gba').read_bytes(), b'after')

    def test_existing_files_preserved(self):
        self.add('games/a.gba', b'new data')
        self.add('games/b.gba', b'identical')
        existing = self.add('ROMS/a.gba', b'already present', self.destination)
        self.add('ROMS/b.gba', b'identical', self.destination)
        backup(self.source, self.archive, self.inventory())
        result = restore(self.archive, self.destination)
        self.assertEqual([f['status'] for f in result['files']], ['conflict','unchanged'])
        self.assertEqual(existing.read_bytes(), b'already present')

    def test_destination_collisions_all_retained(self):
        self.add('games/NES/A.nes', b'one')
        if (self.source / "games/nes/a.nes").exists():
            reason = "source filesystem cannot store names differing only in case"
            print("skip -", self._testMethodName, reason)
            self.skipTest(reason)
        self.add('games/nes/a.nes', b'two')
        self.add('games/nes/second.nes', b'three')
        backup(self.source, self.archive, self.inventory())
        self.assertEqual(len(list((self.archive/'objects').iterdir())), 3)
        result = restore(self.archive, self.destination)
        self.assertEqual([f['status'] for f in result['files']], ['conflict']*3)
        self.assertEqual(list(self.destination.iterdir()), [])

    def test_duplicate_objects_preserve_identity(self):
        self.add('games/A.gba', b'same')
        self.add('games/B.gba', b'same')
        backup(self.source, self.archive, self.inventory())
        self.assertEqual(len(list((self.archive/'objects').iterdir())), 1)
        self.assertEqual([f['status'] for f in restore(self.archive, self.destination)['files']],
                         ['restored','restored'])
        a, b = (self.destination/f'ROMS/{name}.gba' for name in ('A','B'))
        self.assertEqual(a.read_bytes(), b.read_bytes())
        a.write_bytes(b'edited separately')
        self.assertEqual(b.read_bytes(), b'same')
        verify_backup(self.archive)

    def test_unsupported_link_explicitly_reported(self):
        self.add('games/a.gba', b'data')
        (self.source/'games'/'link').symlink_to('a.gba')
        m = self.inventory()
        self.assertEqual(m['unsupported'][0]['kind'], 'symlink')
        self.assertEqual(m['unsupported'][0]['target'], 'a.gba')
        backup(self.source, self.archive, m)
        result = restore(self.archive, self.destination)
        self.assertEqual(result['unsupported'], m['unsupported'])
        self.assertFalse((self.destination/'ROMS/link').exists())

    def test_failed_restore_never_publishes_partial_file(self):
        self.add('games/a.gba', b'data')
        backup(self.source, self.archive, self.inventory())
        with patch('core.os.link', side_effect=OSError('simulated filesystem lacks no-replace publication')):
            result = restore(self.archive, self.destination)
        self.assertEqual(result['files'][0]['status'], 'failed')
        self.assertEqual(list((self.destination/'ROMS').iterdir()), [])
        self.assertEqual(restore(self.archive, self.destination)['files'][0]['status'], 'restored')

    def test_verify_all_before_restore(self):
        self.add('games/a.gba', b'first')
        self.add('games/b.gba', b'second')
        manifest = self.inventory()
        backup(self.source, self.archive, manifest)
        (self.archive/'objects'/manifest['files'][1]['sha256']).write_bytes(b'backup changed')
        with self.assertRaises(MigrationError):
            restore(self.archive, self.destination)
        self.assertEqual(list(self.destination.iterdir()), [])

    def test_insufficient_space_is_refused_before_creating_backup(self):
        self.add('games/a.gba', b'first')
        manifest = self.inventory()
        from collections import namedtuple
        usage = namedtuple('Usage', 'total used free')(10, 9, 1)
        with patch('core.shutil.disk_usage', return_value=usage):
            with self.assertRaises(MigrationError):
                backup(self.source, self.archive, manifest)
        self.assertFalse(self.archive.exists())
        self.assertEqual((self.source/'games/a.gba').read_bytes(), b'first')

    def test_overlap_refused(self):
        self.add('games/a.gba', b'first')
        with self.assertRaises(MigrationError):
            backup(self.source, self.source/'backup', self.inventory())
        backup(self.source, self.archive, self.inventory())
        with self.assertRaises(MigrationError):
            restore(self.archive, self.archive/'objects')


    def test_existing_alias_is_held_and_namespace_verified(self):
        self.add('games/GBA/Test.gba', b'new')
        alias = self.add('ROMS/GBA/test.gba', b'already present', self.destination)
        backup(self.source, self.archive, self.inventory())
        report = restore(self.archive, self.destination)
        self.assertEqual(report['files'][0]['status'], 'conflict')
        self.assertTrue(report['namespace_verified'])
        self.assertFalse(report['all_mapped_files_verified'])
        self.assertEqual(alias.read_bytes(), b'already present')
        self.assertEqual(list(alias.parent.iterdir()), [alias])

    def test_large_folder_bounded_namespace_scans(self):
        for n in range(10000):
            self.add(f'games/GBA/game-{n:05d}.gba', bytes([n % 17]))
        backup(self.source, self.archive, self.inventory())
        original = Path.iterdir
        scans = {}

        def counted(path):
            if path == self.destination or self.destination in path.parents:
                scans[path] = scans.get(path, 0) + 1
            return original(path)

        with patch.object(Path, 'iterdir', counted):
            report = restore(self.archive, self.destination)
        self.assertTrue(report['namespace_verified'])
        self.assertTrue(report['all_mapped_files_verified'])
        self.assertEqual(len(report['files']), 10000)
        self.assertTrue(all(row['status'] == 'restored' for row in report['files']))
        self.assertEqual(scans[self.destination/'ROMS'/'GBA'], 2)
        self.assertEqual(sum(scans.values()), 6)  # first and final scan for each of 3 directories
        for n in range(10000):
            self.assertEqual((self.destination/f'ROMS/GBA/game-{n:05d}.gba').read_bytes(), bytes([n % 17]))

    def test_namespace_change_between_copies_stops_and_reports(self):
        from core import _NamespaceIndex
        self.add('games/GBA/first.gba', b'one')
        self.add('games/GBA/second.gba', b'two')
        backup(self.source, self.archive, self.inventory())
        original = _NamespaceIndex.install

        def ordinary_other_writer(index, obj, target, record):
            status = original(index, obj, target, record)
            if target.name == 'first.gba':
                (target.parent/'unrelated.txt').write_bytes(b'other work')
            return status

        with patch.object(_NamespaceIndex, 'install', ordinary_other_writer):
            report = restore(self.archive, self.destination)
        self.assertFalse(report['namespace_verified'])
        self.assertFalse(report['all_mapped_files_verified'])
        self.assertEqual([r['status'] for r in report['files']], ['restored', 'failed'])
        self.assertEqual((self.destination/'ROMS/GBA/unrelated.txt').read_bytes(), b'other work')
        self.assertFalse((self.destination/'ROMS/GBA/second.gba').exists())
        self.assertTrue(report['namespace_issues'])

    def test_namespace_change_during_copy_reconciled_at_end(self):
        from core import _install
        self.add('games/GBA/only.gba', b'one')
        backup(self.source, self.archive, self.inventory())

        def ordinary_other_writer(obj, target, record, **kwargs):
            status = _install(obj, target, record, **kwargs)
            (target.parent/'unrelated.txt').write_bytes(b'other work')
            return status

        with patch('core._install', ordinary_other_writer):
            report = restore(self.archive, self.destination)
        self.assertEqual(report['files'][0]['status'], 'restored')
        self.assertFalse(report['namespace_verified'])
        self.assertFalse(report['all_mapped_files_verified'])
        self.assertTrue(any('names appeared or disappeared' in r['reason'] for r in report['namespace_issues']))
        self.assertEqual((self.destination/'ROMS/GBA/only.gba').read_bytes(), b'one')
        self.assertEqual((self.destination/'ROMS/GBA/unrelated.txt').read_bytes(), b'other work')


if __name__ == '__main__':
    unittest.main()
