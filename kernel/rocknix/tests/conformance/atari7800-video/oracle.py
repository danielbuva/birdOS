"""Independent expected logical palette-register codes in the 320x192 content window."""
WIDTH,HEIGHT=320,192

def expected(scene):
    hires=scene=='direct320a'
    rich=scene=='direct160b'
    width=1 if hires else 2
    span=32 if hires or scene=='indirect2' else 16
    base_width=32 if hires else 16
    result=bytearray()
    for y in range(HEIGHT):
        row=y%16; start=2*(8+5*((y//16)%3)); front=start+16
        for x in range(WIDTH):
            value=0
            if start<=x<start+base_width*width:
                c=((x-start)//width+row)%(2 if hires else 16 if rich else 4)
                value=(16*c if hires else 8*(3*(c//4)+c%4) if rich and c%4 else 8*c if not rich else 0)
            if front<=x<front+span*width:
                c=((x-front)//width//2+row//3)%(2 if hires else 16 if rich else 4)
                if c%(4 if rich else 2 if hires else 4):
                    value=40 if hires else 8*(3*(4+c//4)+c%4) if rich else 8*(3+c)
                elif scene=='kangaroo160a': value=0
            result.append(value)
    return bytes(result)
