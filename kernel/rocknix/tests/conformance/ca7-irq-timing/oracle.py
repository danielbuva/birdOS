"""Independent VCE frame and HuC6280 timer ratio oracle."""
from fractions import Fraction
WIDTH,HEIGHT=256,243
TOP,BOTTOM=48,176
def ratio(reload):
    # 1365 master cycles per line * 262 lines, timer 3072 master
    # cycles per decrement, reload+1 decrements per interrupt.
    return Fraction(1365*262,3072*(reload+1))
def expected(frame,timer):
    bits=[(frame>>i)&1 for i in range(8)]+[(timer>>i)&1 for i in range(16)]+[1]
    line=bytes(1 if x//8==29 or 2<=x//8<27 and bits[x//8-2] else 0 for x in range(WIDTH))
    return line*(BOTTOM-TOP)
def classify(rgb):
    assert len(rgb)==3*WIDTH*HEIGHT
    black=rgb[3*TOP*WIDTH:3*TOP*WIDTH+3]
    i=3*(TOP*WIDTH+29*8);white=rgb[i:i+3]
    assert sum(white)>sum(black),(black,white)
    out=bytearray()
    for i in range(3*TOP*WIDTH,3*BOTTOM*WIDTH,3):
        c=rgb[i:i+3];assert c in (black,white),(i//3,c)
        out.append(c==white)
    return bytes(out)
def decode(picture):
    bits=[picture[8*i] for i in range(2,27)]
    frame=sum(bits[i]<<i for i in range(8))
    timer=sum(bits[8+i]<<i for i in range(16))
    return frame,timer,bits[24]
def check(values,reload):
    # The unknown initial timer phase does not change exact floor/ceil
    # counts of regular events over consecutive frame intervals.
    first,initial,_=values[0]
    r=ratio(reload)
    for i,(frame,timer,flag) in enumerate(values):
        assert frame==(first+i)&255 and flag==1,(i,frame,flag)
        for j in range(i):
            span=(i-j)*r
            lo,hi=span.numerator//span.denominator,-(-span.numerator//span.denominator)
            delta=(timer-values[j][1])&65535
            assert lo<=delta<=hi,(reload,i,j,delta,lo,hi,values)
