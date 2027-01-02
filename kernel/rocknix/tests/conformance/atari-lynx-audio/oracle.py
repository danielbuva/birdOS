"""Analytical direct square-wave periods and stereo routing, CC0."""
# For tap 0, inverted XOR feeds the complement of the old low bit:
# alternating output every timer reload. Period 2*(backup+1)*2**clock us.
# Literal periods for the independent 1us sample grid.
PARAMS=((12,31,3),(19,19,4),(27,11,5),(35,6,6))
PERIODS=(512,640,768,896)
def cases():
    silent=tuple((0,b,c) for _,b,c in PARAMS)
    yield 'silence',silent,0,(),()
    for ch in range(4):
        settings=tuple(p if i==ch else silent[i] for i,p in enumerate(PARAMS))
        yield f'solo{ch}',settings,0,(ch,),(ch,)
    for ch in range(4):
        settings=tuple(p if i==ch else silent[i] for i,p in enumerate(PARAMS))
        # Manufacturer MSTEREO disables each corresponding route when set.
        yield f'left{ch}',settings,1<<ch,(ch,),()
        yield f'right{ch}',settings,0x10<<ch,(),(ch,)
    yield 'split',PARAMS,0xa5,(0,2),(1,3)
    yield 'split-swap',PARAMS,0x5a,(1,3),(0,2)
    yield 'all',PARAMS,0,(0,1,2,3),(0,1,2,3)
    yield 'mute-all',PARAMS,0xff,(),()
def check_solo(samples,period):
    assert len(samples)==8192
    stable=samples[4096:]
    levels=set(stable)
    assert len(levels)==2 and min(levels)<0 and max(levels)==-min(levels)
    assert stable[:-period]==stable[period:],period
    assert not any(stable[:-p]==stable[p:] for p in range(1,period)),period
def mix(isolated,channels):
    return tuple(sum(isolated[ch][i] for ch in channels) for i in range(8192))
