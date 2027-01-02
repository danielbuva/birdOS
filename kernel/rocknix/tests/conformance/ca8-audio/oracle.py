# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent post-assembly register checks and steady PCM comparison."""
import math

def inspect(rom,case):
    assert len(rom)==512*1024 and int.from_bytes(rom[28:32],'little')==0x200040
    assert rom[0x23]==(16 if case.color else 0)
    pc=64; mem={}; gates=[]
    while rom[pc]==0xf1:
        assert rom[pc+3]==0
        a=int.from_bytes(rom[pc+1:pc+3],'little');v=rom[pc+4];pc+=5
        if a in (0xb8,0xb9):
            gates.append((a,v))
            if len(gates)<=2:assert not mem
            else:assert mem
        else:
            assert gates==[(0xb9,170),(0xb8,170)] and a==0x7000+len(mem)
            mem[a]=v
    assert gates==[(0xb9,170),(0xb8,170),(0xb8,85),(0xb9,85)]
    assert rom[pc:pc+5]==bytes.fromhex('086f4e68fb') and all(x==255 for x in rom[pc+5:])
    p=bytes(mem.values());assert p[0]==0xf3
    i=1;atten=[[15]*4,[15]*4];latch=[None,None]
    tones=[None]*3;noise=None
    while p[i]==0x3e:
        assert p[i+2]==0x32 and p[i+4]==0x40 and p[i+3] in (0,1)
        side=p[i+3];v=p[i+1];i+=5
        if v&128:
            reg=(v>>4)&7;latch[side]=reg
            if reg&1:atten[side][reg//2]=v&15
            elif reg==6:assert side==0;noise=v&7
            else:assert side==1;tones[reg//2]=v&15
        else:
            reg=latch[side];assert side==1 and reg in (0,2,4)
            tones[reg//2]|=(v&63)<<4
    assert p[i:i+3]==bytes((0xc3,i&255,i>>8)) and i+3==len(p)
    assert tones==[200,306,414] and noise==(4 if case.white else 0)
    for side,name in enumerate(('right','left')):
        expected=[15]*4
        if case.channel>=0 and case.route in (name,'both'):expected[case.channel]=4
        assert atten[side]==expected
    return (len(mem),i//5)

def centered(values):
    mean=sum(values)/len(values)
    return [v-mean for v in values]

def rms(x):return math.sqrt(sum(v*v for v in x)/len(x))
def correlation(x,lag):
    a,b=x[:-lag],x[lag:]
    return sum(u*v for u,v in zip(a,b))/math.sqrt(sum(u*u for u in a)*sum(v*v for v in b))

def score(rate,channels,pcm,case):
    assert rate==48000 and channels==2 and len(pcm)>=48000
    raw=[list(pcm[-48000+side::2]) for side in (0,1)]
    xs=[centered(x) for x in raw]
    levels=[rms(x) for x in xs];assert len(xs[0])==24000
    observations=[]
    for idx,name in enumerate(('left','right')):
        active=case.channel>=0 and case.route in (name,'both')
        if not active:
            assert levels[idx]<=5,(case.name,name,levels)
            continue
        assert levels[idx]>=50,(case.name,name,levels)
        if case.lag:
            lag=case.lag
            observed=max(range(lag-2,lag+3),key=lambda k:correlation(xs[idx],k))
            corr=correlation(xs[idx],observed)
            assert abs(observed-lag)<=1 and corr>=.90,(case.name,lag,observed,corr)
            observations.append((name,lag,observed,round(corr,6)))
        else:
            # Public hardware notes do not settle the LFSR width. At fixed
            # clock/512, possible 15-/16-stage periodic repeats are 120/128.
            # Observe both rather than treating either as proven hardware.
            cs=[correlation(xs[idx],q) for q in (120,128)]
            if case.white:
                assert max(map(abs,cs))<.45,(case.name,cs)
            else:
                assert max(cs)>.90,(case.name,cs)
            observations.append((name,'noise correlations 120/128',*[round(v,6) for v in cs]))
    if case.route=='both':
        assert raw[0]==raw[1],(case.name,'stereo sides differ')
    return [round(v,2) for v in levels],observations
