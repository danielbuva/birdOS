"""Independent nominal NTSC oscillator/line and hardware divider calculation."""
from fractions import Fraction
from math import sqrt

# Two audio ticks per 228-color-clock line, nominal NTSC color oscillator.
AUDIO_HZ=Fraction(315_000_000,88*114)
PCM_HZ=48000
# Atari documented independent modes: maximal-length poly4/poly5/poly9
# recurrence periods 2**n-1, pure counter cycles 2/31/6/93.
MODES={1:15,4:2,5:2,6:31,8:511,9:31,10:31,12:6,13:6,14:93}
DIVIDERS={1:5,4:19,5:23,6:4,8:0,9:3,10:6,12:11,13:13,14:2}

def cases():
    yield "silence",0,4,19,0
    for ch in range(2):
        for mode,d in DIVIDERS.items():
            yield f"ch{ch}-mode{mode:x}",ch,mode,d,8

def initial_audio_registers(rom):
    # Decode only the ordinary straight-line setup (until first WSYNC).
    # No execution emulator, branches, or use of the source emitter.
    accumulator=None; registers={}; pc=0
    while pc<256:
        op=rom[pc];pc+=1
        if op in (0x78,0xD8,0x9A):
            continue
        if op==0xA2:
            pc+=1
        elif op==0xA9:
            accumulator=rom[pc];pc+=1
        elif op==0x85:
            assert accumulator is not None
            address=rom[pc];pc+=1
            if address==2:
                return registers
            if 0x15<=address<=0x1A:
                registers[address]=accumulator
        else:
            raise AssertionError(("unexpected setup opcode",op))
    raise AssertionError("no ordinary first WSYNC")


def period(mode,divider):
    return Fraction(PCM_HZ*MODES[mode]*(divider+1),1)/AUDIO_HZ

def score(data,mode,divider,volume):
    assert len(data)==24000
    mean=sum(data)/len(data)
    centered=[x-mean for x in data]
    rms=sqrt(sum(x*x for x in centered)/len(centered))
    if not volume:
        assert rms==0,("silent AC",rms)
        return None,None,rms
    assert rms>.01,("active AC too small",rms)
    expected=float(period(mode,divider))
    nearest=round(expected)
    def corr(lag):
        left=centered[:-lag];right=centered[lag:]
        return sum(a*b for a,b in zip(left,right))/sqrt(sum(a*a for a in left)*sum(b*b for b in right))
    best=max(range(max(1,nearest-2),nearest+3),key=corr)
    correlation=corr(best)
    return best,correlation,rms
