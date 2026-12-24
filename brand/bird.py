"""Pip, the birdOS wren. Unit: body circle centre (0,0) radius 100, stroke 55, baseline 100."""
import math, os
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
INK="#0B0D15"; PLUM="#240A12"; CREAM="#EFE2D9"; TERRA="#C8703F"; RUST="#6E2F1C"; AMBER="#FFB23E"
# tail: parallel to the left tangent, tapering 55 -> 48, 2 deg back, stepped feather cut
# tail: two rounded feathers at the tip, the rest parallel to the left tangent
TAIL="M-100 0 L-104 -180 Q-105 -195 -91 -191 L-58 -180 Q-48 -177 -47 -166 L-45 0 Z"
# a wren's bill: thin, very slightly down-curved
BEAK="M68 -62 C90 -67 108 -60 126 -48 C110 -44 98 -39 87 -31 A92 92 0 0 0 68 -62 Z"
BEAK_O="M68 -62 C90 -74 112 -76 134 -70 L97 -45 L122 -24 C110 -24 98 -27 87 -31 A92 92 0 0 0 68 -62 Z"
WING="M-54 41 Q-46 -2 -22 -23 A44 44 0 1 1 -8 53 Q-29 46 -54 41 Z"
EX,EY=43,-48
STRIPE="M14 -68 C28 -85 50 -88 63 -69 C48 -76 30 -77 14 -68 Z"
def legs(c=AMBER):
    return f'<path d="M-24 92 L-32 126 L-48 130 M-32 126 L-16 132 M30 93 L34 126 L18 132 M34 126 L52 130" fill="none" stroke="{c}" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/>'
def eyeshape(mode,eye,catch,x=EX,y=EY):
    if mode=="shut": return f'<path d="M{x-15} {y} Q{x} {y+13} {x+15} {y}" fill="none" stroke="{eye}" stroke-width="9" stroke-linecap="round"/>'
    if mode=="half": return (f'<circle cx="{x}" cy="{y+1}" r="16" fill="{eye}"/>'
                            f'<path d="M{x-20} {y+8} Q{x-2} {y+1} {x+20} {y-3} L{x+20} {y-22} L{x-20} {y-22} Z" fill="{TERRA}"/>')
    if mode=="heavy": return f'<path d="M{x-16} {y} H{x+16} C{x+16} {y+22} {x-16} {y+22} {x-16} {y}Z" fill="{eye}"/>'
    if mode=="big": return f'<circle cx="{x}" cy="{y}" r="19.5" fill="{eye}"/><circle cx="{x+6}" cy="{y-7}" r="6.5" fill="{CREAM}"/>'
    if mode=="wide": return f'<circle cx="{x}" cy="{y}" r="22" fill="{CREAM}"/><circle cx="{x}" cy="{y}" r="11" fill="{eye}"/>'
    return f'<circle cx="{x}" cy="{y}" r="15" fill="{eye}"/>'+(f'<circle cx="{x+5}" cy="{y-5}" r="4.5" fill="{catch}"/>' if catch else '')
BEAK_GASP="M68 -62 C86 -70 104 -70 120 -65 L96 -45 L112 -25 C104 -26 95 -28 87 -31 A92 92 0 0 0 68 -62 Z"
def bird(body=TERRA,wing=RUST,beak=AMBER,eye=INK,stripe=True,openbeak=False,eyemode="open",catch=CREAM,tail=0,feet=False,droop=0,
         sx=1.0,sy=1.0,wingt="",lean=0,sag=False,gasp=False,wingd=None):
    """sx/sy fluff or squash the body about its foot point; the tail keeps its shape."""
    s=legs(beak) if feet else ''
    u=''
    rot=f' transform="rotate({-12 if sag else tail})"' if (tail or sag) else ''
    u+=f'<path d="{TAIL}" fill="{body}"{rot}/><circle r="100" fill="{body}"/>'
    u+=f'<path d="{BEAK_GASP if gasp else BEAK_O if openbeak else BEAK}" fill="{beak}" stroke="{beak}" stroke-width="3" stroke-linejoin="round" transform="rotate({droop} 84 -44)"/>'
    if wing: u+=f'<path d="{wingd or WING}" fill="{wing}" transform="{wingt}"/>'
    if stripe: u+=f'<path transform="translate(0 {-9 if eyemode=="big" else 0}) rotate({14 if eyemode=="heavy" else 0} 44 -78)" d="{STRIPE}" fill="{CREAM}" stroke="{CREAM}" stroke-width="3" stroke-linejoin="round"/>'
    u+=eyeshape(eyemode,eye,catch)
    if sx!=1 or sy!=1: u=f'<g transform="translate(0 100) scale({sx} {sy}) translate(0 -100)">{u}</g>'
    if lean: u=f'<g transform="rotate({lean} 0 100)">{u}</g>'
    return s+u
_n=[0]
def _pt(r,a): return f"{r*math.cos(math.radians(a)):.1f} {r*math.sin(math.radians(a)):.1f}"
def mono(c,openbeak=False,gap=16):
    _n[0]+=1; i=f"k{_n[0]}"; bk=BEAK_O if openbeak else BEAK
    # one silhouette: the head's outline runs straight on into the bill
    if not openbeak: bk="M66.9 -74.3 C84.7 -58.3 104 -53 130 -48 C116 -43 106 -36 96 -28 Z"
    ex,ey,er=(EX-4,EY+2,15) if gap<20 else (EX-8,EY+4,18)
    return (f'<mask id="{i}" maskUnits="userSpaceOnUse" x="-130" y="-220" width="320" height="360"><rect x="-130" y="-220" width="320" height="360" fill="#fff"/>'
      f'<path d="{WING}" fill="#000" transform="translate(-8 20) scale(.82) translate(8 -10)"/><circle cx="{ex}" cy="{ey}" r="{er}" fill="#000"/></mask>'
      f'<g mask="url(#{i})"><path d="{TAIL}" fill="{c}"/><circle r="100" fill="{c}"/><path d="{bk}" fill="{c}"/></g>')
def ring(cx,R=100,r=45):
    return f'M{cx-R} 0a{R} {R} 0 1 0 {2*R} 0a{R} {R} 0 1 0 {-2*R} 0ZM{cx-r} 0a{r} {r} 0 1 0 {2*r} 0a{r} {r} 0 1 0 {-2*r} 0Z'
def irdOS(c,dot=AMBER):
    s=f'<g fill="{c}">'
    s+=f'<rect x="0" y="-100" width="55" height="200" rx="27.5"/><circle cx="27.5" cy="-153" r="27" fill="{dot}"/>'
    # d is the b mirrored: a ring and a stem that stops at the ring's middle
    s+=f'<g transform="translate(250,0)"><path d="{ring(100,100,45)}" fill-rule="evenodd"/><path d="M145 0 V-162.5 a27.5 27.5 0 0 1 55 0 V0 Z"/></g>'
    s+='</g>'
    s+=f'<g fill="none" stroke="{c}" stroke-linecap="round" stroke-linejoin="round">'
    s+='<path stroke-width="55" d="M107.5 72.5 V-10 A62.5 62.5 0 0 1 206 -61"/>'
    s+='<g stroke-width="53" transform="translate(2,76) scale(1 1.05) translate(0,-76)"><rect x="506" y="-152" width="161" height="228" rx="80.5"/>'
    s+='<path d="M862 -128A66 57 0 1 0 808 -38A71 57 0 1 1 750 52"/></g></g>'
    return s
WX=146  # start of "i" from the bird's centre
def word(c,style="color",gap=16,**kw):
    if style=="mono": return mono(c,gap=gap)+f'<g transform="translate({WX},0)">{irdOS(c,c)}</g>'
    return bird(**kw)+f'<g transform="translate({WX},0)">{irdOS(c,kw.get("beak",AMBER))}</g>'
# word extents in units
W_X0,W_X1,W_Y0,W_Y1=-106,WX+915,-193,103
def word_at(cx,cy,width,c=CREAM,style="color",gap=16,**kw):
    s=width/(W_X1-W_X0)
    return at(cx-s*(W_X0+W_X1)/2,cy-s*(W_Y0+W_Y1)/2,s,word(c,style,gap,**kw))
# text as paths
_fonts={}
# Inter is not kept here: point BIRD_INTER at Inter-Medium.otf if it is elsewhere
_INTER=os.environ.get("BIRD_INTER","/usr/share/fonts/opentype/inter/Inter-Medium.otf")
_FONTDIR=os.path.join(os.path.dirname(os.path.abspath(__file__)),"fonts")
def _font(k):
    if k not in _fonts:
        _fonts[k]=TTFont({"mono":os.path.join(_FONTDIR,"departure-mono.woff2"),"inter":_INTER}[k])
    return _fonts[k]
def text(x,y,s,size,fill,font="mono",anchor="middle",track=0):
    f=_font(font); gs=f.getGlyphSet(); cm=f.getBestCmap(); k=size/f['head'].unitsPerEm
    names=[cm[ord(ch)] for ch in s]; w=sum(gs[n].width*k+track for n in names)-track
    px=x-(w/2 if anchor=="middle" else w if anchor=="end" else 0); out=''
    pixel=font=="mono" and size%11==0
    if pixel: px=round(px)
    for n in names:
        p=SVGPathPen(gs); gs[n].draw(p)
        if p.getCommands(): out+=f'<path transform="translate({px:.2f},{y}) scale({k:.5f},{-k:.5f})" d="{p.getCommands()}"/>'
        px+=gs[n].width*k+track
    return f'<g fill="{fill}"'+(' shape-rendering="crispEdges"' if pixel else '')+f'>{out}</g>'
def svg(w,h,body,bg=None):
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'+(f'<rect width="{w}" height="{h}" fill="{bg}"/>' if bg else '')+body+'</svg>'
def at(x,y,s,inner): return f'<g transform="translate({x:.2f},{y:.2f}) scale({s:.4f})">{inner}</g>'

# ---- pixel masters (t tail/body, w wing, e eye, b beak, s stripe)
PX16=[".t..............",
".tt.............",
".ttt............",
".ttt............",
".ttt............",
".ttt..ttt.......",
".ttt.tttt.......",
".ttttttttt......",
".tttttttsett....",
".ttttttteetbbb..",
".ttttttttttbb...",
".tttttttttttt...",
".tttttttttttt...",
"...ttttttttt....",
".....ttttt......",
"................"]
def pixels(g,x=0,y=0,s=1,mono_c=None):
    col={'t':TERRA,'w':RUST,'e':INK,'b':AMBER,'s':CREAM}
    out=''
    for j,row in enumerate(g):
        i=0
        while i<len(row):
            c=row[i]; m=i+1
            while m<len(row) and row[m]==c: m+=1
            if c!='.':
                fill=col[c] if not mono_c else (None if c in 'we' else mono_c)
                if fill: out+=f'<rect x="{x+i*s}" y="{y+j*s}" width="{(m-i)*s}" height="{s}" fill="{fill}"/>'
            i=m
    return f'<g shape-rendering="crispEdges">{out}</g>'
