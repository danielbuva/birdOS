"""Actual py65 CPU with passive register levels preconfigured in host model."""
import hashlib
import sys
from pathlib import Path

PIN='8e51f149647f2c2b44e5eb54350057771ccaef97f5f3d593fa3737e44c1ce4b7'

class Bus:
    def __init__(self,rom,mode,states):
        self.mem=bytearray(65536)
        self.mem[0x4000:]=rom
        self.reads=[];self.writes=[];self.inputs={}
        ports=0
        for player,(directions,right,left) in enumerate(states):
            # Independent electrical line levels from the 7800 manual.
            for bit,name in enumerate(('up','down','left','right')):
                if name not in directions:ports|=1<<(bit+(4 if player==0 else 0))
            if mode=='single':self.inputs[0x0c+player]=0 if right else 0x80
            else:
                self.inputs[0x08+2*player]=0x80 if right else 0
                self.inputs[0x09+2*player]=0x80 if left else 0
        self.inputs[0x280]=ports
    def __getitem__(self,address):
        if address in self.inputs:
            self.reads.append(address);return self.inputs[address]
        # Only direct ROM and disposable result RAM are used.
        assert address>=0x4000 or address in (0x2200,0x2201),hex(address)
        return self.mem[address]
    def __setitem__(self,address,value):
        assert address in (0x2200,0x2201),hex(address)
        self.writes.append((address,value));self.mem[address]=value

def execute(a78,wheel,mode,states):
    assert hashlib.sha256(Path(wheel).read_bytes()).hexdigest()==PIN
    path=str(Path(wheel).resolve())
    if path not in sys.path:sys.path.insert(0,path)
    from py65.devices.mpu6502 import MPU
    bus=Bus(a78[128:],mode,states);cpu=MPU(memory=bus,pc=None)
    for _ in range(100):
        old=cpu.pc;cpu.step()
        if cpu.pc==old:return bus
    raise AssertionError('terminal loop missing')
