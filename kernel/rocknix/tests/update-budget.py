#!/usr/bin/env python3
"""Explicit, disk-heavy host rehearsal for proposed layout-A update budgets.

Runs on temporary directories, never on mounted card volumes. Only the two
synthetic OS artifact triples are substituted; the usual test signers, update
validation and TUF paths are exercised. Uses a few GiB of temporary space.
"""
import importlib
import os
import shutil
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import patch

fixtures = importlib.import_module("test-offline")
transport = importlib.import_module("test-delivery")
import delivery
import offline as u
import retention

MIB = 1 << 20
SYSTEM_BYTES = 354_856_960
DIAGNOSTIC_KERNEL = 62 * MIB
ORDINARY_KERNEL = 8_505_290
BOOT_REST = 1_942_431
BOOT_FILES = 79
DIAGNOSTIC_128_FREE = 66_153_472


def resize(path, length):
    """Sparse input bytes; copied archives and stages still use real writes."""
    with path.open("r+b") as out:
        out.truncate(length)


def sized_release(boot, runtime, name, options, kernel_bytes):
    fixtures.fixture(boot, runtime, name, options)
    resize(boot/"KERNEL", kernel_bytes)
    resize(runtime/u.SYSTEM, SYSTEM_BYTES)
    manifest = boot/"deploy-manifest.tsv"
    rows = [row.split("\t") for row in manifest.read_text().splitlines()
            if not row.startswith("file\t")]
    for row in rows:
        if row[0] == "input" and row[1] in (u.SYSTEM, "KERNEL"):
            size, sha = u.record((runtime if row[1] == u.SYSTEM else boot)/row[1])
            row[3:5] = str(size), sha
    padding = boot/"bird/budget-pad"
    padding.write_bytes(b"x")
    for i in range(BOOT_FILES - len(u.inventory(boot))):
        (boot/f"bird/budget-{i:02}").write_bytes(b"x")

    def seal():
        files = ((k, size, sha) for k, (size, sha) in sorted(u.inventory(boot).items())
                 if k not in ("deploy-manifest.tsv", ".complete"))
        entries = rows + [["file", k, "644", str(size), sha] for k, size, sha in files]
        manifest.write_text("".join("\t".join(row)+"\n" for row in entries))
        (boot/".complete").write_text(u.record(manifest)[1])

    # The decimal size in the manifest takes a few bytes of its own.
    # Iterate until the inventory (including that manifest) hits the budget.
    for _ in range(4):
        seal()
        total = u.inventory(boot)
        delta = kernel_bytes + BOOT_REST - sum(size for size, _ in total.values())
        if not delta:
            assert len(total) == BOOT_FILES
            break
        resize(padding, padding.stat().st_size + delta)
    else:
        raise AssertionError("synthetic boot inventory did not converge")
    return tuple(u.record(p)[1] for p in (boot/"KERNEL", boot/"dtb.img", runtime/u.SYSTEM))


class Budget(fixtures.UpdateFixture):
    def setUp(self):
        super().setUp()
        self.work = self.flash.parent
        self.base_paths = u.paths(self.flash, self.data, "v1")
        self.new_paths = u.paths(self.flash, self.data, "v2")
        self.before_storage = u.record(self.data/u.STORAGE)
        self.config = self.data/"bird-config.json"
        self.config.write_bytes(b'{"user_choice":"keep"}\n')

    def prepare_size(self, size, loader):
        for name in ("update.json", "update.sig"):
            (self.bundle/name).unlink()
        new = (self.bundle/"boot", self.bundle/"runtime")
        for path in (*self.base_paths, *new):
            shutil.rmtree(path)
        pairs = {
            sized_release(*self.base_paths, "v1", ["music"], size),
            sized_release(*new, "v2", ["portmaster", "sys-gb"], size),
        }
        self.enterContext(patch.object(u, "PAIRINGS", pairs))
        self.enterContext(patch.dict(u.CONTRACT, bootloader=loader))
        self.base = u.current(self.flash, self.data)
        u.sign(self.flash, self.data, self.bundle, self.key)

    def thresholds(self, size, bundle, small_boot=None):
        args = (*self.args[:2], bundle, self.pub)
        expected_boot = size + BOOT_REST + BOOT_FILES * u.PER_FILE + u.MARGIN
        report = u.preflight(*args)
        self.assertEqual(report["boot"]["files_to_copy"], BOOT_FILES)
        self.assertEqual(report["boot"]["required_bytes"], expected_boot)
        data = report["runtime"]["required_bytes"]
        self.assertGreaterEqual(data, SYSTEM_BYTES + u.PER_FILE + u.MARGIN)
        expected = data + expected_boot  # directories share st_dev on this host
        print(f"boot payload={size + BOOT_REST} boot required={expected_boot} "
              f"DATA payload={report['runtime']['payload_bytes']} DATA required={data} "
              f"shared required={expected}", flush=True)
        self.assertEqual(u.preflight(*args, capacity=lambda _: expected), report)
        with self.assertRaisesRegex(ValueError, "insufficient runtime staging capacity"):
            u.install(*args, capacity=lambda _: data - 1)
        with self.assertRaisesRegex(ValueError, "insufficient boot staging capacity"):
            u.install(*args, capacity=lambda _: expected - 1)
        if small_boot is not None:
            with self.assertRaisesRegex(ValueError, "insufficient boot staging capacity"):
                u.install(*args, capacity=lambda _: data + small_boot)
        self.assertEqual(u.current(self.flash, self.data), self.base)
        for dest in self.new_paths:
            self.assertFalse(dest.exists() or u.staging(dest).exists())
        return expected

    def measure_fat(self, capacity, add_successor, stage_required):
        if os.environ.get("BIRD_BUDGET_FAT") != "1":
            return
        image = self.work/"BIRD.img"
        with image.open("wb") as out:
            out.truncate(capacity * MIB)
        try:
            subprocess.run(["mkfs.fat", "-F", "32", "-S", "512", "-s", "2",
                            "-n", "BIRD", image], check=True, stdout=subprocess.DEVNULL)
            env = {**os.environ, "LC_ALL": "C"}

            def mtool(name, *args):
                return subprocess.check_output([name, "-i", image, *args], text=True, env=env)

            def free():
                line = next(row for row in mtool("mdir", "::/").splitlines() if "bytes free" in row)
                return int("".join(line.split("bytes free")[0].split()))

            mtool("mmd", "::/bird-releases")
            mtool("mcopy", "-s", self.flash/"extlinux", "::/")
            mtool("mcopy", "-s", self.base_paths[0], "::/bird-releases/")
            before = free()
            self.assertEqual(before >= stage_required, add_successor)
            after = None
            if add_successor:
                mtool("mcopy", "-s", self.bundle/"boot", "::/bird-releases/v2")
                after = free()
            subprocess.run(["fsck.fat", "-n", image], check=True, stdout=subprocess.DEVNULL)
            print(f"FAT {capacity} MiB: before={before} after={after} "
                  f"preflight margin={before-stage_required}", flush=True)
        finally:
            image.unlink()

    def test_ordinary_update_budget(self):
        self.prepare_size(ORDINARY_KERNEL, u.CONTROL)
        self.measure_fat(128, True, ORDINARY_KERNEL + BOOT_REST + BOOT_FILES*u.PER_FILE + u.MARGIN)
        amount = self.thresholds(ORDINARY_KERNEL, self.bundle)
        u.install(*self.args, capacity=lambda _: amount)
        self.assertEqual(u.current(self.flash, self.data)["release"], "v2")
        u.revert(*self.args)
        self.assertEqual(u.current(self.flash, self.data), self.base)
        self.assertEqual(u.record(self.data/u.STORAGE), self.before_storage)
        self.assertEqual(self.config.read_bytes(), b'{"user_choice":"keep"}\n')

    def test_maximum_size_delivery_and_retention(self):
        # Select a known wider lab limit in the fixture. Do not assert that
        # any installed loader accepts this synthetic pair.
        loader = next(key for key, size in u.LOADERS.items() if size == DIAGNOSTIC_KERNEL)
        self.prepare_size(DIAGNOSTIC_KERNEL, loader)
        boot_required = DIAGNOSTIC_KERNEL + BOOT_REST + BOOT_FILES*u.PER_FILE + u.MARGIN
        self.measure_fat(128, False, boot_required)
        self.measure_fat(192, True, boot_required)
        channel = self.work/"channel"
        channel.mkdir()
        moving = delivery.pack(self.bundle, self.pub, channel)
        repair = delivery.pack(self.bundle, self.pub, channel, repair=True)
        repo = transport.Repository(channel, moving)
        root = self.work/"approved-root"
        shutil.copyfile(channel/"1.root.json", root)
        repo.publish(1, extra=[repair])

        receipt = self.work/u.record(self.bundle/"update.json")[1]
        receipt.mkdir()
        for name in ("update.json", "update.sig"):
            shutil.copyfile(self.bundle/name, receipt/name)
        row = retention.entry(receipt, self.pub, repair)
        ledger = self.work/"support-ledger.json"
        ledger.write_bytes(u.encode(dict(schema=retention.SCHEMA, supported=[row], withdrawn=[])))
        cache = self.work/"review-cache"
        reviewed = retention.review(ledger, None, self.pub, root, cache, channel)
        self.assertEqual(reviewed["archives"], [repair.name])
        repo.rotate(2)
        repo.publish(2, extra=[repair])
        export = self.work/"export"
        reviewed = retention.review(ledger, ledger, self.pub, root, cache, channel, export=export)
        self.assertEqual(reviewed["root"], 2)
        self.assertEqual(u.record(export/repair.name), u.record(repair))

        output = self.work/"received"
        args = (self.flash, self.data, self.pub, root, self.work/"client", None, output)
        info = transport.TargetFile.from_file(moving.name, str(moving), ["sha256"])
        size = info.length
        print(f"ZIP={size} fresh receive={2*size + delivery.MARGIN} "
              f"offline import={size + delivery.MARGIN}", flush=True)
        for asset, threshold in ((None, 2*size + delivery.MARGIN),
                                 (export/moving.name, size + delivery.MARGIN)):
            with patch("delivery.shutil.disk_usage", return_value=SimpleNamespace(free=threshold-1)):
                with self.assertRaisesRegex(ValueError, "insufficient download space"):
                    delivery.prepare(output, info, asset)
            with patch("delivery.shutil.disk_usage", return_value=SimpleNamespace(free=threshold)):
                delivery.prepare(output, info, asset)
        extracted = delivery.receive(*args, offline=export)
        amount = self.thresholds(DIAGNOSTIC_KERNEL, extracted, DIAGNOSTIC_128_FREE)
        install_args = (self.flash, self.data, extracted, self.pub)
        u.install(*install_args, capacity=lambda _: amount)
        u.install(*install_args, accept=True)
        self.assertTrue(all(not tree.exists() for tree in self.base_paths))

        # Retained immutable repair stays usable after the old tree is gone.
        (self.new_paths[1]/u.SYSTEM).write_bytes(b"needs repair")
        repaired = delivery.receive(self.flash, self.data, self.pub, root, self.work/"client",
                                    None, self.work/"repair-import", offline=export, receipt=receipt)
        u.restore(self.flash, self.data, repaired, self.pub, "v2")
        self.assertEqual(u.current(self.flash, self.data)["release"], "v2")
        self.assertEqual(u.record(self.data/u.STORAGE), self.before_storage)
        self.assertEqual(self.config.read_bytes(), b'{"user_choice":"keep"}\n')


if __name__ == "__main__":
    unittest.main()
