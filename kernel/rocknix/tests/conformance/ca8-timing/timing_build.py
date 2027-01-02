# SPDX-License-Identifier: CC0-1.0
"""Original NGP timing witness: scanline changes counted across full VBlank cycles."""
import importlib.util
import struct
from pathlib import Path
spec=importlib.util.spec_from_file_location('ngp_input_setup',Path(__file__).resolve().parents[1]/'ca8-input/cartridge.py')
source=importlib.util.module_from_spec(spec)
spec.loader.exec_module(source)
Program=source.Program

PREV,COUNT,START,SEQUENCE,REFRESH=0x5000,0x5001,0x5002,0x5003,0x5004

def cartridge(color):
    p=Program()
    for i,(size,addr,val) in enumerate(source.setup(color)):
        if i%32==0:p.wait_vblank()
        if size==0:p.bit7(addr,val)
        elif size==1:p.ld8(addr,val)
        else:p.ld16(addr,val)
    p.ld8(SEQUENCE,0)
    def read(a):p.code+=b'\xc1'+struct.pack('<H',a)+b'\x21'
    def store(a):p.code+=b'\xf1'+struct.pack('<H',a)+b'\x41'
    def compare(a):p.code+=b'\xc1'+struct.pack('<H',a)+b'\xf1'
    def inc(a):p.code+=b'\xc1'+struct.pack('<H',a)+b'\x61'
    def branch(cond,target):
        off=target-(len(p.code)+2)
        assert -128<=off<=127
        p.code+=bytes((cond,off&255))
    loop=len(p.code)
    p.wait_vblank()
    read(0x8009)
    store(PREV)
    store(START)
    p.ld8(COUNT,0)
    sample=len(p.code)
    read(0x8009)
    compare(PREV)
    branch(0x66,sample) # JR Z while same line
    store(PREV)
    inc(COUNT)
    compare(START)
    branch(0x6e,sample) # full scan finished when start line repeats
    p.code+=b'\x08\x6f\x4e' # watchdog service, no BIOS vector edits
    inc(SEQUENCE)
    read(0x8006) # read only standard frame period register; never change
    store(REFRESH)
    for row,field in ((3,COUNT),(7,SEQUENCE),(11,REFRESH),(15,START)):
        for bit in range(8):
            address=0x9000+2*(row*32+3+bit)
            read(field)
            p.code+=b'\xc9\xcc'+bytes((1<<bit,))
            p.code+=b'\x66\x08'
            p.ld16(address,257)
            p.code+=b'\x68\x06'
            p.ld16(address,256)
    p.code+=b'\x78'+struct.pack('<h',loop-(len(p.code)+3))
    header=bytearray(source.ENTRY)
    header[:28]=b' LICENSED BY SNK CORPORATION'
    struct.pack_into('<IHBB',header,0x1c,source.LOAD+source.ENTRY,0,0,0x10 if color else 0)
    header[0x24:0x30]=b'BIRD TIMING '
    image=bytes(header)+p.code
    assert len(image)<source.SIZE
    return image+b'\xff'*(source.SIZE-len(image))
