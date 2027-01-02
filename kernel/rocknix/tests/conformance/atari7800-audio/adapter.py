"""Actual pinned py65 CPU writes and unmodified Stella AudioChannel playback."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile

PY_PIN='8e51f149647f2c2b44e5eb54350057771ccaef97f5f3d593fa3737e44c1ce4b7'
STELLA_PIN='69ac3220d37dbd6da3d2de9fffa5971bf93dd24b258613e3c4f86b4c2dd5bbe0'
MEMBERS=('src/common/bspf.hxx','src/emucore/Serializable.hxx','src/emucore/Serializer.hxx',
         'src/emucore/Serializer.cxx','src/emucore/FSNode.hxx',
         'src/emucore/tia/AudioChannel.hxx','src/emucore/tia/AudioChannel.cxx','License.txt')
def compile_chip(archive,folder,cxx):
    assert hashlib.sha256(archive.read_bytes()).hexdigest()==STELLA_PIN
    # Only exact required source members from verified archive, not demo ROMs.
    with tarfile.open(archive,'r:xz') as tar:
        for name in MEMBERS:
            member=tar.getmember('stella-7.0/'+name);assert member.isfile()
            path=folder/name;path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(tar.extractfile(member).read())
    wrapper=Path(__file__).resolve().parent/'chip.cpp'
    exe=folder/'chip'
    subprocess.run([cxx,'-std=c++20','-O2','-ffunction-sections','-fdata-sections','-Wl,--gc-sections',
                    '-I',str(folder/'src/common'),'-I',str(folder/'src/emucore'),'-I',str(folder/'src/emucore/tia'),
                    str(wrapper),str(folder/'src/emucore/tia/AudioChannel.cxx'),str(folder/'src/emucore/Serializer.cxx'),
                    '-o',str(exe)],check=True,timeout=60)
    return exe
class Bus:
    def __init__(self,rom):
        self.mem=bytearray(65536);self.mem[0x4000:]=rom
        self.writes=[]
    def __getitem__(self,addr):
        assert 0x4000<=addr<=0xffff,hex(addr)
        return self.mem[addr]
    def __setitem__(self,addr,value):
        assert 0x15<=addr<=0x1a,hex(addr)
        self.mem[addr]=value;self.writes.append((addr,value))
def execute(a78,wheel):
    assert hashlib.sha256(wheel.read_bytes()).hexdigest()==PY_PIN
    path=str(wheel.resolve())
    if path not in sys.path:sys.path.insert(0,path)
    from py65.devices.mpu6502 import MPU
    bus=Bus(a78[128:]);cpu=MPU(memory=bus,pc=None)
    for _ in range(100):
        old=cpu.pc;cpu.step()
        if cpu.pc==old:
            return bus
    raise AssertionError('terminal loop missing')
def render(exe,bus):
    # Feed actual captured final register values to two TIA AudioChannels.
    args=[bus.mem[reg+ch] for ch in (0,1) for reg in (0x15,0x17,0x19)]
    data=subprocess.check_output([str(exe)]+list(map(str,args)),timeout=10)
    assert len(data)==8192
    return data[::2],data[1::2]
