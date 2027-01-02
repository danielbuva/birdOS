# SPDX-License-Identifier: GPL-2.0-or-later
"""Original one-player digital joystick witness; no game content."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'atari2600-video'))
from build import Code, BASE, SIZE


def build():
    c=Code()
    c.add(0x78,0xd8,0xa2,0xff,0x9a)  # SEI,CLD,LDX,TXS
    c.imm(0xa9,0)
    for n in (0x00,0x04,0x05,0x06,0x07,0x09,0x0a,0x15,0x16,0x17,0x18,0x19,0x1a,0x1b,0x1c,0x1d,0x1e,0x1f,0x25,0x26,0x27,0x28,0x29): c.sta(n)
    c.add(0x8d,0x81,0x02)  # SWACNT all input
    c.imm(0xa9,0xff)
    for n in (0x0d,0x0e,0x0f): c.sta(n)
    c.imm(0xa9,0xc6);c.sta(0x85)  # fixed visible anchor
    c.imm(0xa9,2);c.sta(0x01);c.sta(0x02)
    c.label('frame');c.imm(0xa9,2);c.sta(0x00)
    for _ in range(3):c.sta(0x02)
    c.imm(0xa9,0);c.sta(0x00)
    # One RIOT port read per frame; active-low direction bits.
    c.add(0xad,0x80,0x02,0x85,0x86)
    # One TIA INPT4 read, no latch/dump (VBLANK=$02 during blank).
    c.add(0xa5,0x0c,0x85,0x87)
    for i,mask in enumerate((0x10,0x20,0x40,0x80,0x80)):
        c.add(0xa5,0x86 if i<4 else 0x87,0x29,mask)
        c.branch(0xf0,f'down{i}')
        c.imm(0xa9,0x86);c.branch(0xd0,f'color{i}')
        c.label(f'down{i}');c.imm(0xa9,0x46)
        c.label(f'color{i}');c.sta(0x80+i)
        c.sta(0x02)  # each check occupies one blanking scanline or less
    # Each of the five checks ends one blanking line; the geometry will
    # also be verified against the complete actual snapshot.
    c.imm(0xa2,31)
    c.label('blank');c.sta(0x02);c.add(0xca);c.branch(0xd0,'blank')
    c.imm(0xa2,0);c.imm(0xa0,32);c.imm(0xa9,0);c.sta(0x02);c.sta(0x01)
    c.label('row');c.add(0xb5,0x80);c.sta(0x08);c.sta(0x02);c.add(0x88);c.branch(0xd0,'row')
    c.add(0xe8,0xe0,6);c.branch(0xf0,'visible_done');c.imm(0xa0,32);c.jump('row')
    c.label('visible_done');c.imm(0xa9,2);c.sta(0x01);c.imm(0xa2,30)
    c.label('over');c.sta(0x02);c.add(0xca);c.branch(0xd0,'over');c.jump('frame')
    code=c.finish();assert len(code)<0x200
    rom=bytearray([0xea])*SIZE;rom[:len(code)]=code;rom[-4:]=BASE.to_bytes(2,'little')*2
    return bytes(rom)
