# SPDX-License-Identifier: GPL-2.0-or-later
"""Original controller diagnostic; CP1610 reads the actual parallel PSG ports."""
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
    p.label('title'); p.emit(127,*b'BIRD PAD WITNESS',0)
    p.label('main'); p.emit(3)
    # FGBG with solid GRAM card: permanent color anchors across the
    # first row, and two nonoverlapping eight-bit marker rows below.
    for y in range(12):
        for x in range(20):
            p.store(0x200+y*20+x,0x800 | (x % 8 if y==0 else 0))
    p.store(0x1f8,0x3f)  # sound disabled, both PSG ports input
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
    for row, port in ((3,0x1ff),(7,0x1fe)):
        p.emit(0x281,port) # MVI port,R1
        for bit in range(8):
            p.emit(0x88,0x3b8,1<<bit)  # MOVR R1,R0; ANDI #mask,R0
            # Inactive high -> use neutral color1, active low -> color6.
            # MVII does not alter Z; BNE skips the active-color immediate.
            p.emit(0x2ba,0x801,0x20c,2,0x2ba,0x806)
            p.emit(0x242,0x200+20*row+2+bit*2) # MVO R2,BACKTAB
    p.emit(0xaf)
    return p.finish()
