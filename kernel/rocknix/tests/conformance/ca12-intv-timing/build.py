# SPDX-License-Identifier: GPL-2.0-or-later
"""Original VBlank counter cartridge using only an ordinary ISR and GRAM."""
import importlib.util
from pathlib import Path
spec=importlib.util.spec_from_file_location('intv_stic_build',Path(__file__).resolve().parents[1]/'ca12-intv-video/build.py')
stic=importlib.util.module_from_spec(spec)
spec.loader.exec_module(stic)
CFG=stic.CFG

def cartridge():
    p=stic.Program()
    p.label('zero'); p.emit(0,1)
    p.label('stack'); p.emit(0,0,0,0,0)
    p.label('title'); p.emit(127,*b'BIRD VBLANK',0)
    p.label('main'); p.emit(3)
    for y in range(12):
        for x in range(20):
            p.store(0x200+y*20+x,0x800 | (x % 8 if y==0 else 0))
    p.store(0x140,0)         # private ordinary 8-bit scratch variable
    for r in (11,12,13):p.store(0x1f0+r,0)
    p.store(0x1f8,0x3f)      # silent audio timebase
    p.pointer('first')
    p.emit(2,0x220,1)
    p.label('first')
    p.store(0x21,0)
    for addr in range(0x28,0x2d): p.store(addr,0)
    for addr in (0x30,0x31,0x32): p.store(addr,0)
    for addr in range(8): p.store(addr,0)
    p.store(0x20,0)
    for y in range(8):p.store(0x3800+y,255)
    p.pointer('next')
    p.emit(0xaf)
    p.label('next')
    p.store(0x20,0)
    p.emit(0x281,0x140,0x009,0x241,0x140) # MVI counter,R1; INCR R1; MVO R1,counter
    for bit in range(8):
        p.emit(0x88,0x3b8,1<<bit)  # MOVR R1,R0; ANDI #mask,R0
        p.emit(0x2ba,0x801,0x204,2,0x2ba,0x806) # BEQ over active shade
        p.emit(0x242,0x200+20*5+2+bit*2)
    p.emit(0xaf)
    return p.finish()
