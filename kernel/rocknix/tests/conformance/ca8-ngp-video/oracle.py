# SPDX-License-Identifier: CC0-1.0
"""Analytic picture oracle; no import from cartridge generator."""
W,H=160,152


def scene(x,y,front):
    # Two independently scrolled backgrounds. The first is entirely opaque;
    # reflect local tile coordinates at alternating tile boundaries.
    a=(x-3)%256
    b=(y-5)%256
    col=a%8 if (a//8)%2==0 else 7-a%8
    row=b%8 if (b//8)%2==0 else 7-b%8
    first=1+(col+2*row)%3
    a=(x+13)%256
    b=(y+9)%256
    second=(2+b%2) if (a//8+b//8)%3==0 and a%8>=4 else 0

    def obj(px,py,hflip=False,vflip=False):
        u,v=x-px,y-py
        if not (0<=u<8 and 0<=v<8):
            return 0
        if hflip:
            u=7-u
        if vflip:
            v=7-v
        if u==v:
            return 1
        return 3 if 2<=u<=5 else 0
    # The behind-both object is always obscured by opaque SCR1.
    top=obj(45,47,True)
    if top:
        return 'sprite',top
    mid=obj(80,84,False,True)
    if front==1:
        return 'first',first
    if second:
        return 'second',second
    if mid:
        return 'sprite',mid
    return 'first',first


def picture(color,front):
    if color:
        palettes={'first':(None,(255,0,0),(0,255,0),(0,0,255)),
                  'second':(None,(0,255,255),(255,0,255),(255,255,0)),
                  'sprite':(None,(255,255,255),(136,136,136),(0,0,136))}
        raster=bytearray()
        for y in range(H):
            for x in range(W):
                layer,index=scene(x,y,front)
                raster.extend(palettes[layer][index])
        return b'P6\n160 152\n255\n'+raster
    # Native K1GE shade number, not an assertion about display tint/gamma.
    shade={'first':(0,1,3,5),'second':(0,2,4,6),'sprite':(0,7,2,4)}
    raster=bytearray()
    for y in range(H):
        for x in range(W):
            layer,index=scene(x,y,front)
            raster.append(shade[layer][index])
    return b'P5\n160 152\n7\n'+raster
