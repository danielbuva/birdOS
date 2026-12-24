# the start picture's Pip, drawn at its own pixel size so every row is deliberate
from PIL import Image, ImageDraw
def pip(full=True,brow=False):
    W,H=42,42; im=Image.new("P",(W,H),0); d=ImageDraw.Draw(im)
    T,R,E,B,C=1,2,3,4,5
    d.polygon([(6,1),(8,1),(13,4),(13,24),(6,24)],fill=T)              # tail: straight, one slant
    d.ellipse([6,12,30,36],fill=T)                                     # body
    d.ellipse([12,21,23,31],fill=R); d.polygon([(10,30),(13,23),(18,30)],fill=R)  # wing
    for x,y in (() if not brow else ((21,16),(22,15),(23,15),(24,14),(25,14),(26,15),(27,15),(28,16),(23,14),(26,14))): im.putpixel((x,y),C)
    d.ellipse([23,18,27,22],fill=E); im.putpixel((26,19),C)            # eye and catchlight
    for y,a,b in ((19,30,37),(20,29,35),(21,29,33),(22,29,31)): d.line([(a,y),(b,y)],fill=B)  # short upturned wedge
    for x in ((14,22) if full else ()):                                                   # legs, three toes
        d.line([(x,36),(x,39)],fill=B,width=2); d.line([(x-1,40),(x+3,40)],fill=B)
    return im
def rects(x,y,s):
    from bird import TERRA,RUST,INK,AMBER,CREAM
    col={1:TERRA,2:RUST,3:INK,4:AMBER,5:CREAM}; im=pip(); out=''
    for j in range(im.height):
        i=0
        while i<im.width:
            c=im.getpixel((i,j)); m=i+1
            while m<im.width and im.getpixel((m,j))==c: m+=1
            if c: out+=f'<rect x="{x+i*s}" y="{y+j*s}" width="{(m-i)*s}" height="{s}" fill="{col[c]}"/>'
            i=m
    return f'<g shape-rendering="crispEdges">{out}</g>'

def master(n):
    """24 and 32 px favicons: same anatomy as the start picture, placed pixel by pixel."""
    im=Image.new("P",(n,n),0); d=ImageDraw.Draw(im)
    if n==48:
        d.polygon([(6,1),(9,1),(14,5),(14,27),(6,27)],fill=1); d.ellipse([6,16,35,45],fill=1)
        d.ellipse([13,27,26,40],fill=2); d.rectangle([13,33,19,40],fill=2); d.line([(11,38),(11,40)],fill=2); d.line([(12,36),(12,40)],fill=2)
        d.rectangle([26,22,29,25],fill=3); d.point([(29,22),(28,22),(29,23)],fill=5)
        for y,a,b in ((23,34,45),(24,34,43),(25,34,41),(26,34,38),(27,34,35)): d.line([(a,y),(b,y)],fill=4)
    elif n==24:
        d.polygon([(3,1),(4,1),(7,3),(7,14),(3,14)],fill=1); d.ellipse([3,8,17,22],fill=1)
        d.ellipse([7,14,12,19],fill=2); d.rectangle([6,17,9,19],fill=2)
        d.rectangle([13,11,14,12],fill=3); im.putpixel((14,11),5)
        for y,a,b in ((12,16,21),(13,16,19),(14,16,18)): d.line([(a,y),(b,y)],fill=4)
    else:
        d.polygon([(4,1),(6,1),(9,3),(9,18),(4,18)],fill=1); d.ellipse([4,11,23,30],fill=1)
        d.ellipse([9,18,17,26],fill=2); d.rectangle([9,22,13,26],fill=2); d.line([(8,25),(8,26)],fill=2)
        d.rectangle([17,15,19,17],fill=3); im.putpixel((19,15),5)
        for y,a,b in ((15,22,29),(16,22,27),(17,22,25),(18,22,23)): d.line([(a,y),(b,y)],fill=4)
    return im
def image_rects(im,x,y,s):
    from bird import TERRA,RUST,INK,AMBER,CREAM
    col={1:TERRA,2:RUST,3:INK,4:AMBER,5:CREAM}; out=''
    for j in range(im.height):
        i=0
        while i<im.width:
            c=im.getpixel((i,j)); m=i+1
            while m<im.width and im.getpixel((m,j))==c: m+=1
            if c: out+=f'<rect x="{x+i*s}" y="{y+j*s}" width="{(m-i)*s}" height="{s}" fill="{col[c]}"/>'
            i=m
    return f'<g shape-rendering="crispEdges">{out}</g>'
