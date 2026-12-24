import sys,math,os
HERE=os.path.dirname(os.path.abspath(__file__)); os.chdir(HERE)
sys.path.insert(0,os.path.dirname(HERE)); sys.dont_write_bytecode=True
from bird import INK,PLUM,CREAM,TERRA,RUST,AMBER,irdOS,text,svg,at
def P(d,f,extra=''): return f'<path d="{d}" fill="{f}" {extra}/>'
def C(x,y,r,f): return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{f}"/>'
def L(d,c,w): return f'<path d="{d}" fill="none" stroke="{c}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"/>'
# one sheet layout for every direction, so they are compared like for like
def sheet(name,letter,mark,mono,word,poses,small):
    b=''
    def card(x,y,w,h,f): return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="18" fill="{f}"/>'
    b+=text(40,56,"Direction "+letter,36,INK,anchor="start")
    b+=card(40,80,360,360,INK)+mark(220,260,250,INK)
    b+=card(420,80,360,360,CREAM)+mark(600,260,250,CREAM)
    b+=card(800,80,360,170,INK)+mono(980,165,120,CREAM)+card(800,270,360,170,CREAM)+mono(980,355,120,INK)
    b+=f'<rect x="1200" y="80" width="360" height="360" rx="80" fill="{PLUM}"/>'+mark(1380,260,230,INK)
    b+=card(40,460,750,260,INK)+word(415,590,620,INK)+card(810,460,750,260,CREAM)+word(1185,590,620,CREAM)
    for i,(lab,fn) in enumerate(poses):
        x=40+i*385; b+=card(x,740,365,290,INK)+fn(x+182,875,230)+text(x+182,1012,lab,22,CREAM)
    b+=card(40,1050,1520,120,INK)+small(70,1110)
    open(name+'.svg','w').write(svg(1600,1190,b,"#B9B4B8"))
