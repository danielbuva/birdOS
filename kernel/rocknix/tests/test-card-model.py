#!/usr/bin/env python3
"""The card splitter reads the build's model. The page pins the one it offers."""
import hashlib
import json
from pathlib import Path
import runpy
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT/"kernel/rocknix/provision"))
import card_parts
import device_model
import offline

check = runpy.run_path(str(ROOT/"configurator/check-card.py"))["check"]


class Sample:
    """A description in two nonadjacent clusters in the runtime folder."""
    cluster = 128

    def __init__(self, model, release="v1"):
        raw = json.dumps(dict(schema=offline.BUILD_SCHEMA, release=release, build=1,
                              contract=dict(model=model)), indent=4).encode()
        assert self.cluster < len(raw) <= self.cluster*2
        self.blocks = {7: raw[:self.cluster], 3: raw[self.cluster:].ljust(self.cluster, b"\0")}
        self.files = {"v1.build.json": ([], 0, 7, len(raw), False), "v1.build.sig": ([], 0, 9, 1, True)}

    def find(self, path):
        assert path == "Bird/runtime"
        return None, [2]

    def listing(self, clusters):
        assert clusters == [2]
        return self.files

    def chain(self, first, size, flat):
        assert first == 7 and not flat
        return [7, 3]

    def at(self, cluster):
        return cluster*self.cluster

    def read(self, at, size):
        assert at % self.cluster == 0 and size == self.cluster
        return self.blocks[at//self.cluster]


class Models(unittest.TestCase):
    def test_split_and_download(self):
        for device in (None, "rg35xxsp", "rg35xxh", "rgcubexx", "rg28xx"):
            model = device_model.model(device)
            other = None if device else "rg35xxsp"
            data = Sample(model)
            self.assertEqual(card_parts.image_model(data, "v1", device), model)
            with self.assertRaisesRegex(ValueError, "another handheld"):
                card_parts.image_model(data, "v1", other)
            with tempfile.TemporaryDirectory() as folder:
                plan = dict(name="v1", model=model, schema=1, parts=[], packs={}, tiles=[0, 128])
                raw = json.dumps(plan).encode()
                (Path(folder)/"card.json").write_bytes(raw)
                download = dict(release="v1", sha256=hashlib.sha256(raw).hexdigest())
                offer = dict(choices=[], cleared=[], download=download)
                self.assertEqual(check(Path(folder), offer, model=model), plan)
                with self.assertRaisesRegex(SystemExit, "another handheld"):
                    check(Path(folder), offer, model=device_model.model(other))
                if device:
                    with self.assertRaisesRegex(SystemExit, "another handheld"):
                        check(Path(folder), offer)

    def test_bad_or_missing_description(self):
        data = Sample(device_model.OURS, "v2")
        with self.assertRaisesRegex(ValueError, "another build"):
            card_parts.image_model(data, "v1", None)
        with self.assertRaisesRegex(ValueError, "no description"):
            card_parts.image_model(data, "v2", None)
        data.files.pop("v1.build.sig")
        with self.assertRaisesRegex(ValueError, "incomplete"):
            card_parts.image_model(data, "v1", None)
        data.files.clear()
        with self.assertRaisesRegex(ValueError, "needs a build description"):
            card_parts.image_model(data, "v1", None)
        self.assertIsNone(card_parts.image_model(data, "v1", None, unsigned_fixture=True))
        with self.assertRaisesRegex(ValueError, "needs a build description"):
            card_parts.image_model(data, "v1", "rg35xxsp", unsigned_fixture=True)


if __name__ == "__main__":
    unittest.main()
