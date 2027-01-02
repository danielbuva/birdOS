# SPDX-License-Identifier: GPL-2.0-or-later
"""Original NROM joypad witness, no external program assets."""
from pathlib import Path
import importlib.util
import sys
spec=importlib.util.spec_from_file_location("nes_video_emitter", Path(__file__).resolve().parents[1]/"nes-video/cartridge.py")
module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
Code=module.Code


def build(timing=False):
    c=Code();em,addr=c.emit,c.instruction_addr
    def store(a,v):em(0xa9,v);addr(0x8d,a)
    def ppu(a):store(0x2006,a>>8);store(0x2006,a&255)
    def wait(label):c.mark(label);addr(0x2c,0x2002);c.reference(0x10,label,True)
    em(0x78,0xd8,0xa2,0xff,0x9a)
    for a,v in ((0x4017,0x40),(0x4010,0),(0x4015,0),(0x2000,0),(0x2001,0)):store(a,v)
    addr(0x2c,0x2002);wait('v1');wait('v2')
    # Clear full nametable/attributes with four 256-write pages.
    ppu(0x2000);em(0xa9,0,0xa0,4,0xa2,0)
    c.mark('clear');addr(0x8d,0x2007);em(0xe8);c.reference(0xd0,'clear',True)
    em(0x88);c.reference(0xd0,'clear',True)
    # Universal color 0 = white, color 1 = black; one invariant black tile.
    ppu(0x3f00);store(0x2007,0x30);store(0x2007,0x0f);store(0x2007,0x10);store(0x2007,0x20)
    ppu(0x2011 if timing else 0x2009);store(0x2007,1)
    addr(0x2c,0x2002);wait('ready');store(0x2005,0);store(0x2005,0);store(0x2000,0);store(0x2001,0x0a)
    if timing:
        store(0x0000,0);store(0x0001,0);store(0x2000,0x80)
        c.mark('idle');c.reference(0x4c,'idle')
        c.mark('nmi');em(0x48,0xE6,0)  # PHA; INC low count
        c.reference(0xD0,'no_carry',True);em(0xE6,1);c.mark('no_carry')
        addr(0x2c,0x2002);ppu(0x2000)
        for i in range(16):
            em(0xA5,i//8,0x29,1<<(i%8))
            for _ in range(i%8):em(0x4A)
            addr(0x8D,0x2007)
        store(0x2005,0);store(0x2005,0);store(0x2000,0x80);em(0x68,0x40)
    else:
        wait('frame');store(0x4016,1);store(0x4016,0)
        ppu(0x2000);em(0xa2,8)
        c.mark('read');addr(0xad,0x4016);em(0x29,1);addr(0x8d,0x2007);em(0xca);c.reference(0xd0,'read',True)
        store(0x2005,0);store(0x2005,0);store(0x2000,0);c.reference(0x4c,'frame')
        c.mark('nmi');em(0x40)
    c.mark('irq');em(0x40)
    chr=bytearray(8192);chr[16:24]=bytes([255])*8
    return b'NES\x1a'+bytes((1,1,1,0))+bytes(8)+c.finish()+chr
