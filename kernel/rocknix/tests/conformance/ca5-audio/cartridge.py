#!/usr/bin/env python3
# SPDX-License-Identifier: CC0-1.0
"""Emit original non-musical Mega Drive PSG and FM test cartridges."""
import struct
from dataclasses import dataclass

MASTER_NTSC = 53_693_175

@dataclass(frozen=True)
class Case:
    name: str
    kind: str
    channel: int
    number: int
    panning: int
    block: int = 0

CASES = [Case("silent","silent",0,0,0)]
CASES += [Case(f"psg{n+1}", "psg", n, count, 3)
          for n,count in enumerate((257,193,137))]
CASES += [Case("psg-periodic-noise", "noise",3,0,3)]
CASES += [Case(f"fm{n+1}", "fm",n,fnum,pan,4)
          for n,(fnum,pan) in enumerate(zip((887,971,1067,1091,1201,1297),(2,1,3,1,2,3)))]

CASES += [Case("dac-left","dac",5,1000,2),Case("dac-right","dac",5,1000,1)]

def frequency(case):
    if case.kind == "psg":
        return MASTER_NTSC / 15 / 32 / case.number
    if case.kind == "fm":
        return MASTER_NTSC / 7 / 144 * case.number * 2**(case.block-1) / 2**20
    if case.kind == "noise":
        # Fixed source = PSG clock/512, periodic 16-stage shift register.
        return MASTER_NTSC / 15 / 512 / 16
    if case.kind == "dac":
        # Two MOVE.B immediate-to-absolute-long (20 cycles each), 2N NOPs
        # (4 cycles each), and one BRA.W (10). Nominal no extra bus waits.
        return MASTER_NTSC / 7 / (40 + 8*case.number + 10)
    return None

class Cart:
    def __init__(self):
        self.code = bytearray()
    def op(self,fmt,*values):
        self.code += struct.pack(">"+fmt,*values)
    def byte(self,val,addr):
        self.op("HHI",0x13fc,val,addr)
    def word(self,val,addr):
        self.op("HHI",0x33fc,val,addr)
    def delay(self,n=128):
        # The 68k is clocked by MCLK/7. Even if only four cycles per NOP,
        # this is comfortably longer than the FM busy interval.
        self.code += b"\x4e\x71"*n
    def fm(self,bank,reg,val):
        self.byte(reg,0xa04000+2*bank)
        self.delay(32)
        self.byte(val,0xa04001+2*bank)
        self.delay()
    def psg(self,val):
        self.byte(val,0xc00011)
        self.delay(16)

def build(case):
    c=Cart()
    c.op("HH",0x46fc,0x2700)  # disable CPU interrupts, static diagnostic
    c.op("HIHHH",0x1039,0xa10001,0x0200,0x000f,0x670a)
    c.op("HII",0x23fc,0x53454741,0xa14000) # normal version-dependent VDP init
    c.op("HI",0x3039,0xc00004)
    c.word(0x8104,0xc00004) # Mode 5, display blank
    c.word(0x0100,0xa11100) # request Z80 bus
    c.word(0x0100,0xa11200) # release reset, while bus remains requested
    c.op("HHIH",0x0839,0,0xa11100,0x66f6) # BTST #0,bus; BNE back
    c.delay()
    for i in range(4): c.psg(0x9f | i<<5)
    c.fm(0,0x22,0); c.fm(0,0x27,0); c.fm(0,0x2b,0)
    for n in range(6):
        c.fm(0,0x28,(n//3)*4+n%3)
        c.fm(n//3,0xb4+n%3,0)
    if case.kind=="psg":
        c.psg(0x80 | case.channel<<5 | (case.number&15))
        c.psg(case.number>>4)
        c.psg(0x90 | case.channel<<5 | 4)
    elif case.kind=="noise":
        c.psg(0xe0) # fixed-rate periodic noise
        c.psg(0xf4)
    elif case.kind=="fm":
        bank=case.channel//3; offset=case.channel%3
        # Algorithm 7 is four carriers in parallel. Enable one carrier,
        # with multiplier 1, fixed sustain, no modulation and no feedback.
        for operator in (0,4,8,12):
            base=offset+operator
            for reg,val in ((0x30,1),(0x40,18 if operator==0 else 127),
                            (0x50,31),(0x60,0),(0x70,0),(0x80,15),(0x90,0)):
                c.fm(bank,reg+base,val)
        c.fm(bank,0xb0+offset,7)
        c.fm(bank,0xb4+offset,case.panning<<6)
        c.fm(bank,0xa4+offset,(case.block<<3)|(case.number>>8))
        c.fm(bank,0xa0+offset,case.number&255)
        c.fm(0,0x28,0x10+bank*4+offset)
    if case.kind=="dac":
        c.fm(1,0xb6,case.panning<<6)
        c.fm(0,0x2b,0x80)
        c.byte(0x2a,0xa04000)
        c.delay(32)
        loop=len(c.code)
        c.byte(0xa0,0xa04001)
        c.delay(case.number)
        c.byte(0x60,0xa04001)
        c.delay(case.number)
        # BRA.W displacement is from the first extension word.
        disp=loop-(len(c.code)+2)
        c.op("Hh",0x6000,disp)
    c.op("H",0x60fe)
    rom=bytearray(131072)
    struct.pack_into(">II",rom,0,0xfffffc,0x200)
    for i in range(2,64): struct.pack_into(">I",rom,i*4,0x200+len(c.code)-2)
    for off,size,string in [(0x100,16,"SEGA MEGA DRIVE"),(0x110,16,"(C)BIRDOS 2027"),
                            (0x120,48,"ORIGINAL AUDIO WITNESS"),(0x150,48,"ORIGINAL AUDIO WITNESS"),
                            (0x180,14,"GM 00000000-00"),(0x190,16,"J"),(0x1f0,16,"U")]:
        rom[off:off+size]=string.encode("ascii").ljust(size,b" ")
    struct.pack_into(">IIII",rom,0x1a0,0,len(rom)-1,0xff0000,0xffffff)
    assert 0x200+len(c.code)<len(rom)
    rom[0x200:0x200+len(c.code)]=c.code
    struct.pack_into(">H",rom,0x18e,sum(v[0] for v in struct.iter_unpack(">H",rom[0x200:]))&65535)
    return bytes(rom)

def validate(rom):
    assert len(rom)==131072
    assert struct.unpack_from(">II",rom)==(0xfffffc,0x200)
    assert struct.unpack_from(">H",rom,0x18e)[0]==sum(v[0] for v in struct.iter_unpack(">H",rom[0x200:]))&65535
