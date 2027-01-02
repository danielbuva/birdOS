# SPDX-License-Identifier: GPL-2.0-or-later
"""Original LoROM records ordinary VBlank NMI count and latched VCounter."""
import struct
def le16(n):return struct.pack('<H',n)
def make():
    code=bytearray()
    rom=bytearray([255])*32768
    data_position=0x2000
    def emit(*b):code.extend(b)
    def write(a,v):emit(0xa9,v,0x8d,*le16(a))
    def put(data):
        nonlocal data_position
        pos=data_position;data_position+=len(data);assert data_position<0x7fc0
        rom[pos:data_position]=data;return pos+0x8000
    def dma(data,dest,mode=0):
        a=put(data)
        for r,v in ((0x4300,mode),(0x4301,dest),(0x4302,a&255),(0x4303,a>>8),
                    (0x4304,0),(0x4305,len(data)&255),(0x4306,len(data)>>8),(0x420b,1)):write(r,v)
    def vram(address,data):
        write(0x2116,address&255);write(0x2117,address>>8);dma(data,0x18,1)
    emit(0x78,0xd8,0x18,0xfb,0xc2,0x10,0xe2,0x20,0xa2,0xff,0x1f,0x9a,0x4b,0xab)
    write(0x2100,0x8f)
    for a in (0x4200,0x420c,0x420d,0x2106,0x210b,0x2123,0x2124,0x2125,0x212a,0x212b,
              0x212d,0x212e,0x212f,0x2130,0x2131,0x2133):write(a,0)
    write(0x2105,3);write(0x2107,0x40)
    for a in (0x210d,0x210e):write(a,0);write(a,0)
    write(0x2115,0x80)
    tiles=bytearray()
    for t in range(21):
        for p in range(0,8,2):
            for y in range(8):
                tiles.extend(255 if (t>>bit)&1 else 0 for bit in (p,p+1))
    vram(0,tiles)
    row=[x+1 if x<19 else 20 if x==31 else 0 for x in range(32)]
    vram(0x4000,b''.join(le16(t) for t in row*32))
    write(0x2121,0);dma(b''.join(le16(0x7fff if i==20 else 0) for i in range(21)),0x22)
    write(0x212c,1);write(0x2100,0x0f)
    write(0x4201,0xff) # enable software HV latch, leave external pins high
    write(0x0100,0xf0) # known initial NMI count, designed to wrap early
    # Enable NMI outside VBlank, after clearing previous flag.
    emit(0x2c,0x12,0x42,0x10,0xfb,0x2c,0x12,0x42,0x30,0xfb,0xad,0x10,0x42)
    write(0x4200,0x80)
    loop=0x8000+len(code);emit(0x80,0xfe)
    assert len(code)<0x800
    rom[:len(code)]=code
    code=bytearray()
    # Native NMI, A8/X16. No long computation before latch.
    emit(0x48,0xad,0x37,0x21,0xad,0x3f,0x21) # PHA; latch HV; reset read toggles
    emit(0xad,0x3d,0x21,0x8d,0x01,0x01,0xad,0x3d,0x21,0x29,1,0x8d,0x02,0x01)
    emit(0xad,0x12,0x42,0x29,0x80,0x8d,0x03,0x01) # HVBJOY
    emit(0xad,0x10,0x42,0x29,0x80,0x8d,0x04,0x01) # RDNMI acknowledge
    emit(0xee,0x00,0x01) # INC count
    write(0x2121,1)
    # Output measured bits individually as palette choices. No self-check.
    for addr,bits in ((0x0100,range(8)),(0x0101,range(8)),(0x0102,(0,)),
                      (0x0103,(7,)),(0x0104,(7,))):
        for bit in bits:
            emit(0xad,*le16(addr),0x29,1<<bit,0xf0,12) # BEQ black
            write(0x2122,0xff);write(0x2122,0x7f);emit(0x80,10)
            write(0x2122,0);write(0x2122,0)
    emit(0x68,0x40) # PLA; RTI
    rom[0x800:0x800+len(code)]=code
    rom[0x7fc0:0x7fd5]=b'CA4 NMI TIMING       '
    rom[0x7fd5:0x7fdc]=bytes((0x20,0,5,0,1,0,0))
    for o in range(0x7fe0,0x8000,2):rom[o:o+2]=le16(loop)
    rom[0x7fea:0x7fec]=le16(0x8800) # native NMI vector
    rom[0x7ffa:0x7ffc]=le16(0x8800) # emulation NMI, not used
    rom[0x7ffc:0x7ffe]=le16(0x8000)
    rom[0x7fdc:0x7fe0]=bytes(4);total=(sum(rom)+510)&65535
    rom[0x7fdc:0x7fe0]=le16(total^65535)+le16(total)
    assert len(rom)==32768 and sum(rom)&65535==total
    return bytes(rom)
