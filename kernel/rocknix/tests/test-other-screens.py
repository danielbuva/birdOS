#!/usr/bin/env python3
"""The menu for the 640x480 RG35XX SP and H: their made files are current, and on a
computer their first pictures are the middle of the RG34XX-SP's, pixel for pixel. Apps built
for either draw 640 wide and keep the kit's list, box and keyboard on the screen."""
import os
import pathlib
import runpy
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

ROOT = pathlib.Path(__file__).resolve().parents[3]
SCREEN = ROOT / "tools/device/screen.py"
NAMES = ("rg35xxsp", "rg35xxh")


class OtherScreens(unittest.TestCase):
    @unittest.skipUnless(shutil.which("clang") and shutil.which("ld.lld"), "the early menu needs clang and lld")
    def test_welcome_start_uses_the_selected_device(self):
        # A direct build and the card recipe with explicit headers must
        # produce the same two programs, including the one in the archive.
        panel = ROOT / "devices/rg35xxsp"
        flags = (f'-DBIRD_CONTRACT_HEADER="{panel}/bird-device-contract.h" '
                 f'-DBIRD_THEME_HEADER="{panel}/theme.generated.h"')
        with tempfile.TemporaryDirectory() as tmp:
            def build(name, device="", extra=""):
                out = pathlib.Path(tmp) / name
                env = dict(os.environ, CC="clang", BIRD_DEVICE=device, BIRD_LOOK_FLAGS=extra, BIRD_LOOK_CHECK="1")
                subprocess.run(["sh", ROOT / "tools/look/build.sh", "welcome-first", out], env=env, check=True)
                return [(out / part).read_bytes() for part in ("bird-launcher-early", "bird-launcher")]

            original = build("default")
            explicit = build("explicit", extra=flags)
            chosen = build("selected", "rg35xxsp")
            combined = build("both", "rg35xxsp", flags)
            for old, want, got, both in zip(original, explicit, chosen, combined):
                self.assertTrue(want != old, "the explicit narrow menu was unchanged")
                self.assertTrue(got == want, "the welcome ignored the selected panel")
                self.assertTrue(both == want, "the two ways to set the panel disagreed")

    def test_made_files_are_current(self):
        for name in (*NAMES, "rgcubexx", "rg28xx"):
            subprocess.run([sys.executable, "-B", str(SCREEN), "--check", name], check=True)

    def test_menu_is_the_middle_of_ours(self):
        if not shutil.which("clang"):
            print("SKIP: needs clang")
            sys.exit(77)
        made = runpy.run_path(str(SCREEN))
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            (tmp / "tour").write_text("1000 p home\n500 d\n500 p down\n500 u\n500 a\n600 p play\n500 m\n900 p menu\n")
            shots = {}
            for name, width in (("default", 720), *((name, 640) for name in NAMES)):
                card = tmp / name
                (card / "run/bird").mkdir(parents=True)
                (card / "static-base").write_bytes(made["base"](*made["theme"](width)))
                flags = ["-DFILM_PLAIN", '-DBIRD_STATIC_BASE_PATH="/static-base"']
                if width != 720:
                    flags += [f'-DBIRD_CONTRACT_HEADER="../devices/{name}/bird-device-contract.h"',
                              f'-DBIRD_THEME_HEADER="../devices/{name}/theme.generated.h"']
                film = tmp / f"film-{name}"
                subprocess.run(["clang", "-std=gnu11", "-O2", "-w", *flags, "-o", str(film),
                                str(ROOT / "tools/look/film.c")], check=True)
                shots[name] = subprocess.run(
                    [str(film), str(card), str(tmp / "tour")], check=True, capture_output=True, timeout=120,
                    env={"FILM_FRAMES": str(tmp / "list"), "FILM_MARKED": "1"}).stdout
        size = 640 * 480 * 4
        self.assertEqual(len(shots["default"]) // (720 * 480 * 4), 4)
        row = 720 * 4
        middle = b"".join(shots["default"][at + 160:at + 160 + 640 * 4] for at in range(0, len(shots["default"]), row))
        # The fourth byte of a pixel is not shown.
        for name in NAMES:
            with self.subTest(device=name):
                self.assertEqual(len(shots[name]), 4 * size)
                for colour in range(3):
                    self.assertTrue(middle[colour::4] == shots[name][colour::4], "pixels differ")

    @unittest.skipUnless(shutil.which("clang"), "the launcher needs clang")
    def test_picture_background(self):
        here = pathlib.Path(__file__).parent
        with tempfile.TemporaryDirectory() as tmp:
            exe = pathlib.Path(tmp) / "cover"
            for name in ("default", "rg35xxsp", "rgcubexx"):
                with self.subTest(device=name):
                    flags = [] if name == "default" else [
                        f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/{name}/bird-device-contract.h"',
                        f'-DBIRD_THEME_HEADER="{ROOT}/devices/{name}/theme.generated.h"']
                    subprocess.run(["clang", "-std=c11", "-O1", *flags, here / "launcher-cover-host.c",
                                    "-o", exe], check=True)
                    subprocess.run([exe], check=True)

    @unittest.skipUnless(sys.platform == "linux", "the kit reads linux/input.h")
    def test_kit_fits(self):
        if not shutil.which("clang"):
            print("SKIP: needs clang")
            sys.exit(77)
        for name in NAMES:
            with self.subTest(device=name):
                header = ROOT / "devices" / name / "bird-device-contract.h"
                with tempfile.TemporaryDirectory() as tmp:
                    demo = pathlib.Path(tmp) / "demo"
                    kit = ROOT / "apps/kit"
                    subprocess.run(["clang", "-std=gnu11", "-w", f'-DBIRD_CONTRACT_HEADER="{header}"', "-o", str(demo),
                                    str(kit / "demo.c"), str(kit / "bird-kit.c"), str(kit / "qrcodegen.c")], check=True)
                    # The list, a box over it and the keyboard.
                    for index, words in enumerate(([], ["a"], ["down", "down", "a"])):
                        shot = pathlib.Path(tmp) / f"shot-{index}.png"
                        result = subprocess.run([sys.executable, "-B", str(kit / "try_app.py"), str(demo),
                                                 *words, "wait:300", f"shot:{shot}"],
                                                env=dict(os.environ, KIT_W="640"), timeout=60, capture_output=True)
                        # try_app asks the interactive demo to leave after taking each picture.
                        self.assertEqual(result.returncode, 124, result.stderr)
                        data = shot.read_bytes()
                        self.assertEqual(struct.unpack(">II", data[16:24]), (640, 480))
                        length = struct.unpack(">I", data[33:37])[0]
                        pixels = zlib.decompress(data[41:41 + length])
                        row = 1 + 640 * 3
                        # Nothing reaches the sides: the columns there are all the background.
                        for x in (*range(8), *range(632, 640)):
                            colours = {pixels[y * row + 1 + x * 3:y * row + 4 + x * 3] for y in range(480)}
                            self.assertEqual(colours, {pixels[1:4]}, f"column {x} after {words}")


if __name__ == "__main__":
    unittest.main()
