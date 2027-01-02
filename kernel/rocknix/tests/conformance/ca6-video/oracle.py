"""Independent screen-space oracle. Does not import the cartridge emitter."""
from hashlib import sha256

def color(bank, index):
    code = (index & 7) if not bank else (7 - (index & 7))
    return bytes(255 if code & bit else 0 for bit in (1, 2, 4))

def pattern(tile, x, y):
    if not tile:
        return 0
    # Direct color-index equation, not encoded planar tile bytes.
    return (tile + x * (1 + tile % 3) + 2*y) & 7

def dimensions(target):
    return (160,144) if target == "gg" else (256,192)

def pixels(target, height):
    w,h = dimensions(target)
    origin_x,origin_y = (48,24) if target=="gg" else (0,0)
    result = bytearray()
    for sy in range(origin_y,origin_y+h):
        for sx in range(origin_x,origin_x+w):
            if sx < 8:
                # R0 bit 5 masks the fine-scroll edge with palette 1 color 0.
                result.extend(color(1,0))
                continue
            # Invert the background's rightward 13-pixel and upward
            # 11-pixel displacement. The 28-row plane wraps at 224.
            bx,by = (sx+243)%256,(sy+11)%224
            col, x = divmod(bx,8)
            row, y = divmod(by,8)
            if col%2:
                x=7-x
            if row%2:
                y=7-y
            index=pattern((col+row*2)%5,x,y)
            bank=(col//2+row)%2
            # Independently list the semantic sprite rectangles.
            if not (index and (col+row)%4==0):
                for left,top,tile in ((83,57,6),(86,60,8),(121,91,10),
                                     (179,129,12),(33,17,14),(220,173,4)):
                    dx,dy=sx-left,sy-top
                    if 0<=dx<8 and 0<=dy<height:
                        sample=pattern(tile+dy//8,dx,dy%8)
                        if sample:
                            index=sample
                            bank=1
                            break
            result.extend(color(bank,index))
    return bytes(result)

def ppm(target,height):
    w,h=dimensions(target)
    return f"P6\n{w} {h}\n255\n".encode()+pixels(target,height)

def digest(target,height):
    return sha256(pixels(target,height)).hexdigest()
