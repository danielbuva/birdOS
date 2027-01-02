# SPDX-License-Identifier: GPL-2.0-or-later
"""Expected screen directly from scene coordinates, not ROM/VRAM bytes."""
WIDTH, HEIGHT = 160, 144
# Ideal RGB coordinates; no display color correction or DMG tint.
COLORS = dict(W=(255,255,255), K=(0,0,0), R=(255,0,0), G=(0,255,0),
              B=(0,0,255), Y=(255,255,0), C=(0,255,255), M=(255,0,255))
BACKGROUND = ("WRGK", "WBYK", "WCMK", "KMYW")
OBJECT = ("KGRB", "KMCY", "KRBG", "KWBR")


def pattern(tile, x, y):
    if tile == 0:
        return x % 4
    if tile == 1:
        return (x // 2 + y) % 4
    if tile == 2:
        return int("0123210"[(x+y%4)%7])
    if tile == 3:
        return 3-y%4
    if tile == 4:
        return int(1 <= (x-y)%8 <= 3)
    if tile == 5:
        return 0 if y == 0 else 3 if y == 7 else x%4
    if tile == 6:
        return 3 if x==y else 1 if x+y==7 else 0
    if tile == 7:
        if x in (0,7) or y in (0,7):
            return 1
        return 2 if (2<=x<=4 and y in (2,4)) or (x in (2,4) and y==3) else 0
    raise ValueError(tile)


def rgb(cgb, palette, index, sprite):
    if not cgb:
        shade = (255,170,85,0)[3-index if sprite and palette else index]
        return (shade,)*3
    return COLORS[(OBJECT if sprite else BACKGROUND)[palette][index]]


def pixel(case, x, y):
    cgb = case.startswith("cgb")
    signed = case.endswith("s16")
    # Window starts exactly at x=101, y=90 and ignores background scroll.
    window = x>=101 and y>=90
    if window:
        row, py = divmod(y-90,8)
        col, px = divmod(x-101,8)
        tile = (3*col+row+1)%4
    else:
        sy=(y+251)%256
        sx=(x+(247 if y<72 else 11))%256
        row,py=divmod(sy,8)
        col,px=divmod(sx,8)
        tile=(col+3*row)%4
    bank=col%2 if cgb else 0
    priority=cgb and (col+row)%5==0
    if cgb:
        if row%2:
            px=7-px
        if col%4>=2:
            py=7-py
    bg_index=(pattern(tile,px,py)+int(signed))%4
    if bank:
        bg_index=3-bg_index
    bg_rgb=rgb(cgb,(col^row)%4,bg_index,False)

    # In both DMG X-order and CGB OAM-order the overlapping pair has the
    # same precedence. Ignore transparent candidates before testing BG priority.
    height=16 if signed else 8
    for k,(ox,oy,tile,hflip,vflip,behind) in enumerate((
        (9,4,4,False,False,False),
        (32,30,5,True,False,False),
        (36,32,6,False,True,True),
        (101,94,7,False,False,False),
        (155,137,7,True,True,False),
    )):
        # CGB bank 1 is selected by sprites 1, 2 and 4.
        if not (ox<=x<ox+8 and oy<=y<oy+height):
            continue
        dx,dy=x-ox,y-oy
        if hflip: dx=7-dx
        if vflip: dy=height-1-dy
        if signed:
            tile=tile//2*2+dy//8
        obj_index=pattern(tile,dx,dy%8)
        if cgb and k in (1,2,4):
            obj_index=3-obj_index
        if obj_index==0:
            continue
        if bg_index and (behind or priority):
            return bg_rgb
        palette=(0,1,2,2,3)[k] if cgb else (0,1,0,1,0)[k]
        return rgb(cgb,palette,obj_index,True)
    return bg_rgb


def frame(case):
    return bytes(v for y in range(HEIGHT) for x in range(WIDTH) for v in pixel(case,x,y))


def ppm(case):
    return b"P6\n160 144\n255\n"+frame(case)
