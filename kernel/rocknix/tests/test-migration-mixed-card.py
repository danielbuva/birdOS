#!/usr/bin/env python3
"""Ordinary mixed filesystem whole-card simulation; regular files only."""
import importlib.util
import json
from pathlib import Path
import shutil
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest

# Reuse existing card fixture geometry, helpers and authored fixture bytes.
spec = importlib.util.spec_from_file_location("bird_card_fixture",
                                              Path(__file__).with_name("test-migration-card.py"))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)
CLI, MIGRATE = fixture.CLI, fixture.MIGRATE
sys.path.insert(0, str(CLI.parent))
from exfat_projection import _library, project_exfat, REPO
from layout_probe import probe_image

TOOLS = fixture.TOOLS + ("mkfs.ext4", "e2fsck", "debugfs", "fsck.exfat")
MISSING = [tool for tool in TOOLS if not shutil.which(tool)]
CARD_SIZE, MIB = fixture.CARD_SIZE, fixture.MIB
DATA_OFFSET, DATA_SIZE = fixture.DATA_OFFSET, fixture.DATA_SIZE


def tree(path, files):
    path.mkdir()
    for rel, payload in files.items():
        target = path / rel
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_bytes(payload)


def make_data(work, files, kind):
    work.mkdir()
    data = work / "data"
    tree(data, files)
    image = work / "data.img"
    if kind == "ext4":
        with image.open("xb") as output:
            output.truncate(DATA_SIZE)
        fixture.command("mkfs.ext4", "-F", "-q", "-L", "SHARE", "-d", data, image)
        fixture.command("e2fsck", "-fn", image)
    else:
        # Exactly the current project image writer, with actual partition LBA
        # and both checksummed boot regions supplied by the existing function.
        _, _, _, builder = _library(REPO)
        builder.exfat(work, SimpleNamespace(start=DATA_OFFSET // 512,
                                             length=DATA_SIZE // 512))
        fixture.command("fsck.exfat", "-n", image)
    return image


def mixed_card(path, files, kind):
    with path.open("xb") as card:
        card.truncate(CARD_SIZE)
    ptype = "83" if kind == "ext4" else "7"
    fixture.command("sfdisk", "--no-reread", "--no-tell-kernel", path,
                    data=("label: dos\nunit: sectors\n\n"
                          f"start={MIB // 512},size={DATA_SIZE // 512},type=c\n"
                          f"start={DATA_OFFSET // 512},size={DATA_SIZE // 512},type={ptype}\n"))
    boot = path.with_suffix(".boot.img")
    fixture.make_fat(boot, fixture.BOOT, "BOOT")
    data = make_data(path.with_suffix(".data"), files, kind)
    with path.open("r+b") as card:
        for partition, offset in ((boot, MIB), (data, DATA_OFFSET)):
            card.seek(offset)
            with partition.open("rb") as source:
                shutil.copyfileobj(source, card)
        card.seek(MIB // 2)
        card.write(fixture.PREFIX)
        card.seek(DATA_OFFSET + DATA_SIZE + MIB)
        card.write(fixture.TRAILER)


class MixedCard(unittest.TestCase):
    def setUp(self):
        scope = tempfile.TemporaryDirectory(prefix="bird-mixed-card-")
        self.addCleanup(scope.cleanup)
        self.root = Path(scope.name)
        self.source, self.seed = self.root / "source.img", self.root / "seed.img"
        self.backup, self.output = self.root / "backup", self.root / "result.img"

    def prepare(self, kind):
        mixed_card(self.source, fixture.SOURCE, kind)
        mixed_card(self.seed, fixture.SEED, "exfat")
        self.source_sha, self.seed_sha = fixture.digest(self.source), fixture.digest(self.seed)

    def run_card(self):
        import subprocess
        return subprocess.run([sys.executable, str(CLI), str(self.source), str(self.seed),
                               self.seed_sha, str(self.backup), str(self.output)],
                              text=True, capture_output=True)

    def unchanged(self):
        self.assertEqual(fixture.digest(self.source), self.source_sha)
        self.assertEqual(fixture.digest(self.seed), self.seed_sha)

    def success(self, kind):
        self.prepare(kind)
        from desktop import Workflow, ImageRehearsal, call_cli
        wizard = Workflow(rehearsal=ImageRehearsal(str(self.source), str(self.seed), self.seed_sha,
                                                   str(self.backup), str(self.output)))
        receipt = call_cli(wizard.arguments("rehearse-card")[1:], cli=CLI)
        wizard.completed("rehearse-card", receipt)
        self.assertEqual(wizard.verified, str(self.backup))
        self.assertTrue(receipt["verified"])
        self.assertTrue(receipt["original_image_preserved"])
        self.assertTrue(receipt["outside_extent_byte_exact"])
        self.assertEqual(receipt["source_filesystem"], kind)
        self.assertEqual(receipt["target_filesystem"], "exfat")
        self.assertIn("not timestamps", receipt["target_metadata"])
        self.assertEqual({row["status"] for row in receipt["partition_restore"]["files"]},
                         {"restored", "retained"})
        self.assertEqual(fixture.digest(self.backup / "source.img"), self.source_sha)
        fixture.command(sys.executable, CLI, "verify-backup", self.backup)
        manifest = json.loads((self.backup / "manifest.json").read_text())
        self.assertEqual({r["path"]: (self.backup / "objects" / r["sha256"]).read_bytes()
                          for r in manifest["files"]}, fixture.SOURCE)
        self.assertEqual(self.output.stat().st_size, CARD_SIZE)
        self.assertEqual(fixture.digest(self.output), receipt["output_sha256"])
        with self.seed.open("rb") as old, self.output.open("rb") as new:
            for start, end in ((0, DATA_OFFSET), (DATA_OFFSET + DATA_SIZE, CARD_SIZE)):
                old.seek(start)
                new.seek(start)
                for position in range(start, end, MIB):
                    size = min(MIB, end - position)
                    self.assertEqual(old.read(size), new.read(size))
        layout = probe_image(self.output)
        self.assertEqual(layout["status"], "partitioned")
        data = layout["partitions"][1]
        self.assertEqual(data["offset_bytes"], DATA_OFFSET)
        self.assertEqual(data["filesystem"]["type"], "exfat")
        self.assertEqual(data["filesystem"]["label"], "BIRD-DATA")
        result_data = self.root / "readback.img"
        fixture.extract(self.output, DATA_OFFSET, DATA_SIZE, result_data)
        fixture.command("fsck.exfat", "-n", result_data)

        # Verify the production writer's ordinary offset metadata in both
        # boot-region copies, not an inferred partition offset or new parser.
        with result_data.open("rb") as raw:
            first = raw.read(12 * 512)
            second = raw.read(12 * 512)
        self.assertEqual(first, second)
        self.assertEqual(struct.unpack_from("<Q", first, 64)[0], DATA_OFFSET // 512)
        readback = self.root / "readback"
        project_exfat(result_data, readback)
        self.assertEqual({p.relative_to(readback).as_posix(): p.read_bytes()
                          for p in readback.rglob("*") if p.is_file()},
                         dict(fixture.SEED, **fixture.PORTABLE))
        self.unchanged()

        # The complete single-card backup also supports explicit original-tree
        # recovery, including the saves deliberately held during migration.
        from desktop import Workflow, call_cli
        private = self.root / "private"
        private.mkdir()
        workflow = Workflow(backup=str(self.backup), volume_workspace=str(private))
        workflow.completed("verify", call_cli(workflow.arguments("verify")))
        inventory = call_cli(workflow.arguments("volume-inventory")[1:],
                             cli=CLI.with_name("inventory_volumes.py"))
        workflow.completed("volume-inventory", inventory)
        selected = [row for row in inventory["volumes"] if row["selected_data"]]
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0]["role"], "source")
        self.assertEqual(selected[0]["filesystem"]["type"], kind)
        workflow.volume_selection = next(choice for choice in workflow.volume_options if choice[3])
        recovered = self.root / "original-files"
        workflow.volume_target = str(recovered)
        preview = call_cli(workflow.arguments("volume-preview")[1:],
                           cli=CLI.with_name("recover_volume.py"))
        workflow.completed("volume-preview", preview)
        self.assertFalse(recovered.exists())
        self.assertTrue(workflow.ready("volume-apply"))
        outcome = call_cli(workflow.arguments("volume-apply")[1:],
                           cli=CLI.with_name("recover_volume.py"))
        workflow.completed("volume-apply", outcome)
        self.assertTrue(outcome["selected_data"])
        self.assertFalse(outcome["installed"])
        self.assertEqual({p.relative_to(recovered).as_posix(): p.read_bytes()
                          for p in recovered.rglob("*") if p.is_file()}, fixture.SOURCE)
        self.assertEqual(fixture.digest(self.backup / "source.img"), self.source_sha)
        self.assertEqual(fixture.digest(self.output), receipt["output_sha256"])
        self.unchanged()

    def test_ext4_source_exfat_target(self):
        self.success("ext4")

    def test_exfat_source_exfat_target(self):
        self.success("exfat")

    def test_existing_output_no_overwrite(self):
        self.prepare("ext4")
        self.output.write_bytes(b"previous result")
        result = self.run_card()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.output.read_bytes(), b"previous result")
        self.assertFalse(self.backup.exists())
        self.unchanged()


if __name__ == "__main__":
    if (sys.platform != "linux" or MISSING
            or importlib.util.find_spec("FATtools") is None):
        print("SKIP: simulated mixed card needs FATtools, Linux and filesystem tools")
        raise SystemExit(77)
    unittest.main()
