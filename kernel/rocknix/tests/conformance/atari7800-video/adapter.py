"""External CPU witness and bounded decoder of documented ordinary MARIA setup.

The actual py65 CPU executes the cartridge initialization. The model below only
represents a VBlank-ready register bus and declared display-list subset; it is
not an Atari 7800 emulator or DMA/timing model.
"""
import hashlib
import sys
from pathlib import Path

PIN='8e51f149647f2c2b44e5eb54350057771ccaef97f5f3d593fa3737e44c1ce4b7'


class Bus:
    def __init__(self,rom):
        self.mem=bytearray(65536);self.mem[0x4000:]=rom; self.writes=[]
    def __getitem__(self,address):
        if address==0x28:return 0x80 # model only: a ready VBlank
        return self.mem[address]
    def __setitem__(self,address,value):
        assert address<0x4000
        self.writes.append((address,value));self.mem[address]=value


def execute(a78,wheel):
    assert hashlib.sha256(Path(wheel).read_bytes()).hexdigest()==PIN
    sys.path.insert(0,str(Path(wheel).resolve()))
    from py65.devices.mpu6502 import MPU
    bus=Bus(a78[128:]); cpu=MPU(memory=bus,pc=None)
    for _ in range(10000):
        old=cpu.pc;cpu.step()
        if cpu.pc==old: break
    else: raise AssertionError('initialization did not settle')
    assert bus.writes[0]==(0x3c,0x60) and bus.writes[-1][0]==0x3c
    assert bus.writes[-1][1]&0x60==0x40
    positions={a:i for i,(a,_) in enumerate(bus.writes)}
    assert positions[0x2c]<positions[0x3c] and positions[0x30]<positions[0x3c]
    return bus


def decode(mem):
    ctrl=mem[0x3c]; high=ctrl&3==3; background=mem[0x20]; dll=mem[0x2c]*256+mem[0x30]
    rows=[]
    for entry in range(16):
        flags,hi,lo=mem[dll+entry*3:dll+entry*3+3]; assert flags==15
        dl=(hi<<8)|lo
        for offset in range(flags,-1,-1):
            pixels=bytearray((background,))*320
            p=dl
            rich=None
            for _ in range(8):
                low,mode=mem[p:p+2]
                if not mode: break
                if mode&31:
                    assert rich is not None
                    header=mode; addr=mem[p+2]*256+low; pos=mem[p+3]; indirect=False;p+=4
                else:
                    assert mode&0x40 and not mode&0x1f
                    rich=bool(mode&128);indirect=bool(mode&32)
                    addr=mem[p+2]*256+low; header=mem[p+3];pos=mem[p+4];p+=5
                count=32-(header&31); pal=header>>5; raw=[]
                if indirect:
                    for i in range(count):
                        char=((mem[0x34]+offset)&255)*256+mem[addr+i]
                        raw.extend(mem[char:char+ (2 if ctrl&16 else 1)])
                else:
                    addr=(addr+offset*256)&65535;raw=mem[addr:addr+count]
                codes=[]
                for b in raw:
                    if high:
                        assert not rich
                        codes.extend((b>>i)&1 for i in range(7,-1,-1))
                    elif rich:
                        codes.extend((((b>>6)&3)|b&12,((b>>4)&3)|((b&3)<<2)))
                    else:
                        codes.extend((b>>i)&3 for i in (6,4,2,0))
                # The 320A fixture pairs overlay zeros/ones; partially transparent
                # pairs are only used on initially blank base. No other pair behavior claimed.
                for i,c in enumerate(codes):
                    col=0
                    if high:
                        col=mem[0x20+4*pal+2] if c else 0
                    elif rich:
                        if c&3:col=mem[0x20+4*((pal&4)+(c>>2))+(c&3)]
                    else:
                        if c:col=mem[0x20+4*pal+c]
                    x=pos*2+i*(1 if high else 2)
                    if col or ctrl&4:
                        assert 0<=x<320
                        n=1 if high else 2
                        pixels[x:x+n]=bytes((col if col else background,))*n
            else: raise AssertionError('missing display list terminator')
            rows.append(bytes(pixels))
    assert all(row==bytes((background,))*320 for row in rows[:16]+rows[208:])
    return b''.join(rows[16:208])
