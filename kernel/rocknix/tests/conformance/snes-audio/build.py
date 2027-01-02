# SPDX-License-Identifier: GPL-2.0-or-later
"""Emit an original 65C816 cartridge uploading an original SPC700 program.

No boot ROM bytes are included: only the documented normal four-port protocol.
"""
import struct

CASES = ('silent',) + tuple(f'voice{i}-{side}' for i in range(8) for side in ('left','right'))
# Rational periods in 32 kHz S-DSP sample units; 16 BRR sample loop.
PITCHES = (0x200, 0x280, 0x300, 0x380, 0x400, 0x480, 0x500, 0x600)
SAMPLE = (0,3,5,6,7,6,5,3,0,-3,-5,-6,-7,-6,-5,-3)


def pack16(x):
    return struct.pack('<H', x)


def apu(case):
    assert case in CASES
    code = bytearray()
    def dsp(address, value):
        # SPC700 MOV dp,#imm (operand order imm,dp)
        code.extend((0x8f,address,0xf2,0x8f,value,0xf3))
    code.append(0x20)  # CLRP: direct page zero
    # Mute and keep echo disabled during voice setup. No echo RAM writes.
    for address,value in ((0x6c,0x60),(0x4c,0),(0x5c,255),
                          (0x2d,0),(0x3d,0),(0x4d,0),(0x0c,0x7f),
                          (0x1c,0x7f),(0x2c,0),(0x3c,0),
                          (0x5d,4),(0x6d,0x60),(0x7d,0)):
        dsp(address,value)
    for v in range(8):
        dsp(16*v,0)
        dsp(16*v+1,0)
    if case != 'silent':
        v=int(case[5]); side=case.split('-')[1]; pitch=PITCHES[v]; reg=16*v
        for address,value in ((reg,0x60 if side=='left' else 0),
                              (reg+1,0x60 if side=='right' else 0),
                              (reg+2,pitch&255),(reg+3,pitch>>8),
                              (reg+4,0),(reg+5,0),(reg+6,0),(reg+7,127)):
            dsp(address,value)
    dsp(0x6c,0x20) # unmute, no echo writes
    dsp(0x5c,0)
    dsp(0x4c,0 if case=='silent' else 1<<int(case[5]))
    code.extend((0x2f,0xfe)) # BRA self, stable steady state
    assert len(code)<0x200
    # Upload base $0200, directory at $0400, loop data at $0410.
    b=bytearray(0x219)
    b[:len(code)]=code
    b[0x200:0x204]=pack16(0x0410)*2
    b[0x210]=0xA3 # shift 10, filter 0, end+loop
    b[0x211:0x219]=bytes(((a&15)<<4)|(z&15) for a,z in zip(SAMPLE[::2],SAMPLE[1::2]))
    return bytes(b)


def build(case):
    payload=apu(case)
    rom=bytearray(b'\xff'*32768)
    code=bytearray()
    def emit(*x): code.extend(x)
    def absop(op,address): emit(op,*pack16(address))
    def write(address,value): emit(0xa9,value);absop(0x8d,address)
    def branch(op,at):
        delta=at-(len(code)+2)
        assert -128<=delta<=127
        emit(op,delta&255)
    def wait(address,val):
        start=len(code);absop(0xad,address);emit(0xc9,val);branch(0xd0,start)
    emit(0x78,0xd8,0x18,0xfb,0xc2,0x10,0xe2,0x20,
         0xa2,0xff,0x1f,0x9a,0x4b,0xab) # known CPU mode, stack, DB
    write(0x4200,0); write(0x2100,0x80)
    wait(0x2140,0xaa);wait(0x2141,0xbb)
    write(0x2142,0);write(0x2143,2);write(0x2141,1);write(0x2140,0xcc)
    wait(0x2140,0xcc)
    emit(0xa2,0,0) # X=0, 16-bit
    loop=len(code)
    absop(0xbd,0x9000);absop(0x8d,0x2141) # data byte
    emit(0x8a);absop(0x8d,0x2140) # low byte of X is token
    check=len(code);absop(0xcd,0x2140);branch(0xd0,check)
    emit(0xe8,0xe0,*pack16(len(payload)));branch(0xd0,loop)
    write(0x2142,0);write(0x2143,2);write(0x2141,0)
    write(0x2140,(len(payload)+1)&255) # next token after skipping one => execute
    halt_address=0x8000+len(code);emit(0x80,0xfe)
    assert len(code)<0x1000
    rom[:len(code)]=code
    rom[0x1000:0x1000+len(payload)]=payload
    rom[0x7fc0:0x7fd5]=b'CA4 APU VOICE TEST   '
    rom[0x7fd5:0x7fdc]=bytes((0x20,0,5,0,1,0,0))
    for offset in range(0x7fe0,0x8000,2):rom[offset:offset+2]=pack16(halt_address)
    rom[0x7ffc:0x7ffe]=pack16(0x8000)
    rom[0x7fdc:0x7fe0]=bytes(4)
    chk=(sum(rom)+510)&65535
    rom[0x7fdc:0x7fe0]=pack16(chk^65535)+pack16(chk)
    assert len(rom)==32768 and sum(rom)&65535==chk
    return bytes(rom)
