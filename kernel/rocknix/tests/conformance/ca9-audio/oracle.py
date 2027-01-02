# SPDX-License-Identifier: CC0-1.0
"""Independent physical-period expectations from WSdev's public sound documentation."""
import math

CLOCK=3_072_000
# Wave test hardware counts in CPU clocks between each wavetable position.
CLOCKS=(128,192,256,320)
# Mode 2..7 documented short LFSR sequence lengths.
LENGTHS=(254,217,73,63,42,28)

def expected_period(case,rate):
    _,channel,_,tap=case
    if channel<4:return CLOCKS[channel]*32*rate/CLOCK
    if channel==4:return 128*LENGTHS[tap-2]*rate/CLOCK
    return None

def centered_pcm(values):
    mean=sum(values)/len(values)
    return [v-mean for v in values]

def rms(values):
    return math.sqrt(sum(x*x for x in values)/len(values))

def corr(values,lag):
    a,b=values[:-lag],values[lag:]
    return sum(x*y for x,y in zip(a,b))/math.sqrt(sum(x*x for x in a)*sum(y*y for y in b))

def check(case,rate,channels,pcm):
    _,ch,route,_=case
    assert rate==48000 and channels==2 and len(pcm)>=48000
    left=list(pcm[-48000::2]);right=list(pcm[-47999::2])
    assert len(left)==len(right)==24000
    expected=expected_period(case,rate)
    lanes=[]
    for letter,values in (("left",left),("right",right)):
        x=centered_pcm(values);level=rms(x)
        active=route in (letter,"both")
        if not active:
            assert level<=5,(case,letter,"inactive AC RMS",level)
        else:
            assert level>50,(case,letter,"active AC RMS",level)
            nearest=round(expected)
            lag,score=max(((l,corr(x,l)) for l in range(nearest-1,nearest+2)),key=lambda a:a[1])
            assert score>=.95 and abs(lag-expected)<=1.0,(case,letter,"period",expected,lag,score)
            lanes.append((letter,lag,score))
    if route=="both":assert left==right,(case,"stereo duplicate samples differ")
    return len(pcm)//2,lanes
