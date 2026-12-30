"""Compare native host overlay box records at the two compile-time heights."""
import struct


def records(path,height):
    data=path.read_bytes()
    at=0
    out=[]
    while at<len(data):
        x,y,w,h=struct.unpack_from("=iiii",data,at)
        at+=16
        assert 0<=x<720 and 0<=y<height and 0<w<=720-x and 0<h<=height-y
        size=w*h*4
        assert at+size<=len(data)
        out.append((x,y,w,h,data[at:at+size]))
        at+=size
    return out


def compare_shift(first,second):
    a,b=records(first,480),records(second,720)
    assert a and len(a)==len(b)
    for (x,y,w,h,pixels),(xx,yy,ww,hh,other) in zip(a,b):
        assert (x,y+120,w,h)==(xx,yy,ww,hh)
        assert pixels==other,(first.name,x,y,w,h)
    return len(a)
