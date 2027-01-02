# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent frame cadence and marker geometry from documented clock rates."""
from fractions import Fraction
CLOCKS={'NTSC':Fraction(89488625,100),'PAL':Fraction(1000000)}
CYCLES={'NTSC':14934,'PAL':19968}
SAMPLE_RATE=48000
def fps(region):
    return CLOCKS[region]/CYCLES[region]
def audio_bounds(region,frames):
    # One sample of fractional initial phase, with additional one sample
    # allowance at endpoint. Do not fit the bound to observed callback sizes.
    exact=frames*SAMPLE_RATE/fps(region)
    return exact.numerator//exact.denominator-1,-(-exact.numerator//exact.denominator)+1
def expected(count):
    out=bytearray()
    for y in range(96):
        for x in range(159):
            cx,cy=x//8,y//8
            if cy==0:color=cx%8
            elif cy==5 and 2<=cx<=16 and cx%2==0:
                color=6 if count & (1<<((cx-2)//2)) else 1
            else: color=0
            out.append(color)
    return bytes(out)
