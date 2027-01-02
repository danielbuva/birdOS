# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent digital timing and output routing observations for SMS/GG PSG."""
import math
from fractions import Fraction

NTSC_CLOCK=3579545


def period_clocks(case):
    _name,ch,n,noise,_route=case
    if ch is None: return None
    if ch<3: return 32*n
    if noise&4: return None # white noise does not have short periodic repeat
    shift=32*n if (noise&3)==3 else 512*(2**(noise&3))
    return shift*16 # Sega integrated 16-stage shift register


def expected_channels(target, case):
    _name,ch,_period,_noise,route=case
    if ch is None: return False,False
    if target=='sms': return True,True
    return route in ('left','both'),route in ('right','both')


def center(samples):
    mean=sum(samples)/len(samples)
    return [s-mean for s in samples]


def rms(samples):
    return math.sqrt(sum(s*s for s in samples)/len(samples))


def corr(samples,lag):
    a,b=samples[:-lag],samples[lag:]
    norm=math.sqrt(sum(v*v for v in a)*sum(v*v for v in b))
    return sum(x*y for x,y in zip(a,b))/norm if norm else 0


def check(target,case,rate,channels,samples):
    assert rate==48000 and channels in (1,2)
    assert channels==2 or target=='sms', 'GG stereo required'
    # Fixed steady final half-second; startup and frontend filter settling not scored.
    assert len(samples)>=rate*channels
    left=center(samples[::channels][-rate//2:])
    right=center(samples[1::2][-rate//2:]) if channels==2 else left
    amps=(rms(left),rms(right)); expected=expected_channels(target,case)
    active=[]
    for on,amp,values in zip(expected,amps,(left,right)):
        if on:
            assert amp>50, (case,'missing active channel',amps)
            active.append(values)
        else:
            assert amp<=5, (case,'unexpected inactive channel signal',amps)
    if expected==(True,True):
        assert left==right, (case,'dual routed signal differs')
    p=period_clocks(case)
    result={'rms':[round(x,2) for x in amps]}
    if p is not None:
        want=Fraction(rate*p,NTSC_CLOCK)
        near=round(want)
        ls=list(range(near-2,near+3))
        for x in active:
            best=max(ls,key=lambda lag:corr(x,lag)); c=corr(x,best)
            assert abs(best-float(want))<=1.0 and c>=0.90,(case,float(want),best,c)
        result.update(expected_lag=round(float(want),3),lag=best,correlation=round(c,5))
    elif active: # White noise compared with the same rate's periodic-noise lag.
        shift=512*(2**(case[3]&3)); lag=round(rate*16*shift/NTSC_CLOCK)
        maxc=max(abs(corr(x,lag)) for x in active)
        assert maxc<0.45, (case,'white repeats short periodic sequence?',maxc)
        result.update(periodic_lag=lag,abs_correlation=round(maxc,5))
    return result
