#!/usr/bin/env python3
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[3] / "tools/a53/psp_gpu_usage.py"
spec = importlib.util.spec_from_file_location("psp_gpu_usage", TOOL)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def fd(name="ppsspp", pid=12, number=4, client=7, ns=100, cycles=200):
    out = f"BIRD_DRM_FD {name} {pid} {number}\ndrm-driver:\tpanfrost\ndrm-client-id:\t{client}\n"
    if ns is not None:
        out += f"drm-engine-fragment:\t{ns} ns\n"
    if cycles is not None:
        out += f"drm-cycles-fragment:\t{cycles}\n"
    return out + "drm-curfreq-fragment:\t600000000 Hz\n"


def shot(when, *records):
    return f"BIRD_DRM_SNAPSHOT {when}\n" + "".join(records)


class GpuUsage(unittest.TestCase):
    def test_delta_and_missing_engine(self):
        r = mod.compare(shot("2.00", fd()), shot("32.00", fd(ns=180, cycles=230)))
        self.assertEqual(r["snapshot_interval_seconds"], 30)
        e = r["clients"][0]["engines"]
        self.assertEqual(e["fragment"]["estimated_engine_ns"], 80)
        self.assertEqual(e["fragment"]["estimated_cycles"], 30)
        self.assertIsNone(e["vertex-tiler"]["estimated_cycles"])

    def test_aliases_deduplicated_and_shared(self):
        a = shot(1, fd(), fd(number=5, ns=120), fd(name="bird-kiosk", pid=13, ns=110))
        b = shot(31, fd(ns=155), fd(number=5, ns=170), fd(name="bird-kiosk", pid=13, ns=160))
        r = mod.compare(a, b)["clients"]
        self.assertEqual(len(r), 1)
        self.assertTrue(r[0]["shared"])
        self.assertEqual(r[0]["fds_before_after"], [3, 3])
        self.assertEqual(r[0]["engines"]["fragment"]["estimated_engine_ns"], 50)

    def test_separate_clients(self):
        r = mod.compare(shot(1, fd(), fd(name="bird-kiosk", pid=13, client=8)),
                        shot(31, fd(ns=110), fd(name="bird-kiosk", pid=13, client=8, ns=200)))
        self.assertEqual([c["engines"]["fragment"]["estimated_engine_ns"] for c in r["clients"]], [10, 100])
        self.assertFalse(any(c["shared"] for c in r["clients"]))

    def test_frequency_only_is_not_zero_utilization(self):
        r = mod.compare(shot(1, fd(ns=None, cycles=None)), shot(31, fd(ns=None, cycles=None)))
        self.assertIsNone(r["clients"][0]["engines"]["fragment"]["estimated_engine_ns"])

    def test_changed_identity_and_counter_regression(self):
        for b in (shot(31, fd(client=8)), shot(31, fd(pid=99)), shot(31, fd(ns=90))):
            with self.assertRaises(ValueError):
                mod.compare(shot(1, fd()), b)

    def test_cli_read_only(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d)/"a.txt", Path(d)/"b.txt"
            a.write_text(shot(1, fd()))
            b.write_text(shot(31, fd(ns=130)))
            before = (a.read_bytes(), b.read_bytes())
            out = subprocess.check_output([sys.executable, "-B", TOOL, a, b], text=True)
            self.assertEqual(json.loads(out)["clients"][0]["engines"]["fragment"]["estimated_engine_ns"], 30)
            self.assertEqual((a.read_bytes(), b.read_bytes()), before)


if __name__ == "__main__":
    unittest.main()
