# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent hardware-register and sample-period oracle."""
import struct
from fractions import Fraction

# Independent expected final map: mode, channel, tone divider, noise divider, fixed volume.
EXPECTED={
 'silent':('silent',None,0,0,0),
 'a173':('tone',0,173,0,15),'b257':('tone',1,257,0,15),'c383':('tone',2,383,0,15),
 'a257':('tone',0,257,0,15),'c257':('tone',2,257,0,15),'a257-quiet':('tone',0,257,0,13),
 'a-zero':('tone',0,0,0,15),
 'noise-a31':('noise',0,0,31,15),'noise-b31':('noise',1,0,31,15),'noise-c31':('noise',2,0,31,15),
 'noise-a9':('noise',0,0,9,15),
}
COLOR_CLOCK=3579545  # documented effective NTSC oscillator numerator


def inspect(name,data):
    """Decode only original straight-line setup, not an emulator or BIOS."""
    rom=struct.unpack('>4096H',data)
    assert rom[12]==0x3c0
    ptr=rom[4]|rom[5]<<8
    pos=ptr-0x5000
    assert rom[pos]==3
    pos+=1;writes=[]
    while rom[pos]==0x2b8:
        _,v,op,a=rom[pos:pos+4]
        assert op==0x240
        writes.append((a,v));pos+=4
    assert rom[pos:pos+3]==(2,0x220,1)
    assert [a for a,v in writes[-2:]]==[0x100,0x101]
    handler=(writes[-2][1]|writes[-1][1]<<8)-0x5000
    assert rom[handler:handler+5]==(0x2b8,0,0x240,0x20,0xaf)
    register=dict(writes[:-2]);assert set(register)==set(range(0x1f0,0x1fe))
    tone=[register[0x1f0+i]|register[0x1f4+i]<<8 for i in range(3)]
    vols=[register[0x1fb+i] for i in range(3)]
    mixer=register[0x1f8];noise=register[0x1f9]
    mode,ch,p,n,v=EXPECTED[name]
    expected_tones=[0]*3;expected_vols=[0]*3;expected_mixer=0x3f
    if mode!='silent':
        expected_tones[ch]=p;expected_vols[ch]=v
        expected_mixer -= (1<<ch) if mode=='tone' else (8<<ch)
    assert tone==expected_tones and vols==expected_vols and noise==n and mixer==expected_mixer
    assert all(register[x]==0 for x in (0x1f3,0x1f7,0x1fa))
    return len(writes)-2


def nominal_period(name,rate):
    mode,_,p,_,_=EXPECTED[name]
    if mode=='tone':return Fraction(rate*32*(p or 4096),COLOR_CLOCK)
    return None
