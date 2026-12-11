#!/usr/bin/env python3
"""Host tests for build-time launcher themes (firmware/launcher_theme.py)."""

import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "firmware"))
import launcher_theme as lt  # noqa: E402

# The nine regions the launcher hard-coded before themes existed.
LEGACY_REGIONS = [(0, 0, 720, 36), (0, 36, 160, 40), (560, 36, 160, 40), (0, 76, 720, 28),
                  (0, 104, 160, 288), (560, 104, 160, 288), (0, 392, 163, 3), (560, 392, 160, 3),
                  (0, 395, 720, 85)]
LEGACY_OFFSETS = [0, 103680, 129280, 154880, 235520, 419840, 604160, 606128, 608048]


class DefaultTheme(unittest.TestCase):
    def test_default_theme_reproduces_the_accepted_layout(self):
        theme = lt.load()
        regions = lt.visible_regions(theme)
        self.assertEqual(regions, LEGACY_REGIONS)
        offsets, total = lt.layout(regions)
        self.assertEqual(offsets, LEGACY_OFFSETS)
        self.assertEqual(total, 852848)
        footer = lt.restore_sources(theme, regions)[0]
        self.assertEqual((footer["offset"], footer["y0"], footer["x0"], footer["stride"]), (608048, 395, 0, 2880))

    def test_generated_files_are_current(self):
        r = subprocess.run([sys.executable, str(ROOT / "firmware/generate-launcher-theme.py"), "--check"])
        self.assertEqual(r.returncode, 0)

    def test_launcher_uses_the_generated_table(self):
        source = (ROOT / "launcher/bird-launcher.c").read_text()
        self.assertIn('#include "theme.generated.h"', source)
        self.assertIn("BIRD_THEME_COPY_STATIC_BASE(copy_static_base_region);", source)
        self.assertNotIn("#define STATIC_BASE_8", source)


@unittest.skipUnless(subprocess.run(["sh", "-c", "command -v clang"], capture_output=True).returncode == 0,
                     "clang missing")
class SolidBackground(unittest.TestCase):
    FLAGS = ["--target=aarch64-linux-gnu", "-mcpu=cortex-a53", "-O2", "-ffreestanding", "-fno-builtin",
             "-fno-stack-protector", "-nostdlib", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function",
             '-DROM_ROOT="/storage/roms"', '-DLIVE_STORAGE_ROOT="/storage"',
             '-DFAVORITES_PATH="/f"', '-DFAVORITES_TEMP="/f.tmp"', '-DRECENT_PATH="/r"', '-DRECENT_TEMP="/r.tmp"',
             '-DBIRD_STATIC_BASE_PATH="/flash/bird/launcher-base.xrgb"', "-DPERSIST_UI_STATE"]

    def build(self, extra):
        with tempfile.TemporaryDirectory() as tmp:
            obj = pathlib.Path(tmp) / "l.o"
            subprocess.run(["clang", *self.FLAGS, *extra, "-c", str(ROOT / "launcher/bird-launcher.c"), "-o", str(obj)],
                           check=True)
            return obj.read_bytes()

    def test_solid_color_launcher_never_touches_the_static_base(self):
        solid = self.build(["-DBIRD_SOLID_BACKGROUND=0x2a6f4e"])
        self.assertNotIn(b"launcher-base.xrgb", solid)
        self.assertIn(b"solid-color", solid)
        default = self.build([])
        self.assertIn(b"launcher-base.xrgb", default)
        self.assertLess(len(solid), len(default))


class OtherLayouts(unittest.TestCase):
    def theme(self, chrome, restore=()):
        return {"schema": 1, "id": "t", "name": "t", "screen": [720, 480], "static_layers": [],
                "background": {}, "chrome": [{"role": f"c{i}", "rect": r, "fill": [0, 0, 0], "opaque": o}
                                             for i, (r, o) in enumerate(chrome)],
                "restore": [{"role": "footer", "rect": r} for r in restore]}

    def covered(self, regions):
        mask = bytearray(720 * 480)
        for x, y, w, h in regions:
            for row in range(y, y + h):
                for col in range(x, x + w):
                    self.assertEqual(mask[row * 720 + col], 0, "regions overlap")
                    mask[row * 720 + col] = 1
        return mask

    def test_regions_cover_exactly_the_unoccluded_pixels(self):
        chrome = [([0, 0, 200, 480], True), ([300, 100, 300, 200], True), ([250, 400, 100, 50], False),
                  ([580, 250, 100, 100], True)]
        theme = self.theme(chrome)
        mask = self.covered(lt.visible_regions(theme))
        for row in range(480):
            for col in range(720):
                hidden = any(o and r[0] <= col < r[0] + r[2] and r[1] <= row < r[1] + r[3] for r, o in chrome)
                self.assertEqual(mask[row * 720 + col], 0 if hidden else 1, (col, row))

    def test_no_opaque_chrome_stores_the_whole_screen(self):
        regions = lt.visible_regions(self.theme([([100, 100, 200, 200], False)]))
        self.assertEqual(regions, [(0, 0, 720, 480)])
        self.assertEqual(lt.layout(regions)[1], 720 * 480 * 4)

    def test_restore_must_sit_in_one_region(self):
        theme = self.theme([([300, 0, 100, 480], True)], restore=[[250, 10, 100, 10]])
        with self.assertRaises(SystemExit):
            lt.restore_sources(theme, lt.visible_regions(theme))

    def test_pack_matches_regions(self):
        theme = self.theme([([1, 1, 718, 478], True)])
        regions = lt.visible_regions(theme)
        xrgb = bytes(range(256)) * (720 * 480 * 4 // 256)
        packed = lt.pack(xrgb, regions)
        self.assertEqual(len(packed), lt.layout(regions)[1])
        self.assertEqual(packed[:8], xrgb[:8])

    def test_header_compiles_into_a_copy_sequence(self):
        theme = self.theme([([0, 100, 720, 50], True)], restore=[[160, 404, 400, 60]])
        text = lt.header(theme)
        self.assertIn("#define STATIC_BASE_REGION_COUNT 2U", text)
        self.assertIn("copy(0U, 0U, 720U, 100U, STATIC_BASE_0, 2880U);", text)
        self.assertIn("#define THEME_RESTORE_FOOTER_Y0 150", text)


if __name__ == "__main__":
    unittest.main()
