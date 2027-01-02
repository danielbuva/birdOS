"""Independent expected 224-line NTSC NMI and VBlank timing fields."""
W,H=256,224
VSTART=225
def expected(count):
    bits=[(count>>b)&1 for b in range(8)]+[(VSTART>>b)&1 for b in range(8)]+[0,1,1]
    line=bytes(255 if x//8==31 or x//8<len(bits) and bits[x//8] else 0 for x in range(W))
    return bytes(v for v in line for _ in range(3))*H
def decode(rgb):
    assert len(rgb)==W*H*3
    bits=[]
    for col in range(19):
        color=rgb[8*col*3:8*col*3+3];assert color in (bytes(3),bytes([255])*3),color
        bits.append(int(color[0]>0))
    count=sum(bits[i]<<i for i in range(8))
    vertical=sum(bits[8+i]<<i for i in range(8))|(bits[16]<<8)
    return count,vertical,bits[17],bits[18]
