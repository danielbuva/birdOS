# SPDX-License-Identifier: CC0-1.0
"""Independent documented scanline/frame and video marker expectations."""
from fractions import Fraction
CLOCK=3072000
CYCLES_PER_LINE=256
LINES=159
FPS=Fraction(CLOCK,CYCLES_PER_LINE*LINES)
SAMPLE_RATE=44100
WIDTH,HEIGHT=224,144
def bounds(frames):
    # Independent documented clock and line counts, plus one stereo sample
    # per endpoint for discrete sample accumulation phase.
    n=Fraction(frames*SAMPLE_RATE,1)/FPS
    return n.numerator//n.denominator-1,-(-n.numerator//n.denominator)+1

def expected(values):
    out=bytearray([255])*(WIDTH*HEIGHT*3)
    tiles=[(2,2)]
    for row,value,width in zip((4,7,10,13,16),values,(8,16,16,8,8)):
        tiles.extend((4+i,row) for i in range(width) if value & 1<<i)
    for x,y in tiles:
        for line in range(y*8,y*8+8):
            start=(line*WIDTH+x*8)*3
            out[start:start+24]=bytes(24)
    return bytes(out)
