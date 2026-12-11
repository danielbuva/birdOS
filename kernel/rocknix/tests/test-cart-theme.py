#!/usr/bin/env python3
"""Host tests for the cartridge shelf theme (firmware/cart_theme.py + launcher).

The launcher's shelf code runs on the host inside cart-theme-host.c against a
real pack; every frame it draws (full renders and dirty moves) must equal the
Python reference renderer pixel for pixel.
"""

import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "firmware"))
import cart_theme as ct  # noqa: E402

HAVE_CLANG = subprocess.run(["sh", "-c", "command -v clang"], capture_output=True).returncode == 0
THEMES = ("cart-original", "cart-bird")
_PACKS: dict[str, bytes] = {}


def pack_for(theme_id: str, variant: str | None = None) -> bytes:
    key = f"{theme_id}/{variant}"
    if key not in _PACKS:
        _PACKS[key] = ct.build(theme_id, variant)[0]
    return _PACKS[key]


class Layout(unittest.TestCase):
    def test_short_name_drops_tags_like_slot(self):
        self.assertEqual(ct.short_name("SUPER MARIO WORLD (USA)"), b"SUPER MARIO WORLD")
        self.assertEqual(ct.short_name("ZELDA - A LINK TO THE PAST [!] (USA, EUROPE)"),
                         b"ZELDA A LINK TO THE PAST")
        self.assertEqual(ct.short_name("(USA)"), b"(USA)")

    def test_every_catalogue_system_gets_a_shell(self):
        # New folders (another thread's emulator packs) fall back, never fail.
        pack = ct.Pack(pack_for("cart-original"))
        self.assertEqual(pack.shell_name(pack.shell_for_folder("NO_SUCH_SYSTEM")), "snes")
        self.assertEqual(pack.shell_name(pack.shell_for_folder("GBA")), "gba")
        self.assertEqual(pack.shell_name(pack.shell_for_folder("FC")), "nes")

    def test_pack_header_and_identity(self):
        for theme in THEMES:
            data = pack_for(theme)
            pack = ct.Pack(data)
            self.assertEqual(pack.size, len(data))
            self.assertEqual(data[112:128], ct.hashlib.sha256(data[:112] + bytes(16) + data[128:]).digest()[:16])
            self.assertLess(len(data), 64 << 20)

    def test_birdos_edition_is_small_and_mit(self):
        # Colour runs: the whole pack, font included, stays under 2 MB.
        self.assertLess(len(pack_for("cart-bird")), 2 << 20)
        pack = ct.Pack(pack_for("cart-bird"))
        self.assertTrue(pack.backdrop_off & ct.RUNS_FLAG)
        self.assertEqual(pack.shell_name(pack.shell_for_folder("NO_SUCH_SYSTEM")), "wide-plum")
        theme = ct.load("cart-bird")
        self.assertTrue(theme["licence"].startswith("MIT"))

    def test_side_cells_never_overlap_the_centre(self):
        for theme in THEMES:
            self.side_cells_never_overlap(ct.Pack(pack_for(theme)))

    def side_cells_never_overlap(self, pack):
        for centre in range(pack.shell_count):
            c = pack.cell(centre, 0)
            for side in range(pack.shell_count):
                for offset in (-1, 1):
                    s = pack.cell(side, ct.side_cell_index(pack, centre, side, offset))
                    if s["w"] == 0:
                        continue
                    if offset < 0:
                        self.assertLessEqual(s["x"] + s["w"], c["x"], (centre, side))
                    else:
                        self.assertGreaterEqual(s["x"], c["x"] + c["w"], (centre, side))


class PixelFontAndVariants(unittest.TestCase):
    def test_label_font_is_crisp_pixels(self):
        # Whole-pixel glyphs: every coverage nibble is empty or full ink.
        pack = ct.Pack(pack_for("cart-bird"))
        metrics = ct.PackMetrics(pack)
        for px in (pack.min_px, 20, pack.max_px):
            for code in range(ct.FONT_FIRST, ct.FONT_LAST + 1):
                adv, _, _, gw, gh, _, cov = metrics.glyph[px][code]
                self.assertEqual(adv % 64, 0)
                for i in range(gh * ((gw + 1) // 2)):
                    byte = pack.data[cov + i]
                    self.assertIn(byte >> 4, (0, 15))
                    self.assertIn(byte & 15, (0, 15))

    def test_every_system_on_a_game_boy_cartridge(self):
        # Only GB and GBC keep the moulded logo; everything else, new folders
        # included, gets the logo-free shell. Media keep their own shells.
        pack = ct.Pack(pack_for("cart-original", "gb"))
        for folder, shell in (("GB", "gb"), ("GBC", "gbc"), ("GBA", "gb-plain"), ("SNES", "gb-plain"),
                              ("PS", "gb-plain"), ("Ports", "gb-plain"), ("NO_SUCH_SYSTEM", "gb-plain")):
            self.assertEqual(pack.shell_name(pack.shell_for_folder(folder)), shell, folder)
        self.side_cells_never_overlap(pack)

    def test_every_system_on_a_gba_cartridge(self):
        for theme, logo, plain in (("cart-original", "gba", "gba-plain"), ("cart-bird", "slim-indigo", "slim-indigo")):
            pack = ct.Pack(pack_for(theme, "gba"))
            self.assertEqual(pack.shell_name(pack.shell_for_folder("GBA")), logo)
            for folder in ("GB", "SNES", "MD", "NO_SUCH_SYSTEM"):
                self.assertEqual(pack.shell_name(pack.shell_for_folder(folder)), plain, (theme, folder))

    def test_logo_is_painted_out(self):
        theme = ct.load("cart-original")
        base = theme["_dir"] / "art" / "faces"
        for name, spec in theme["derived_faces"].items():
            w, h, plain = ct.read_png(base / f"{spec['from']}.art.png")
            original = bytes(plain)
            for box in spec["erase"]:
                ct.erase_logo(plain, w, box, spec["grain"])
            x0, y0, bw, bh = spec["erase"][0]
            changed = {(i // 4) % w for i in range(len(plain)) if plain[i] != original[i]}, \
                      {(i // 4) // w for i in range(len(plain)) if plain[i] != original[i]}
            self.assertTrue(changed[0] and changed[1], name)
            self.assertGreaterEqual(min(changed[0]), x0)
            self.assertLess(max(changed[0]), x0 + bw)
            self.assertGreaterEqual(min(changed[1]), y0)
            self.assertLess(max(changed[1]), y0 + bh)

    side_cells_never_overlap = Layout.side_cells_never_overlap


@unittest.skipUnless(HAVE_CLANG, "clang missing")
class LauncherMatchesReference(unittest.TestCase):
    def test_launcher_frames_match_the_reference_renderer(self):
        for theme in THEMES:
            with self.subTest(theme=theme):
                self.frames_match(theme)

    def frames_match(self, theme):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            pack_path = tmp / "cart.birdtheme"
            pack_path.write_bytes(pack_for(theme))
            exe = tmp / "cart-theme-host"
            subprocess.run(["clang", "-std=c11", "-O1", "-Wall", "-Wextra", "-Werror",
                            "-Wno-unused-function", "-Wno-unused-variable",
                            f'-DBIRD_CART_THEME_PATH="{pack_path}"',
                            str(ROOT / "kernel/rocknix/tests/cart-theme-host.c"), "-o", str(exe)],
                           check=True)
            out = tmp / "frames"
            out.mkdir()
            run = subprocess.run([str(exe), str(out)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            pack = ct.Pack(pack_path.read_bytes())
            frames = sorted(out.glob("*.fb"))
            self.assertEqual(len(frames), 13)
            for frame in frames:
                slots = []
                for line in frame.with_suffix(".slots").read_text().splitlines():
                    if line == "-":
                        slots.append(None)
                        continue
                    shell, favorite, name = line.split("\t", 2)
                    slots.append({"shell": int(shell), "favorite": favorite == "1", "name": name})
                expected = ct.render_slots(pack, slots[0], slots[1], slots[2])
                got = frame.read_bytes()
                if got != bytes(expected):
                    diff = sum(1 for i in range(0, len(got), 4) if got[i:i + 3] != expected[i:i + 3])
                    ct.write_png(tmp / "got.png", 720, 480, got)
                    self.fail(f"{theme} {frame.stem}: {diff} pixels differ from the reference")
            names = {f.stem for f in frames}
            self.assertIn("favorites-next2", names)
            # Favourites mix shells; their slot file must show more than one.
            shells = {line.split("\t")[0] for line in (out / "favorites-next.slots").read_text().splitlines()}
            self.assertGreater(len(shells), 1)


@unittest.skipUnless(HAVE_CLANG, "clang missing")
class DefaultLauncherUnchanged(unittest.TestCase):
    FLAGS = ["--target=aarch64-linux-gnu", "-mcpu=cortex-a53", "-O2", "-ffreestanding", "-fno-builtin",
             "-fno-stack-protector", "-nostdlib", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function",
             '-DROM_ROOT="/storage/roms"', '-DLIVE_STORAGE_ROOT="/storage"',
             '-DFAVORITES_PATH="/f"', '-DFAVORITES_TEMP="/f.tmp"', '-DRECENT_PATH="/r"', '-DRECENT_TEMP="/r.tmp"',
             '-DBIRD_STATIC_BASE_PATH="/flash/bird/launcher-base.xrgb"', "-DPERSIST_UI_STATE"]

    def build(self, extra):
        with tempfile.TemporaryDirectory() as tmp:
            obj = pathlib.Path(tmp) / "l.o"
            subprocess.run(["clang", *self.FLAGS, *extra, "-c", str(ROOT / "launcher/bird-launcher.c"),
                            "-o", str(obj)], check=True)
            return obj.read_bytes()

    def test_cart_code_exists_only_with_the_flag(self):
        default = self.build([])
        self.assertNotIn(b"cart_theme", default)
        carts = self.build(['-DBIRD_CART_THEME_PATH="/flash/bird/cart.birdtheme"'])
        self.assertIn(b"/flash/bird/cart.birdtheme", carts)
        self.assertIn(b"cart_theme result=ready", carts)


if __name__ == "__main__":
    unittest.main()
