"""Expected geometry and numerical RGB444 palette, without reading load image."""
WIDTH,HEIGHT=160,102
BASES=(0x8000,0xA000)


def pen(x,y,phase):
    # Each adjacent pair differs; the right member advances another y+7.
    return ((x//2)+(y if x%2==0 else 2*y+7)+phase)%16


def pixel(p,shift):
    # Display-register components interpreted as digital 4-bit values.
    return bytes((17*((p+shift)%16),17*((5*p+2*shift)%16),17*((2*p+shift+1)%16)))


def expected(case, base=None):
    if base is None: base=BASES[int(case.startswith("page1"))]
    phase=0 if base==BASES[0] else 5
    shift=3 if case.endswith("3") else 0
    return b"".join(pixel(pen(x,y,phase),shift) for y in range(HEIGHT) for x in range(WIDTH))


def packed(case, base):
    phase=0 if base==BASES[0] else 5
    return bytes(16*pen(x,y,phase)+pen(x+1,y,phase) for y in range(HEIGHT) for x in range(0,WIDTH,2))


def ppm(rgb):
    assert len(rgb)==WIDTH*HEIGHT*3
    return b"P6\n160 102\n255\n"+rgb
