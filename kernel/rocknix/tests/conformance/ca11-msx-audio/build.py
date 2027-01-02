# SPDX-License-Identifier: CC0-1.0
"""Original direct-entry MSX1 16KiB cartridge PSG diagnostics."""
import struct
BASE=0x4000; ENTRY=0x4010
CASES=(('silent','silence',0,0),('tone-a','tone',0,233),('tone-b','tone',1,317),('tone-c','tone',2,157),('quiet-a','quiet',0,233),('noise-a','noise',0,7),('noise-b','noise',1,7),('noise-c','noise',2,7))

def make(case):
    _,kind,channel,n=case
    code=bytearray((0xf3,)) # DI
    def out(port,value):
        code.extend((0x3e,value,0xd3,port,0,0,0,0,0,0,0,0))
    def register(r,v):out(0xa0,r);out(0xa1,v)
    # PSG port A remains input, B output; no I/O data registers are written.
    for r in (8,9,10):register(r,0)
    register(7,0xbf)
    for r in range(6):register(r,0)
    register(6,7)
    if kind in ('tone','quiet'):
        register(2*channel,n&255);register(2*channel+1,n>>8)
        register(7,0xbf^(1<<channel));register(8+channel,12 if kind=='quiet' else 15)
    elif kind=='noise':
        register(6,n);register(7,0xbf^(1<<(channel+3)));register(8+channel,15)
    code.extend((0x76,0x18,0xfd)) # ordinary HALT, stable sound; no interrupts delivered in witness
    rom=bytearray(0x4000);rom[:2]=b'AB';struct.pack_into('<H',rom,2,ENTRY)
    rom[ENTRY-BASE:ENTRY-BASE+len(code)]=code
    return bytes(rom)
