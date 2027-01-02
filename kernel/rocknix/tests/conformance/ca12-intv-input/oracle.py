# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent expected controller port encodings (active-low), then raster."""
# Pinned ivemu 0.1.2 action and keypad layout, not the inconsistent
# later prose table; ROM does not contain these values. D-pad N/S/W/E.
PORT_BYTE={0:0x5f,1:0x9f,8:0x3f,9:0x7e,10:0xbe,11:0xde,2:0x77,3:0xd7,4:0xfb,5:0xfe,6:0xf7,7:0xfd}
CASES=(
    ((),(), 'neutral'),
    ((0,),(), 'P1 top'),
    ((0,),(), 'held'),
    ((1,),(8,), 'P1 left + P2 right action'),
    ((),(8,), 'P1 release, P2 holds'),
    ((),(), 'release'),
    ((9,),(10,), 'P1 keypad 1, P2 keypad 2'),
    ((11,),(2,), 'P1 keypad 3, P2 clear'),
    ((2,),(3,), 'P1 clear, P2 enter'),
    ((3,),(), 'P1 enter, P2 release'),
    ((4,),(5,), 'P1 north, P2 south'),
    ((6,),(7,), 'P1 west, P2 east'),
    ((7,0),(), 'P1 east + top action'),
    ((7,),(), 'P1 east, release action'),
    ((),(), 'release again'),
)
def expected(left,right):
    words=[]
    for buttons in (left,right):
        word=255
        for button in buttons: word &= PORT_BYTE[button]
        words.append(word)
    out=bytearray()
    for y in range(96):
        for x in range(159):
            cx,cy=x//8,y//8
            if cy==0: color=cx%8
            elif cy in (3,7) and 2<=cx<=16 and cx%2==0:
                color=1 if words[cy//7] & (1<<((cx-2)//2)) else 6
            else: color=0
            out.append(color)
    return bytes(out)
