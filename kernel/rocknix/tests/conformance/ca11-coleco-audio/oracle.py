# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent register, period and amplitude expectations from TI equations."""
from fractions import Fraction
import math
CLOCK=3579545
RATE=48000


def registers(writes):
    tone=[None]*3;volume=[None]*4;noise=None;selected=None;last=-100
    for tick,value in writes:
        assert tick-last>=32;last=tick
        if value&128:
            selected=(value>>4)&7
            if selected&1:volume[selected//2]=value&15
            elif selected==6:noise=value&7
            else:
                ch=selected//2
                tone[ch]=((tone[ch] or 0)&0x3f0)|(value&15)
        else:
            assert selected in (0,2,4) and tone[selected//2] is not None
            ch=selected//2;tone[ch]=(tone[ch]&15)|((value&63)<<4)
    return tone,volume,noise


def expected(case):
    _,ch,n,noise,level=case
    periods=[255]*3;volumes=[15]*4
    if ch is not None:volumes[ch]=level
    if ch in (0,1,2):periods[ch]=n
    if ch==3 and noise&3==3:periods[2]=n
    return periods,volumes,noise


def tone_period(case):
    _,ch,n,_,_=case
    return Fraction(32*n*RATE,CLOCK) if ch in (0,1,2) else None


def center(x):
    mean=sum(x)/len(x);return [v-mean for v in x]


def rms(x):return math.sqrt(sum(v*v for v in x)/len(x))


def corr(x,lag):
    a,b=x[:-lag],x[lag:];p=sum(v*v for v in a)*sum(v*v for v in b)
    return sum(v*w for v,w in zip(a,b))/math.sqrt(p) if p else 0.0


def check(case,samples):
    assert len(samples)==2*RATE
    left=center(samples[::2][-RATE//2:]);right=center(samples[1::2][-RATE//2:])
    assert left==right, 'mono output must be duplicated'
    amp=rms(left);result={'ac_rms':round(amp,4)}
    ch=case[1]
    if ch is None:
        assert amp<=2,('silent control',amp);return result
    assert amp>50,('active output missing',case,amp)
    want=tone_period(case)
    if want is not None:
        near=round(want);lag=max(range(near-2,near+3),key=lambda n:corr(left,n));score=corr(left,lag)
        assert abs(lag-float(want))<=1.0 and score>.95,(case,float(want),lag,score)
        result.update(expected_lag=round(float(want),6),lag=lag,corr=round(score,6))
    else:
        # Periodic recurrence in a *declared VGM variant* is diagnostic only:
        # expose width candidates, don't infer physical chip width from software.
        noise=case[3]&3;shift=32*case[2] if noise==3 else 512<<noise
        for width in (15,16,17):
            lag=round(Fraction(shift*width*RATE,CLOCK));result[f'candidate{width}']=(lag,round(corr(left,lag),6))
        # The VGM test input expressly declares 17 stages. This tests that
        # configured software variant; it says nothing about which chip a
        # physical ColecoVision revision actually uses.
        if case[3]&4:
            assert max(abs(result[f'candidate{w}'][1]) for w in (15,16,17))<.45,(case,result)
        else:
            lag,score=result['candidate17'];assert score>.95,(case,lag,score)
    return result
