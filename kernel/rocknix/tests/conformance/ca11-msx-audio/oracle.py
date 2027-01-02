# SPDX-License-Identifier: CC0-1.0
"""Independent PSG state/nominal-cycle oracle; no renderer internals."""
import math,struct
CLOCK=1789773 # integer API clock nearest documented 1789772.5 Hz
CPU=3579545
RATE=223721 # approx chip clock/8, direct sampling

def static_trace(rom):
    assert len(rom)==16384 and rom[:2]==b'AB' and struct.unpack_from('<H',rom,2)[0]==0x4010
    p=0x10;assert rom[p]==0xf3;p+=1;clock=4;result=[]
    while rom[p]!=0x76:
        assert rom[p]==0x3e and rom[p+2]==0xd3 and rom[p+4:p+12]==bytes(8)
        result.append((clock+7,rom[p+3],rom[p+1]));clock+=7+11+8*4;p+=12
    assert rom[p:p+3]==b'\x76\x18\xfd'
    return result

def registers(trace):
    r=[None]*11;latch=None
    for t,p,v in trace:
        if p==0xa0:assert v<=10;latch=v
        else:
            assert p==0xa1 and latch is not None;r[latch]=v;latch=None
    assert latch is None and None not in r
    return r

def expected(case):
    _,kind,ch,period=case
    r=[0]*11;r[6]=7;r[7]=0xbf
    if kind in ('tone','quiet'):
        r[ch*2]=period%256;r[ch*2+1]=period//256;r[7]-=2**ch;r[8+ch]=12 if kind=='quiet' else 15
    elif kind=='noise':r[6]=period;r[7]-=2**(3+ch);r[8+ch]=15
    return r

def check(case,pcm):
    _,kind,ch,n=case
    p=pcm[-RATE//4:];avg=sum(p)/len(p);x=[v-avg for v in p];rms=math.sqrt(sum(v*v for v in x)/len(x));levels=len(set(p))
    if kind=='silence':assert rms==0 and not any(p);return (rms,0,0.0,levels)
    assert rms>0 and levels>=2
    def corr(lag):
        a=x[:-lag];b=x[lag:];return sum(u*v for u,v in zip(a,b))/math.sqrt(sum(u*u for u in a)*sum(v*v for v in b))
    if kind in ('tone','quiet'):
        predicted=16*n*RATE/1789772.5;lag=round(predicted);c=corr(lag);assert c>.99,(case,predicted,c)
        assert corr(round(predicted/2))<-.98
        return (rms,lag,c,levels)
    # Noise-only is not assigned an undocumented exact sequence/period; ensure
    # reproducible nonconstant output and reject a mistaken short square wave.
    c=max(abs(corr(l)) for l in (2*n,4*n,8*n,16*n));assert c<.15,(case,c)
    return (rms,0,c,levels)
