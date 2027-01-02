# SPDX-License-Identifier: GPL-2.0-or-later
"""Original NGP audio witness: TLCS-900/H copies a tiny original Z80 program."""
import struct
from dataclasses import dataclass

SIZE=512*1024
DIVIDERS=(200,306,414)

@dataclass(frozen=True)
class Case:
    color: bool
    channel: int
    route: str
    white: bool=False
    @property
    def name(self):
        return ('ngpc' if self.color else 'ngp')+'-'+('silent' if self.channel<0 else
            ('white' if self.white else 'periodic' if self.channel==3 else 'tone'+str(self.channel))+'-'+self.route)
    @property
    def lag(self):
        # Tone period in 48 kHz samples; 3.072 MHz / 32 / divisor.
        return DIVIDERS[self.channel]//2 if 0<=self.channel<3 else None

CASES=tuple(Case(color,ch,route,white)
    for color in (False,True)
    for ch,route,white in [(-1,'none',False)]+[(ch,route,False) for ch in range(4)
    for route in ('left','right','both')]+[(3,'both',True)])

def z80(case):
    b=bytearray((0xf3,))  # DI (the sound CPU is now ours)
    def write(port,value):
        b.extend((0x3e,value,0x32,port&255,port>>8))
    # Separate attenuators on each output. Set every voice silent first.
    for port in (0x4000,0x4001):
        for channel in range(4):
            write(port,0x9f+32*channel)
    for channel,n in enumerate(DIVIDERS):
        write(0x4001,0x80+32*channel+(n&15));write(0x4001,n>>4)
    # Noise frequency is independent of tone 2, use documented fixed clock.
    write(0x4000,0xe4 if case.white else 0xe0)
    if case.channel>=0:
        volume=0x90+32*case.channel+4
        if case.route in ('left','both'):write(0x4001,volume)
        if case.route in ('right','both'):write(0x4000,volume)
    pc=len(b); b.extend((0xc3,pc&255,pc>>8))
    return b

def cartridge(case):
    code=bytearray()
    def ld8(a,v):code.extend(b'\xf1'+struct.pack('<H',a)+bytes((0,v)))
    # Normal stop-and-upload/start handshake; adjacent B8 sound enable and B9 Z80 gate.
    ld8(0x00b9,0xaa);ld8(0x00b8,0xaa)
    for i,v in enumerate(z80(case)):ld8(0x7000+i,v)
    ld8(0x00b8,0x55);ld8(0x00b9,0x55)
    # Normal watchdog service while audio hardware runs, no cartridge writes.
    code.extend(b'\x08\x6f\x4e\x68\xfb')
    h=bytearray(64);h[:28]=b' LICENSED BY SNK CORPORATION'
    struct.pack_into('<IHBB',h,0x1c,0x200040,0,0,0x10 if case.color else 0)
    h[0x24:0x30]=b'BIRD CA8 PSG'
    out=bytes(h)+code
    assert len(out)<SIZE
    return out+b'\xff'*(SIZE-len(out))
