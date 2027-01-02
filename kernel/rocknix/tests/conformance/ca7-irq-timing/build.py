# SPDX-License-Identifier: CC0-1.0
"""Original HuCard VDC VBlank/timer interrupt timing witness."""
from pathlib import Path
import importlib.util
import os
import sys
import struct

source=Path(os.environ.get('BIRD_CA7_EMITTER',Path(__file__).resolve().parents[1]/'ca7-video'/'build.py'))
spec=importlib.util.spec_from_file_location('ca7_emitter',source)
emitter=importlib.util.module_from_spec(spec);sys.modules[spec.name]=emitter;spec.loader.exec_module(emitter)
def make(reload):
    assert reload in (3,7)
    p=emitter.Program()
    p.emit(0x78,0xd8,0xd4,0xa9,0xff,0x53,1,0xa9,0xf8,0x53,2,0xa2,0xff,0x9a)
    p.store(0x1402,7);p.store(0x0c01,0);p.reg(5,0)
    p.store(0x0400,0);p.store(0x0402,0);p.store(0x0403,0)
    p.transfer(0x0404,emitter.words([0,511]+[0]*510))
    p.reg(9,0);p.reg(10,0x0202);p.reg(11,0x041f);p.reg(12,0x1702)
    p.reg(13,223);p.reg(14,0x000c)
    row=[0x100]*32;row[2:27]=range(0x102,0x11b);row[29]=0x101
    p.vram(0,row*32)
    p.vram(0x1000,[0]*16+[0xff]*8+[0]*8+[0]*400)
    p.reg(7,0);p.reg(8,0)
    p.store(0x2000,0);p.store(0x2001,0);p.store(0x2002,0xf0)
    p.reg(5,0x88) # BG and VBlank source only
    p.emit(0xad,0,0) # clear prior VDC status
    p.store(0x1403,0);p.store(0x0c00,reload);p.store(0x0c01,1)
    p.store(0x1402,1) # mask IRQ2, enable timer and IRQ1
    p.emit(0x58) # CLI
    loop=emitter.ORIGIN+len(p.code);p.emit(0x4c,loop&255,loop>>8)
    timer=emitter.ORIGIN+len(p.code)
    p.emit(0x48,0xee,0,0x20,0xd0,3,0xee,1,0x20) # PHA; inc low/high timer count
    p.store(0x1403,0);p.emit(0x68,0x40) # acknowledge, PLA; RTI
    vdc=emitter.ORIGIN+len(p.code)
    p.emit(0x48,0xad,0,0,0x29,0x20,0x8d,3,0x20,0xee,2,0x20) # status/ack and frame count
    # Render observed frame count, timer counter and actual VBlank flag.
    for addr,bits in ((0x2002,range(8)),(0x2000,range(8)),(0x2001,range(8)),(0x2003,(5,))):
        for i,bit in enumerate(bits):
            idx=(0 if addr==0x2002 else 8 if addr==0x2000 else 16 if addr==0x2001 else 24)+i
            p.reg(0,0x1000+16*(2+idx));p.emit(0x03,2)
            p.emit(0xad,addr&255,addr>>8,0x29,1<<bit,0xf0,4,
                   0xa9,0xff,0x80,2,0xa9,0)
            for _ in range(8):p.emit(0x8d,2,0,0x23,0)
    p.emit(0x68,0x40)
    rom=bytearray(p.finish())
    for offset in range(0,len(rom),8192):
        struct.pack_into('<H',rom,offset+8192-8,vdc)
        struct.pack_into('<H',rom,offset+8192-6,timer)
    return bytes(rom)
