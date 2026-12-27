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


class WiderOracleTests(unittest.TestCase):
    def test_mooneye_terminal_and_registers(self):
        from wide import gambatte_fields, mooneye_status
        regs = {'pc': 0x4ab4, 'rombank': 0, 'b': 3, 'c': 5, 'd': 8,
                'e': 13, 'h': 21, 'l': 34}
        def state(fields):
            raw = bytearray(b"\0\1\0\0\0")
            for name, n in fields.items():
                size = 2 if name in ('pc','rombank') else 1
                raw.extend(name.encode()+b"\0"+size.to_bytes(3,'big')+n.to_bytes(size,'big'))
            return bytes(raw)
        rom = bytearray(32768)
        rom[0x4ab3:0x4ab6] = b'\x40\x18\xfe'
        syms = '01:4ab4 quit@halt_execution_0'
        f = gambatte_fields(state(regs))
        self.assertEqual(f, regs)
        self.assertIsNone(gambatte_fields(state(regs)[:-1]))
        self.assertEqual(mooneye_status(f,rom,syms)['status'],'PASS')
        self.assertIsNone(mooneye_status({**regs,'pc':0x4ab0},rom,syms))
        self.assertEqual(mooneye_status({**regs,'b':4},rom,syms)['status'],'UNRESOLVED')
        fail={**regs,**dict.fromkeys('bcdehl',0x42)}
        self.assertEqual(mooneye_status(fail,rom,syms)['status'],'FAIL')
        rom[0x147]=1
        self.assertIsNone(mooneye_status(f,rom,syms))

    def test_samesuite_requires_native_cgb_terminal_and_actual_bytes(self):
        from wide import samesuite_status
        rom=bytearray(32768);rom[0x143]=0x80;rom[0x52c:0x52f]=b'\x40\x76\x00'
        fields={'halt':1,'pc':0x52e,'rombank':0,'b':3,'c':5,'d':8,'e':13,'h':21,'l':34}
        ram=bytearray(32768);ram[:8]=bytes([0xc4,0xc5]*4);ram[0xffe]=ord('P')
        self.assertEqual(samesuite_status(fields,ram,rom)['status'],'PASS')
        self.assertIsNone(samesuite_status({**fields,'halt':0},ram,rom))
        self.assertEqual(samesuite_status(fields,ram[:8192],rom)['status'],'UNRESOLVED')
        ram[7]=0xc4
        self.assertEqual(samesuite_status(fields,ram,rom)['status'],'UNRESOLVED')
        ram[0xffe]=ord('F'); fields.update(dict.fromkeys('bcdehl',0x42))
        self.assertEqual(samesuite_status(fields,ram,rom)['status'],'FAIL')

    def test_holy_requires_matching_terminal_text_and_ram(self):
        from wide import holy_status
        rom=bytearray(16+8*16384+32768); rom[4]=8
        off=16+8*16384
        for c in range(64):
            for y in range(8): rom[off+c*16+y]=(c*3+y*19)&255
        ram=bytearray(2048)
        for i,v in {0x15:1,0x17:31,0x18:1,0x19:3,0x1c:1}.items():ram[i]=v
        def screen(text):
            img=Image.new('RGB',(256,224),(0,21,168))
            for i,ch in enumerate(text):
                tile=rom[off+(ord(ch)&63)*16:off+(ord(ch)&63)*16+16]
                for y in range(8):
                    for x in range(8):
                        if tile[y]&(128>>x): img.putpixel((16+i*8+x,56+y),(239,227,148))
            return img
        img=screen('DETAILED TEST RESULT: 0000')
        self.assertEqual(holy_status(img,ram,rom)['status'],'PASS')
        # A zero result structure on a blank screen isn't a valid terminal.
        self.assertIsNone(holy_status(Image.new('RGB',(256,224)),ram,rom))
        ram[0x1f]=1
        self.assertIsNone(holy_status(img,ram,rom))
        self.assertEqual(holy_status(screen('DETAILED TEST RESULT: 0100'),ram,rom)['status'],'FAIL')

    def test_md_pad_masks_direction_bits_in_low_phase(self):
        from wide import md_pad_sample
        ram=bytearray(65536)
        ram[1 if sys.byteorder=='little' else 0]=0x3e
        ram[0 if sys.byteorder=='little' else 1]=0x32
        im=Image.new('RGB',(320,224),(32,0,0))
        self.assertTrue(md_pad_sample(im,ram,1)[0])
        self.assertFalse(md_pad_sample(Image.new('RGB',(320,224),(32,32,0)),ram,1)[0])
        ram[0 if sys.byteorder=='little' else 1]=0x33
        self.assertFalse(md_pad_sample(im,ram,1)[0])

    def test_pce_hash_requires_expected_deltas_and_complete_input(self):
        from wide import pad_status
        expected=[0x7e,0x7d,0x7c,0x7a,0x76,0x7d,0x7c,0x7a,0x76,0x7e]
        samples={i:[d]*4 for i,d in enumerate(expected)}
        self.assertEqual(pad_status('pce-pad',samples)['status'],'PASS')
        samples[1][0]=0x7e
        self.assertEqual(pad_status('pce-pad',samples)['status'],'FAIL')
        del samples[9]
        self.assertIsNone(pad_status('pce-pad',samples))


if __name__ == "__main__":
    unittest.main()
