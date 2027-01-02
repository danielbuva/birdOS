# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent period, route and finite-shift recurrence oracles."""
from fractions import Fraction
from math import sqrt
from statistics import fmean


def noise_length(tap):
    # Independent published hardware recurrence; period is a closed-state cycle.
    positions=(14,10,13,4,8,6,9,11)
    s=0x7fff;seen={}
    while s not in seen:
        seen[s]=len(seen)
        feedback=((s>>7)^(s>>positions[tap]))&1
        s=((s<<1)&0x7fff)|feedback
    return len(seen)-seen[s]


def predicted(case,rate):
    if not case.channel:return None
    clocks=128*case.divider if case.channel<=5 else 40*case.divider*noise_length(case.tap)
    return Fraction(clocks,20_000_000)*Fraction(rate)


def rms(x):
    mean=fmean(x);return sqrt(fmean((v-mean)**2 for v in x))


def corr(x,lag):
    a=x[:-lag];b=x[lag:];ma,mb=fmean(a),fmean(b)
    aa=sum((v-ma)**2 for v in a);bb=sum((v-mb)**2 for v in b)
    return sum((u-ma)*(v-mb) for u,v in zip(a,b))/sqrt(aa*bb)


def analyze(case,rate,samples):
    assert len(samples)%2==0 and len(samples)//2>=20000
    left,right=samples[::2],samples[1::2]
    # Last half second avoids reset settling without ignoring steady leakage.
    left,right=left[-int(rate/2):],right[-int(rate/2):]
    expectation=predicted(case,rate)
    if not case.channel:
        assert rms(left)==rms(right)==0
        return []
    active=(case.route!='right',case.route!='left');obs=[]
    for want,lane in zip(active,(left,right)):
        if not want:
            assert rms(lane)==0;continue
        assert rms(lane)>20,(case.name,'quiet',rms(lane))
        p=float(expectation);center=round(p)
        best=max((corr(lane,lag),lag) for lag in range(center-2,center+3))
        assert abs(best[1]-p)<=1,(case.name,p,best)
        assert best[0]>.94,(case.name,p,best)
        if case.channel<=5:
            opposite=corr(lane,round(p/2))
            assert opposite<-.94,(case.name,p,opposite)
        obs.append(best)
    if case.route=='both':assert left==right
    return obs


def verify_rom(case,rom):
    """Decode the actual finite store stream and check its entire state."""
    from struct import unpack_from
    # Direct decode of the documented MOVHI, ORI and ST.B instruction formats.
    def load_constant(at,reg):
        op,hi,op2,lo=unpack_from('<4H',rom,at)
        assert op>>10==0x2f and op&31==0 and (op>>5)&31==reg
        assert op2>>10==0x2c and op2&31==reg and (op2>>5)&31==reg
        return hi<<16|lo
    writes=[];out={};at=0
    while unpack_from('<H',rom,at)[0]!=0x8a00: # BR 0
        a,v=load_constant(at,1),load_constant(at+8,2)
        store,off=unpack_from('<2H',rom,at+16)
        assert store>>10==0x34 and store&31==1 and (store>>5)&31==2 and off==0
        assert 0<=v<=255 and 0x01000000<=a<=0x01000580
        writes.append((a,v));out[a]=v;at+=20;assert at<0x10000
    assert writes[0]==(0x01000580,1)
    assert writes[1:7]==[(0x01000400+i*64,0) for i in range(6)]
    for i in range(160):assert out[0x01000000+i*4]==(63 if i%32<16 else 0)
    for c in range(1,7):assert out[0x01000400+(c-1)*64]==(0x80 if c==case.channel else 0)
    if case.channel:
        a=0x01000400+(case.channel-1)*64
        assert (out[a+8]|out[a+12]<<8)==2048-case.divider
        assert out[a+4]=={'left':240,'right':15,'both':255}[case.route]
        assert out[a+16]==240
        assert out[a+20]==(128+16*case.tap if case.channel==6 else 0)
        assert writes[-1]==(a,128)
        if case.channel<=5:assert out[a+24]==case.channel-1
        if case.channel==5:assert out[a+28]==0
    return len(writes)
