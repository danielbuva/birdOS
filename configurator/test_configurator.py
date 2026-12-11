#!/usr/bin/env python3
"""Host tests for the birdOS release configurator catalog and pack builder."""

import importlib.util
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
spec = importlib.util.spec_from_file_location("build_catalog", HERE / "build-catalog.py")
bc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bc)


class Catalog(unittest.TestCase):
    def setUp(self):
        self.model = bc.build_model()
        self.by_id = {o["id"]: o for o in self.model["options"]}

    def test_generated_catalog_is_current(self):
        r = subprocess.run([sys.executable, str(HERE / "build-catalog.py"), "--check"])
        self.assertEqual(r.returncode, 0)

    def test_every_dispatched_folder_has_an_option(self):
        folders = {o.get("folder") for o in self.model["options"]}
        self.assertEqual(set(bc.dispatcher_tuples()) - folders, set())

    def test_portmaster_needs_wifi(self):
        self.assertIn("wifi", self.by_id["portmaster"]["requires"])

    def test_presets_are_closed_under_requires_and_nested(self):
        sets = {}
        for p in self.model["presets"]:
            s = set(p["options"])
            for oid in s:
                self.assertTrue(set(self.by_id[oid]["requires"]) <= s, (p["id"], oid))
                self.assertIn(self.by_id[oid]["status"], bc.SELECTABLE)
            sets[p["id"]] = s
        order = ["ultra-minimal", "minimal", "standard", "full"]
        for a, b in zip(order, order[1:]):
            self.assertTrue(sets[a] < sets[b], (a, b))

    def test_hdmi_is_always_on(self):
        self.assertEqual(self.by_id["hdmi"]["status"], "included")
        self.assertEqual(self.by_id["hdmi"]["packs"], [])

    def test_radio_packs_carry_firmware_and_modules(self):
        wifi = self.model["packs"]["wifi"]
        self.assertTrue(any("firmware/rtw88" in p for p in wifi))
        self.assertTrue(any("realtek/rtw88" in p for p in wifi))
        bt = self.model["packs"]["bluetooth"]
        self.assertTrue(any("firmware/rtl_bt" in p for p in bt))
        self.assertTrue(any("kernel/net/bluetooth" in p for p in bt))

    def test_every_pack_is_sized(self):
        sizes = bc.load_sizes()
        for pid in self.model["packs"]:
            self.assertIn(pid, sizes)

    def test_prefix_matching(self):
        self.assertTrue(bc.matches("usr/lib/iwd/x", "usr/lib/iwd"))
        self.assertFalse(bc.matches("usr/lib/iwdx", "usr/lib/iwd"))
        self.assertTrue(bc.matches("usr/lib/libbluetooth.so.3.19", "usr/lib/libbluetooth.so"))
        self.assertTrue(bc.matches("usr/lib/systemd/system/hdmi-hotplug.path", "usr/lib/systemd/system/hdmi-hotplug."))


@unittest.skipUnless(shutil.which("mksquashfs") and shutil.which("unsquashfs"), "squashfs-tools missing")
class Packs(unittest.TestCase):
    def test_build_core_pack(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            sysroot = tmp / "system"
            core = sysroot / "usr/lib/libretro/snes9x_libretro.so"
            core.parent.mkdir(parents=True)
            core.write_bytes(b"\x7fELF" + b"x" * 1000)
            (sysroot / "usr/lib/libretro/mgba_libretro.so").write_bytes(b"other")
            out = tmp / "out"
            subprocess.run([sys.executable, str(HERE / "build-packs.py"), "--system-root", str(sysroot),
                            "--release", "test-1", "--out", str(out), "--only", "core-snes9x"],
                           check=True, capture_output=True)
            manifest = json.loads((out / "packs-manifest.json").read_text())
            self.assertEqual(list(manifest["packs"]), ["core-snes9x"])
            subprocess.run(["unsquashfs", "-d", str(tmp / "x"), str(out / "core-snes9x.birdpack")],
                           check=True, capture_output=True)
            header = (tmp / "x/pack.tsv").read_text().splitlines()
            self.assertEqual(header[:3], ["birdpack\t1", "id\tcore-snes9x", "release\ttest-1"])
            self.assertTrue(header[3].startswith("usr/lib/libretro/snes9x_libretro.so\t1004\t"))
            self.assertFalse((tmp / "x/usr/lib/libretro/mgba_libretro.so").exists())


if __name__ == "__main__":
    unittest.main()
