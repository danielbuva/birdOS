# hand masters of A for small sizes: straight stem, two-step tail (flat at 16), square eye, D counter, 2 px beak
from PIL import Image
def grid(n,spans,hole,eye):
    g=[['.']*n for _ in range(n)]
    for y,(a,b) in spans.items():
        for x in range(a,b+1): g[y][x]='t'
    for y,(a,b) in hole.items():
        for x in range(a,b+1): g[y][x]='.'
    x0,y0,w=eye
    for y in range(y0,y0+w):
        for x in range(x0,x0+w): g[y][x]='e'
    return [''.join(r) for r in g]
def run(y0,y1,a,b): return {y:(a,b) for y in range(y0,y1+1)}
M={
16:grid(16,{**run(1,5,2,4),6:(2,8),7:(2,10),8:(2,11),9:(2,13),10:(2,15),11:(2,13),12:(2,11),13:(3,10),14:(5,8)},
        run(10,12,5,8),(9,8,2)),
24:grid(24,{1:(3,5),2:(3,8),**run(3,8,3,8),9:(3,12),10:(3,14),11:(3,15),12:(3,16),13:(3,18),14:(3,20),15:(3,22),16:(3,22),17:(3,18),18:(3,17),19:(3,16),20:(4,15),21:(5,14),22:(7,12)},
        run(15,19,8,13),(13,11,3)),
32:grid(32,{1:(4,7),2:(4,11),**run(3,11,4,11),12:(4,16),13:(4,18),14:(4,20),15:(4,21),16:(4,22),17:(4,23),18:(4,25),19:(4,27),20:(4,30),21:(4,30),22:(4,25),23:(4,24),24:(4,23),25:(5,22),26:(5,22),27:(6,21),28:(8,19),29:(10,17)},
        run(20,26,11,18),(17,15,4))}
def master(n):
    im=Image.new("P",(n,n),0)
    for y,r in enumerate(M[n]):
        for x,c in enumerate(r):
            if c!='.': im.putpixel((x,y),1 if c=='t' else 2)
    return im
