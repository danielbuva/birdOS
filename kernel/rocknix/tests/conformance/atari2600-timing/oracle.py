"""Independent Atari scanline / RIOT timer phase-invariant oracle."""
from fractions import Fraction
W,H=160,192
def ratio(divider):return Fraction(76,divider)
def expected(values):
    out=bytearray()
    for value in values:
        bits=[1]*4+[(value>>(7-i))&1 for i in range(8)]+[0]*8
        out.extend(v for bit in bits*2 for v in [bit]*4)
    return bytes(out)
def decode(picture):
    assert len(picture)==W*H
    values=[]
    for row in range(H):
        value=0
        for i in range(8):value=(value<<1)|picture[row*W+16+i*4]
        values.append(value)
    return values
def classify(image):
    assert image.size==(320,228),image.size
    px=image.load();black=px[0,0];bright=px[0,14]
    assert sum(bright)>sum(black)
    assert all(px[x,y]==black for y in (*range(14),*range(206,228)) for x in range(320))
    out=bytearray()
    for y in range(14,206):
        for x in range(0,320,2):
            color=px[x,y];assert color==px[x+1,y]
            assert color in (black,bright),(x,y,color)
            out.append(int(color==bright))
    return bytes(out)
def check(values,divider):
    assert len(values)==H
    # Timer was loaded with 255 during the immediately preceding blank line;
    # first sample follows at most one scanline plus seven CPU cycles.
    # MOS 6532 specifies an initial short interval; allow that first
    # decrement plus complete divider periods in the bounded startup.
    assert 255-(1+82//divider)<=values[0]<=255 and min(values)>0,(divider,values)
    for i,v in enumerate(values):
        for j in range(i):
            q=(i-j)*ratio(divider)
            lo=q.numerator//q.denominator;hi=-(-q.numerator//q.denominator)
            assert lo<=values[j]-v<=hi,(divider,i,j,values[j],v,lo,hi)
