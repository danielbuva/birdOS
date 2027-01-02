"""Actual independent 65C02 CPU witness; no full Lynx hardware model."""
from pathlib import Path
import hashlib
import sys
PIN="8e51f149647f2c2b44e5eb54350057771ccaef97f5f3d593fa3737e44c1ce4b7"
SIZE=8160


class Bus:
    def __init__(self,bll):
        assert bll[:2]==b"\x80\x08" and bll[6:10]==b"BS93"
        load=int.from_bytes(bll[2:4],"big")
        assert load==0x200 and int.from_bytes(bll[4:6],"big")==len(bll)
        self.mem=bytearray(65536);self.mem[load:load+len(bll)-10]=bll[10:]
        self.writes=[]
    def __getitem__(self,address):return self.mem[address]
    def __setitem__(self,address,value):
        assert (0<=address<0x200 or 0x8000<=address<0x8000+SIZE
                or 0xA000<=address<0xA000+SIZE or address in (0xFD00,0xFD01,0xFD02,0xFD08,
                0xFD09,0xFD0A,0xFD92,0xFD93,0xFD94,0xFD95) or 0xFDA0<=address<0xFDC0)
        self.mem[address]=value;self.writes.append((address,value))


def execute(bll,wheel):
    assert hashlib.sha256(Path(wheel).read_bytes()).hexdigest()==PIN
    sys.path.insert(0,str(Path(wheel).resolve()))
    from py65.devices.mpu65c02 import MPU
    bus=Bus(bll);cpu=MPU(memory=bus,pc=0x200)
    for _ in range(800000):
        prev=cpu.pc;cpu.step()
        if cpu.pc==prev:break
    else:raise AssertionError("bounded initialization did not settle")
    assert bus.writes[0]==(0xFD92,0) and bus.writes[-1]==(0xFD92,0x0D)
    for address,v in ((0xFD00,158),(0xFD01,0x18),(0xFD02,158),(0xFD08,104),(0xFD09,0x1F),
                      (0xFD0A,104),(0xFD92,0x0D),(0xFD93,41)):
        assert bus.mem[address]==v
    # Every framebuffer byte must be written exactly once, no guard regions touched.
    for base in (0x8000,0xA000):
        assert [address for address,_ in bus.writes if base<=address<base+SIZE]==list(range(base,base+SIZE))
    # Palette registers must be written before DMA is enabled.
    assert [a for a,_ in bus.writes if 0xFDA0<=a<0xFDC0]==[a for i in range(16) for a in (0xFDA0+i,0xFDB0+i)]
    return bus


def decode(mem,base=None):
    assert mem[0xFD92]==0x0D
    if base is None:
        base=(mem[0xFD95]<<8)|(mem[0xFD94]&0xFC)
    assert base in (0x8000,0xA000)
    colors=[]
    for p in range(16):
        green=mem[0xFDA0+p];br=mem[0xFDB0+p]
        colors.append(bytes(((br&15)*17,(green&15)*17,(br>>4)*17)))
    return b"".join(colors[p] for pair in mem[base:base+SIZE] for p in (pair>>4,pair&15))
