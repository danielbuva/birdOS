#!/usr/bin/env python3
"""Offline A53 search, correctness, final-code and evidence tests."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/a53"))
import device
import layout
import tune


class Layout(unittest.TestCase):
    def test_signed_offsets_and_calls(self):
        # B +8, BL +4, CBNZ -8, B.eq -4, TBZ -8
        edges = layout.branches(struct.pack("<5I", 0x14000002, 0x94000001,
                                           0xb5ffffc0, 0x54ffffe0, 0x3607ffc0), 0x204)
        self.assertEqual(edges, dict(calls=[0x20c], backward=[0x204, 0x20c],
                                     targets=[0x204, 0x20c]))
        with self.assertRaises(ValueError):
            layout.elf(b"not an image")

    def test_real_worker(self):
        clang = shutil.which(tune.CLANG) or shutil.which("clang")
        lld = shutil.which(tune.LLD) or shutil.which("ld.lld")
        if not clang or not lld:
            self.skipTest("need Clang and LLD")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            subprocess.run([clang, "--target=aarch64-linux-gnu", "-Os", "-ffreestanding",
                            "-c", tune.SOURCE, "-o", path/"worker.o"], check=True)
            subprocess.run([lld, "-static", "-s", path/"worker.o", "-o", path/"worker"], check=True)
            report = layout.inspect(path/"worker")
            self.assertTrue(report["backward"])
            self.assertEqual(report["bytes"] % 4, 0)
            profile = {"worker": report.copy()}
            self.assertIn("reviewed bytes", layout.summary("worker", report, profile))
            # Surrounding bytes count even if the .text itself didn't move.
            with (path/"worker").open("ab") as dst:
                dst.write(b"x")
            self.assertIn("remeasure", layout.summary("worker", layout.inspect(path/"worker"), profile))

    def test_pinned_decoder_only(self):
        with self.assertRaises(ValueError):
            tune.decoder.proper("inline", bytes(411977))
        with self.assertRaises(ValueError):
            tune.decoder.layout(bytes(292168), 2)
        with self.assertRaises(ValueError):
            tune.copy_cases(None, bytes(292168))
        code = bytearray(292168)
        code[0x2c6e0] = 1
        code[0x32000] = 2
        moved = tune.decoder.layout(code, 4)
        self.assertEqual((moved[0x6e4], moved[0x6000]), (1, 2))

    def test_guard_and_recovery(self):
        with patch.object(device.Path, "read_text", return_value="65000"):
            with self.assertRaises(RuntimeError):
                device.conditions()
        with self.assertRaises(ValueError), tempfile.TemporaryDirectory() as tmp:
            lab = Path(tmp)
            (lab/"B").mkdir()
            (lab/"B/area.bin").write_bytes(b"wrong")
            tune.preflight(lab)

    def test_only_loader_changes_in_live_prefix(self):
        with tempfile.TemporaryDirectory() as tmp:
            lab = Path(tmp)
            (lab/"B").mkdir()
            (lab/"placement-a").mkdir()
            area = b"control".ljust(1 << 20, b"\0")
            prefix = (bytes(8192) + area).ljust(16 << 20, b"\0")
            (lab/"B/area.bin").write_bytes(area)
            (lab/"B/prefix.bin").write_bytes(prefix)
            (lab/"placement-a/control.bin").write_bytes(b"control")
            (lab/"placement-a/inline.bin").write_bytes(b"inline!")
            with patch.object(tune.decoder, "proper"):
                self.assertEqual(tune.expected_prefix(lab),
                                 layout.sha(prefix.replace(b"control", b"inline!")))
                (lab/"B/area.bin").write_bytes(area[:-1] + b"x")
                with self.assertRaises(ValueError):
                    tune.expected_prefix(lab)


class Evidence(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cache = Path(self.tmp.name)
        self.cases = [dict(name=name) for name in ("a", "b")]
        self.rows = [dict(name=n, round=i, temp=[38000, 39000], pmu={},
                          ns=99_000_000 if i == 0 else 1_000_000)
                     for i, names in enumerate(("ab", "ba", "ab")) for n in names]
        self.plan = dict(cases=self.cases, pairs=1, kind="restore")

    def test_warmup_order_partial_and_tails(self):
        tune.validate(self.plan, self.rows)
        self.assertEqual(tune.compare(self.rows, "a")["median"], 1)
        for change in (dict(ns=0), dict(ns=float("nan")), dict(temp=[30000,65000]),
                       dict(name="a"), dict(round=0)):
            broken = self.rows.copy()
            broken[2] = dict(broken[2], **change)
            with self.assertRaises(ValueError):
                tune.validate(self.plan, broken)
        with self.assertRaises(ValueError):
            tune.validate(self.plan, self.rows[:-1])
        slow = self.rows.copy()
        slow[-1] = dict(slow[-1], ns=20_000_000)
        with redirect_stdout(io.StringIO()) as log:
            result = tune.report(slow, self.plan, self.rows)
        self.assertIn("ADVISORY", log.getvalue())
        self.assertEqual(result["b"]["high"], 20)

    def test_resumption_and_invalidation(self):
        args = SimpleNamespace(cache=self.cache, repeat=False, pairs=1, no_pmu=False)
        env = dict(hwdb="fixture", khz=480000)
        with patch.object(tune.subprocess, "check_output", return_value="fixture"):
            search = tune.Search(args, self.cache, "boot", env)
        def screen(data=b"image"):
            return search.block("restore", self.cases, {"app": data}, "prediction")
        with patch.object(tune, "execute", return_value=self.rows) as run, redirect_stdout(io.StringIO()):
            screen()
            screen()
            self.assertEqual(run.call_count, 1)
            screen(b"moved")
            env["khz"] += 1
            screen()
            search.identity["tools"]["clang"] = "another compiler"
            screen()
            self.cases[0]["flags"] = ["-O3"]
            screen()
            self.assertEqual(run.call_count, 5)
            args.repeat = True
            run.side_effect = RuntimeError("transport")
            with self.assertRaises(RuntimeError):
                screen()
            args.repeat = False
            screen()
            self.assertEqual(run.call_count, 6)
            for path in self.cache.glob("*.json"):
                doc = json.loads(path.read_bytes())
                doc["rows"].pop()
                path.write_text(json.dumps(doc))
            with self.assertRaises(ValueError):
                screen()

    def test_noise_aware_parent_selection(self):
        s = {"fast": dict(median=5, mad=2, high=11),
             "steady": dict(median=6, mad=0, high=7), "cc": dict(median=6, mad=1, high=7)}
        self.assertEqual(tune.choose(s, ["fast", "steady"], ["cc"]), ["steady", "cc"])

    def test_profile_orders_measured_intervals(self):
        bench = SimpleNamespace(read_samples=lambda _: [dict(metrics=dict(
            release_hashes=73, counter_minus_boottime=1400, systemd_hwdb=620,
            usable=204, launcher_start=202))], boot_stats=lambda _: {})
        with patch.object(tune, "import_module", return_value=bench), redirect_stdout(io.StringIO()):
            self.assertEqual(tune.profile(None), ["decode", "restore", "hash", "render"])

    def test_decoder_and_subtiming_checks(self):
        copy = dict(self.plan, kind="copy", cases=[dict(c, pc=0x22e8) for c in self.cases])
        tune.validate(copy, [dict(r, pc=0x2e8) for r in self.rows])
        with self.assertRaises(ValueError):
            tune.validate(copy, [dict(r, pc=0x2ec) for r in self.rows])
        plan = dict(self.plan, kind="decode", cases=[dict(c, pc=0x10004, copy=True) for c in self.cases])
        rows = [dict(r, pc=4, copy_ns=1) for r in self.rows]
        tune.validate(plan, rows)
        for change in (dict(copy_ns=0), dict(copy_ns=1000000), dict(pc=8)):
            with self.assertRaises(ValueError):
                tune.validate(plan, rows[:-1]+[dict(rows[-1], **change)])


if __name__ == "__main__":
    unittest.main()
