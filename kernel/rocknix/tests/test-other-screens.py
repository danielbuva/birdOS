#!/usr/bin/env python3
"""The menu for a 640x480 handheld (devices/rg35xxsp): its made files are current, and on a
computer its first pictures are the middle of the RG34XX-SP's, pixel for pixel."""
import pathlib
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
SCREEN = ROOT / "tools/device/screen.py"
NAME = "rg35xxsp"


class OtherScreens(unittest.TestCase):
    def test_made_files_are_current(self):
        subprocess.run([sys.executable, "-B", str(SCREEN), "--check", NAME], check=True)

    def test_menu_is_the_middle_of_ours(self):
        if not shutil.which("clang"):
            print("SKIP: needs clang")
            sys.exit(77)
        made = runpy.run_path(str(SCREEN))
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            (tmp / "tour").write_text("1000 p home\n500 d\n500 p down\n500 u\n500 a\n600 p play\n500 m\n900 p menu\n")
            shots = {}
            for width in (720, 480 * 4 // 3):
                card = tmp / str(width)
                (card / "run/bird").mkdir(parents=True)
                (card / "static-base").write_bytes(made["base"](*made["theme"](width)))
                flags = ["-DFILM_PLAIN", '-DBIRD_STATIC_BASE_PATH="/static-base"']
                if width != 720:
                    flags += [f'-DBIRD_CONTRACT_HEADER="../devices/{NAME}/bird-device-contract.h"',
                              f'-DBIRD_THEME_HEADER="../devices/{NAME}/theme.generated.h"']
                film = tmp / f"film{width}"
                subprocess.run(["clang", "-std=gnu11", "-O2", "-w", *flags, "-o", str(film),
                                str(ROOT / "tools/look/film.c")], check=True)
                shots[width] = subprocess.run(
                    [str(film), str(card), str(tmp / "tour")], check=True, capture_output=True, timeout=120,
                    env={"FILM_FRAMES": str(tmp / "list"), "FILM_MARKED": "1"}).stdout
        size = 640 * 480 * 4
        self.assertEqual(len(shots[640]), 4 * size)
        self.assertEqual(len(shots[720]) // (720 * 480 * 4), 4)
        row = 720 * 4
        middle = b"".join(shots[720][at + 160:at + 160 + 640 * 4] for at in range(0, len(shots[720]), row))
        # The fourth byte of a pixel is not shown.
        for colour in range(3):
            self.assertTrue(middle[colour::4] == shots[640][colour::4], "pixels differ")


if __name__ == "__main__":
    unittest.main()
