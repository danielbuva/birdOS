"""Actual py65 NMOS/CMOS CPU timing and passive controller read sink."""
import hashlib
import sys
from pathlib import Path
PIN='8e51f149647f2c2b44e5eb54350057771ccaef97f5f3d593fa3737e44c1ce4b7'
# Named input sequence, electrical levels built independently of expected values.
FRAMES=((),('up',),('right',),('up','right'),('down',),('left',),(),('right',),())

class Bus:
    def __init__(self,payload,system):
        self.mem=bytearray(65536)
        self.base,self.port,self.result=(0x4000,0x280,0x2200) if system=='7800' else (0x200,0xfcb0,0x1800)
        data=payload[128:] if system=='7800' else payload[10:]
        self.mem[self.base:self.base+len(data)]=data;self.end=self.base+len(data)
        self.system=system;self.clock=0;self.reads=[];self.writes=[]
    def __getitem__(self,addr):
        if addr==self.port:
            controls=FRAMES[len(self.reads)]
            if self.system=='7800':
                value=0x0f|sum((name not in controls)<<(4+i) for i,name in enumerate(('up','down','left','right')))
            else:
                value=sum((name in controls)<<(4+i) for i,name in enumerate(('right','left','down','up')))
            self.reads.append((self.clock,value));return value
        assert self.base<=addr<self.end,hex(addr)
        return self.mem[addr]
    def __setitem__(self,addr,value):
        assert self.result<=addr<self.result+9,hex(addr)
        self.mem[addr]=value;self.writes.append((addr,value))

def execute(payload,wheel,system):
    assert hashlib.sha256(Path(wheel).read_bytes()).hexdigest()==PIN
    path=str(Path(wheel).resolve())
    if path not in sys.path:sys.path.insert(0,path)
    if system=='7800':
        from py65.devices.mpu6502 import MPU
    else:
        from py65.devices.mpu65c02 import MPU
    bus=Bus(payload,system);cpu=MPU(memory=bus,pc=None if system=='7800' else 0x200)
    initial=cpu.processorCycles
    for step in range(3000):
        bus.clock=cpu.processorCycles-initial
        prev=cpu.pc;cpu.step()
        if cpu.pc==prev:return bus,cpu.processorCycles-initial,step+1
    raise AssertionError('terminal loop missing')
