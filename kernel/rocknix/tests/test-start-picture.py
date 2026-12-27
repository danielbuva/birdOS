#!/usr/bin/env python3
"""A start picture of one's own (docs/START_PICTURE.md): the file the menu
reads, the start archive it goes into, the page, the updater, power cuts and the
supervisor's line that shows it after a game."""
import importlib
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

if not shutil.which("cpio"):
    print("SKIP: needs cpio")
    sys.exit(77)

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT/"kernel/rocknix/provision"))
sys.path.insert(0, str(ROOT/"firmware"))
import offline as u
import themes as t
import handheld as h
import launcher_theme

themed = importlib.import_module("test-themes")
plain = importlib.import_module("test-offline")
spec = importlib.util.spec_from_file_location("bootlogo", ROOT/"firmware/generate-launcher-bootlogo.py")
bootlogo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bootlogo)

WIDTH, HEIGHT = t.SCREEN
BIRDOS = ROOT/"firmware/assets/bird-launcher-backdrop.png"
STATIC_SHA256 = "017dfa6aade7a27340bb5f92965067d3cb4c1ef948bddcb7febf6f8194b6091d"


def backdrop():
    bgr = bootlogo.load_png_bgr(BIRDOS)
    rgb = bytearray(len(bgr))
    rgb[0::3], rgb[1::3], rgb[2::3] = bgr[2::3], bgr[1::3], bgr[0::3]
    return bytes(rgb)


BACKDROP = backdrop()
OURS = t.wallpaper(BACKDROP)


def photo(seed=1):
    """Soft colours with grain, as a camera gives: too much for the first levels."""
    noise = random.Random(seed).randbytes(WIDTH*HEIGHT*3)
    return bytes(((x//3 + y + c*40 + (noise[(y*WIDTH+x)*3+c] & 15)) & 255)
                 for y in range(HEIGHT) for x in range(WIDTH) for c in range(3))


PHOTO = photo()


def archive(version):
    """test-offline's, with a wallpaper of the real size."""
    whole = stand_in(version)
    (base, _), (_, ours) = t.pieces(whole)
    listed = [t.entry(name, 0o100644, OURS) if name == t.WALL else part for name, part in t.entries(ours)]
    return base + bytes(-len(base) % 512) + t.packed(listed)


stand_in = plain.archive


class Wallpaper(unittest.TestCase):
    def test_the_parts_of_the_screen_are_the_themes(self):
        regions = launcher_theme.visible_regions(launcher_theme.load())
        self.assertEqual(list(t.REGIONS), regions)

    def test_our_own_picture_packs_to_the_builds_file(self):
        with patch.object(t, "FOOTER", (0, 0, 0, 0)):
            packed = t.wallpaper(BACKDROP)
        self.assertEqual(u.hashlib.sha256(packed).hexdigest(), STATIC_SHA256)

    def test_a_photo_keeps_to_its_room(self):
        signed = archive("v1")
        base, content = t.fitted(signed, PHOTO)
        # Our own picture packs far smaller, and does not make a photo coarser.
        self.assertGreater(t.room(signed), t.PICTURE_ROOM*9//10)
        self.assertGreater(len(content), len(signed))
        self.assertLessEqual(len(t.packed([t.entry(t.WALL, 0o100644, base)])), t.PICTURE_ROOM + 512)
        self.assertLessEqual(len(content), len(signed) + t.room(signed))
        self.assertEqual(len(base), t.BASE_BYTES)

        def files(data):
            return {name: whole for _, body in t.pieces(data) for name, whole in t.entries(body)}
        before, after = files(signed), files(content)
        self.assertEqual(before.keys(), after.keys())
        self.assertEqual([name for name in before if before[name] != after[name]], [t.WALL])
        self.assertIn(base, after[t.WALL])

    def test_only_the_piece_with_the_picture_may_grow(self):
        def two(wall, other):
            first = t.packed([t.entry(t.WALL, 0o100644, wall)])
            second = t.packed([t.entry("late", 0o100644, other)])
            return first + bytes(-len(first) % 512) + second
        noise = random.Random(3).randbytes
        rest, small = noise(3000), noise(900)
        old = two(noise(1000), rest)
        grown = two(noise(1100), rest[:2000])
        self.assertLess(len(grown), len(old))  # Smaller as a whole,
        with patch.object(t, "PICTURE_ROOM", 0):
            self.assertFalse(t.fits(old, grown))  # but the piece with the picture grew.
            self.assertTrue(t.fits(old, two(small, rest)))
        # Only the piece with the picture may use the room.
        self.assertTrue(t.fits(old, grown))
        self.assertFalse(t.fits(old, two(small, rest + noise(100))))
        base, content = t.fitted(archive("v1"), PHOTO)
        for (ours, _), (new, _) in zip(t.pieces(archive("v1")), t.pieces(content)):
            self.assertLessEqual(len(new), len(ours) + t.room(archive("v1")))

    def test_the_flat_colour_is_the_menus_and_stays_flat(self):
        launcher = (ROOT/"launcher/bird-launcher.c").read_text()
        self.assertIn("#define BIRD_BACKGROUND_FILL color(%d, %d, %d)" % t.FLAT, launcher)
        base, content = t.fitted(archive("v1"), bytes(t.FLAT)*(WIDTH*HEIGHT), shade=False)
        # Every pixel the menu reads, under the help line too. The spare half of
        # a row's last pair is never shown.
        flat, at = bytes(t.FLAT[::-1]) + b"\0", 0
        for _, _, w, h in t.REGIONS:
            for _ in range(h):
                self.assertEqual(base[at:at+w*4], flat*w)
                at += (w + (w & 1))*4
        self.assertEqual(at, len(base))
        self.assertLess(len(content), len(archive("v1")))  # Smaller than the quail.

    def test_what_is_not_a_picture_is_refused(self):
        with self.assertRaisesRegex(ValueError, "damaged"):
            t.wallpaper(b"short")
        with self.assertRaisesRegex(ValueError, "too much detail"):
            with patch.object(t, "PICTURE_ROOM", 1000):
                t.fitted(archive("v1"), random.Random(9).randbytes(WIDTH*HEIGHT*3))


def solid(r, g, b):
    return bytes((r, g, b))*(WIDTH*HEIGHT)


def stripes(*colors):
    row = b"".join(bytes(c)*(WIDTH//len(colors)) for c in colors)
    return row.ljust(WIDTH*3, b"\0")*HEIGHT


def pictures():
    hard = {"white": solid(255, 255, 255), "black": solid(0, 0, 0), "grey": solid(120, 120, 120),
            "photo": PHOTO, "birdos": BACKDROP, "two": stripes((20, 90, 220), (250, 150, 10)),
            "noise": random.Random(9).randbytes(WIDTH*HEIGHT*3)}
    for r in (0, 128, 255):
        for g in (0, 128, 255):
            for b in (0, 128, 255):
                hard[f"{r} {g} {b}"] = solid(r, g, b)
    return hard


def relative(color):
    """WCAG's relative luminance, of the real sRGB curve."""
    parts = [((color >> shift) & 255)/255 for shift in (16, 8, 0)]
    r, g, b = (c/12.92 if c <= 0.04045 else ((c+0.055)/1.055)**2.4 for c in parts)
    return 0.2126*r + 0.7152*g + 0.0722*b


def seen_by(color, matrix):
    """As a person with a colour deficiency sees it (Machado 2009, full strength)."""
    parts = [((color >> shift) & 255)/255 for shift in (16, 8, 0)]
    linear = [c/12.92 if c <= 0.04045 else ((c+0.055)/1.055)**2.4 for c in parts]
    out = [min(1, max(0, sum(m*c for m, c in zip(row, linear)))) for row in matrix]
    r, g, b = (c*12.92 if c <= 0.0031308 else 1.055*c**(1/2.4)-0.055 for c in out)
    return round(r*255) << 16 | round(g*255) << 8 | round(b*255)


DEFICIENCIES = (((1, 0, 0), (0, 1, 0), (0, 0, 1)),
                ((0.152286, 1.052583, -0.204868), (0.114503, 0.786281, 0.099216), (-0.003882, -0.048116, 1.051998)),
                ((0.367322, 0.860646, -0.227968), (0.280085, 0.672501, 0.047413), (-0.011820, 0.042940, 0.968881)),
                ((1.255528, -0.076749, -0.178779), (-0.078411, 0.930809, 0.147602), (0.004733, 0.691367, 0.303900)))


def contrast(a, b):
    high, low = sorted((relative(a), relative(b)), reverse=True)
    return (high+0.05)/(low+0.05)


class Colors(unittest.TestCase):
    def check(self, what, color, on, least):
        for matrix in DEFICIENCIES:
            got = contrast(seen_by(color, matrix), seen_by(on, matrix))
            self.assertGreaterEqual(got, least, f"{what}: {color:06x} on {on:06x}")

    def test_text_stands_out_on_any_picture_for_any_colour_vision(self):
        names = [role[0] for role in t.ROLES]
        for name, rgb in pictures().items():
            c = dict(zip(names, t.menu_colors(rgb)))
            with self.subTest(name):
                self.check("a row", c["primary"], c["menu_panel"], 10)
                self.check("a value", c["muted"], c["menu_panel"], 6)
                self.check("a row not there yet", c["inert"], c["menu_panel"], 2.8)
                self.check("the chosen row", c["ink"], c["selected"], 9)
                self.check("the way here", c["ink"], c["panel"], 9)
                self.check("the label", c["ink"], c["sidebar"], 9)
                self.check("the chosen row against the list", c["selected"], c["menu_panel"], 9)

    def test_the_help_line_stands_out_on_the_picture(self):
        x, y, w, h = t.FOOTER
        for name, rgb in pictures().items():
            c = dict(zip((role[0] for role in t.ROLES), t.menu_colors(rgb)))
            out = t.wallpaper(rgb, t.menu_colors(rgb))
            # The strip is in the last region, which is the whole width.
            left, top, width, _ = t.REGIONS[-1]
            start = t.BASE_BYTES - width*4*t.REGIONS[-1][3] + (y - top)*width*4
            behind = {out[start + row*width*4 + i*4:][:3] for row in range(0, h, 7) for i in range(x, x+w, 3)}
            brightest = max((int.from_bytes(pixel, "little") for pixel in behind), key=relative)
            with self.subTest(name):
                self.check("a button's word", c["primary"], brightest, 8)
                self.check("the note", c["muted"], brightest, 4.5)

    def test_very_different_pictures_give_different_colours(self):
        found = {name: tuple(t.menu_colors(rgb)) for name, rgb in pictures().items()}
        self.assertEqual(len({found[n] for n in ("255 0 0", "0 255 0", "0 0 255", "grey")}), 4)
        self.assertEqual(found["white"], found["black"])
        for color in found["grey"][:10]:
            self.assertEqual(len({color >> 16, color >> 8 & 255, color & 255}), 1)

    def test_the_picture_is_not_changed_by_its_colours_elsewhere(self):
        colored = t.wallpaper(PHOTO, t.menu_colors(PHOTO))
        self.assertEqual(len(colored), t.BASE_BYTES + t.TRAILER)
        unchanged = t.BASE_BYTES - t.REGIONS[-1][2]*4*t.REGIONS[-1][3]
        self.assertEqual(colored[:unchanged], t.wallpaper(PHOTO)[:unchanged])

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_the_page_gets_the_same_colours(self):
        chosen = pictures()
        script = """const c = require(process.argv[1]), fs = require("fs");
        for (const file of process.argv.slice(2)) {
          const rgb = fs.readFileSync(file), rgba = Buffer.alloc(720*480*4);
          for (let i = 0; i < 720*480; i++) rgb.copy(rgba, i*4, i*3, i*3+3);
          console.log(c.trailerHex(c.menuColors(rgba)));
        }"""
        with tempfile.TemporaryDirectory() as folder:
            files = []
            for n, rgb in enumerate(chosen.values()):
                files.append(Path(folder)/str(n))
                files[-1].write_bytes(rgb)
            out = subprocess.run(["node", "-e", script, ROOT/"site/menu-colors.js", *files],
                                 check=True, capture_output=True, text=True).stdout.split()
        self.assertEqual(out, [t.trailer(t.menu_colors(rgb)).hex() for rgb in chosen.values()])


class StartPicture(themed.Themes):
    @classmethod
    def setUpClass(cls):
        patcher = patch.object(plain, "archive", archive)
        patcher.start()
        cls.addClassCleanup(patcher.stop)
        super().setUpClass()

    def staged(self, rgb=PHOTO):
        plain.put(self.data, t.STAGED, rgb)

    def pick(self, *answers):
        return self.choose(*answers, argv=("picture",))

    def number(self):
        theme, number = self.started()
        self.assertEqual(theme, t.PICTURE)
        return number

    def test_take_a_photo_then_ours_again(self):
        before = u.inventory(self.flash)
        self.staged()
        status, shown = self.pick(True, False)
        self.assertEqual(status, t.SWITCH, shown)
        self.assertTrue(shown[0].startswith("USE YOUR PHOTO BEHIND THE MENU?"), shown)
        kept = t.kept(self.data, self.number())
        self.assertEqual(t.number_of(kept.read_bytes()), self.number())
        content = t.start_archive(self.flash/f"bird-menu/v1/start-picture-{self.number()}.cpio.gz")
        signed = t.start_archive(self.flash/"bird-releases/v1"/t.ARCHIVE)
        self.assertLessEqual(len(content), len(signed) + t.room(signed))
        # The photo again (for its colours), the flat colour, black, then ours,
        # which takes every trace away.
        status, shown = self.pick(False, False, False, True)
        self.assertEqual(status, t.SWITCH, shown)
        self.assertIsNone(self.started())
        self.assertEqual(u.inventory(self.flash), before)
        self.assertEqual(t.pictures(self.data), [])

    def test_colors_are_off_unless_asked_for(self):
        self.staged()
        status, shown = self.pick(True, False)
        self.assertIn("COLOR THE MENU FROM IT TOO?", shown[1])
        plain_number = self.number()
        self.assertEqual(len(t.kept(self.data, plain_number).read_bytes()), t.BASE_BYTES)
        # The same photo is offered again, for its colours.
        status, shown = self.pick(True, True)
        self.assertEqual(status, t.SWITCH, shown)
        self.assertNotEqual(self.number(), plain_number)
        kept = t.kept(self.data, self.number()).read_bytes()
        self.assertEqual(kept[t.BASE_BYTES:], t.trailer(t.menu_colors(PHOTO)))
        content = t.start_archive(self.flash/f"bird-menu/v1/start-picture-{self.number()}.cpio.gz")
        signed = t.start_archive(self.flash/"bird-releases/v1"/t.ARCHIVE)
        self.assertLessEqual(len(content), len(signed) + t.room(signed))
        # Asked for again, nothing changes.
        status, shown = self.pick(True, True)
        self.assertEqual((status, shown[-1]), (0, "NOTHING CHANGED"), shown)

    def test_one_picture_is_kept(self):
        self.staged()
        self.pick(True, False)
        first = self.number()
        self.staged(photo(2))
        self.pick(True, False)
        self.assertNotEqual(self.number(), first)
        self.assertEqual([p.name for p in t.pictures(self.data)], [t.kept(self.data, self.number()).name])
        self.assertEqual(len(list((self.flash/"bird-menu/v1").iterdir())), 1)

    def test_the_flat_colour_is_taken_and_not_offered_again(self):
        status, shown = self.pick(True)
        self.assertEqual(status, t.SWITCH, shown)
        self.assertTrue(shown[0].startswith("USE DARK BLUE BEHIND THE MENU?"), shown)
        kept = t.kept(self.data, self.number()).read_bytes()
        self.assertEqual(kept, t.wallpaper(bytes(t.FLAT)*(WIDTH*HEIGHT), shade=False))
        # Black and ours are left, and no question about colours.
        status, shown = self.pick(False, False)
        self.assertEqual((status, shown[-1]), (0, "NOTHING CHANGED"), shown)
        self.assertIn("USE BLACK BEHIND THE MENU?", shown[0])
        self.assertIn("BUILT-IN PICTURE", shown[1])

    def test_without_a_photo_two_flat_ones_are_offered_and_b_changes_nothing(self):
        before = u.inventory(self.flash)
        status, shown = self.pick(False, False)
        self.assertEqual(status, 0, shown)
        self.assertIn("DARK BLUE", shown[0])
        self.assertIn("BLACK", shown[1])
        self.assertIn("PHOTOS", shown[0])
        self.assertEqual(shown[-1], "NOTHING CHANGED")
        self.assertEqual(u.inventory(self.flash), before)

    def test_a_theme_and_a_picture_replace_each_other(self):
        self.theme()
        self.use()
        self.staged()
        status, shown = self.pick(True, False)
        self.assertEqual(status, t.SWITCH, shown)
        self.assertIn("THE CHOSEN MENU THEME IS LEFT", shown[0])
        self.number()
        self.use()
        self.assertEqual(self.started(), ("plain", "1"))

    def test_a_damaged_kept_picture_is_not_used(self):
        self.staged()
        self.pick(True, False)
        kept = t.kept(self.data, self.number())
        kept.write_bytes(kept.read_bytes()[:-1] + b"x")
        self.refused("damaged", t.PICTURE)

    def test_a_new_build_keeps_the_picture(self):
        self.staged()
        self.pick(True, False)
        number = self.number()
        self.copy("v2", 2, 1)
        status, shown = self.press(True)
        self.assertEqual(status, h.RESTART, shown)
        self.assertEqual(self.started("v2"), (t.PICTURE, number))
        self.assertEqual([p.name for p in (self.flash/"bird-menu").iterdir()], ["v2"])
        self.assertEqual(self.press(True)[0], 0)
        self.assertEqual(self.started("v2"), (t.PICTURE, number))

    def test_power_cuts_with_a_picture(self):
        base, _ = t.fitted(t.start_archive(self.flash/"bird-releases/v1"/t.ARCHIVE), PHOTO)
        number = t.keep_picture(self.data, base, self.root/"run")
        self.cuts(lambda: self.use(t.PICTURE), [None, (t.PICTURE, number)])


class Supervisor(unittest.TestCase):
    """The lines that show the picture in the menu after a game."""
    def run_start(self, selector, trial=None):
        text = (ROOT/"kernel/rocknix/stock-root/supervisor.sh").read_text()
        start = text.index("START_MENUS=")
        lines = text[start:text.index("\n}\n", start)+3]
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder/"menus").mkdir()
            (folder/"selector").write_text(selector)
            if trial is not None:  # A new build's one try (docs/LOADER_SAFETY.md).
                (folder/"trial.conf").write_text(trial)
            (folder/"mount").write_text(f'#!/bin/sh\necho "$@" >{folder}/mounted\n')
            os.chmod(folder/"mount", 0o755)
            env = dict(os.environ, PATH=f"{folder}:{os.environ['PATH']}", BIRD_START_MENUS=str(folder/"menus"),
                       START_SELECTOR=str(folder/"selector"), BIRD_START_WALL="/wall", BIRD_START_STATE="/state",
                       BIRD_WALL_OURS=str(folder/"wall-ours"),  # not the one of the computer that runs this
                       RELEASE_ID="v2")
            subprocess.run(["bash", "-euc", lines + "show_start_picture\nwait\n"], env=env, check=True)
            return (folder/"mounted").read_text() if (folder/"mounted").exists() else None

    def test_only_a_picture_is_shown(self):
        selector = "LABEL BIRD\n  LINUX /a\n  INITRD /{}\n  FDT /b\n"
        self.assertEqual(self.run_start(selector.format("bird-menu/v1/start-picture-7.cpio.gz")),
                         "--bind /state/start-picture-7.xrgb /wall\n")
        for other in ("bird-menu/v1/plain-1.cpio.gz", "bird-releases/v1/bird-initramfs.cpio.gz"):
            self.assertIsNone(self.run_start(selector.format(other)))
        # During a try the start came from the second selector, if it names this build.
        old = selector.format("bird-menu/v1/start-picture-7.cpio.gz")
        plain = "  APPEND bird_release={} quiet\n"
        self.assertIsNone(self.run_start(old, selector.format("bird-releases/v2/x") + plain.format("v2")))
        self.assertEqual(self.run_start(old, selector.format("bird-releases/v3/x") + plain.format("v3")),
                         "--bind /state/start-picture-7.xrgb /wall\n")


for name in [n for n in dir(themed.Themes) if n.startswith("test_")]:
    if name not in vars(StartPicture):
        setattr(StartPicture, name, None)
del themed.Themes

if __name__ == "__main__":
    unittest.main()
