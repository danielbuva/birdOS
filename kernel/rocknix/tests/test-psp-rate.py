#!/usr/bin/env python3
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
TOOL = ROOT / "tools/a53/psp_rate.py"
spec = importlib.util.spec_from_file_location("psp_rate", TOOL)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

# Authored ordinary fixture reproduces the pinned seed + launcher toggle,
# not a captured device profile.
SEED = "[Graphics]\nFrameSkip = 3\nAutoFrameSkip = False\nRenderDuplicateFrames = True\nVSyncInterval = False\n"


class PspRate(unittest.TestCase):
    def test_fixed_skip(self):
        result = mod.analyze(SEED)
        self.assertEqual(result["source_model"]["mode"], "fixed skipping")
        self.assertEqual(result["source_model"]["regular_flip_opportunity_draw_ratio"], "1/4")
        self.assertFalse(result["source_model"]["configured_duplicate_path"])
        self.assertTrue(result["settings"]["VerticalSync"]["value"])
        self.assertEqual(result["legacy_not_current_keys"][0]["key"], "vsyncinterval")

    def test_title_override_and_duplicate(self):
        result = mod.analyze(SEED, '[Graphics]\nFrameSkip = "0" # explicitly chosen\n')
        self.assertEqual(result["settings"]["FrameSkip"]["source"], "title")
        self.assertEqual(result["settings"]["AutoFrameSkip"]["source"], "global")
        self.assertEqual(result["source_model"]["mode"], "no configured skipping")
        self.assertTrue(result["source_model"]["configured_duplicate_path"])
        result = mod.analyze(SEED + "SkipBufferEffects = True\n", "[Graphics]\nFrameSkip = 0\n")
        self.assertFalse(result["source_model"]["configured_duplicate_path"])

    def test_adaptive_and_cleanup(self):
        r = mod.analyze(SEED + "SkipBufferEffects = True\n", "[Graphics]\nAutoFrameSkip = 1\n")
        self.assertEqual(r["source_model"]["mode"], "adaptive skipping")
        self.assertIsNone(r["source_model"]["regular_flip_opportunity_draw_ratio"])
        self.assertFalse(r["settings"]["SkipBufferEffects"]["value"])

    def test_global_cleanup_before_title(self):
        r = mod.analyze("[Graphics]\nAutoFrameSkip = True\nSkipBufferEffects = True\n", "[Graphics]\nAutoFrameSkip = False\n")
        self.assertFalse(r["settings"]["SkipBufferEffects"]["value"])
        self.assertEqual(r["settings"]["SkipBufferEffects"]["source"], "global post-load cleanup")

    def test_missing_and_explicit_user_choice(self):
        r = mod.analyze("[Graphics]\n", "[CPU]\nCPUSpeed = 333\n")
        self.assertEqual(r["settings"]["FrameSkip"]["value"], 0)
        self.assertEqual(r["settings"]["CPUSpeed"]["value"], 333)
        self.assertIsNone(r["settings"]["InternalResolution"]["value"])
        r = mod.analyze("[Graphics]\nFrameSkip = 2\n")
        self.assertEqual(r["source_model"]["regular_flip_opportunity_draw_ratio"], "1/3")
        self.assertEqual(r["settings"]["FrameSkip"]["source"], "global")

    def test_first_key_and_section(self):
        r = mod.analyze("[Graphics]\nFrameSkip = 3\nframeskip = 0\n[GRAPHICS]\nAutoFrameSkip = True\n")
        self.assertEqual(r["settings"]["FrameSkip"]["value"], 3)
        self.assertFalse(r["settings"]["AutoFrameSkip"]["value"])
        self.assertEqual(len(r["warnings"]), 2)

    def test_unreviewed_value(self):
        r = mod.analyze("[Graphics]\nFrameSkip = 3 unknown\n")
        self.assertEqual(r["source_model"]["mode"], "unknown")
        self.assertTrue(r["warnings"])

    def test_cli_never_writes(self):
        with tempfile.TemporaryDirectory() as d:
            global_ini, title = Path(d)/"ppsspp.ini", Path(d)/"UCES00465_ppsspp.ini"
            global_ini.write_text(SEED)
            title.write_text("[Graphics]\nFrameSkip = 0\n")
            before = (global_ini.read_bytes(), title.read_bytes())
            out = subprocess.check_output([sys.executable, "-B", TOOL, global_ini, "--title", title], text=True)
            self.assertEqual(json.loads(out)["settings"]["FrameSkip"]["value"], 0)
            self.assertEqual((global_ini.read_bytes(), title.read_bytes()), before)


if __name__ == "__main__":
    unittest.main()
