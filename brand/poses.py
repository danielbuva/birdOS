import math
from bird import *
TW="#A9855F"  # twig
def twigs(lines,w=11,c=TW): return f'<path d="{lines}" fill="none" stroke="{c}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"/>'
def Z(x,y,s): return at(x,y,s,f'<path d="M0 0 H30 L0 34 H30" fill="none" stroke="{CREAM}" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/>')
def pose(name):
    """each pose is drawn around the bird's centre; boxes for layout are in BOX"""
    if name=="hello":
        # leaning back to sing, wing lifted
        return (twigs("M-116 142 H134",7,"#77717E")+legs()+bird(openbeak=True,lean=-10,wingd="M-86 -36 C-86 -51 -60 -55 -36 -47 C0 -35 22 -10 18 16 C14 47 -22 56 -42 35 C-62 14 -86 -20 -86 -36 Z")
                +twigs("M170 -104 L194 -122 M180 -72 L208 -76 M176 -40 L198 -28",9,CREAM))
    if name=="first start":
        # just out: standing in the lower half, the lid fallen beside him
        zig="M-116 24 L-87 56 L-58 24 L-29 56 L0 24 L29 56 L58 24 L87 56 L116 24"
        shell=zig+" C114 108 68 152 0 152 C-68 152 -116 108 -116 24Z"
        lid=zig+" C112 -112 -112 -112 -116 24Z"
        return (twigs("M-150 156 H288",7,"#77717E")+bird(wing=None)+f'<path d="{shell}" fill="{CREAM}"/>'
                +at(208,106,.56,f'<g transform="rotate(12)"><path d="{lid}" transform="scale(1 -1)" fill="{CREAM}"/></g>'))
    if name=="asleep":
        # fluffed and sunk on the branch, head tucked
        toes=at(0,-18,1,f'<path d="M-32 116 V126 L-48 132 M-32 126 L-16 132 M34 116 V126 L18 132 M34 126 L52 132" fill="none" stroke="{AMBER}" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/>')
        return (twigs("M-166 112 L166 112 M80 112 L118 138",16)+bird(eyemode="shut",sx=1.16,sy=.9,droop=14,wingt="translate(0 8)")+toes
                +Z(124,-146,.9)+Z(164,-200,.6))
    if name=="updating":
        # two arrows going round
        r=58
        def pt(a,rr=r): return f"{rr*math.cos(math.radians(a)):.1f} {rr*math.sin(math.radians(a)):.1f}"
        arrows=''
        for a0 in (-60,120):
            a1=a0+125
            arrows+=f'<path d="M{pt(a0)} A{r} {r} 0 0 1 {pt(a1)}" fill="none" stroke="{AMBER}" stroke-width="17" stroke-linecap="round"/>'
            arrows+=f'<path d="M{pt(a1,r-21)} L{pt(a1,r+21)} L{pt(a1+32)} Z" fill="{AMBER}" stroke="{AMBER}" stroke-width="5" stroke-linejoin="round"/>'
        return twigs("M-130 142 H306",7,"#77717E")+legs()+bird()+at(234,30,1,arrows)
    if name=="went wrong":
        # startled
        mark=f'<path d="M0 0 V42" stroke="{AMBER}" stroke-width="17" stroke-linecap="round"/><circle cy="72" r="10" fill="{AMBER}"/>'
        return twigs("M-130 142 H236",7,"#77717E")+at(0,0,1,f'<g transform="translate(0 92) scale(1.45 1) translate(0 -92)">{legs()}</g>')+bird(eyemode="big",gasp=True)+at(190,-160,1,mark)
    if name=="low battery":
        bat=f'<rect x="0" y="0" width="86" height="46" rx="8" fill="none" stroke="{CREAM}" stroke-width="9"/><rect x="93" y="13" width="10" height="20" rx="3" fill="{CREAM}"/><rect x="12" y="11" width="14" height="24" rx="3" fill="{AMBER}"/>'
        me=bird(eyemode="heavy",droop=19,sx=1.04,sy=.94,wingt="translate(0 8) rotate(-10 -8 10)")
        return at(0,37,1,me)+twigs("M-150 142 H240",7,"#77717E")+at(140,-130,1,bat)
    if name=="empty":
        # an empty card, waiting to be filled
        card=(f'<path d="M-58 -62 Q-58 -76 -44 -76 H26 L58 -44 V62 Q58 76 44 76 H-44 Q-58 76 -58 62 Z" fill="none" stroke="{CREAM}" stroke-width="8" stroke-dasharray="17 17" stroke-linecap="round" stroke-linejoin="round"/>'
              f'<path d="M-22 12 H22 M0 -10 V34" stroke="{AMBER}" stroke-width="13" stroke-linecap="round"/>')
        return twigs("M-130 142 H306",7,"#77717E")+legs()+bird(droop=14)+at(224,56,1,card)
    raise ValueError(name)
# x0,y0,x1,y1 of each pose
BOX={"hello":(-160,-200,215,137),"first start":(-154,-193,292,160),"asleep":(-176,-204,196,142),
     "updating":(-130,-193,310,146),"went wrong":(-134,-193,240,146),"low battery":(-160,-150,246,146),"empty":(-130,-193,310,146)}
def pose_at(name,cx,cy,h=None,w=None):
    x0,y0,x1,y1=BOX[name]
    s=min((h or 1e9)/(y1-y0),(w or 1e9)/(x1-x0))
    return at(cx-s*(x0+x1)/2,cy-s*(y0+y1)/2,s,pose(name))
