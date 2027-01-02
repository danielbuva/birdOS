# SPDX-License-Identifier: CC0-1.0
"""Independent line count and hardware-timing/audio oracle."""
from fractions import Fraction
WIDTH,HEIGHT=160,152
LINES=199
CLOCK=6144000
CYCLES_PER_LINE=515
SAMPLE_RATE=44100
FPS=Fraction(CLOCK,CYCLES_PER_LINE*LINES)
def bounds(frames):
    n=Fraction(frames*SAMPLE_RATE,1)/FPS
    return n.numerator//n.denominator-1,-(-n.numerator//n.denominator)+1

def palette(color):
    # CA8c's black/white color endpoints or normal NeoPop inverted mono
    # shade number one/seven through fixed negotiated RGB565.
    if color:return bytes(3),bytes([255])*3
    def shade(n):
        v=17*(15-2*n)
        return bytes(((v>>(8-w))*255+((1<<w)-1)//2)//((1<<w)-1) for w in (5,6,5))
    return shade(1),shade(7)

def expected(color,values):
    off,on=palette(color)
    out=bytearray(off)*(WIDTH*HEIGHT)
    cells=[(14,6)]
    for row,value in zip((3,7,11,15),values):
        cells.extend((3+i,row) for i in range(8) if value & 1<<i)
    for x,y in cells:
        for line in range(y*8,y*8+8):
            start=(line*WIDTH+x*8)*3
            out[start:start+24]=on*8
    return bytes(out)
