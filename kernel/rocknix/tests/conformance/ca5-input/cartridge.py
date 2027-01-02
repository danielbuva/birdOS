# SPDX-License-Identifier: CC0-1.0
"""Original three-button Mega Drive joypad witness; no external program data."""
import importlib.util
from pathlib import Path

# Existing small original 68000 emitter/ROM header, no emulator code.
P=Path(__file__).resolve().parents[1]/'ca5-vdp/diagnostic.py'
spec=importlib.util.spec_from_file_location('ca5_vdp_emitter',P)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
Cartridge=m.Cartridge


def build():
    c=Cartridge()
    c.op('HH',0x46fc,0x2700)
    # Normal cartridge startup marker, identical to the prior CA5a witness.
    c.op('HIHHH',0x1039,0xa10001,0x0200,0x000f,0x670a)
    c.move_l(0x53454741,0xa14000)
    c.op('HI',0x3039,0xc00004)
    regs=[4,4,0x30,0x2c,7,0x68,0,0,0,0,0xff,0,0,0x3c,0,2,1,0,0,0,0,0,0,0]
    for n,v in enumerate(regs):c.reg(n,v)
    c.data(3,0,[0,0xeee]+[0]*62)
    c.data(1,0,[0]*16+[0x1111]*16)
    # A and B 64x32 clear, sprite list terminated, scroll zero.
    c.data(1,0xc000,[0]*2048);c.data(1,0xe000,[0]*2048)
    c.data(1,0xd000,[0]*4);c.data(1,0xf000,[0]*2);c.data(5,0,[0]*40)
    c.data(1,0xc012,[1]);c.reg(1,0x44)
    # Control bit 6: TH output. Other lines remain inputs.
    def byte(value,address):c.op('HHI',0x13fc,value,address)
    byte(0x40,0xa10009)
    start=len(c.code)
    # Wait for VBlank to end and the next VBlank to begin (VDP status bit3).
    for branch in (0x66f4,0x67f4):
        c.op('HIHHH',0x3439,0xc00004,0x0802,3,branch)
    # TH high reads U,D,L,R,B,C. TH low reads U,D,0,0,A,Start.
    byte(0x40,0xa10003);c.op('HHHH',0x4e71,0x4e71,0x4e71,0x4e71)
    c.op('HI',0x1039,0xa10003) # MOVE.B port,D0
    byte(0,0xa10003);c.op('HHHH',0x4e71,0x4e71,0x4e71,0x4e71)
    c.op('HI',0x1239,0xa10003) # MOVE.B port,D1
    byte(0x40,0xa10003)
    # Plane A first 8 tiles. For each independently read active-low bit,
    # tile 1 iff pressed, otherwise tile 0 (MOVEQ, BTST, BNE, MOVEQ).
    c.move_l(0x40000003,0xc00004)
    for reg,bit in [(0,i) for i in range(6)]+[(1,4),(1,5)]:
        c.op('HHHHH',0x7400,0x0800|reg,bit,0x6602,0x7401)
        c.op('HI',0x33c2,0xc00000)
    c.op('Hh',0x6000,start-(len(c.code)+2))
    return c.finish(),0x200+start
