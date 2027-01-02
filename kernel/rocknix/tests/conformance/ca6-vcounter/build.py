# SPDX-License-Identifier: GPL-2.0-or-later
"""Original Sega Mode 4 vertical-counter recorder, CPU/display only."""
def make(gg):
    rom=bytearray(32768)
    rom[:3]=bytes((0xc3,0,1));rom[0x38:0x3a]=b'\xed\x4d';rom[0x66:0x68]=b'\xed\x45'
    code=bytearray((0xf3,0x31,0xf0,0xdf,0xdb,0xbf))
    def emit(*ops):code.extend(ops)
    def out(port,value):emit(0x3e,value,0xd3,port,0,0,0)
    def reg(n,v):out(0xbf,v);out(0xbf,0x80|n)
    def address(addr,cram=False):out(0xbf,addr&255);out(0xbf,0xc0 if cram else 0x40|(addr>>8))
    def copy(src,addr,data,cram=False):
        address(addr,cram);n=len(data)
        emit(0x21,src&255,src>>8,0x01,n&255,n>>8)
        emit(0x7e,0xd3,0xbe,0x23,0x0b,0x78,0xb1,0x20,0xf7)
        rom[src:src+n]=data
    reg(1,0x80)
    for volume in (0x9f,0xbf,0xdf,0xff):out(0x7f,volume)
    for n,v in ((0,0x06),(2,0xff),(3,0xff),(4,0xff),(5,0xff),
                (6,0xfb),(7,0),(8,0),(9,0),(10,0xff)):reg(n,v)
    copy(0x1000,0,bytes(32)+bytes((255,0,0,0))*8)
    names=bytearray(32*28*2)
    names[2*(5*32+15)]=1 # fixed white reference
    for tile in range(66):
        x=7+tile//16;y=5+tile%16
        names[2*(y*32+x)]=16+tile
    copy(0x1100,0x3800,names)
    copy(0x1800,0x3f00,bytes((0xd0,)))
    pal=bytearray(64 if gg else 32)
    if gg:pal[2:4]=bytes((255,15))
    else:pal[1]=0x3f
    copy(0x1900,0,pal,cram=True)
    # Keep display blank until trace copied; VCounter runs normally anyway.
    emit(0x21,0,0xc0,0x11,0x0d,0x02) # HL=C000, DE=525
    emit(0xdb,0x7e,0xb7,0x20,0xfb) # wait for line zero
    loop=len(code)
    emit(0x77,0x23,0x1b,0x47,0x7a,0xb3,0x28,0) # store,next,count,save prev,test DE,done?
    done_branch=len(code)-1
    emit(0xdb,0x7e,0xb8,0x28,0xfb) # wait for VCounter different than B
    emit(0x18,(loop-(len(code)+2))&255)
    code[done_branch]=(len(code)-(done_branch+1))&255
    emit(0xaf,0x77,0x23,0x77,0x23,0x77) # three zero padding rows
    # 528 rows, plane 0 = trace byte; other planes zero. 66 consecutive tiles.
    address(16*32)
    emit(0x21,0,0xc0,0x01,0x10,0x02) # HL=C000, BC=528
    draw=len(code)
    emit(0x7e,0xd3,0xbe,0,0,0,0xaf)
    for _ in range(3):emit(0xd3,0xbe,0,0,0)
    emit(0x23,0x0b,0x78,0xb1,0x20,(draw-(len(code)+6))&255)
    reg(1,0xc0);emit(0x18,0xfe)
    assert 0x100+len(code)<0x1000
    rom[0x100:0x100+len(code)]=code
    rom[0x7ff0:0x7ff8]=b'TMR SEGA'
    rom[0x7ffa:0x7ffc]=(sum(rom[:0x7ff0])&65535).to_bytes(2,'little')
    rom[0x7fff]=0x6c if gg else 0x4c
    return bytes(rom)
