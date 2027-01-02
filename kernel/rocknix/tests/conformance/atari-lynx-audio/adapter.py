"""Pinned actual py65 CPU and unmodified native libvgm Mikey core."""
import hashlib
from pathlib import Path
import struct
import subprocess
import sys
import tarfile
PY_PIN='8e51f149647f2c2b44e5eb54350057771ccaef97f5f3d593fa3737e44c1ce4b7'
COMMIT='faa326bbf6818a435eddf328ca1f9e5cc34d1a42'
CHIP_PIN='880680f8d505edf44d08320665fca8d8f8e6201ffd3044cf01bf483de716e804'
MEMBERS=('_stdbool.h','stdtype.h','common_def.h','emu/EmuCores.h','emu/EmuHelper.h',
         'emu/EmuStructs.h','emu/SoundDevs.h','emu/cores/emutypes.h','emu/snddef.h',
         'emu/cores/mikey.c','emu/cores/mikey.h')
def compile_chip(archive,folder,cc):
    assert hashlib.sha256(archive.read_bytes()).hexdigest()==CHIP_PIN
    with tarfile.open(archive,'r:gz') as tar:
        for name in MEMBERS:
            member=tar.getmember(f'libvgm-{COMMIT}/{name}');assert member.isfile()
            path=folder/name;path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(tar.extractfile(member).read())
    wrapper=Path(__file__).resolve().parent/'chip.c';exe=folder/'chip'
    subprocess.run([cc,'-std=c99','-O2','-I',str(folder),str(wrapper),
                    str(folder/'emu/cores/mikey.c'),'-o',str(exe)],check=True,timeout=60)
    return exe
class Bus:
    def __init__(self,bll):
        assert bll[:4]==b'\x80\x08\x02\x00' and bll[6:10]==b'BS93'
        assert int.from_bytes(bll[4:6],'big')==len(bll)
        self.mem=bytearray(65536);self.mem[0x200:0x200+len(bll)-10]=bll[10:]
        self.end=0x200+len(bll)-10;self.writes=[]
    def __getitem__(self,addr):
        assert 0x200<=addr<self.end,hex(addr)
        return self.mem[addr]
    def __setitem__(self,addr,value):
        assert 0xfd20<=addr<=0xfd3f or addr==0xfd50,hex(addr)
        self.writes.append((addr,value))
def execute(bll,wheel):
    assert hashlib.sha256(wheel.read_bytes()).hexdigest()==PY_PIN
    path=str(wheel.resolve())
    if path not in sys.path:sys.path.insert(0,path)
    from py65.devices.mpu65c02 import MPU
    bus=Bus(bll);cpu=MPU(memory=bus,pc=0x200)
    for _ in range(160):
        old=cpu.pc;cpu.step()
        if cpu.pc==old:return bus
    raise AssertionError('terminal loop missing')
def render(exe,bus):
    args=[str(v) for reg,val in bus.writes for v in (reg&255,val)]
    data=subprocess.check_output([str(exe)]+args,timeout=10)
    assert len(data)==8192*8
    left,right=zip(*struct.iter_unpack('<ii',data))
    return left,right,data
