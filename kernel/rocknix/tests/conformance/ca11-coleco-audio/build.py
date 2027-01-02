# SPDX-License-Identifier: GPL-2.0-or-later
"""Original Coleco sound-only cartridges using ordinary Z80 I/O instructions."""
import struct

# name, isolated generator (0..2=tone; 3=noise; None=silence),
# divider, noise selector, attenuation code.
CASES=(('silent',None,0,0,15),('tone0',0,233,0,0),('tone1',1,317,0,0),
       ('tone2',2,157,0,0),('tone0-quiet',0,233,0,3),
       ('periodic0',3,0,0,0),('periodic1',3,0,1,0),('periodic2',3,0,2,0),
       ('periodic-linked',3,157,3,0),('white',3,0,4,0))


def make(case):
    name, channel, divider, noise, volume=case
    code=bytearray((0xf3,))  # DI
    def wr(value):
        # LD A,n; OUT (FFh),A; eight NOP = at least 32 T-states between writes.
        code.extend((0x3e,value,0xd3,0xff));code.extend(bytes(8))
    for ch in range(4):wr(0x9f+0x20*ch)
    # Initial tone registers are explicitly loaded while muted.
    for ch in range(3):
        n=divider if channel==ch or channel==3 and noise&3==3 and ch==2 else 255
        wr(0x80+0x20*ch+(n&15));wr(n>>4)
    wr(0xe0+noise)
    if channel is not None:wr(0x90+0x20*channel+volume)
    code.append(0x76)  # HALT after static output setup
    rom=bytearray(32768);rom[:2]=b'\x55\xaa';struct.pack_into('<H',rom,10,0x8040)
    rom[0x40:0x40+len(code)]=code
    return bytes(rom)


def static_trace(rom):
    """Strict decode of the source-local emitter's small allowed instruction set."""
    assert rom[:2]==b'\x55\xaa' and struct.unpack_from('<H',rom,10)==(0x8040,)
    at=0x40;cycle=0;a=0;writes=[]
    while at<len(rom):
        op=rom[at];at+=1
        if op in (0xf3,0x00):cycle+=4
        elif op==0x3e:a=rom[at];at+=1;cycle+=7
        elif op==0xd3:
            assert rom[at]==255;at+=1;writes.append((cycle,a));cycle+=11
        elif op==0x76:return writes
        else:raise AssertionError(('unexpected emitted opcode',op))
    raise AssertionError('missing halt')
