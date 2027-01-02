# SPDX-License-Identifier: GPL-2.0-or-later
"""Original V810 VSU isolated channel cartridges; no external assets."""
import importlib.util
from pathlib import Path
from dataclasses import dataclass

spec=importlib.util.spec_from_file_location('vb_video_emitter',Path(__file__).resolve().parents[1]/'ca12-vb-video/build.py')
emitter=importlib.util.module_from_spec(spec);spec.loader.exec_module(emitter)
Emit=emitter.Emit

@dataclass(frozen=True)
class Case:
    name:str
    channel:int
    divider:int
    route:str
    tap:int=0

ROUTES={'left':0xf0,'right':0x0f,'both':0xff}
CASES=[Case('silent',0,0,'both')]+[Case(f'wave{c}-{r}',c,d,r) for c,d in enumerate((400,500,600,700,800),1) for r in ROUTES]+[Case(f'noise{tap}-{r}',6,500,r,tap) for tap in (4,5,6,7) for r in ROUTES]


def program(case):
    e=Emit()
    # ST.B is the documented byte store; VSU register addresses are four apart.
    def write(a,v):
        e.const(1,a);e.const(2,v);e.wide(0x34,1,2,0)
    write(0x01000580,1) # global sound stop while programming wave RAM
    for c in range(6):write(0x01000400+c*0x40,0)
    for bank in range(5):
        for i in range(32):
            # Original two-level square test signal, no sampled music.
            write(0x01000000+bank*0x80+i*4,63 if i<16 else 0)
    if case.channel:
        a=0x01000400+(case.channel-1)*0x40
        frequency=2048-case.divider
        for off,value in ((4,ROUTES[case.route]),(8,frequency&255),(12,frequency>>8),(16,0xf0),(20,(0x80|case.tap<<4) if case.channel==6 else 0)):
            write(a+off,value)
        if case.channel<=5:write(a+24,case.channel-1)
        if case.channel==5:write(a+28,0) # disable sweep and modulation
        write(a,0x80) # on, no interval expiry
    e.branch(5,len(e.code))
    return bytes(e.code)


def cartridge(case):
    rom=bytearray(128*1024);code=program(case);assert len(code)<0x10000
    rom[:len(code)]=code
    rom[-0x220:-0x220+20]=b'BIRD VSU TEST       '
    rom[-0x207:-0x203]=b'BVSU'
    reset=Emit();reset.const(1,0x07000000);reset.reg(6,1,0)
    rom[-16:-16+len(reset.code)]=reset.code
    return bytes(rom)
