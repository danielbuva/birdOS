import os, math, random
from poses import *
import pix
from bird import _font
os.chdir(os.path.dirname(os.path.abspath(__file__))); os.makedirs("svg",exist_ok=True)
def save(n,w,h,body,bg=None): open(f"svg/{n}.svg","w").write(svg(w,h,body,bg))
LINE="Up before you are."
# marks
for n,inner in (("mark",bird()),("mark-cream",mono(CREAM)),("mark-ink",mono(INK))):
    save(n,357,296,at(106,193,1,inner))
def mark_at(cx,cy,h,inner=None):
    s=h/293; return at(cx-s*22.5,cy+s*46.5,s,inner or bird())
save("wordmark-dark",1200,460,word_at(600,230,1000),INK)
save("wordmark-light",1200,460,word_at(600,230,1000,INK,beak="#D98A12"),CREAM)
save("wordmark-mono-cream",1200,460,word_at(600,230,1000,CREAM,"mono"),PLUM)
save("wordmark-mono-ink",1200,460,word_at(600,230,1000,INK,"mono"),CREAM)
save("tagline",1200,560,word_at(600,230,900)+text(600,470,LINE,55,CREAM),INK)
def arc(s,cx,cy,r,a0,size,fill,flip=False,track=5):
    f=_font("inter"); cm=f.getBestCmap(); gs=f.getGlyphSet(); k=size/f['head'].unitsPerEm
    adv=[gs[cm[ord(ch)]].width*k+track for ch in s]; pos=-(sum(adv)-track)/2; out=''
    for ch,w in zip(s,adv):
        mid=pos+(w-track)/2; pos+=w
        a=a0+(1 if flip else -1)*math.degrees(mid/r)
        x=cx+r*math.cos(math.radians(a)); y=cy+r*math.sin(math.radians(a))
        if ch!=" ": out+=f'<g transform="translate({x:.1f},{y:.1f}) rotate({a+(90 if flip else -90):.2f})">{text(0,0,ch,size,fill,"inter")}</g>'
    return out
save("stamp",800,800,f'<circle cx="400" cy="400" r="380" fill="none" stroke="{INK}" stroke-width="18"/><circle cx="400" cy="400" r="296" fill="none" stroke="{INK}" stroke-width="9"/>'
     +mark_at(420,400,362,mono(INK,gap=24))+f'<circle cx="64" cy="400" r="11" fill="{INK}"/><circle cx="736" cy="400" r="11" fill="{INK}"/>'+'<g stroke="%s" stroke-width="1.8">'%INK+arc("RG34XX-SP",400,400,354,90,54,INK)+arc("UP BEFORE YOU ARE",400,400,320,270,48,INK,True)+"</g>",CREAM)
# app icon
save("app-icon",1024,1024,f'<rect width="1024" height="1024" rx="230" fill="{INK}"/>'+mark_at(542,512,640))
# favicons from the pixel masters
save("favicon-16",16,16,pixels(PX16))
for n in (24,32): save(f"favicon-{n}",n,n,pix.image_rects(pix.master(n),0,0,1))
save("favicon-48",48,48,pix.image_rects(pix.master(48),-2,1,1))
# banners: the legless lockup, letters and bird sitting on the same wire
def scene(w,h,wy,width,cx,tag_y,tag_size,extra=''):
    s=width/(W_X1-W_X0); x=cx-s*(W_X0+W_X1)/2; base=wy-s*100
    out=at(x,base,s,word(CREAM))
    return out+text(cx,tag_y,LINE,tag_size,CREAM)+extra
save("github-social",1280,640,scene(1280,640,372,980,640,472,46,
     text(640,552,"An operating system for one handheld: the RG34XX-SP",36,"#C9BFBA","inter")),INK)
save("readme-banner",1280,320,scene(1280,320,208,620,640,276,32),INK)
save("discord-banner",960,540,scene(960,540,320,780,480,420,38),INK)
save("discord-icon",512,512,mark_at(271,256,310),INK)
# device screens 720x480
def screen(n,posename,title,hint,extra=''):
    save(n,720,480,pose_at(posename,360,170,h=270,w=460)+text(360,372,title,44,CREAM)+text(360,426,hint,33,"#D6CBC5")+extra,INK)
screen("screen-first-start","first start","Hello. I'm Pip.","Press A to begin")
screen("screen-empty","empty","Nothing here yet","Add games to your card")
screen("screen-updating","updating","Updating birdOS","Keep the power connected")
screen("screen-error","went wrong","Something went wrong","Restart to try again")
screen("screen-low-battery","low battery","Battery low","Plug in to charge")
# boot mark: one colour
save("boot-mark",720,480,mark_at(360,240,176,mono(CREAM)),INK)
# start picture: it sits behind the menu, so the art lives outside it
def start():
    # centred in the left gutter (the menu covers x160..560 y36..392), on a line level with the menu's foot
    return pix.rects(35,392-41*2,2)
save("start-picture",720,480,start(),INK)
# poses
names=list(BOX)
for n in names:
    save("pose-"+n.replace(" ","-"),520,400,pose_at(n,260,200,h=340,w=470))
# stickers: round badges with one even cream rim
def badge(x,y,r,inner): return f'<circle cx="{x}" cy="{y}" r="{r+16}" fill="#FFF8F1"/><circle cx="{x}" cy="{y}" r="{r}" fill="{INK}"/>'+inner
save("stickers",1200,800,'<g transform="translate(0,-5)">'+badge(210,210,165,pose_at("hello",214,214,w=246,h=220).replace(twigs("M-116 142 H134",7,"#5A5560"),""))
   +badge(600,210,165,pose_at("asleep",596,218,w=218,h=205))
   +badge(990,210,165,mark_at(998,218,205))
   +f'<rect x="29" y="454" width="752" height="292" rx="56" fill="#FFF8F1"/><rect x="45" y="470" width="720" height="260" rx="40" fill="{INK}"/>'+word_at(405,576,492)+text(405,698,LINE,31,CREAM)
   +badge(990,600,165,pose_at("first start",990,600,w=216,h=220))+"</g>","#8C8690")
# usage sheet
def no(x,y,inner,label):
    return f'<rect x="{x}" y="{y}" width="250" height="230" rx="16" fill="{INK}"/>'+inner+text(x+125,y+210,label,19,CREAM,"inter")+f'<path d="M{x+20} {y+20} l34 34 m0 -34 l-34 34" stroke="#FF6B5E" stroke-width="7" stroke-linecap="round"/>'
u=text(40,60,"Using Pip",40,INK,anchor="start")
u+=f'<rect x="40" y="90" width="620" height="330" rx="16" fill="{INK}"/>'+word_at(350,255,460)
s=460/(W_X1-W_X0); R=100*s; hh=(W_Y1-W_Y0)*s
x0,y0=350-230,255-hh/2
u+=f'<g fill="none" stroke="{AMBER}" stroke-width="2"><rect x="{x0-R}" y="{y0-R}" width="{460+2*R}" height="{hh+2*R}" stroke-dasharray="6 6"/>'
u+=f'<rect x="{x0}" y="{y0}" width="460" height="{hh}" stroke-opacity=".35"/>'
for cx,cy in ((350,y0-R/2),(350,y0+hh+R/2),(x0-R/2,255),(x0+460+R/2,255)):
    u+=f'<circle cx="{cx}" cy="{cy}" r="{R/2}"/>'
u+='</g>'+text(350,405,"Clear space on every side: the body's radius",18,CREAM,"inter")
for i,(c,h,lab) in enumerate(((INK,"#0B0D15","Ink"),(PLUM,"#240A12","Plum"),(CREAM,"#EFE2D9","Cream"),(TERRA,"#C8703F","Terracotta"),(RUST,"#6E2F1C","Rust"),(AMBER,"#FFB23E","Amber"))):
    x=700+(i%3)*165; y=90+(i//3)*170
    u+=f'<rect x="{x}" y="{y}" width="150" height="100" rx="12" fill="{c}" stroke="{INK}" stroke-width="2"/>'+text(x,y+126,lab,20,INK,"inter","start")+text(x,y+150,h,17,INK,"inter","start")
u+=no(40,460,f'<g transform="rotate(25 165 560)">{mark_at(165,560,130)}</g>',"No rotating")
u+=no(310,460,mark_at(435,560,130,bird(body="#3D8BD9",wing="#1E5A99")),"No recolouring")
u+=no(580,460,mark_at(705,560,130,f'<g stroke="#fff" stroke-width="24" stroke-linejoin="round"><path d="{TAIL}" fill="#fff"/><circle r="100" fill="#fff"/></g>{bird()}'),"No outlines")
rnd=random.Random(4); busy=""
for i in range(70):
    x=rnd.uniform(882,1070); y=rnd.uniform(498,622); r=rnd.uniform(9,26)
    if x<950 and y<540: continue
    c=rnd.choice(["#5E8C5A","#C9534F","#4F8FC0","#D9C14A","#8E5BA8","#E8E2D8","#C8703F"])
    busy+=(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{r*.7:.0f}" fill="{c}"/>' if i%3==0 else
           f'<path d="M{x-r:.0f} {y+r*.6:.0f} L{x:.0f} {y-r:.0f} L{x+r:.0f} {y+r*.4:.0f}Z" fill="{c}"/>' if i%3==1 else
           f'<path d="M{x-r:.0f} {y:.0f} q{r:.0f} {-r:.0f} {2*r:.0f} 0" stroke="{c}" stroke-width="8" fill="none"/>')
u+=no(850,460,f'<clipPath id="bz"><rect x="850" y="460" width="250" height="185" rx="16"/></clipPath><g clip-path="url(#bz)">{busy}</g>'+mark_at(975,555,130),"Not on busy pictures")+f'<rect x="862" y="472" width="50" height="50" rx="10" fill="{INK}"/><path d="M870 480 l34 34 m0 -34 l-34 34" stroke="#FF6B5E" stroke-width="7" stroke-linecap="round"/>'

u+=text(40,748,"One colour, and small sizes",28,INK,anchor="start")
u+=f'<rect x="40" y="768" width="250" height="190" rx="16" fill="{INK}"/>'+mark_at(165,863,130,mono(CREAM))
u+=f'<rect x="310" y="768" width="250" height="190" rx="16" fill="{CREAM}"/>'+mark_at(435,863,130,mono(INK))
x=620
for n,g in ((48,pix.master(48)),(32,pix.master(32)),(24,pix.master(24)),(16,PX16)):
    art=pixels(PX16,x,880-n,1) if n==16 else pix.image_rects(g,x,880-n,1)
    u+=art+text(x+n/2,912,f"{n} px",17,INK,"inter"); x+=n+56
u+=text(620,946,"Under 48 px use the pixel drawings. Never below 16 px.",17,INK,"inter","start")
save("usage",1200,990,u,"#FFF8F1")
