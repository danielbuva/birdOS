# SPDX-License-Identifier: GPL-2.0-or-later
"""Original SM83 joypad witness: display eight active-low input bits each VBlank."""
import struct
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'gb-video'))
from build import Program, HEADER_CONSTANT


def build(cgb, timing=False):
    p=Program()
    p.emit(0xF3,0x31,0xFE,0xFF,0xAF,0xEA,0xFF,0xFF)  # DI, stack, IE=0
    p.write(0x0F,0)
    p.emit(0xF0,0x40,0xE6,0x80)
    p.ref(0xCA,'lcd_off'); p.ref(0xCD,'vblank')
    p.label('lcd_off');p.write(0x40,0);p.write(0x26,0)
    if cgb:
        p.write(0x4F,1);p.copy('map_clear',0x9800,1024);p.write(0x4F,0)
        p.write(0x68,0x80)
        for value in (0xFF,0x7F,0x10,0x42,0x08,0x21,0,0):p.write(0x69,value)
    else:p.write(0x47,0xE4)
    p.copy('tiles',0x8000,32);p.copy('map_clear',0x9800,1024)
    # An invariant black tile at column 9 anchors the screen's two digital shades.
    p.emit(0x3E,1,0xEA,0x09,0x98)
    if timing:p.emit(0x3E,1,0xEA,0x49,0x98)
    p.write(0x42,0);p.write(0x43,0);p.write(0x40,0x91)
    if timing:
        p.ref(0xCD,'vblank');p.emit(0xF0,0x04,0x47,0x0E,0) # read DIV, B=previous, C=count
    p.label('frame');p.ref(0xCD,'vblank')
    if timing:
        p.emit(0xF0,0x04,0x57,0x90,0x5F,0x42,0x0C) # D=now; E=now-B; update B; ++C
        for row,load in ((0,0x7B),(0x40,0x79)):
            for i in range(8):
                p.emit(load,0xE6,1<<i)
                for _ in range(i):p.emit(0xCB,0x3F)
                p.emit(0xEA,row+i,0x98)
        p.ref(0xC3,'frame')
    else:
        # Directions (P14 low), then action buttons (P15 low). Each bit is independently
        # inverted and written as tile 0/1 into the BG map. Group reads occur in VBlank.
        for group,select in enumerate((0x20,0x10)):
            p.write(0x00,select)
            for _ in range(6):p.emit(0xF0,0x00)
            p.emit(0x2F,0xE6,0x0F,0x47) # CPL; AND 0x0f; LD B,A
            for i in range(4):
                p.emit(0x78,0xE6,1<<i)
                for _ in range(i):p.emit(0xCB,0x3F) # SRL A
                p.emit(0xEA,group*4+i,0x98)
        p.write(0x00,0x30);p.ref(0xC3,'frame')
    p.label('vblank');p.label('leave');p.emit(0xF0,0x44,0xFE,144);p.ref(0xD2,'leave')
    p.label('enter');p.emit(0xF0,0x44,0xFE,144);p.ref(0xDA,'enter');p.emit(0xC9)
    p.label('copy');p.emit(0x2A,0x12,0x13,0x0B,0x78,0xB1);p.ref(0xC2,'copy');p.emit(0xC9)
    p.data('tiles',bytes(16)+bytes([255])*16);p.data('map_clear',bytes(1024))
    rom=bytearray(32768);rom[0x100:0x104]=bytes((0,0xC3,0x50,1));rom[0x104:0x134]=HEADER_CONSTANT
    rom[0x134:0x13B]=b'BIRDTIM' if timing else b'BIRDKEY';rom[0x143]=0xC0 if cgb else 0;rom[0x144:0x146]=b'00';rom[0x14A]=1;rom[0x14B]=0x33
    rom[0x14D]=(-sum(rom[0x134:0x14D])-25)&255
    code=p.finish();assert 0x150+len(code)<=len(rom);rom[0x150:0x150+len(code)]=code
    rom[0x14E:0x150]=struct.pack('>H',sum(rom)&65535)
    return bytes(rom)
