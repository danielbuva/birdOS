#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Change one part of a synthetic diagnostic and require --identical to fail."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

from PIL import Image

import compare


def observation(work, spec, color=0):
    work.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (4, 2), (color, 0, 0))
    image.save(work / "picture.png")
    return dict(status="FAIL", detail="Failed test 1", runs=20,
                options=spec["options"].copy(), picture_size=list(image.size),
                picture_sha256=hashlib.sha256(image.tobytes()).hexdigest())


class IdenticalTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.out = Path(scratch.name)
        self.case = compare.CASES[0]
        self.name = self.case["id"]
        self.runs = [{self.name: {side: observation(self.path(n, side), self.case)
                                  for side in ("before", "after")}} for n in (1, 2)]
        self.last = self.runs[1][self.name]["after"]

    def path(self, n, side):
        return self.out / f"run-{n}" / (self.name.replace("/", "-") + "-" + side)

    def errors(self):
        return compare.identity_errors([self.case], self.runs, self.out)

    def test_unchanged_failure_and_pass(self):
        self.assertEqual(self.errors(), [])
        for report in self.runs:
            for row in report[self.name].values():
                row.update(status="PASS", detail="Success")
        self.assertEqual(self.errors(), [])

    def test_missing_case_side_or_repeat(self):
        self.assertTrue(compare.identity_errors([], [{}, {}], self.out))
        self.assertTrue(compare.identity_errors([self.case], self.runs[:1], self.out))
        self.runs[1][self.name].pop("after")
        self.assertTrue(self.errors())
        self.runs[1].clear()
        self.assertTrue(self.errors())

    def test_unfinished_or_incomplete_even_if_repeated(self):
        for change in (dict(status="BLOCKED"), dict(status="UNRESOLVED"), dict(status="ERROR"),
                       dict(detail=""), dict(options={}), dict(runs=0), dict(runs=self.case["frames"] + 1),
                       dict(picture_size=[2, 4]), dict(picture_sha256="0" * 64)):
            with self.subTest(change=change):
                runs = [{self.name: {s: {**row, **change} for s, row in r[self.name].items()}}
                        for r in self.runs]
                self.assertTrue(compare.identity_errors([self.case], runs, self.out))
        self.last.pop("picture_sha256")
        self.assertTrue(self.errors())

    def test_last_repeat_differs_even_with_matching_table(self):
        for field, value in (("detail", "Failed\ttest 1"), ("runs", 21),
                             ("picture_sha256", "0" * 64), ("picture_size", [2, 4])):
            with self.subTest(field=field):
                old = self.last[field]
                self.last[field] = value
                self.assertEqual(compare.table(self.runs[0]), compare.table(self.runs[1]))
                self.assertTrue(self.errors())
                self.last[field] = old

    def test_pngs_must_exist_and_match_their_reports_and_each_other(self):
        path = self.path(2, "after")
        picture = path / "picture.png"
        picture.rename(path / "absent")
        self.assertTrue(self.errors())
        picture.write_bytes(b"not an image")
        self.assertTrue(self.errors())
        changed = observation(path, self.case, color=1)
        self.assertTrue(self.errors())
        self.last.update(changed)
        self.assertTrue(self.errors())
        self.last.update(observation(path, self.case))
        Image.new("RGB", (4, 2)).save(picture, compress_level=0)
        self.assertTrue(self.errors())

    def test_cli_rejects_even_a_repeatable_improvement_only_when_requested(self):
        def improved(binary, spec, assets, work):
            row = observation(work, spec)
            if work.name.endswith("-after"):
                row.update(status="PASS", detail="Success")
            return row

        for strict in (False, True):
            out = self.out / ("strict" if strict else "default")
            args = ["compare.py", str(out), "--cache", str(self.out / "cache"),
                    "--before-dir", str(self.out), "--after-dir", str(self.out),
                    "--repo", str(self.out / "repo"), "--case", self.name]
            if strict:
                args.append("--identical")
            with (mock.patch.object(sys, "argv", args),
                  mock.patch.object(compare, "materialize", return_value={}),
                  mock.patch.object(compare, "run_one", side_effect=improved),
                  contextlib.redirect_stdout(io.StringIO())):
                self.assertEqual(compare.main(), 2 if strict else 0)
            summary = json.loads((out / "summary.json").read_text())
            self.assertEqual(bool(summary.get("identity_errors")), strict)


if __name__ == "__main__":
    unittest.main()
