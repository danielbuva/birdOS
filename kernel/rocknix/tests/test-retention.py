#!/usr/bin/env python3
"""Publisher-side retention: real local TUF history, no network or production keys."""
import importlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch
from zipfile import ZipFile

tests = importlib.import_module("test-delivery")
import delivery
import offline as u
import retention


class Retention(tests.fixture.UpdateFixture):
    def setUp(self):
        super().setUp()
        self.work = self.data.parent
        self.directory = self.work/"signed"
        self.directory.mkdir()
        self.moving = delivery.pack(self.bundle, self.pub, self.directory)
        self.repair = delivery.pack(self.bundle, self.pub, self.directory, repair=True)
        self.repo = tests.Repository(self.directory, self.moving)
        self.root = self.work/"approved-root"
        shutil.copyfile(self.directory/"1.root.json", self.root)
        self.repo.publish(1, extra=[self.repair])
        self.receipt = self.work/u.record(self.bundle/"update.json")[1]
        self.receipt.mkdir()
        for name in ("update.json", "update.sig"):
            shutil.copyfile(self.bundle/name, self.receipt/name)
        self.row = retention.entry(self.receipt, self.pub, self.repair)
        self.first = self.ledger("first", [self.row])
        self.cache, self.export = self.work/"private-cache", self.work/"offline"

    def ledger(self, name, rows, withdrawn=()):
        path = self.work/(name+".json")
        path.write_bytes(u.encode(dict(schema=retention.SCHEMA, supported=rows,
                                       withdrawn=list(withdrawn))))
        return path

    def review(self, path=None, previous=None, export=None):
        return retention.review(path or self.first, previous, self.pub, self.root, self.cache,
                                self.directory, export=export)

    def cli(self, *args, status=0):
        # Swap only the synthetic kernel, device tree and SYSTEM fixture triples.
        script = f"""
import os, runpy, sys
sys.argv.pop(0)
sys.path.insert(0, os.path.dirname(sys.argv[0]))
import offline
offline.PAIRINGS = {u.PAIRINGS!r}
runpy.run_path(sys.argv[0], run_name="__main__")
"""
        run = subprocess.run([sys.executable, "-c", script, retention.__file__, *args],
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(run.returncode, status, run.stderr)
        return run.stderr if status else json.loads(run.stdout)

    def test_rotation_and_offline_export(self):
        self.assertEqual(self.cli("entry", self.receipt, self.pub, self.repair), self.row)
        args = "review", self.first, self.pub, self.root, self.cache, self.directory
        self.assertEqual(self.cli(*args)["root"], 1)
        self.repo.rotate(2)
        self.repo.publish(2, extra=[self.repair])
        (self.directory/"obsolete.zip").write_bytes(b"not a signed target")
        result = self.cli(*args, "--previous", self.first, "--export", self.export)
        self.assertEqual(result["root"], 2)
        self.assertEqual(result["targets"], 2)
        self.assertEqual(result["archives"], [self.repair.name])
        self.assertEqual({p.name for p in self.export.iterdir()},
                         {"timestamp.json", "2.snapshot.json", "2.targets.json",
                          "1.root.json", "2.root.json", self.moving.name, self.repair.name})
        for path in self.export.iterdir():
            self.assertEqual(u.record(path), u.record(self.directory/path.name))
        with self.assertRaises(ValueError):
            self.review(export=self.export)
        with self.assertRaises(ValueError):
            self.review(export=self.directory/"export")

    def test_publish_two_successors_and_keep_both(self):
        self.review()
        other = self.work/"successor"
        boot, runtime = other/"boot", other/"runtime"
        tests.fixture.fixture(boot, runtime, "v3", ["portmaster", "sys-gb"])
        pair = u.record(boot/"KERNEL")[1], u.record(boot/"dtb.img")[1], u.record(runtime/u.SYSTEM)[1]
        self.enterContext(patch.object(u, "PAIRINGS", u.PAIRINGS | {pair}))
        u.sign(self.flash, self.data, other, self.key)
        self.moving.unlink()
        self.assertEqual(delivery.pack(other, self.pub, self.directory), self.moving)
        repair = delivery.pack(other, self.pub, self.directory, repair=True)
        receipt = self.work/u.record(other/"update.json")[1]
        receipt.mkdir()
        for name in ("update.json", "update.sig"):
            shutil.copyfile(other/name, receipt/name)
        row = retention.entry(receipt, self.pub, repair)
        both = self.ledger("both", sorted([self.row, row], key=lambda r: r["transition"]))
        self.repo.rotate(2)
        self.repo.publish(2, extra=[self.repair, repair])
        result = self.review(both, self.first, self.export)
        self.assertEqual(result["archives"], sorted([self.repair.name, repair.name]))
        for asset in (self.moving, self.repair, repair):
            self.assertEqual(u.record(asset), u.record(self.export/asset.name))
        # Losing one support copy must not let a stale previous ledger
        # forget the second promise even when its archive is no longer listed.
        (self.cache/"support.json").unlink()
        self.repo.publish(3, extra=[self.repair])
        with self.assertRaisesRegex(ValueError, "dropped"):
            self.review(self.first, self.first)
        self.repo.publish(4, extra=[repair])
        with self.assertRaisesRegex(ValueError, "not listed"):
            self.review(both, both)
        self.repo.publish(5, extra=[self.repair, repair])
        self.assertEqual(self.review(both, both)["supported"], 2)

    def test_no_legacy_or_cached_substitute(self):
        self.review()
        target = self.directory/"1.targets.json"
        target.rename(self.work/"old")
        with self.assertRaises((tests.exceptions.DownloadError, ValueError)):
            self.review(export=self.export)
        self.repo.publish(2)
        with self.assertRaisesRegex(ValueError, "not listed"):
            self.review(export=self.export)
        self.assertFalse(self.export.exists())

    def test_signed_name_alone_is_insufficient(self):
        self.review()
        self.repair.unlink()
        with self.assertRaises(ValueError):
            self.review(export=self.export)
        self.repair.write_bytes(b"interrupted")
        with self.assertRaises(tests.exceptions.LengthOrHashMismatchError):
            self.review(export=self.export)
        self.repo.publish(2, extra=[self.repair])
        with self.assertRaisesRegex(ValueError, "archive changed"):
            self.review(export=self.export)
        self.assertFalse(self.export.exists())

    def test_signature_transition_and_loader_remain_independent(self):
        bad = self.work/self.repair.name
        with ZipFile(self.repair) as src, ZipFile(bad, "w") as dst:
            for name in src.namelist():
                dst.writestr(name, b"wrong signature" if name == "update.sig" else src.read(name))
        with self.assertRaises(subprocess.CalledProcessError):
            retention.entry(self.receipt, self.pub, bad)
        for field in ("transition", "signature", "archive_sha256"):
            changed = self.ledger("replaced", [{**self.row, field: "a"*64}])
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.review(changed, self.first)
        wrong = next(digest for digest in u.LOADERS if digest != u.CONTROL)
        with patch.dict(u.CONTRACT, bootloader=wrong), self.assertRaises(ValueError):
            self.review()
        with self.assertRaises(ValueError):
            self.review(self.ledger("ambiguous", [self.row, self.row]))

    def test_explicit_withdrawal_not_implicit_cleanup(self):
        self.review()
        self.repo.publish(2)
        absent = self.ledger("absent", [])
        with self.assertRaisesRegex(ValueError, "dropped"):
            self.review(absent)
        decision = dict(transition=self.row["transition"], reason="lab support retired")
        withdrawn = self.ledger("withdrawn", [], [decision])
        self.repo.publish(3, extra=[self.repair])
        with self.assertRaisesRegex(ValueError, "withdrawn repair advertised"):
            self.review(withdrawn, self.first)
        self.repo.publish(4)
        result = self.review(withdrawn, self.first, self.export)
        self.assertEqual(result["withdrawn"], 1)
        self.assertEqual(result["archives"], [])
        self.assertFalse((self.export/self.repair.name).exists())
        self.assertTrue(self.repair.is_file())  # an export never deletes the source
        with self.assertRaisesRegex(ValueError, "withdrawal history changed"):
            self.review(self.first)
        with self.assertRaises(ValueError):
            self.review(self.ledger("no-reason", [], [{**decision, "reason": ""}]), self.first)

    def test_support_cache_loss_does_not_silently_reenroll(self):
        self.review()
        (self.cache/"support.json").unlink()
        with self.assertRaisesRegex(ValueError, "missing support history"):
            self.review()
        self.assertEqual(self.review(previous=self.first)["supported"], 1)
        self.assertTrue((self.cache/"support.json").is_file())

    def test_archive_must_match_the_complete_transition(self):
        # A trusted test signer can produce another valid transition to
        # exactly the same target inventory. Its base is different.
        other = u.signed_transition(self.bundle, self.pub)
        other["base"]["release"] = "v0"
        body = u.encode(other)
        signature = subprocess.check_output(["openssl", "dgst", "-sha256", "-sign", self.key],
                                            input=body)
        bad = self.work/self.repair.name
        with ZipFile(self.repair) as src, ZipFile(bad, "w") as dst:
            for name in src.namelist():
                entry = {"update.json": body, "update.sig": signature}.get(name)
                dst.writestr(name, src.read(name) if entry is None else entry)
        with self.assertRaisesRegex(ValueError, "wrong installed base"):
            retention.entry(self.receipt, self.pub, bad)

    def test_bootstrap_copy_is_checked_despite_independent_pin(self):
        original = retention.copy

        def interrupted(source, dest):
            original(source, dest)
            if source == self.root:
                dest.write_bytes(b"short bootstrap copy")

        with patch.object(retention, "copy", interrupted), \
                self.assertRaisesRegex(ValueError, "different exported root"):
            self.review(export=self.export)
        self.assertFalse(self.export.exists())
        self.assertEqual(self.review(export=self.export)["supported"], 1)

    def test_interrupted_history_write_keeps_a_restart_floor(self):
        record = retention.record_support

        def interrupted(path, data):
            if path.name == "support.floor.json":
                raise OSError("failed second support write")
            record(path, data)

        with patch.object(retention, "record_support", interrupted), self.assertRaises(OSError):
            self.review(export=self.export)
        self.assertFalse(self.export.exists())
        with self.assertRaisesRegex(ValueError, "missing support history"):
            self.review()
        with self.assertRaisesRegex(ValueError, "dropped"):
            self.review(self.ledger("dropped", []), self.first)
        self.assertEqual(self.review(previous=self.first)["supported"], 1)
        self.assertEqual((self.cache/"support.floor.json").read_bytes(), self.first.read_bytes())

    def test_failed_copy_cannot_publish_a_partial_export(self):
        original = retention.copy

        def interrupted(source, dest):
            original(source, dest)
            if source == self.repair:
                dest.write_bytes(b"interrupted copy")

        with patch.object(retention, "copy", interrupted), \
                self.assertRaises(tests.exceptions.LengthOrHashMismatchError):
            self.review(export=self.export)
        self.assertFalse(self.export.exists())
        self.assertEqual(self.review(export=self.export)["supported"], 1)


if __name__ == "__main__":
    unittest.main()
