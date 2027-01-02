# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent periods and routing, not a model of the DSP interpolator."""
from fractions import Fraction
from math import sqrt

# These pitches, sample-loop length and channel selections are the public
# test contract, stated independently of the cartridge generator.
SPEC = (
    ('voice0',0x200),('voice1',0x280),('voice2',0x300),('voice3',0x380),
    ('voice4',0x400),('voice5',0x480),('voice6',0x500),('voice7',0x600),
)
PERIODS={f'{voice}-{side}':(channel,Fraction(65536,pitch))
         for voice,pitch in SPEC for channel,side in enumerate(('left','right'))}


def measure(case, samples, rate):
    assert len(samples)%2==0 and 30000<rate<34000
    # Last nominal half-second only; discard startup and key-on transients.
    n=int(rate/2)
    assert len(samples)//2>=n
    left,right=samples[-2*n::2],samples[-2*n+1::2]
    if case=='silent':
        assert not any(left) and not any(right), 'silence control'
        return 'both channels exactly silent'
    channel,period=PERIODS[case]
    active,inactive=(left,right) if channel==0 else (right,left)
    assert not any(inactive), (case,'other channel must be silent')
    mean=sum(active)/n
    centered=[x-mean for x in active]
    rms=sqrt(sum(x*x for x in centered)/n)
    assert rms>=100 and max(active)<32767 and min(active)>-32768,(case,rms)
    crossings=[i for i in range(1,n) if centered[i-1]<0<=centered[i]]
    assert len(crossings)>30,(case,len(crossings))
    measured=(crossings[-1]-crossings[0])/(len(crossings)-1)
    # At most one native sample mean period error. Check the rational repeat
    # lag as well, so a non-periodic signal with the right crossing count fails.
    assert abs(measured-float(period))<1,(case,measured,period)
    lag=period.numerator
    a,b=centered[:-lag],centered[lag:]
    correlation=sum(x*y for x,y in zip(a,b))/sqrt(sum(x*x for x in a)*sum(y*y for y in b))
    assert correlation>0.99,(case,correlation)
    return (f'{"LR"[channel]} only, expected {float(period):.6f} samples, '
            f'observed {measured:.6f}, lag {lag} corr {correlation:.6f}, RMS {rms:.2f}')
