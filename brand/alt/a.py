from common import *
# A: the letter itself. A ring like the d's, a cocked stem, a straight bill and one eye. One colour.
# one outline: blunt wedge tail, stem tangent to the bowl, crown, beak, belly. Droop turns the tail end only.
def body(c,droop):
    a=math.radians(-droop); px,py=-72,-30
    def R(x,y): return (px+(x-px)*math.cos(a)-(y-py)*math.sin(a), py+(x-px)*math.sin(a)+(y-py)*math.cos(a))
    def f(p): return f"{p[0]:.1f} {p[1]:.1f}"
    L0,Lc,L1,N,R1,Rc,R0=R(-118,-176),R(-120,-189),R(-107,-188),R(-88,-176),R(-71,-182),R(-59,-183),R(-61,-169)
    d=math.hypot(*L0); t=math.atan2(L0[1],L0[0])-math.acos(100/d)
    T=(100*math.cos(t),100*math.sin(t))
    lo,hi=0.0,1.0
    for _ in range(40):
        m=(lo+hi)/2; x=R0[0]+(-45-R0[0])*m; y=R0[1]*(1-m)
        lo,hi=(m,hi) if math.hypot(x,y)>100 else (lo,m)
    J=(R0[0]+(-45-R0[0])*lo, R0[1]*(1-lo))
    return (f"M{f(T)}L{f(L0)}Q{f(Lc)} {f(L1)}L{f(N)}L{f(R1)}Q{f(Rc)} {f(R0)}L{f(J)}"
            "A100 100 0 0 1 57.4 -81.9C82 -65 108 -58 142 -55Q155 -50 142 -43C118 -37 101 -27 99.5 -10"
            f"A100 100 0 {int((math.degrees(math.atan2(T[1],T[0]))+5.7)%360>180)} 1 {f(T)}Z")
# a half ellipse whose straight side runs beside the stem's outer edge
HOLE="M-38 2C8 -8 46 9 46 36C46 63 14 78 -22 68Q-29 66 -30 59L-38 10Q-39 3 -38 2Z"
def bird(c,eyec,eye="open",bg=None,droop=0):
    s=P(body(c,droop)+HOLE,c,'fill-rule="evenodd"')
    x,y=45,-46
    if eye=="open": s+=C(x,y,22,eyec)
    if eye=="shut": s+=L(f"M{x-20} {y-3} Q{x} {y+17} {x+20} {y-3}",eyec,15)
    if eye=="happy": s+=L(f"M{x-20} {y+9} Q{x} {y-17} {x+20} {y+9}",eyec,15)
    if eye=="low": s+=P(f"M{x-24} {y-3}H{x+24}A24 24 0 0 1 {x-24} {y-3}Z",eyec)
    if eye=="cross": s+=L(f"M{x-16} {y-16}L{x+16} {y+16}M{x+16} {y-16}L{x-16} {y+16}",eyec,16)
    return s
# the name: O and S a little narrower than in the first set, so they don't shout
def irdOS(c,dot):
    s=f'<g fill="{c}"><rect x="0" y="-100" width="55" height="200" rx="27.5"/><circle cx="27.5" cy="-153" r="27" fill="{dot}"/>'
    s+=f'<g transform="translate(250,0)"><path d="M0 0A100 100 0 1 0 200 0A100 100 0 1 0 0 0ZM55 0A45 45 0 1 1 145 0A45 45 0 1 1 55 0Z" fill-rule="evenodd"/><path d="M145 0V-162.5a27.5 27.5 0 0 1 55 0V0Z"/></g></g>'
    s+=f'<g fill="none" stroke="{c}" stroke-width="54" stroke-linecap="round" stroke-linejoin="round"><path d="M107.5 72.5V-10A62.5 62.5 0 0 1 206 -61"/>'
    s+='<g transform="translate(2,76) scale(1 1.05) translate(0,-76)"><rect x="505" y="-152" width="146" height="228" rx="73"/><path d="M822 -130A58 57 0 1 0 774 -38A63 57 0 1 1 722 50"/></g></g>'
    return s
def fit(cx,cy,h,inner): s=h/290; return at(cx-s*18,cy+s*45,s,inner)
def mark(cx,cy,h,bg): return fit(cx,cy,h,bird(TERRA,CREAM if bg==INK else INK))
def mono(cx,cy,h,c): return fit(cx,cy,h,bird(c,INK if c==CREAM else CREAM))
def word(cx,cy,w,bg):
    ink=CREAM if bg==INK else INK; s=w/1195
    return at(cx-s*466,cy+s*45,s,bird(TERRA,CREAM if bg==INK else INK)+f'<g transform="translate(194,0)">{irdOS(ink,ink)}</g>')
def pose(kind):
    def f(cx,cy,h):
        foot="M-13 86H13V108H24Q34 114 26 126H-6Q-13 124 -13 116Z"
        legs=at(-26,0,1,P(foot,TERRA))+at(28,0,1,P(foot,TERRA))
        toe="M-20 112Q-20 90 4 90Q26 92 26 112Z"
        toes=at(-36,2,1,P(toe,TERRA))+at(34,2,1,P(toe,TERRA))
        if kind=="hello": b=legs+bird(TERRA,CREAM,"happy")+L("M178 -92 L204 -108M188 -56 L218 -54M178 -20 L204 -4",AMBER,11)
        if kind=="sleep": b=toes+at(0,8,1,bird(TERRA,CREAM,"shut"))+L("M112 -120h34l-34 38h34",CREAM,11)+L("M172 -165h24l-24 28h24",CREAM,9)
        if kind=="error": b=legs+bird(TERRA,CREAM,"cross")+L("M186 -130V-66",AMBER,22)+C(186,-24,13,AMBER)
        if kind=="low": b=toes+at(0,8,1,f'<g transform="rotate(9 0 100)">'+bird(TERRA,CREAM,"low")+"</g>")+f'<rect x="124" y="-150" width="86" height="46" rx="8" fill="none" stroke="{CREAM}" stroke-width="9"/><rect x="136" y="-139" width="14" height="24" fill="{AMBER}"/><rect x="218" y="-137" width="10" height="20" fill="{CREAM}"/>'
        return at(cx-20,cy+10,h/340,b)
    return f
def small(x,y):
    s=''
    import pixA
    for n,sc in ((32,3),(24,3),(16,3),(32,1),(24,1),(16,1)):
        im=pixA.master(n)
        for j in range(n):
            for i in range(n):
                c=im.getpixel((i,j))
                if c: s+=f'<rect x="{x+i*sc}" y="{y-10-n*sc/2+j*sc}" width="{sc}" height="{sc}" fill="{TERRA if c==1 else CREAM}" shape-rendering="crispEdges"/>'
        s+=text(x+n*sc/2,y+52,f"{n} px"+(f" x{sc}" if sc>1 else ""),16,CREAM)
        x+=n*sc+(90 if sc==1 else 70)
    return s
sheet('A','A',mark,mono,word,[("hello",pose("hello")),("asleep",pose("sleep")),("error",pose("error")),("low battery",pose("low"))],small)
