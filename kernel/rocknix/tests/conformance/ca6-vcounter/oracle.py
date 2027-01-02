"""Independent NTSC 192-line VCounter sequence and visible bit geometry."""
FRAME=bytes(range(0xdb))+bytes(range(0xd5,0x100))
TRACE=FRAME+FRAME+b'\x00'
def geometry(gg):return (160,144) if gg else (256,192)
def position(gg,index,bit):
    # 16 tiles high = 128 trace rows per column, MSB on left.
    x=56+(index//128)*8+bit-(48 if gg else 0)
    y=40+index%128-(24 if gg else 0)
    return x,y
def expected(gg):
    w,h=geometry(gg);out=bytearray(w*h)
    for i,value in enumerate(TRACE):
        for bit in range(8):
            x,y=position(gg,i,bit)
            out[y*w+x]=(value>>(7-bit))&1
    for y in range(40-(24 if gg else 0),48-(24 if gg else 0)):
        for x in range(120-(48 if gg else 0),128-(48 if gg else 0)):
            out[y*w+x]=1
    return bytes(out)
def classify(rgb,gg):
    w,h=geometry(gg);assert len(rgb)==w*h*3
    black=rgb[:3]
    ref=((40-(24 if gg else 0))*w+120-(48 if gg else 0))*3
    white=rgb[ref:ref+3];assert sum(white)>sum(black)
    result=bytearray()
    for i in range(0,len(rgb),3):
        c=rgb[i:i+3];assert c in (black,white),(i//3,c)
        result.append(c==white)
    return bytes(result)
def decode(image,gg):
    w,h=geometry(gg);out=bytearray()
    for i in range(len(TRACE)):
        value=0
        for bit in range(8):
            x,y=position(gg,i,bit);value=(value<<1)|image[y*w+x]
        out.append(value)
    return bytes(out)
