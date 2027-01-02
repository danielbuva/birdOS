# SPDX-License-Identifier: CC0-1.0
"""Analytic full-frame expected picture. No ROM-byte or emulator dependency."""
WIDTH, HEIGHT = 224, 144

def raster(mode):
    n=16 if mode>=0xc0 else 4
    def xy_tile(x,y):
        return (7-x%8 if x//8%2 else x%8,7-y%8 if y//8%2 else y%8)
    def color(p,i):
        if mode:
            return ((i&3)*85,(i>>2)*85,p*17)
        shade={0:(0,5,10,15),4:(0,10,15,5),12:(0,15,5,10)}[p][i]
        return ((15-shade)*17,)*3
    result = bytearray()
    for y in range(HEIGHT):
        for x in range(WIDTH):
            sx, sy=(x+37)&255,(y+139)&255
            i,j=xy_tile(sx,sy)
            if (sx//8+sy//8)%3==0:
                base=0 if i==j or i+j==7 else 1+(i*2+j)%(n-1)
            else:
                base=(i+j*3)%n
            p,v=0,base
            def sprite(left, top, flip):
                u, w = x-left, y-top
                if not (0<=u<8 and 0<=w<8):
                    return None
                if flip:
                    u,w=7-u,7-w
                return None if (u+w)%4==0 else 1+(u+2*w)%(n-1)
            # Low priority sprite behind screen 2.
            low = sprite(72,41,False)
            if low is not None:
                p,v=12,low
            # Screen 2 occupies the inclusive rectangular window; transparent
            # zero reveals the plane below. Tile 0 outside its rectangle is zero.
            if 67<=x<=99 and 35<=y<=60 and 8<=x//8<=12 and 4<=y//8<=7:
                fx,fy=xy_tile(x,y)
                if fx!=fy and fx+fy!=7:
                    p,v=4,1+(2*fx+fy)%(n-1)
            # High-priority sprites are fully disjoint.
            for left, top, flip in ((84,49,True),(20,20,False)):
                high=sprite(left,top,flip)
                if high is not None:
                    p,v=12,high
            result.extend(color(p,v))
    return bytes(result)

def ppm(mode):
    return b"P6\n224 144\n255\n"+raster(mode)
