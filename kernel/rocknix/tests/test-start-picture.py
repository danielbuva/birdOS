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
STATIC_SHA256 = "e6f9ca8ef4100cdf384bc2f8f3f7b902bc83cee6c4bc36e82fbc666328b382de"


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

    def test_a_photo_is_never_larger_than_ours(self):
        signed = archive("v1")
        base, content = t.fitted(signed, PHOTO)
        self.assertLessEqual(len(content), len(signed))
        self.assertEqual(len(base), t.BASE_BYTES)

        def files(data):
            return {name: whole for _, body in t.pieces(data) for name, whole in t.entries(body)}
        before, after = files(signed), files(content)
        self.assertEqual(before.keys(), after.keys())
        self.assertEqual([name for name in before if before[name] != after[name]], [t.WALL])
        self.assertIn(base, after[t.WALL])

    def test_the_piece_with_the_picture_does_not_grow(self):
        def two(wall, other):
            first = t.packed([t.entry(t.WALL, 0o100644, wall)])
            second = t.packed([t.entry("late", 0o100644, other)])
            return first + bytes(-len(first) % 512) + second
        noise = random.Random(3).randbytes
        rest, small = noise(3000), noise(900)
        old = two(noise(1000), rest)
        grown = two(noise(1100), rest[:2000])
        self.assertLess(len(grown), len(old))  # Smaller as a whole,
        self.assertFalse(t.fits(old, grown))  # but the piece with the picture grew.
        self.assertTrue(t.fits(old, two(small, rest)))
        base, content = t.fitted(archive("v1"), PHOTO)
        for (ours, _), (new, _) in zip(t.pieces(archive("v1")), t.pieces(content)):
            self.assertLessEqual(len(new), len(ours))

    def test_what_is_not_a_picture_is_refused(self):
        with self.assertRaisesRegex(ValueError, "damaged"):
            t.wallpaper(b"short")
        with self.assertRaisesRegex(ValueError, "too much detail"):
            t.fitted(stand_in("v1"), PHOTO)  # Its wallpaper is a few bytes.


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
        status, shown = self.pick(True)
        self.assertEqual(status, h.RESTART, shown)
        self.assertTrue(shown[0].startswith("START WITH YOUR PHOTO?"), shown)
        kept = t.kept(self.data, self.number())
        self.assertEqual(t.number_of(kept.read_bytes()), self.number())
        content = (self.flash/f"bird-menu/v1/start-picture-{self.number()}.cpio.gz").read_bytes()
        self.assertLessEqual(len(content), len((self.flash/"bird-releases/v1"/t.ARCHIVE).read_bytes()))
        # Black is offered next, then ours. Ours takes every trace away.
        status, shown = self.pick(False, True)
        self.assertEqual(status, h.RESTART, shown)
        self.assertIsNone(self.started())
        self.assertEqual(u.inventory(self.flash), before)
        self.assertEqual(t.pictures(self.data), [])

    def test_one_picture_is_kept(self):
        self.staged()
        self.pick(True)
        first = self.number()
        self.staged(photo(2))
        self.pick(True)
        self.assertNotEqual(self.number(), first)
        self.assertEqual([p.name for p in t.pictures(self.data)], [t.kept(self.data, self.number()).name])
        self.assertEqual(len(list((self.flash/"bird-menu/v1").iterdir())), 1)

    def test_without_a_photo_black_is_offered_and_b_changes_nothing(self):
        before = u.inventory(self.flash)
        status, shown = self.pick(False)
        self.assertEqual(status, 0, shown)
        self.assertIn("BLACK", shown[0])
        self.assertIn("PHOTOS", shown[0])
        self.assertEqual(shown[-1], "NOTHING CHANGED")
        self.assertEqual(u.inventory(self.flash), before)

    def test_a_theme_and_a_picture_replace_each_other(self):
        self.theme()
        self.use()
        self.staged()
        status, shown = self.pick(True)
        self.assertEqual(status, h.RESTART, shown)
        self.assertIn("THE CHOSEN MENU THEME IS LEFT", shown[0])
        self.number()
        self.use()
        self.assertEqual(self.started(), ("plain", "1"))

    def test_a_damaged_kept_picture_is_not_used(self):
        self.staged()
        self.pick(True)
        kept = t.kept(self.data, self.number())
        kept.write_bytes(kept.read_bytes()[:-1] + b"x")
        self.refused("damaged", t.PICTURE)

    def test_a_new_build_keeps_the_picture(self):
        self.staged()
        self.pick(True)
        number = self.number()
        self.copy("v2", 2, 1)
        status, shown = self.press(True)
        self.assertEqual(status, h.RESTART, shown)
        self.assertEqual(self.started("v2"), (t.PICTURE, number))
        self.assertEqual([p.name for p in (self.flash/"bird-menu").iterdir()], ["v2"])
        self.assertEqual(self.press(True)[0], 0)
        self.assertEqual(self.started("v2"), (t.PICTURE, number))

    def test_power_cuts_with_a_picture(self):
        base, _ = t.fitted((self.flash/"bird-releases/v1"/t.ARCHIVE).read_bytes(), PHOTO)
        number = t.keep_picture(self.data, base, self.root/"run")
        self.cuts(lambda: self.use(t.PICTURE), [None, (t.PICTURE, number)])


class Supervisor(unittest.TestCase):
    """The lines that show the picture in the menu after a game."""
    def run_start(self, selector):
        text = (ROOT/"kernel/rocknix/stock-root/supervisor.sh").read_text()
        start = text.index("START_MENUS=")
        lines = text[start:text.index("\n}\n", start)+3]
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder/"menus").mkdir()
            (folder/"selector").write_text(selector)
            (folder/"mount").write_text(f'#!/bin/sh\necho "$@" >{folder}/mounted\n')
            os.chmod(folder/"mount", 0o755)
            env = dict(os.environ, PATH=f"{folder}:{os.environ['PATH']}", BIRD_START_MENUS=str(folder/"menus"),
                       BIRD_START_SELECTOR=str(folder/"selector"), BIRD_START_WALL="/wall", BIRD_START_STATE="/state")
            subprocess.run(["bash", "-euc", lines + "show_start_picture\nwait\n"], env=env, check=True)
            return (folder/"mounted").read_text() if (folder/"mounted").exists() else None

    def test_only_a_picture_is_shown(self):
        selector = "LABEL BIRD\n  LINUX /a\n  INITRD /{}\n  FDT /b\n"
        self.assertEqual(self.run_start(selector.format("bird-menu/v1/start-picture-7.cpio.gz")),
                         "--bind /state/start-picture-7.xrgb /wall\n")
        for other in ("bird-menu/v1/plain-1.cpio.gz", "bird-releases/v1/bird-initramfs.cpio.gz"):
            self.assertIsNone(self.run_start(selector.format(other)))


for name in [n for n in dir(themed.Themes) if n.startswith("test_")]:
    if name not in vars(StartPicture):
        setattr(StartPicture, name, None)
del themed.Themes

if __name__ == "__main__":
    unittest.main()
