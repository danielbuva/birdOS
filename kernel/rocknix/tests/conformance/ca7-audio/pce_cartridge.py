# SPDX-License-Identifier: CC0-1.0
"""Original HuCard six-channel PSG waveform fixtures (no ROM assets)."""
from dataclasses import dataclass
import struct
from pathlib import Path
import importlib.util
import sys
import os

# Use the existing CA7a source-local emitter, not copied assembler machinery.
source=Path(os.environ.get("BIRD_CA7_EMITTER",Path(__file__).resolve().parents[1]/"ca7-video"/"build.py"))
spec=importlib.util.spec_from_file_location('ca7_emitter',source)
emitter=importlib.util.module_from_spec(spec);sys.modules[spec.name]=emitter;spec.loader.exec_module(emitter)

@dataclass(frozen=True)
class Case:
    name:str
    channel:int
    divisor:int
    balance:int

CASES=[Case('silent',-1,0,0)]+[Case(f'voice{ch+1}-{name}',ch,div,bal) for ch,div in enumerate((257,293,331,379,419,457)) for name,bal in (('left',0xf0),('right',0x0f),('both',0xff))]
# Analytic square pulse, not a melody. Two plateaux in a single cycle.
WAVE=bytes([5]*16+[27]*16)

def build(case):
    p=emitter.Program()
    p.emit(0x78,0xd8,0xd4,0xa9,0xff,0x53,1,0xa9,0xf8,0x53,2,0xa2,0xff,0x9a)
    p.store(0x1402,7);p.store(0x0c01,0)
    # No VDC interrupts or screen dependencies. Blank video is fine for audio.
    p.reg(5,0)
    p.store(0x0801,0xff);p.store(0x0809,0)
    for ch in range(6):
        p.store(0x0800,ch);p.store(0x0804,0)
        p.store(0x0805,0)
        if ch>=4:p.store(0x0807,0)
    if case.channel>=0:
        p.store(0x0800,case.channel)
        # DDA-to-wave transition resets the write index; waveform loaded off.
        p.store(0x0804,0x40);p.store(0x0804,0)
        for sample in WAVE:p.store(0x0806,sample)
        p.store(0x0802,case.divisor&255);p.store(0x0803,case.divisor>>8)
        p.store(0x0805,case.balance);p.store(0x0804,0x9f)
    return p.finish()


def validate(case,rom):
    """Decode emitted setup instructions independently of Program.store."""
    assert len(rom)==32768 and all(rom[i:i+8192]==rom[:8192] for i in range(0,len(rom),8192))
    assert struct.unpack('<5H',rom[8182:8192])==(0xe000,)*5
    # Reset setup prefix is explicit and known: 14 bytes; then ST0/1/2 and LDA/STA.
    pos=14; selected=None; channels=[dict(wave=[],on=0,vol=0,frequency=0) for _ in range(6)];main=None;lfo=None
    while pos<8192:
        op=rom[pos]
        if op==0x4c:
            assert struct.unpack_from('<H',rom,pos+1)[0]==0xe000+pos
            break
        if op==0x03:
            assert rom[pos+2]==0x13 and rom[pos+4]==0x23
            assert rom[pos+1]==5 and rom[pos+3]==rom[pos+5]==0
            pos+=6;continue
        assert op==0xa9 and rom[pos+2]==0x8d,(pos,hex(op))
        value=rom[pos+1];addr=struct.unpack_from('<H',rom,pos+3)[0];pos+=5
        if addr==0x0800:
            selected=value;assert 0<=selected<6
        elif addr==0x0801:main=value
        elif addr==0x0809:lfo=value
        elif addr in (0x0802,0x0803,0x0804,0x0805,0x0806,0x0807):
            assert selected is not None
            state=channels[selected]
            if addr==0x0802:state['frequency']=(state['frequency']&0xf00)|value
            elif addr==0x0803:state['frequency']=(state['frequency']&255)|(value<<8)
            elif addr==0x0804:state['on']=value
            elif addr==0x0805:state['vol']=value
            elif addr==0x0806:state['wave'].append(value)
            elif addr==0x0807:assert selected>=4 and value==0
        else:assert addr in (0x1402,0x0c01)
    assert main==0xff and lfo==0
    for ch,state in enumerate(channels):
        if ch==case.channel:
            assert state==dict(wave=list(WAVE),on=0x9f,vol=case.balance,frequency=case.divisor)
        else:assert state==dict(wave=[],on=0,vol=0,frequency=0)
