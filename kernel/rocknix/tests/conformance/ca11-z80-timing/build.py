"""Original MSX and ColecoVision CPU pulse-train cartridges, CC0."""
import struct

SYSTEMS=('msx','coleco')

def make(system):
    if system=='msx':
        base,entry,rom=0x4000,0x4040,bytearray(0x4000)
        rom[:2]=b'AB'
        struct.pack_into('<H',rom,2,entry)
    else:
        assert system=='coleco'
        base,entry,rom=0x8000,0x8040,bytearray(0x8000)
        rom[:2]=b'\x55\xaa'
        struct.pack_into('<5H',rom,2,0x7000,0x7080,0x7100,0x7128,entry)
        for i in range(7):rom[12+3*i:15+3*i]=bytes((0xc3,0x30,0x80))
        rom[33:36]=bytes((0xc3,0x31,0x80))
        rom[0x30:0x33]=bytes((0xc9,0xed,0x45))
    code=bytearray((0xf3,)) # DI
    def out(port,value):
        code.extend((0x3e,value,0xd3,port)) # LD A,n ; OUT (n),A
    if system=='msx':
        # Choose PSG amplitude A, then ordinary fixed-volume data writes.
        out(0xa0,8)
        port,on,off=0xa1,15,0
    else:
        # SN76489 channel 0 attenuation commands (mute / audible).
        port,on,off=0xff,0x90,0x9f
    # First write then eight ordinary intervals.
    out(port,off)
    for index,count in enumerate((1,2,17,64,128,255,17,1)):
        code.extend((0x06,count,0x10,0xfe)) # LD B,n ; DJNZ self
        out(port,on if index%2==0 else off)
    code.extend((0x76,0x18,0xfd)) # HALT; stay halted if resumed
    rom[entry-base:entry-base+len(code)]=code
    return bytes(rom)
