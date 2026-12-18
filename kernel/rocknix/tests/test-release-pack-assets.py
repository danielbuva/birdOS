#!/usr/bin/env python3
"""Host-only release pack and draft upload checks; never talk to GitHub."""
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

TOOL = Path(__file__).resolve().parents[3] / "tools/system/release-pack-assets.py"
helper = runpy.run_path(str(TOOL))
TAG = "v6.23-lab"
PID = "core-gambatte"
MANIFEST = helper["MANIFEST"]


class Assets(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        payload = b"fake pack for host checks"
        self.file = self.root / f"{PID}.birdpack"
        self.file.write_bytes(payload)
        self.info = {"file": self.file.name, "bytes": len(payload),
                     "sha256": hashlib.sha256(payload).hexdigest()}
        self.write_manifest()

    def write_manifest(self):
        (self.root / MANIFEST).write_text(json.dumps(
            {"release": TAG, "schema": 1, "packs": {PID: self.info}}))

    def check(self, tag=TAG, only=(PID,)):
        return helper["checked_assets"](self.root, tag, only)

    def test_read_only_cli_and_exact_inventory(self):
        run = subprocess.run([sys.executable, str(TOOL), "--tag", TAG,
                              "--out", str(self.root), "--only", PID],
                             check=True, capture_output=True, text=True)
        self.assertIn("no upload", run.stdout)
        self.assertEqual(self.check(), [self.file, self.root / MANIFEST])
        with self.assertRaisesRegex(ValueError, "release"):
            self.check(tag="v6.23-other")
        with self.assertRaisesRegex(ValueError, "approved"):
            self.check(only=("core-fake",))
        (self.root / "unapproved.birdpack").touch()
        with self.assertRaisesRegex(ValueError, "unexpected files"):
            self.check()

    def test_build_entry_point_stages_exact_assets(self):
        system = self.root / "system"
        core = system / "usr/lib/libretro/gambatte_libretro.so"
        core.parent.mkdir(parents=True)
        core.write_bytes(b"test core")
        core.with_suffix(".info").write_bytes(b"test metadata")
        compressor = self.root / "mksquashfs-fixture"
        # Exercise the actual pack builder with a deterministic substitute
        # for mksquashfs; validate the embedded release before making output.
        compressor.write_text(
            '#!/bin/sh\nset -eu\n'
            'grep -Fx "release\tv6.23-lab" "$1/pack.tsv" >/dev/null\n'
            'cat "$1/pack.tsv" >"$2"\n')
        compressor.chmod(0o755)
        out = self.root / "assets"
        subprocess.run([sys.executable, str(TOOL), "--tag", TAG, "--out", str(out),
                        "--system-root", str(system), "--only", PID,
                        "--mksquashfs", str(compressor)], check=True, capture_output=True, text=True)
        self.assertEqual([p.name for p in helper["checked_assets"](out, TAG, [PID])],
                         [self.file.name, MANIFEST])

    def test_bad_bytes_and_symlink_refused(self):
        self.file.write_bytes(b"X" * self.info["bytes"])
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            self.check()
        self.file.unlink()
        self.file.symlink_to(self.root / MANIFEST)
        with self.assertRaisesRegex(ValueError, "regular asset"):
            self.check()

    def test_dead_or_ambiguous_manifest_refused(self):
        (self.root / MANIFEST).write_text('{"schema":1,"schema":1}')
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.check()
        self.info["file"] = "../" + self.file.name
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "unexpected asset name"):
            self.check()

    def asset_row(self, name):
        path = self.root/name
        return {"name": name, "state": "uploaded", "size": path.stat().st_size,
                "digest": "sha256:"+helper["sha256"](path)}

    def test_upload_gates_on_draft_and_puts_manifest_last(self):
        assets = self.check()
        seen = []
        known = set()
        is_draft = True

        def fake_run(cmd, **kwargs):
            self.assertEqual(cmd[:2], ["gh", "release"])
            self.assertTrue(kwargs["check"])
            self.assertEqual(cmd[3:6], [TAG, "--repo", helper["REPO"]])
            seen.append(cmd[2])
            if cmd[2] == "view":
                return SimpleNamespace(stdout=json.dumps({
                    "isDraft": is_draft, "tagName": TAG,
                    "assets": [self.asset_row(name) for name in sorted(known)]}))
            self.assertEqual(cmd[2], "upload")
            self.assertNotIn("--clobber", cmd)
            if MANIFEST in {Path(a).name for a in cmd[6:]}:
                self.assertIn(self.file.name, known)
            known.update(Path(a).name for a in cmd[6:])

        helper["upload_draft"](TAG, assets, run=fake_run)
        self.assertEqual(seen, ["view", "upload", "view", "upload", "view"])
        self.assertEqual(known, {self.file.name, MANIFEST})
        with self.assertRaisesRegex(ValueError, "no overwrite"):
            helper["upload_draft"](TAG, assets, run=fake_run)
        known.clear()
        is_draft = False
        with self.assertRaisesRegex(ValueError, "existing draft"):
            helper["upload_draft"](TAG, assets, run=fake_run)
        self.assertEqual(seen.count("upload"), 2)

    def test_bad_server_metadata_blocks_the_manifest_or_reports_failure(self):
        assets = self.check()
        for filename, field, bad, count in (
            (self.file.name, "digest", "sha256:" + "0"*64, 1),
            (self.file.name, "digest", None, 1),
            (self.file.name, "state", "starter", 1),
            (self.file.name, "size", self.info["bytes"] + 1, 1),
            (MANIFEST, "digest", "sha256:" + "0"*64, 2),
        ):
            uploaded = set()
            uploads = []

            def fake_run(cmd, **kwargs):
                if cmd[2] == "upload":
                    names = {Path(a).name for a in cmd[6:]}
                    uploaded.update(names)
                    uploads.append(names)
                    return
                rows = [self.asset_row(name) for name in sorted(uploaded)]
                for row in rows:
                    if row["name"] == filename:
                        row[field] = bad
                return SimpleNamespace(stdout=json.dumps(
                    {"isDraft": True, "tagName": TAG, "assets": rows}))

            with self.subTest(filename=filename, field=field, value=bad):
                with self.assertRaisesRegex(ValueError, "asset state, size or SHA-256"):
                    helper["upload_draft"](TAG, assets, run=fake_run)
                self.assertEqual(len(uploads), count)
                self.assertEqual(MANIFEST in uploaded, count == 2)

    def test_unapproved_pages_asset_is_rejected_at_every_check(self):
        assets = self.check()
        for inject_on_check in (None, 1, 2, 3):
            uploaded = set()
            checks = 0
            uploads = []

            def fake_run(cmd, **kwargs):
                nonlocal checks
                if cmd[2] == "upload":
                    names = {Path(a).name for a in cmd[6:]}
                    uploaded.update(names)
                    uploads.append(names)
                    return
                checks += 1
                rows = [{"name": "birdOS.img.gz"}]
                rows.extend(self.asset_row(name) for name in sorted(uploaded))
                if checks == inject_on_check:
                    rows.append({"name": "unapproved.birdpack"})
                return SimpleNamespace(stdout=json.dumps(
                    {"isDraft": True, "tagName": TAG, "assets": rows}))

            with self.subTest(inject_on_check=inject_on_check):
                if inject_on_check is None:
                    helper["upload_draft"](TAG, assets, run=fake_run)
                    self.assertEqual(uploads, [{self.file.name}, {MANIFEST}])
                else:
                    with self.assertRaisesRegex(ValueError, "Pages pack|pack inventory"):
                        helper["upload_draft"](TAG, assets, run=fake_run)
                    self.assertEqual(len(uploads), inject_on_check - 1)

    def test_partial_upload_never_offers_manifest(self):
        assets = self.check()
        uploads = []
        def fake_run(cmd, **kwargs):
            if cmd[2] == "view":
                return SimpleNamespace(stdout=json.dumps({"isDraft": True, "tagName": TAG, "assets": []}))
            uploads.append(cmd)
            raise subprocess.CalledProcessError(1, cmd)
        with self.assertRaises(subprocess.CalledProcessError):
            helper["upload_draft"](TAG, assets, run=fake_run)
        self.assertEqual(len(uploads), 1)
        self.assertNotIn(str(self.root / MANIFEST), uploads[0])


if __name__ == "__main__":
    unittest.main()
