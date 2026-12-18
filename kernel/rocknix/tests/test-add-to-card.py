#!/usr/bin/env python3
"""Offline browser regression for two consecutive add-on exports."""

import io
import json
from pathlib import Path
import sys
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "configurator"))
try:
    import test_chooser as chooser
except unittest.SkipTest as error:
    print(f"SKIP: {error}")
    sys.exit(77)


class AddToCard(chooser.Chooser):
    def test_consecutive_exports_fetch_only_new_providers(self):
        assets = {
            "core-gambatte": b"already on the card",
            "mpv": b"first add-on",
            "core-mgba": b"second add-on",
        }
        manifest = dict(schema=1, release="v1", packs={})
        for provider, body in assets.items():
            name = provider + ".birdpack"
            manifest["packs"][provider] = chooser.asset(name, body)
            self.files["packs/" + name] = body
        self.files["packs/packs-manifest.json"] = manifest
        original = dict(chooser.OLD, background="bird-theme", backgroundColor="#123456", menu="list")
        self.open("#add")

        def extend(cfg, picks, fetch, expected_options, expected_packs):
            self.upload(cfg, "#addon-file")
            selected = self.option(cfg["options"][0])
            chooser.expect(selected).to_be_checked()
            chooser.expect(selected).to_be_disabled()
            for choice in picks:
                self.option(choice).check()
            self.requests.clear()
            with ZipFile(io.BytesIO(self.download())) as archive:
                self.assertIsNone(archive.testzip())
                self.assertEqual([name for name in archive.namelist() if name.endswith(".birdpack")],
                                 [f"BIRD-DATA/Bird/packs/{fetch}.birdpack"])
                self.assertEqual(archive.read(f"BIRD-DATA/Bird/packs/{fetch}.birdpack"), assets[fetch])
                merged = json.loads(archive.read("BIRD/bird-config.json"))
            self.assertEqual([name for name in self.requests if name.endswith(".birdpack")],
                             [f"packs/{fetch}.birdpack"])
            self.assertEqual(set(merged["options"]), set(expected_options))
            self.assertEqual(merged["packs"], sorted(expected_packs))
            for field in ("schema", "release", "preset", "background", "backgroundColor", "menu"):
                self.assertEqual(merged[field], cfg[field])
            return merged

        first = extend(original, ["music"], "mpv",
                       ["sys-gb", "music"], ["core-gambatte", "mpv"])
        # Reopen the exported config. Movies shares MPV, so only mGBA downloads.
        extend(first, ["movies", "sys-gba"], "core-mgba",
               ["sys-gb", "music", "movies", "sys-gba"],
               ["core-gambatte", "mpv", "core-mgba"])


if __name__ == "__main__":
    suite = unittest.TestSuite([AddToCard("test_consecutive_exports_fetch_only_new_providers")])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if result.skipped:
        print(f"SKIP: {result.skipped[0][1]}")
        sys.exit(77)
    sys.exit(not result.wasSuccessful())
