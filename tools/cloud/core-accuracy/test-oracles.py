#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Planted witness failures: an image/hash/boot by itself is never a pass."""
import sys
import unittest

from PIL import Image

from observe import compare_reference, gba_status, md_status, nes_status, snes_status


def glyphs():
    # Artificial deterministic glyph table, not any actual game's font.
    return {chr(i): [int(bool(i & (1 << ((x + y) % 7))))
                     for y in range(8) for x in range(8)] for i in range(128)}


def draw(image, x, y, text, table, fg):
    for i, char in enumerate(text):
        for yy in range(8):
            for xx in range(8):
                if table[char][yy * 8 + xx]:
                    image.putpixel((x + i * 8 + xx, y + yy), fg)


class AuthorWitnessTests(unittest.TestCase):
    def test_reference_one_wrong_pixel(self):
        ref = Image.new("RGB", (2, 1), (255, 255, 255))
        actual = ref.copy()
        self.assertEqual(compare_reference(actual, ref)["status"], "PASS")
        actual.putpixel((1, 0), (0, 255, 255))
        self.assertEqual(compare_reference(actual, ref)["status"], "FAIL")
        self.assertEqual(compare_reference(Image.new("RGB", (1, 1)), ref)["status"],
                         "UNRESOLVED")

    def test_gba_requires_exact_text(self):
        table = glyphs()
        img = Image.new("RGB", (240, 160), (255, 255, 255))
        self.assertIsNone(gba_status(img, table))
        draw(img, 56, 76, "All tests passed", table, (0, 0, 0))
        self.assertEqual(gba_status(img, table)["status"], "PASS")
        p = img.getpixel((56, 76))
        img.putpixel((56, 76), tuple(255 - v for v in p))
        self.assertIsNone(gba_status(img, table))
        fail = Image.new("RGB", (240, 160), (255, 255, 255))
        draw(fail, 60, 76, "Failed test 123", table, (0, 0, 0))
        self.assertEqual(gba_status(fail, table)["detail"], "Failed test 123")

    def test_snes_marker_and_index(self):
        table = glyphs()
        img = Image.new("RGB", (256, 224), (0, 0, 0))
        ram = bytearray(0x12)
        self.assertIsNone(snes_status(img, ram, table, 0x649))
        draw(img, 144, 8, "Success", table, (255, 255, 255))
        self.assertEqual(snes_status(img, ram, table, 0x649)["status"], "UNRESOLVED")
        ram[0x10:0x12] = bytes([0x49, 6])
        self.assertEqual(snes_status(img, ram, table, 0x649)["status"], "PASS")
        fail = Image.new("RGB", (256, 224), (0, 0, 0))
        draw(fail, 144, 8, "Failed", table, (255, 255, 255))
        self.assertEqual(snes_status(fail, ram, table, 0x649)["status"], "FAIL")

    def test_nes_status_not_uninitialized(self):
        ram = bytearray(2048)
        ram[8] = 2
        ram[3:7] = bytes([1, 0xfe, 1, 0xfe])
        self.assertIsNone(nes_status(ram, False))
        self.assertEqual(nes_status(ram, True)["status"], "PASS")
        ram[5] = 0
        self.assertEqual(nes_status(ram, True)["status"], "UNRESOLVED")
        ram[8] = 3
        self.assertEqual(nes_status(ram, True)["status"], "FAIL")

    def test_md_both_crc_and_color(self):
        ram = bytearray(0x10000)
        ram[0xa000 ^ (sys.byteorder == "little")] = 0xff
        frame = Image.new("RGB", (320, 224))
        self.assertIsNone(md_status(frame, ram))
        for x in (216, 248):
            frame.paste((255, 0, 0), (x, 200, x + 8, 208))
        self.assertEqual(md_status(frame, ram)["status"], "FAIL")
        frame.paste((0, 255, 0), (216, 200, 224, 208))
        self.assertEqual(md_status(frame, ram)["status"], "UNRESOLVED")


if __name__ == "__main__":
    unittest.main()
