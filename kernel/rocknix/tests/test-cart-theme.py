#!/usr/bin/env python3
"""Host tests for the cartridge shelf theme (firmware/cart_theme.py + launcher).

The launcher's shelf code runs on the host inside cart-theme-host.c against a
real pack; every frame it draws (full renders and dirty moves) must equal the
Python reference renderer pixel for pixel.
"""

import atexit
import functools
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "firmware"))
import cart_labels as cl  # noqa: E402
import cart_theme as ct  # noqa: E402

HAVE_CLANG = subprocess.run(["sh", "-c", "command -v clang"], capture_output=True).returncode == 0
THEMES = ("cart-original", "cart-bird", "cart-3d")
_PACKS: dict[str, bytes] = {}


_DRAWN: dict[bytes, tuple] = {}


def once(work):
    """A drawing step that gives the same again for the same: a theme's variants share
    most of their shells. Only a plain ct.build() draws everything itself."""
    def step(*given):
        key = ct.hashlib.sha256(repr((work.__name__, *(bytes(g) if isinstance(g, bytearray) else g
                                                       for g in given))).encode()).digest()
        if key not in _DRAWN:
            _DRAWN[key] = work(*given)
        made = _DRAWN[key]
        return tuple(bytearray(part) if isinstance(part, bytearray) else part for part in made)
    return step


def pack_for(theme_id: str, variant: str | None = None) -> bytes:
    key = f"{theme_id}/{variant}"
    if key not in _PACKS:
        with patch.object(ct, "scale_rgba", once(ct.scale_rgba)), patch.object(ct, "read_png", once(ct.read_png)), \
                patch.object(ct, "drawn_shells", once(ct.drawn_shells)):
            _PACKS[key] = ct.build(theme_id, variant)[0]
    return _PACKS[key]


@functools.cache
def made_up_library():
    """The flag that compiles the menu with made-up games (the committed list is empty)."""
    folder = tempfile.mkdtemp()
    atexit.register(shutil.rmtree, folder, True)
    header = pathlib.Path(folder) / "made-up.h"
    subprocess.run([sys.executable, str(ROOT / "kernel/rocknix/tests/made-up-library.py"), str(header)], check=True)
    return f'-DBIRD_CATALOG_HEADER="{header}"'


@functools.cache
def shelf_program():
    """Each run opens its own pack and labels in its working directory."""
    folder = tempfile.mkdtemp()
    atexit.register(shutil.rmtree, folder, True)
    exe = pathlib.Path(folder) / "cart-theme-host"
    subprocess.run(["clang", made_up_library(), "-std=c11", "-O1", "-Wall", "-Wextra", "-Werror",
                    "-Wno-unused-function", "-Wno-unused-variable",
                    '-DBIRD_CART_THEME_PATH="cart.birdtheme"', '-DBIRD_CART_LABELS_PATH="cart.birdlabels"',
                    ROOT / "kernel/rocknix/tests/cart-theme-host.c", "-o", exe], check=True)
    return exe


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
        with patch.object(ct, "drawn_shells", once(ct.drawn_shells)):
            theme = ct.load("cart-bird")
        self.assertTrue(theme["licence"].startswith("GPL-2.0-or-later"))

    def test_3d_pack_is_reproducible_and_small(self):
        data = pack_for("cart-3d")
        self.assertLess(len(data), 12_000_000)
        rebuilt, info = ct.build("cart-3d")
        self.assertTrue(data == rebuilt, "cart-3d rebuild changed pack bytes")
        pack = ct.Pack(data)
        self.assertEqual(pack.shell_name(pack.shell_for_folder("NO_SUCH_SYSTEM")), "wide-plum")
        # Check the original faces before the builder covers the wells with paper.
        magenta = bytes((255, 0, 255, 255))
        for name, (w, h, rgba, (x, y, lw, lh)) in info["theme"]["_drawn"].items():
            self.assertEqual(len(rgba), w * h * 4, name)
            self.assertEqual(rgba.count(magenta), lw * lh, name)
            for row in range(y, y + lh):
                start = (row * w + x) * 4
                self.assertEqual(rgba[start:start + lw * 4], magenta * lw, name)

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


class GameLabels(unittest.TestCase):
    def test_label_file_has_one_image_per_well_size(self):
        pack_bytes = pack_for("cart-bird")
        pack = ct.Pack(pack_bytes)
        rgba = bytes((200, 30, 30, 255)) * (40 * 30)
        data = cl.build(pack_bytes, [("ROMS/GBA/Metroid Fusion (USA).gba", rgba, 40, 30)])
        labels = cl.Labels(data)
        sizes = cl.label_sizes(pack, pack.shell_for_folder("GBA"))
        self.assertEqual(len(labels.entries), len(sizes))
        for w, h in sizes:
            # The launcher's absolute catalogue path finds the same entry.
            off = labels.image("/storage/roms/GBA/Metroid Fusion (USA).gba", w, h)
            self.assertIsNotNone(off)
            self.assertEqual(off % 4, 0)
            self.assertEqual(cl.from_565(data[off] | data[off + 1] << 8) >> 16, 0xCE)
        self.assertIsNone(labels.image("/storage/roms/GBA/Other.gba", *sizes[0]))
        self.assertEqual(data[32:48], ct.hashlib.sha256(data[:32] + bytes(16) + data[48:]).digest()[:16])

    def test_565_expands_like_the_launcher(self):
        self.assertEqual(cl.from_565(0xFFFF), 0xFFFFFF)
        self.assertEqual(cl.from_565(0), 0)
        self.assertEqual(cl.fnv1a(b""), 0xCBF29CE484222325)


@unittest.skipUnless(HAVE_CLANG, "clang missing")
class LauncherMatchesReference(unittest.TestCase):
    def test_launcher_frames_match_the_reference_renderer(self):
        for theme in THEMES:
            with self.subTest(theme=theme):
                self.frames_match(theme)

    def test_early_image_pack_draws_the_shelf_before_storage(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            boot = tmp / "boot.birdtheme"
            boot.write_bytes(pack_for("cart-bird"))
            exe = tmp / "cart-theme-host"
            subprocess.run(["clang", made_up_library(), "-std=c11", "-O1", "-Wall", "-Wextra", "-Werror",
                            "-Wno-unused-function", "-Wno-unused-variable",
                            f'-DBIRD_CART_THEME_PATH="{tmp / "missing.birdtheme"}"',
                            f'-DBIRD_CART_BOOT_PATH="{boot}"',
                            f'-DBIRD_CART_LABELS_PATH="{tmp / "none.birdlabels"}"',
                            str(ROOT / "kernel/rocknix/tests/cart-theme-host.c"), "-o", str(exe)],
                           check=True)
            out = tmp / "frames"
            out.mkdir()
            run = subprocess.run([str(exe), str(out)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            pack = ct.Pack(boot.read_bytes())
            lines = (out / "boot-games-full.slots").read_text().splitlines()
            slots = [None if l == "-" else dict(zip(("shell", "favorite", "path", "name"), l.split("\t", 3)))
                     for l in lines[1:]]
            for slot in slots:
                if slot:
                    slot["shell"] = int(slot["shell"])
                    slot["favorite"] = slot["favorite"] == "1"
            expected = ct.render_slots(pack, *slots, title=lines[0].split("\t", 1)[1])
            self.assertEqual((out / "boot-games-full.fb").read_bytes(), bytes(expected))

    def test_launcher_draws_game_label_images(self):
        # Every other game on screen gets a (synthetic) label image; the
        # rest keep paper and name. Moves mix both in one frame.
        self.frames_match("cart-bird", with_labels=True)

    def frames_match(self, theme, with_labels=False):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            pack_path = tmp / "cart.birdtheme"
            pack_path.write_bytes(pack_for(theme))
            labels_path = tmp / "cart.birdlabels"
            exe = shelf_program()
            out = tmp / "frames"
            out.mkdir()
            run = subprocess.run([exe, out], cwd=tmp, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            labels = None
            if with_labels:
                paths = sorted({line.split("\t")[2] for f in out.glob("*.slots")
                                for line in f.read_text().splitlines() if line.count("\t") == 3} - {""})
                self.assertGreater(len(paths), 6)
                games = []
                for i, path in enumerate(paths[::2]):
                    w, h = 64 + i * 7, 48 + i * 5
                    rgba = bytes(v for y in range(h) for x in range(w)
                                 for v in ((x * 255) // w, (y * 255) // h, (i * 53) % 256, 255))
                    games.append((path, rgba, w, h))
                labels_path.write_bytes(cl.build(pack_path.read_bytes(), games))
                labels = cl.Labels(labels_path.read_bytes())
                for f in out.iterdir():
                    f.unlink()
                run = subprocess.run([exe, out], cwd=tmp, capture_output=True, text=True,
                                     env={"CART_HOST_LOG": "1"})
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertIn("cart_labels result=ready", run.stderr)
            pack = ct.Pack(pack_path.read_bytes())
            frames = sorted(out.glob("*.fb"))
            self.assertEqual(len(frames), 15)
            for frame in frames:
                lines = frame.with_suffix(".slots").read_text().splitlines()
                if lines[0].startswith("settings\t"):
                    expected = ct.render_settings(pack, int(lines[0].split("\t")[1]))
                else:
                    title = lines[0].split("\t", 1)[1]
                    slots = []
                    for line in lines[1:]:
                        if line == "-":
                            slots.append(None)
                            continue
                        shell, favorite, path, name = line.split("\t", 3)
                        slots.append({"shell": int(shell), "favorite": favorite == "1", "name": name,
                                      "path": path})
                    expected = ct.render_slots(pack, slots[0], slots[1], slots[2], labels, title)
                got = frame.read_bytes()
                if got != bytes(expected):
                    diff = sum(1 for i in range(0, len(got), 4) if got[i:i + 3] != expected[i:i + 3])
                    ct.write_png(tmp / "got.png", 720, 480, got)
                    self.fail(f"{theme} {frame.stem}: {diff} pixels differ from the reference")
            if labels is not None:
                shown = [l.split("\t")[2] for f in frames for l in f.with_suffix(".slots").read_text().splitlines()
                         if l.count("\t") == 3 and l.split("\t")[2]]
                with_image = [p for p in shown if any(k[0] == cl.fnv1a(cl.game_key(p)) for k in labels.entries)]
                self.assertTrue(with_image and len(with_image) < len(shown))
            names = {f.stem for f in frames}
            self.assertIn("favorites-next2", names)
            # Favourites mix shells; their slot file must show more than one.
            shells = {line.split("\t")[0] for line in (out / "favorites-next.slots").read_text().splitlines()[1:]}
            self.assertGreater(len(shells), 1)


@unittest.skipUnless(HAVE_CLANG, "clang missing")
class DefaultLauncherUnchanged(unittest.TestCase):
    FLAGS = ["--target=aarch64-linux-gnu", "-mcpu=cortex-a53", "-O2", "-ffreestanding", "-fno-builtin",
             "-fno-stack-protector", "-nostdlib", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function",
             '-DROM_ROOT="/storage/roms"', '-DLIVE_STORAGE_ROOT="/storage"',
             '-DFAVORITES_PATH="/f"', '-DFAVORITES_TEMP="/f.tmp"', '-DRECENT_PATH="/r"', '-DRECENT_TEMP="/r.tmp"',
             '-DBIRD_STATIC_BASE_PATH="/flash/bird/launcher-base.xrgb"', "-DPERSIST_UI_STATE"]

    def build(self, source, extra=()):
        with tempfile.TemporaryDirectory() as tmp:
            obj = pathlib.Path(tmp) / "l.o"
            subprocess.run(["clang", *self.FLAGS, *extra, "-c", str(ROOT / "launcher" / source),
                            "-o", str(obj)], check=True)
            return obj.read_bytes()

    def test_default_launcher_has_no_cart_code(self):
        source = (ROOT / "launcher/bird-launcher.c").read_text()
        self.assertNotIn("cart_", source)
        self.assertNotIn("BIRD_CART", source)
        default = self.build("bird-launcher.c")
        self.assertNotIn(b"cart_theme", default)
        # The flag means nothing to the default launcher: same object.
        self.assertEqual(default, self.build("bird-launcher.c", ['-DBIRD_CART_THEME_PATH="/x"']))

    def test_slot_launcher_always_has_the_shelf(self):
        carts = self.build("slot-launcher.c")
        self.assertIn(b"/storage/bird-data/Bird/themes/cart.birdtheme", carts)
        self.assertIn(b"cart_theme result=ready", carts)
        carts = self.build("slot-launcher.c", ['-DBIRD_CART_THEME_PATH="/flash/bird/cart.birdtheme"'])
        self.assertIn(b"/flash/bird/cart.birdtheme", carts)

if __name__ == "__main__":
    unittest.main()
