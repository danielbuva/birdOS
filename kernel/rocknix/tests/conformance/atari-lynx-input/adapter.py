"""Independent py65 CPU executes RAM object against synthetic read-only inputs."""
import hashlib
import sys
from pathlib import Path
PIN='8e51f149647f2c2b44e5eb54350057771ccaef97f5f3d593fa3737e44c1ce4b7'
class Bus:
    def __init__(self,bll,orientation,frames,cart_lines):
        self.mem=bytearray(65536)
        start=int.from_bytes(bll[2:4],'big')
        assert bll[:2]==b'\x80\x08' and bll[6:10]==b'BS93' and start==0x200
        assert int.from_bytes(bll[4:6],'big')==len(bll)
        self.mem[start:start+len(bll)-10]=bll[10:]
        self.end=start+len(bll)-10
        self.frames=frames;self.idx=0;self.cart_lines=cart_lines
        # Register-level line order from Epyx/Atari Handy hardware addresses.
        self.order=('outside','inside','option2','option1')+(
            ('right','left','down','up') if orientation=='normal' else ('left','right','up','down'))
        self.reads=[];self.writes=[]
    def __getitem__(self,addr):
        if addr==0xfcb0:
            self.reads.append(addr)
            return sum((name in self.frames[self.idx])<<bit for bit,name in enumerate(self.order))
        if addr==0xfcb1:
            self.reads.append(addr)
            result=self.cart_lines | int('pause' in self.frames[self.idx])
            self.idx+=1;return result
        assert 0x200<=addr<self.end or 0x400<=addr<0x410,hex(addr)
        return self.mem[addr]
    def __setitem__(self,addr,value):
        assert 0x400<=addr<0x410,hex(addr)
        self.mem[addr]=value;self.writes.append((addr,value))

def execute(bll,wheel,orientation,frames,cart_lines):
    assert hashlib.sha256(Path(wheel).read_bytes()).hexdigest()==PIN
    path=str(Path(wheel).resolve())
    if path not in sys.path:sys.path.insert(0,path)
    from py65.devices.mpu65c02 import MPU
    bus=Bus(bll,orientation,frames,cart_lines)
    cpu=MPU(memory=bus,pc=0x200)
    for _ in range(100):
        old=cpu.pc;cpu.step()
        if cpu.pc==old:return bus
    raise AssertionError('terminal loop missing')
