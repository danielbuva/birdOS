# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent geometrical scene and a small host register-write decoder.

The decoder is a stand-in for write verification, not a cycle-accurate core.
Expected geometry is expressed directly, never decoded from captured bytes.
"""
import struct

WIDTH, HEIGHT = 240, 160
BACK, RED, YELLOW, GREEN, BLUE, WHITE, MAGENTA = (
    0x4208, 0x001F, 0x03FF, 0x03E0, 0x7C00, 0x7FFF, 0x7C1F
)


def expected(mode):
    def pixel(x, y):
        if 34 <= x < 38 and 25 <= y < 33:
            return WHITE
        if 190 <= x < 198 and 130 <= y < 138:
            return MAGENTA
        if mode == 5 and (x >= 160 or y >= 128):
            return BACK
        if mode >= 3:
            if x < 8 or y < 8:
                return RED
            if x >= 112 and y >= 64:
                return BLUE
            return GREEN if (x // 16 + y // 16) % 2 else YELLOW
        if mode <= 1:
            if 128 <= x < 216 and 16 <= y < 88 and x % 8 < 4:
                return RED
            if 69 <= x < 149 and 35 <= y < 115:
                return YELLOW
        if mode == 0:
            return GREEN if 9 <= x < 97 and 21 <= y < 101 else BLUE
        # Quarter turn: texture u = y+5, v = 127-x, with 128-pixel wrap.
        if (11 <= y % 128 < 83) and (32 <= x % 128 < 104):
            return GREEN
        return BLUE
    return [pixel(x, y) for y in range(HEIGHT) for x in range(WIDTH)]


def decode_state(raw):
    """Decode only ordinary fixed scene features, independent of scene source."""
    if len(raw) != 0x100 + 0x400 + 0x18000 + 0x400:
        raise ValueError("unexpected host witness length")
    io, pal, vram, oam = raw[:0x100], raw[0x100:0x500], raw[0x500:0x18500], raw[0x18500:]
    def word(buf, offset):
        return struct.unpack_from("<H", buf, offset)[0]
    def short(buf, offset):
        return struct.unpack_from("<h", buf, offset)[0]
    def ref(offset):
        value = struct.unpack_from("<I", io, offset)[0] & 0x0FFFFFFF
        return value - (1 << 28) if value & (1 << 27) else value
    ctrl = word(io, 0)
    mode = ctrl & 7
    assert not ctrl & 0x80 and ctrl & 0x40 and mode <= 5
    backgrounds = []
    for layer in range(4):
        if not ctrl & (0x100 << layer):
            continue
        config = word(io, 8+2*layer)
        tile_address = ((config >> 2) & 3) * 0x4000
        map_address = ((config >> 8) & 31) * 0x800
        regular = mode == 0 or (mode == 1 and layer < 2)
        if regular:
            assert not config & 0xC080  # only 256x256 4bpp regular fixtures
            off_x, off_y = word(io,16+4*layer), word(io,18+4*layer)
            def sample(x,y,tx=tile_address,mp=map_address,ox=off_x,oy=off_y):
                u,v=(x+ox)%256,(y+oy)%256
                entry=word(vram,mp+2*((v//8)*32+u//8))
                assert not entry & 0x0C00
                packed=vram[tx+32*(entry&0x3ff)+4*(v%8)+(u%8)//2]
                index=(packed>>(4*(u%2))) & 15
                return word(pal,2*(((entry>>12)*16)+index)) if index else None
        else:
            assert layer in (2,3)
            off=0x20+0x10*(layer-2)
            a,b,c,d=(short(io,off+2*i) for i in range(4))
            rx,ry=ref(off+8),ref(off+12)
            page=0xA000 if ctrl&0x10 else 0
            def sample(x,y,tx=tile_address,mp=map_address,a=a,b=b,c=c,d=d,rx=rx,ry=ry,config=config):
                u,v=(rx+a*x+b*y)//256,(ry+c*x+d*y)//256
                if mode <= 2:
                    assert not config & 0xC000 and config & 0x2000
                    u,v=u%128,v%128
                    tile=vram[mp+(v//8)*16+u//8]
                    index=vram[tx+tile*64+(v%8)*8+u%8]
                    return word(pal,2*index) if index else None
                w,h=(160,128) if mode==5 else (240,160)
                if not(0<=u<w and 0<=v<h): return None
                p=v*w+u
                if mode==4:
                    index=vram[page+p]
                    return word(pal,2*index) if index else None
                return word(vram,(page if mode==5 else 0)+2*p)&0x7FFF
        backgrounds.append((config&3,layer,sample))
    sprites=[]
    assert ctrl & 0x1000
    for i in range(128):
        a,b,c=struct.unpack_from("<HHH",oam,i*8)
        if a&0x0300==0x0200: continue
        assert a&0xC300==0 and b&0xC000==0  # regular 8x8 square fixture
        assert not a&0x0c00
        ox,oy=b&511,a&255
        base=0x10000+32*(c&1023)
        def sample(x,y,a=a,b=b,c=c,base=base,ox=ox,oy=oy):
            u,v=x-ox,y-oy
            if not(0<=u<8 and 0<=v<8):return None
            if b&0x1000:u=7-u
            if b&0x2000:v=7-v
            if a&0x2000:index=vram[base+v*8+u]
            else:
                packed=vram[base+v*4+u//2]
                index=(packed>>(4*(u%2)))&15
                if index:index+=16*(c>>12)
            return word(pal,0x200+2*index) if index else None
        sprites.append(((c>>10)&3,i,sample))
    layers=[(priority,1,layer,fn) for priority,layer,fn in backgrounds]
    layers += [(priority,0,i,fn) for priority,i,fn in sprites]
    layers.sort(key=lambda item:item[:3])
    def pixel(x,y):
        for _,_,_,fn in layers:
            value=fn(x,y)
            if value is not None:return value
        return word(pal,0)
    return mode,[pixel(x,y) for y in range(HEIGHT) for x in range(WIDTH)]


def rgb888(colors):
    return bytes((x << 3) | (x >> 2) for c in colors for x in (c&31,(c>>5)&31,(c>>10)&31))


def ppm(colors):
    return b"P6\n240 160\n255\n" + rgb888(colors)
